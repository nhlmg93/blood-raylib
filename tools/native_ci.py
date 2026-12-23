"""Headless package gates for native hosts, not a rendered-frame test."""

import platform
import subprocess

print(platform.platform(), platform.machine(), flush=True)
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
