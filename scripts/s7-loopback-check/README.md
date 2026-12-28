# S7 software loopback check

This optional check links the production `S7PlcClient` source and uses the
python-snap7 3.9.1 software server on an ephemeral **127.0.0.1** port. It never
connects to a PLC or reads a configured device address. It uses synthetic data
and writes only to the in-process server's DB1 and memory area.

From the repository root, with .NET 8 and Python available

```powershell
python -m venv .venv-s7-check
& ./.venv-s7-check/Scripts/python.exe -m pip install -r scripts/s7-loopback-check/requirements.txt
dotnet build scripts/s7-loopback-check/S7LoopbackCheck.csproj
& ./.venv-s7-check/Scripts/python.exe scripts/s7-loopback-check/run.py
```

The check verifies the 16-word DB1 round trip, eight seeded DB2 words,
M10.0/M10.1/M10.4 behavior, connection state and selected invalid inputs.
It also checks the server-side bytes independently and stops the server in a
`finally` block. It does not validate real PLC firmware, network timing,
hardware access permissions or physical machine behavior. It does not test
Modbus RTU or claim a full hardware acceptance.

## Optional test-runner integration

After the setup above, run the same check through the headless test entry point:

```powershell
dotnet run --project VirtualPathVision.Tests -- --only s7
```

The runner uses `.venv-s7-check` when present. Set `S7_LOOPBACK_PYTHON` to an
explicit Python executable to select another environment; otherwise it probes
`python` and, on Windows, the `py -3` launcher (the Microsoft Store
`python.exe` alias is skipped). If Python or `python-snap7` is absent, the
check reports **SKIP**; an installed but failing simulator or an invalid
explicit executable fails the check. The normal test run does not start the
simulator unless `RUN_S7_LOOPBACK=1` is set. CI can install the pinned
requirements, build the S7 project as above and opt in with that variable or
`--only s7`. No physical PLC address is accepted.

## Optional Linux CI

In **Build → Run workflow**, select `run_s7_loopback` to publish the isolated
Linux harness and run it against the pinned Python simulator. The job is
skipped for pushes and pull requests and needs only read access to contents.
It uses synthetic data on an ephemeral loopback port, without secrets or PLC
network access. To run the same published executable locally on Linux:

```sh
dotnet publish scripts/s7-loopback-check/S7LoopbackCheck.csproj -c Release -r linux-x64 --self-contained true -o /tmp/s7-loopback-publish
python3 scripts/s7-loopback-check/run.py /tmp/s7-loopback-publish/S7LoopbackCheck
```
