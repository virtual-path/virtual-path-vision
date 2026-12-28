using VirtualPathVision.Industrial;
using VirtualPathVision.Industrial.Plc;
using System.Text.RegularExpressions;

if (!OperatingSystem.IsLinux() || Environment.GetEnvironmentVariable("RTU_LOOPBACK_RUNNER") != "1" ||
    args.Length != 1 || !Regex.IsMatch(args[0], @"\A/dev/pts/[0-9]+\z"))
    throw new ArgumentException("Run through run.py with its newly created Linux pseudo-terminal.");

var checks = 0;
void Check(bool ok, string name)
{
    if (!ok) throw new InvalidOperationException(name);
    checks++;
}

var custom = Environment.GetEnvironmentVariable("RTU_LOOPBACK_CUSTOM") == "1";
using var client = new ModbusRtuPlcClient(new ModbusRtuPlcClientOptions
{
    PortName = args[0], TimeoutMilliseconds = 700,
    UnitId = (byte)(custom ? 17 : 1),
    RecipeRegisterBase = (ushort)(custom ? 4000 : 0),
    AlarmRegisterBase = (ushort)(custom ? 4200 : 100),
    DataBlockRegisterBase = (ushort)(custom ? 5000 : 200),
    DataBlockRegisterStride = (ushort)(custom ? 40 : 100),
    CoilBase = (ushort)(custom ? 6000 : 1000)
});
var states = new List<DeviceDriverState>();
client.OnStateChanged += states.Add;
Check(await client.ConnectAsync(), "connect");
Check(client.State == DeviceDriverState.Connected, "connected state");
var recipe = Enumerable.Range(0, 16).Select(i => (ushort)(0x1100 + i)).ToArray();
client.WriteBlock(1, 0, recipe);
Check(client.ReadBlock(1, 0, 16).SequenceEqual(recipe), "DB1 round trip");
Check(client.ReadBlock(2, 0, 8).SequenceEqual(Enumerable.Range(0, 8).Select(i => (ushort)(0x2200 + i))), "DB2 seeded alarms");
client.WriteBlock(3, 0, new ushort[] { 0x1234, 0xABCD });
Check(client.ReadBlock(3, 0, 2).SequenceEqual(new ushort[] { 0x1234, 0xABCD }), "DB3 mapping");
if (custom)
{
    client.WriteBlock(4, 3, new ushort[] { 0x5678, 0x9ABC });
    Check(client.ReadBlock(4, 3, 2).SequenceEqual(new ushort[] { 0x5678, 0x9ABC }), "custom DB4 stride and offset");
}
client.WriteBit(10, 0, true);
client.WriteBit(10, 4, true);
Check(client.ReadBit(10, 0) && client.ReadBit(10, 4), "M10 bits set");
client.WriteBit(10, 0, false);
Check(!client.ReadBit(10, 0) && client.ReadBit(10, 4), "M10 independent clear");
client.Disconnect();
Check(client.State == DeviceDriverState.Disconnected, "disconnected state");
try { client.ReadBlock(1, 0, 1); throw new Exception("disconnected read accepted"); }
catch (InvalidOperationException) { checks++; }
Check(await client.ConnectAsync(), "reconnect");
Check(client.ReadBlock(1, 0, 1)[0] == recipe[0], "state survives reconnect");
try { client.ReadBit(10, 8); throw new Exception("invalid bit accepted"); }
catch (ArgumentOutOfRangeException) { checks++; }
client.Disconnect();
Check(states.SequenceEqual(new[] { DeviceDriverState.Connecting, DeviceDriverState.Connected,
    DeviceDriverState.Disconnected, DeviceDriverState.Connecting, DeviceDriverState.Connected,
    DeviceDriverState.Disconnected }), "connection lifecycle");
Console.WriteLine($"RTU_CHECKS_PASSED={checks}");
