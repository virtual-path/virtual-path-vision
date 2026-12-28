# Modbus RTU serial loopback check

This optional Linux check links the unmodified `ModbusRtuPlcClient` and mapping
sources into a small .NET 8 executable. A Python 3 standard-library slave uses
a Linux pseudo-terminal pair. No PLC, external network, serial driver install,
or production configuration is required. The runner verifies request CRCs and
independently checks the slave's register and coil memory.

From the repository root on Linux with the .NET 8 SDK and Python 3:

```sh
dotnet publish scripts/rtu-loopback-check/RtuLoopbackCheck.csproj -c Release -r linux-x64 --self-contained true -o /tmp/rtu-loopback-publish
python3 scripts/rtu-loopback-check/run.py /tmp/rtu-loopback-publish
```

The runner stages the executable in a temporary directory, opens a local PTY,
and removes the temporary files and closes the PTY after the check. It uses
invariant globalization for this numeric protocol test. The expected result
includes `RTU_CHECKS_PASSED=13`, `crc_checked: true`, and
`slave_memory_verified: true`. It exits nonzero on failure or timeout.

Coverage includes DB1 write/readback, seeded DB2 alarms, DB3 mapping, independent
M10 coil changes, disconnect/reconnect and invalid bit offsets. It exercises
the real serial-port and NModbus RTU paths with synthetic data. A PTY does not
verify UART timing, electrical RS-485, real PLC acknowledgement logic, Windows
COM drivers, or physical hardware. The check is not part of the default suite.

## Custom address and unit check

Run the same executable with `python3 scripts/rtu-loopback-check/run.py /tmp/rtu-loopback-publish --custom`.
This opt-in case uses unit 17, recipe base 4000, alarm base 4200, data-block
base 5000 with stride 40, and coil base 6000. The slave rejects other unit IDs
and checks its own register and coil memory. The client also round-trips DB4
at offset 3 to exercise the stride. The default check remains unchanged.
This tests software address mapping over a PTY, not a physical RS-485 device.

## Optional GitHub Actions run

In the Build workflow, select **Run workflow** and enable
`run_rtu_loopback` to run the Linux PTY check. Push and pull request
builds keep their existing behavior. The job publishes the isolated harness
and runs the same Python slave and assertions shown above. It does not
connect to a PLC or require secrets. A passing run covers software loopback
only; physical timing and hardware acceptance remain separate.
