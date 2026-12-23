"""Check the root library against the pinned native source and FFI inventory."""

import difflib
import re
from pathlib import Path

manifest = Path("package.blood").read_text()
actual = set(re.findall(r'"(\w+)"', manifest.split("symbols: [")[1].split("]")[0]))
expected = set(re.findall(r' = "(\w+)"', Path("raw.blood").read_text()))
if actual != expected:
    raise SystemExit(
        f"Update package.blood symbols: missing {expected - actual}, stale {actual - expected}"
    )
patch = ""
for path in sorted(Path("native").rglob("*")):
    if path.is_file() and path != Path("native/bridge.c"):
        source = Path(".deps/raylib/src") / path.relative_to("native")
        if path == Path("native/rglfw.m"):  # Compile Cocoa GLFW as Objective-C.
            source = source.with_suffix(".c")
        if path.read_bytes() != source.read_bytes():
            patch += "".join(
                difflib.unified_diff(
                    source.read_text().splitlines(True),
                    path.read_text().splitlines(True),
                    "a/" + str(path),
                    "b/" + str(path),
                )
            )
if patch != Path("tools/blood-ffi.patch").read_text():
    raise SystemExit("Native changes differ from tools/blood-ffi.patch")
