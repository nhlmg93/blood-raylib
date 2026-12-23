"""Generate native Blood declarations and independent C prototype/link checks."""

import json
import re
import subprocess
from pathlib import Path

from gallery.inventory import calls as gallery_calls
from scan import aliases, callbacks, enums, funcs, metadata, src, structs

info = {f["name"]: f for f in metadata["functions"]}
assert info.keys() == {n for n, f in funcs.items() if f["header"] == "raylib"}
for name, official in info.items():
    function = funcs[name]
    actual = [function["ret"], *(p["type"] for p in function["params"])]
    if function["variadic"]:
        actual.append("...")
    expected = [
        official["returnType"],
        *(p["type"] for p in official.get("params", [])),
    ]
    if [s.replace(" ", "") for s in actual] != [s.replace(" ", "") for s in expected]:
        raise ValueError(f"rlparser/header drift: {name}: {expected} != {actual}")
Path("api.json").write_text(
    json.dumps(
        {
            "structs": structs,
            "functions": funcs,
            "aliases": aliases,
            "callbacks": callbacks,
        },
        indent=2,
    )
    + "\n"
)
primitive = {
    "int": "i32",
    "unsigned int": "u32",
    "float": "f32",
    "double": "f64",
    "char": "i8",
    "unsigned char": "u8",
    "long": "i64",
    "bool": "bool",
    "void": "()",
}


def blood(t, param=False):
    if param and t == "const char *":
        return "std.ffi.CStr"
    if t in callbacks:
        return "std.ffi.Ptr<u8>"
    if "*" in t:
        return "std.ffi." + ("Ptr" if t.startswith("const ") else "MutPtr") + "<u8>"
    if t in aliases:
        return blood(aliases[t])
    if m := re.fullmatch(r"(.*)\[(\d+)\]", t):
        return f"[{blood(m[1])}; {m[2]}]"
    t = t.removeprefix("const ")
    return primitive.get(t, t)


def ident(n):
    return (
        "r#" + n
        if n in ("type", "fn", "in", "match", "loop", "test", "move", "mut")
        else n
    )


out = [
    "// Generated Blood adaptation of raylib headers. See RAYLIB-LICENSE. Do not edit.",
    "namespace raylib",
    "",
]
for s in structs:
    out.extend(["@repr(C) @derive(Copy)", "pub struct " + s["name"] + " {"])
    for field in s["fields"]:
        out.append("    pub " + ident(field["name"]) + ": " + blood(field["type"]))
    out.extend(["}", ""])

macros = subprocess.check_output(
    ["clang", "-std=c11", "-I" + str(src), "-dM", "-E", "tools/headers.h"], text=True
)
for n, val in re.findall(
    r"^#define ((?:RL_|RAYLIB_VERSION_|MAX_TOUCH_POINTS)\w*) (0x[0-9A-Fa-f]+|[0-9]+)$",
    macros,
    re.MULTILINE,
):
    enums[n] = int(val, 0)
for n, target in re.findall(r"^#define (\w+) (\w+)$", macros, re.MULTILINE):
    if target in enums:
        enums[n] = enums[target]
for n, v in enums.items():
    typ = "u32" if n.startswith(("FLAG_", "GESTURE_")) or v > 2147483647 else "i32"
    out.append(f"pub const {n}: {typ} = {v}")
for n, body in re.findall(
    r"#define (\w+)\s+CLITERAL\(Color\)\{([^}]+)", (src / "raylib.h").read_text()
):
    fields = ", ".join(
        k + ": " + v.strip() for k, v in zip("rgba", body.split(","), strict=True)
    )
    out.append(f"pub const {n}: Color = Color {{ {fields} }}")
for name, value in [
    ("RL_CULL_DISTANCE_NEAR", 0.05),
    ("RL_CULL_DISTANCE_FAR", 4000.0),
    ("PI", 3.141592653589793),
    ("DEG2RAD", 0.01745329252),
    ("RAD2DEG", 57.29577951),
    ("EPSILON", 0.000001),
]:
    out.append(f"pub const {name}: f32 = {value:.12f}")

records = {s["name"] for s in structs}


def slot(t, param=False):
    typ = blood(t, param)
    return "Option<" + typ + ">" if "Ptr<" in typ else typ


def argument(p):
    typ = slot(p["type"], True)
    mode = "move " if typ in records else ""
    return mode + ident(p["name"]) + ": " + typ


out.extend(["", "pub extern service RL {"])
check = [
    '#include "headers.h"',
    '_Static_assert(sizeof(long)==8 && sizeof(void*)==8 && sizeof(int)==4 && sizeof(bool)==1, "LP64 required");',
]
for n, d in funcs.items():
    params = d["params"]
    ret = d["ret"]
    args = [p["type"] for p in params]
    if d["variadic"]:
        args.append("...")
    check.append(f"{ret} (*volatile check_{n})({', '.join(args) or 'void'}) = &{n};")
    if n in info:
        out.append("    // " + info[n]["description"])
    bp = ", ".join(argument(p) for p in params)
    result = "" if ret == "void" else " -> " + slot(ret)
    sym = "br_" + n if d["variadic"] or ret == "long" else n
    out.append(f'    fn {n}({bp}){result} = "{sym}"')
out.append("}")
# Additional borrowing forms for synchronous calls only: never for data
# Raylib may retain, resize at the outer level, or free.
out.extend(["", "pub extern service Buffer {"])
for n, d in funcs.items():
    if not (
        d["header"] == "rcamera"
        or n.startswith("DrawSpline")
        or n
        in {
            "CameraYaw",
            "Vector3OrthoNormalize",
            "QuaternionToAxisAngle",
            "MatrixDecompose",
            "UpdateCamera",
            "UpdateCameraPro",
            "DrawLineStrip",
            "DrawTriangleFan",
            "DrawTriangleStrip",
            "DrawTriangleStrip3D",
            "CheckCollisionPointPoly",
            "CheckCollisionLines",
            "GenTextureMipmaps",
            "DrawTextCodepoints",
            "rlMultMatrixf",
            "LoadImageFromMemory",
            "LoadWaveFromMemory",
            "DrawMeshInstanced",
            "LoadFileData",
            "GetCodepoint",
            "GetCodepointNext",
            "LoadImageAnim",
            "LoadImageAnimFromMemory",
        }
    ):
        continue
    args = []
    sliced = False
    for p in d["params"]:
        t = p["type"]
        if t.endswith(" *") and t != "const char *":
            mode = "" if t.startswith("const ") else "mut "
            args.append("@ptr " + mode + ident(p["name"]) + ": [" + blood(t[:-2]) + "]")
            sliced = True
        else:
            args.append(argument(p))
    if sliced:
        result = "" if d["ret"] == "void" else " -> " + slot(d["ret"])
        out.append(f'    fn {n}({", ".join(args)}){result} = "{n}"')
out.extend(["}", "", "pub extern service Nullable {"])
for n in ["LoadShader", "LoadShaderFromMemory", "LoadAutomationEventList"]:
    d = funcs[n]
    args = ", ".join(
        ident(p["name"]) + ": Option<std.ffi.Ptr<u8>>" for p in d["params"]
    )
    out.append(f'    fn {n}({args}) -> {slot(d["ret"])} = "{n}"')
out.append("}")
Path("raw.blood").write_text("\n".join(out) + "\n")
check.append("int main(void) { return 0; }")
Path(".deps/signatures.c").write_text("\n".join(check) + "\n")

# Keep the exact list of exercised entry points auditable, without presenting
# synthetic ABI tests as end-to-end tests of the underlying C library.
report = [
    "# API coverage",
    "",
    "Generated by `tools/generate.py` from the pinned headers and local call sites.",
    "`make verify` checks each prototype/link and each RL call against a C test double.",
    "The last two columns list **real-library call sites**, not an execution trace or a guarantee about all argument combinations. Gallery counts refer to distinct example entry files in [GALLERY.md](GALLERY.md), not shared helper modules. The gallery uses native Blood for raymath; its differential tests call the C oracle.",
    "",
    "| Header | Entry point | Binding | Workspace | Gallery ports |",
    "|---|---|---|---|---:|",
]
sources = {
    str(p): set(
        re.findall(r"\b(?:RL|Buffer|Nullable|Fragment)\.(\w+)\(", p.read_text())
    )
    for p in sorted([*Path(".").glob("*.blood"), *Path("tools").glob("*/*.blood")])
    if p.is_file() and p.name != "raw.blood"
}
gallery = [
    set.union(*gallery_calls(p.read_text())) for p in Path("examples").glob("*/*.blood")
]
for name, d in funcs.items():
    count = sum(name in calls for calls in gallery)
    names = (
        ", ".join(f"`{file}`" for file, calls in sources.items() if name in calls)
        or "—"
    )
    how = "literal only" if d["variadic"] else "direct"
    report.append(f"| {d['header']}.h | `{name}` | {how} | {names} | {count} |")
Path("COVERAGE.md").write_text("\n".join(report) + "\n")
