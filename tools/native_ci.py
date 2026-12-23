"""Headless package gates for native hosts, not a rendered-frame test."""

import platform
import subprocess
import sys
from pathlib import Path

print(platform.platform(), platform.machine(), flush=True)
# Re-probe the target C ABI rather than assuming it matches x86-64 Linux.
layout = Path("abi_tests.blood")
expected = layout.read_text()
subprocess.run([sys.executable, "tools/abi.py"], check=True)
if layout.read_text() != expected:
    raise SystemExit("native record layouts differ from the published bindings")
subprocess.run([sys.executable, "tools/calls.py"], check=True)
for command in (
    "--version",
    "pkg fetch",
    "check",
    "test",
    "test --release",
    "test --release --seeds 256",
    "lint",
    "run app.main",
    "build showcase.main -o "
    + ("showcase.exe" if platform.system() == "Windows" else "showcase"),
):
    print(f"::group::blood {command}", flush=True)
    subprocess.run(["blood", *command.split()], check=True)
    print("::endgroup::", flush=True)
