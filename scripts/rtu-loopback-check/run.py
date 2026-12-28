"""Linux-only isolated Modbus RTU slave on a pseudo-terminal; no network or hardware."""
import collections
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc.to_bytes(2, "little")


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--custom") or not sys.platform.startswith("linux"):
        raise SystemExit("Usage: python3 run.py /absolute/path/to/publish-directory [--custom] (Linux)")
    with tempfile.TemporaryDirectory(prefix="rtu-loopback-") as temp:
        stage = os.path.join(temp, "app")
        shutil.copytree(sys.argv[1], stage)
        executable = os.path.join(stage, "RtuLoopbackCheck")
        os.chmod(executable, 0o700)
        run_check(executable, custom=len(sys.argv) == 3)


def run_check(executable, custom=False):
    # Imported lazily so non-Linux launches get the usage message instead of ModuleNotFoundError.
    import pty
    import tty

    master, slave = pty.openpty()
    tty.setraw(slave)
    port = os.ttyname(slave)
    unit = 17 if custom else 1
    recipe_base, alarm_base, data_base, coil_base = (4000, 4200, 5000, 6000) if custom else (0, 100, 200, 1000)
    registers = {alarm_base + i: 0x2200 + i for i in range(8)}
    coils = {}
    counts = collections.Counter()
    pending = bytearray()
    process = None
    try:
        # The isolated harness uses no culture-dependent operations or ICU data.
        env = dict(os.environ, DOTNET_SYSTEM_GLOBALIZATION_INVARIANT="1", RTU_LOOPBACK_RUNNER="1", RTU_LOOPBACK_CUSTOM="1" if custom else "0")
        process = subprocess.Popen([executable, port], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        deadline = time.monotonic() + 30
        while process.poll() is None:
            if time.monotonic() > deadline:
                raise TimeoutError("RTU check timed out")
            if not select.select([master], [], [], 0.1)[0]:
                continue
            pending.extend(os.read(master, 4096))
            while len(pending) >= 2:
                function = pending[1]
                if function not in (1, 3, 5, 16):
                    raise ValueError(f"Unexpected function {function}")
                if function == 16 and len(pending) < 7:
                    break
                length = 9 + pending[6] if function == 16 else 8
                if len(pending) < length:
                    break
                frame = bytes(pending[:length]); del pending[:length]
                if frame[0] != unit or crc16(frame[:-2]) != frame[-2:]:
                    raise ValueError("Invalid unit or CRC")
                counts[function] += 1
                address = int.from_bytes(frame[2:4], "big")
                quantity = int.from_bytes(frame[4:6], "big")
                if function == 3:
                    payload = b"".join(registers.get(address + i, 0).to_bytes(2, "big") for i in range(quantity))
                    response = bytes((unit, 3, len(payload))) + payload
                elif function == 1:
                    payload = bytearray((quantity + 7) // 8)
                    for i in range(quantity):
                        if coils.get(address + i, False):
                            payload[i // 8] |= 1 << (i % 8)
                    response = bytes((unit, 1, len(payload))) + payload
                elif function == 5:
                    if quantity not in (0, 0xFF00):
                        raise ValueError("Invalid coil value")
                    coils[address] = quantity == 0xFF00
                    response = frame[:-2]
                else:
                    if frame[6] != quantity * 2:
                        raise ValueError("Invalid register byte count")
                    for i in range(quantity):
                        registers[address + i] = int.from_bytes(frame[7 + 2*i:9 + 2*i], "big")
                    response = frame[:6]
                os.write(master, response + crc16(response))
        stdout, stderr = process.communicate(timeout=3)
        if process.returncode != 0:
            raise RuntimeError(stderr.decode(errors="replace")[:2000])
        if b"RTU_CHECKS_PASSED=" not in stdout or pending:
            raise RuntimeError("Incomplete client check")
        if [registers.get(recipe_base + i) for i in range(16)] != list(range(0x1100, 0x1110)):
            raise RuntimeError("DB1 slave memory mismatch")
        if [registers.get(data_base + i) for i in range(2)] != [0x1234, 0xABCD]:
            raise RuntimeError("DB3 slave memory mismatch")
        if custom and [registers.get(5043 + i) for i in range(2)] != [0x5678, 0x9ABC]:
            raise RuntimeError("Custom DB4 slave memory mismatch")
        if coils.get(coil_base + 80) is not False or coils.get(coil_base + 84) is not True:
            raise RuntimeError("Coil slave memory mismatch")
        if not all(counts[f] > 0 for f in (1, 3, 5, 16)):
            raise RuntimeError("Expected RTU functions were not exercised")
        print(json.dumps({"client": stdout.decode().strip(), "crc_checked": True,
                          "slave_memory_verified": True, "requests_by_function": counts,
                          "transport": "Linux PTY", "physical_hardware": False, "custom_mapping": custom, "unit_id": unit}))
    finally:
        if process is not None and process.poll() is None:
            process.kill(); process.wait()
        os.close(master); os.close(slave)


if __name__ == "__main__":
    main()
