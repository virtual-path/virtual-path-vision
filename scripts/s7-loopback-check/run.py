"""Run the linked S7 adapter against an isolated, loopback-only software server."""
import json
import socket
import subprocess
import sys
from pathlib import Path

from snap7.server import Server
from snap7.type import SrvArea

HERE = Path(__file__).resolve().parent
if len(sys.argv) > 2:
    raise SystemExit("Usage: run.py [published-harness-executable]")
if len(sys.argv) == 2:
    executable = Path(sys.argv[1]).resolve(strict=True)
    if not executable.is_file():
        raise SystemExit("Published harness must be a file.")
    command = [str(executable)]
else:
    command = ["dotnet", "run", "--project", str(HERE / "S7LoopbackCheck.csproj"), "--no-restore", "--"]
server = Server(log=False, max_clients=1)
server.host = "127.0.0.1"
db1 = bytearray(32)
db2 = bytearray().join((0xA100 + i).to_bytes(2, "big") for i in range(8))
memory = bytearray(32)
memory[10] = 2
server.register_area(SrvArea.DB, 1, db1)
server.register_area(SrvArea.DB, 2, db2)
server.register_area(SrvArea.MK, 0, memory)
with socket.socket() as reservation:
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
server.start(tcp_port=port)
try:
    subprocess.run(
        [*command, str(port)],
        check=True, timeout=30,
    )
    expected = b"".join((0x1200 + i).to_bytes(2, "big") for i in range(16))
    if bytes(db1) != expected or memory[10] != 0x12:
        raise AssertionError("Independent server-side memory verification failed")
    print(json.dumps({"server": "python-snap7 3.9.1", "bind": "loopback", "server_memory_verified": True}))
finally:
    server.stop()
