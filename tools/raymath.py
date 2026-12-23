"""Translate the vendored raymath.h scalar algorithms to Blood. Run at package root.

Clang supplies the preprocessed, typed expression tree (not executable code).
Keep C's expression order and f32 rounding; reject unfamiliar statement forms.
"""

import json
import subprocess
from pathlib import Path
from textwrap import indent

HEADER = Path("native/raymath.h")
SOURCE = HEADER.read_bytes()
FIELDS = {
    "Vector2": "xy",
    "Vector3": "xyz",
    "Vector4": "xyzw",
    "Matrix": [f"m{r + c * 4}" for r in range(4) for c in range(4)],
    "float3": "v",
    "float16": "v",
}
TYPES = {
    "float": "f32",
    "int": "i32",
    "Quaternion": "Vector4",
    "Vector3[3]": "[Vector3; 3]",
    "float[3]": "[f32; 3]",
}


def typ(node):
    t = node["type"]["qualType"].removesuffix(" *").removeprefix("const ")
    return TYPES.get(t, t)


def ident(n):
    return "depthRange" if n["name"] == "fn" else n["name"]


def expr(n):
    k = n["kind"]
    a = n.get("inner", [])
    if k == "DeclRefExpr":
        return ident(n["referencedDecl"])
    if k == "MemberExpr":
        return expr(a[0]) + "." + n["name"]
    if k == "ArraySubscriptExpr":
        return f"{expr(a[0])}[{expr(a[1])}]"
    if k == "ImplicitValueInitExpr":
        return "0.0"
    if k == "IntegerLiteral":
        return n["value"]
    if k == "FloatingLiteral":
        loc = n["range"]["begin"]
        loc = loc.get("spellingLoc", loc)
        pos = loc["offset"]
        text = SOURCE[pos : pos + loc["tokLen"]].decode().rstrip("fF")
        return "0.000000001" if text == "1e-9" else text
    if k in ("ImplicitCastExpr", "CStyleCastExpr", "ConstantExpr"):
        value = expr(a[0])
        if n.get("castKind") == "IntegralToFloating":
            assert value.lstrip("-").isdigit(), value
            return value + ".0"
        return value
    if k == "UnaryOperator":
        assert n["opcode"] in ("*", "-")
        return n["opcode"].strip("*") + expr(a[0])
    if k == "ParenExpr":
        return "(" + expr(a[0]) + ")"
    if k in ("BinaryOperator", "CompoundAssignOperator"):
        return f"{expr(a[0])} {n['opcode']} {expr(a[1])}"
    if k == "ConditionalOperator":
        return f"if {expr(a[0])} {{ {expr(a[1])} }} else {{ {expr(a[2])} }}"
    if k == "CallExpr":
        name = expr(a[0])
        if name[0].islower():
            assert name.endswith("f")
            base = name[:-1]
            name = "std.f32." + {"fabs": "abs", "fmax": "max", "fmin": "min"}.get(
                base, base
            )
        return name + "(" + ", ".join(map(expr, a[1:])) + ")"
    if k == "InitListExpr":
        t = typ(n)
        if t == "[Vector3; 3]":
            return "[" + ", ".join(map(expr, a)) + "]"
        if t in ("[f32; 3]", "float[16]"):
            assert not a and all(expr(v) == "0.0" for v in n["array_filler"])
            return "[0.0; 3]" if t == "[f32; 3]" else "[0.0; 16]"
        fields = [f"{field}: {expr(v)}" for field, v in zip(FIELDS[t], a, strict=True)]
        if sum(map(len, fields)) > 100:
            width = 4 if t == "Matrix" and max(map(len, fields)) < 28 else 1
            rows = [
                ", ".join(fields[i : i + width]) for i in range(0, len(fields), width)
            ]
            return t + " {\n    " + ",\n    ".join(rows) + "\n}"
        return t + " { " + ", ".join(fields) + " }"
    raise ValueError(k)


def assignment(node):
    """Wrap long sums between terms, without reordering or regrouping them."""
    line = expr(node)
    if len(line) <= 160 or node.get("opcode") != "=":
        return line
    lhs, rhs = node["inner"]
    if rhs["kind"] == "ParenExpr":
        rhs = rhs["inner"][0]
    terms = []
    while rhs.get("opcode") in ("+", "-"):
        left, right = rhs["inner"]
        terms.append(" " + rhs["opcode"] + "\n    " + expr(right))
        rhs = left
    return expr(lhs) + " = " + expr(rhs) + "".join(reversed(terms))


def block(n, depth=1):
    statements = n["inner"] if n["kind"] == "CompoundStmt" else [n]
    lines = []
    for s in statements:
        k = s["kind"]
        a = s.get("inner", [])
        if k == "DeclStmt":
            for v in a:
                value = expr(v["inner"][0])
                if typ(v) == "i32" and v["name"] == "result":
                    value = value.replace(" && ", " &&\n    ").replace(
                        " || ", " ||\n    "
                    )
                    value = f"if {value} {{ 1 }} else {{ 0 }}"
                lines.append(f"let {ident(v)}: {typ(v)} = {value}")
        elif k == "IfStmt":
            lines.append(f"if {expr(a[0])} {{")
            lines.extend(block(a[1], depth + 1))
            if len(a) == 3:
                lines.append("} else {")
                lines.extend(block(a[2], depth + 1))
            lines.append("}")
        elif k == "SwitchStmt":
            # QuaternionFromMatrix: one independent assignment group per axis.
            for item in a[1]["inner"]:
                if item["kind"] == "CaseStmt":
                    index, first = item["inner"]
                    lines.append(f"if {expr(a[0])} == {expr(index)} {{")
                    lines.append("    " + expr(first))
                elif item["kind"] == "BreakStmt":
                    lines.append("}")
                else:
                    lines.append("    " + expr(item))
        elif k == "ForStmt":
            # MatrixDecompose has the sole loop; indices in Blood are u64.
            assert expr(a[2]) == "i < 3" and a[3]["opcode"] == "++"
            lines.append("for i in 0..3 {")
            lines.extend(block(a[4], depth + 1))
            lines.append("}")
        elif k == "ReturnStmt":
            lines.append(("return " if depth > 1 else "") + expr(a[0]))
        else:
            lines.append(assignment(s))
    return [indent(line, "    ") for line in lines]


def mutations(node):
    if node.get("kind") == "CompoundAssignOperator" or node.get("opcode") == "=":
        yield expr(node["inner"][0]).split(".")[0]
    for sub in node.get("inner", []):
        yield from mutations(sub)


# Only component operations with matching Raymath semantics. In particular,
# quaternion multiplication isn't componentwise, and normalization, min/max
# and matrix operations have different exceptional cases or conventions.
VEC_METHODS = {
    "Add": "add",
    "Subtract": "sub",
    "Multiply": "mul",
    "Divide": "div",
    "Negate": "neg",
    "Scale": "scale",
    "Lerp": "lerp",
    "DotProduct": "dot",
    "Length": "length",
    "LengthSqr": "length_sq",
    "Distance": "distance",
    "DistanceSqr": "distance_sq",
    "AddValue": "add",
    "SubtractValue": "sub",
}


def adapters(n):
    fields = "xyzw"[:n]
    args = ", ".join(f"v.{c}" for c in fields)
    init = ", ".join(f"{c}: v.{c}" for c in fields)
    return f"""priv fn toMath{n}(v: Vector{n}) -> math.Vec{n} {{ math.Vec{n}.new({args}) }}
priv fn fromMath{n}(v: math.Vec{n}) -> Vector{n} {{ Vector{n} {{ {init} }} }}"""


def delegate(name, params, result):
    for family, n in [
        ("Vector2", 2),
        ("Vector3", 3),
        ("Vector4", 4),
        ("Quaternion", 4),
    ]:
        if name.startswith(family):
            break
    else:
        return None
    op = name.removeprefix(family)
    if family == "Quaternion" and op == "Multiply":
        return None
    method = "cross" if name == "Vector3CrossProduct" else VEC_METHODS.get(op)
    if not method:
        return None
    args = []
    for param in params:
        value = param["name"]
        if typ(param) != "f32":
            value = f"toMath{n}({value})"
        elif op.endswith("Value"):
            value = f"math.Vec{n}.splat({value})"
        args.append(value)
    call = f"{args[0]}.{method}({', '.join(args[1:])})"
    return call if result == "float" else f"fromMath{n}({call})"


def function(fn):
    *params, body = fn["inner"]
    result = typ(fn).split(" ")[0]
    ret = "" if result == "void" else " -> " + TYPES.get(result, result)
    args, copies = [], []
    changed = set(mutations(body))
    for param in params:
        name = param["name"]
        if param["type"]["qualType"].endswith("*"):
            name = "mut " + name
        elif name in changed:
            copies.append(f"    let {name} = {name}Input")
            name += "Input"
        args.append(name + ": " + typ(param))
    head = f"pub fn {fn['name']}({', '.join(args)}){ret} {{"
    docs = []
    for line in reversed(SOURCE[: fn["loc"]["offset"]].decode().splitlines()[:-1]):
        if not line.startswith("//"):
            break
        if not line.startswith("// TODO:"):
            text = line[2:].strip().replace("0.0f", "0.0").replace("1.0f", "1.0")
            docs.insert(0, "/// " + text)
    assert docs, fn["name"]
    call = delegate(fn["name"], params, result)
    if call:
        assert not copies
        return "\n".join([*docs, head, "    " + call, "}"])
    lines = block(body)
    # Return freshly computed values as tail expressions. Keep named results
    # where the algorithm incrementally assigns fields or modifies a value.
    if lines[-1] == "    result" and lines[-2].startswith("    let result: "):
        lines[-2:] = ["    " + lines[-2].split(" = ", 1)[1]]
    return "\n".join([*docs, head, *copies, *lines, "}"])


def main():
    tree = json.loads(
        subprocess.check_output(
            [
                "clang",
                "-x",
                "c",
                "-DRAYMATH_STATIC_INLINE",
                "-Xclang",
                "-ast-dump=json",
                "-fsyntax-only",
                HEADER,
            ]
        )
    )
    funcs = [
        function(n)
        for n in tree["inner"]
        if n["kind"] == "FunctionDecl"
        and n.get("inner")
        and n["inner"][-1]["kind"] == "CompoundStmt"
        and "includedFrom" not in n["loc"]
    ]
    assert len(funcs) == 146
    license = SOURCE.decode().split("   LICENSE: ", 1)[1].split("\n********", 1)[0]
    prefix = (
        "// Altered version of raymath.h: generated Blood port by tools/raymath.py.\n"
    )
    prefix += "// LICENSE: " + license.replace("\n*", "\n//") + "\nnamespace raylib"
    prefix += """

// Native raymath: no service or unsafe block required. Angles are radians.
// Quaternions use Vector4 (x, y, z, w); equality functions return 1 or 0.
// Use mut arguments for outputs, e.g. Vector3OrthoNormalize(mut a, mut b).
// Matrices store rows contiguously; MatrixToFloatV emits m0 through m15."""
    Path("raymath.blood").write_text(
        "\n\n".join([prefix, *(adapters(n) for n in (2, 3, 4)), *funcs]) + "\n"
    )


if __name__ == "__main__":
    main()
