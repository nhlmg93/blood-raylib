import json
import subprocess
from pathlib import Path

src = Path(".deps/raylib/src")
metadata = json.loads(
    (src.parent / "tools/rlparser/output/raylib_api.json").read_text()
)
ast = json.loads(
    subprocess.check_output(
        [
            "clang",
            "-std=c11",
            "-I" + str(src),
            "-Xclang",
            "-ast-dump=json",
            "-fsyntax-only",
            "tools/headers.h",
        ]
    )
)
structs = []
funcs = {}
enums = {}
aliases = {}
callbacks = {}
# Clang elides repeated file names in its JSON source locations.
header = ""


def fields(inner, kind):
    return [
        {
            "name": f.get("name"),
            "type": f["type"]["qualType"].replace("_Bool", "bool"),
        }
        for f in inner
        if f["kind"] == kind
    ]


for d in ast["inner"]:
    loc = d.get("loc", {})
    if "file" in loc:
        header = Path(loc["file"]).stem
    if loc.get("includedFrom", {}).get("file") != "tools/headers.h":
        continue
    n = d.get("name")
    k = d["kind"]
    inner = d.get("inner", [])

    if k == "RecordDecl" and d.get("completeDefinition"):
        structs.append(
            {"name": n, "fields": fields(inner, "FieldDecl"), "header": header}
        )
    if k == "TypedefDecl":
        t = d["type"]["qualType"].replace("_Bool", "bool")
        if structs and not structs[-1]["name"]:
            structs[-1]["name"] = n
        if "(*" in t:
            callbacks[n] = t
        elif t != n and not t.startswith(("enum ", "struct ")):
            aliases[n] = t
    if k == "FunctionDecl":
        funcs[n] = {
            "header": header,
            "ret": d["type"]["qualType"].replace("_Bool", "bool").split("(")[0].strip(),
            "params": fields(inner, "ParmVarDecl"),
            "variadic": d.get("variadic", False),
        }
    if k == "EnumDecl":
        v = -1
        for e in inner:
            if e["kind"] != "EnumConstantDecl":
                continue
            v += 1
            if e.get("inner"):
                x = e["inner"][0]
                while "value" not in x:
                    x = x["inner"][0]
                v = int(x["value"])
            enums[e["name"]] = v
