"""Exercise every generated RL signature against a harmless typed C test double.

Never feed invented handles to Raylib. Compare nonzero argument/return markers
(including every aggregate field) on both sides of the real Blood C ABI.
"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

api = json.loads(Path("api.json").read_text())
aliases, callbacks = api["aliases"], api["callbacks"]
records = {s["name"]: s["fields"] for s in api["structs"]}


def marker(t, i, path, checks, c_side):
    t = t.removeprefix("const ")
    if t in aliases:
        return marker(aliases[t], i, path, checks, c_side)
    if t in records:
        fields = []
        for j, f in enumerate(records[t]):
            n = f["name"]
            if not c_side and n == "type":
                n = "r#type"
            x = marker(f["type"], i + j, path + "." + n, checks, c_side)
            fields.append((("" if c_side else ".") + n + (": " if c_side else "=")) + x)
        return (t if c_side else "(" + t + ")") + " { " + ", ".join(fields) + " }"
    if m := re.fullmatch(r"(.*)\[(\d+)\]", t):
        vals = [
            marker(m[1], i + j, f"{path}[{j}]", checks, c_side)
            for j in range(int(m[2]))
        ]
        return ("[" if c_side else "{") + ", ".join(vals) + ("]" if c_side else "}")
    if "*" in t or t in callbacks:
        if c_side:
            checks.append(f"{path} == NULL")
            if "." in path:
                return "std.ffi.MutPtr<u8>.null()"
            return ".None"
        checks.append(f"{path}.is_none()" if "." not in path else f"{path}.is_null()")
        return "NULL"
    if t == "int64_t":  # Win64 C long is widened by the bridge.
        checks.append(f"{path} == -7")
        return "-7"
    x = "true" if t == "bool" else str(i) + (".5" if t in ("float", "double") else "")
    checks.append(f"{path} == {x}")
    return x


c = ["#include <stdlib.h>", "#include <stdint.h>", '#include "headers.h"']
b = ["namespace raylib"]
raw = Path("raw.blood").read_text().split("pub extern service RL {")[1].split("\n}")[0]
for idx, (name, f) in enumerate(api["functions"].items()):
    if idx % 20 == 0:
        if idx:
            b.append("} }")
        b.append(f'test "call ABI {idx}" {{ provide {{ RL }} {{')
    args = []
    params = []
    checks = []
    for j, p in enumerate(f["params"]):
        t = p["type"]
        key = f"p{j}"
        params.append(f"{t} {key}")
        if t == "const char *":
            args.append('c"abc"')
            checks.append(key + "[1]=='b'")
        else:
            args.append(marker(t, j + 1, key, checks, True))
    ret = f["ret"]
    sym = "br_" + name if f["variadic"] or ret == "long" else name
    if ret == "long":
        ret = "int64_t"
    call = f"RL.{name}({', '.join(args)})"
    c.append(f"{ret} stub_{sym}({', '.join(params) or 'void'}) {{")
    if checks:
        c.append("if (!(" + " && ".join(checks) + ")) abort();")
    if ret == "void":
        b.append(call)
    else:
        checks = []
        key = f"v{idx}"
        value = marker(ret, 7, key, checks, False)
        c.append("return " + value + ";")
        b.append(f"let {key} = {call}")
        b.extend("assert " + x for x in checks)
    c.append("}")
b.append("} }")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "package.blood").write_text(
        'Package { name: "raylib", ffi: Ffi { symbols: ["stub_*"], common: Link { c_sources: ["calls.c"], include_dirs: ["inc"] } } }'
    )
    (root / "inc").mkdir()
    for h in ["raylib", "raymath", "rcamera", "rgestures", "rlgl"]:
        (root / f"inc/{h}.h").write_bytes(Path(f"native/{h}.h").read_bytes())
    (root / "inc/headers.h").write_bytes(Path("tools/headers.h").read_bytes())
    (root / "calls.c").write_text("\n".join(c) + "\n")
    (root / "raw.blood").write_text(
        Path("raw.blood").read_text().split("pub extern service RL {")[0]
        + "pub extern service RL {"
        + raw.replace(' = "', ' = "stub_')
        + "\n}\n"
    )
    (root / "calls_tests.blood").write_text("\n".join(b) + "\n")
    subprocess.run(
        ["blood", "test", "--engine", "native", "--release"], cwd=root, check=True
    )
