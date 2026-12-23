"""Generate headless Blood differential tests for every function in raymath.h."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Reuse the same named vectors in 2, 3 and 4 dimensions (truncate on the right).
VECTORS = {
    "A": (2, -3.25, 1.5, -4),
    "B": (-1.25, 5, 3, 2),
    "C": (3, 0.5, -2, 1),
    "D": (0.75, -1, 4, -2),
    "ZERO": (0, 0, 0, 0),
    "X": (1, 0, 0, 0),
    "Y": (0, 1, 0, 0),
}
MATRICES = {
    # Rows as declared in raylib, not flat m0..m15 order.
    "DENSE": (2, 1, -3, 5, 1, -2, 0.5, 3, 0, 1, 4, 1, 1, 0, -1, 2),
    "AFFINE": (0, -3, 0, 7, 2, 0, 0, -5, 0, 0, 4, 1, 0, 0, 0, 1),
    "ZERO": (0,) * 16,
    "MIRROR": (-2, 1, 1, 5, 0, 3, 1, 2, 0, 0, 1, 4, 0, 0, 0, 1),
}


def fixtures():
    for d in (2, 3, 4):
        for key, values in VECTORS.items():
            fields = ", ".join(f"{k}: {float(x)}" for k, x in zip("xyzw"[:d], values))
            yield f"const MC{d}_{key}: Vector{d} = Vector{d} {{ {fields} }}"
    for key, values in MATRICES.items():
        yield f"const MC_{key}: Matrix = Matrix {{"
        for row in range(4):
            yield "    " + ", ".join(
                f"m{4 * c + row}: {float(values[row * 4 + c])}" for c in range(4)
            )
        yield "}"


# Finite inputs: compare every component with a small mixed absolute/relative
# tolerance for f32 rounding across compilers. Equality predicates are exact.
HELPERS = """
fn mc_float(got: f32, expected: f32) -> bool {
    std.f32.abs(got - expected) <= 0.000001 * (1.0 + std.f32.abs(expected))
}

fn mc_int(got: i32, expected: i32) -> bool { got == expected }
"""


def comparisons():
    fields = {"Matrix": [f"m{i}" for i in range(16)]}
    for d in (2, 3, 4):
        fields[f"Vector{d}"] = "xyzw"[:d]
    for size in (3, 16):
        fields[f"float{size}"] = [f"v[{i}]" for i in range(size)]
    for ty, keys in fields.items():
        yield f"fn mc_{ty}(got: {ty}, expected: {ty}) -> bool {{"
        for key in keys:
            yield f"    if !mc_float(got.{key}, expected.{key}) {{ return false }}"
        yield "    true"
        yield "}\n"


# Each expression is evaluated identically for Blood and C. Use C alone to
# construct reference fixtures; no function under test supplies input.
CASES = {
    "Clamp": ["-4.0, -1.0, 3.0", "0.5, -1.0, 3.0", "5.0, -1.0, 3.0"],
    "Wrap": ["-7.5, -1.0, 3.0", "3.0, -1.0, 3.0", "12.5, -1.0, 3.0"],
    "Normalize": ["2.5, -1.0, 4.0", "7.0, 5.0, 2.0"],
    "Remap": ["2.5, -1.0, 4.0, 10.0, 2.0", "-2.0, 0.0, 1.0, 5.0, 9.0"],
    "Lerp": ["-3.0, 2.0, 0.25", "1.0, -2.0, 1.5"],
    "FloatEquals": ["-2.0, 1.0", "0.0, 0.0000005", "1000.0, 1000.0005", "1.0, 1.00001"],
    "MatrixFrustum": ["-2.0, 3.0, -1.0, 4.0, 0.125, 50.0"],
    "MatrixOrtho": ["-2.0, 3.0, -1.0, 4.0, 0.125, 50.0"],
    "MatrixPerspective": ["1.25, 1.5, 0.125, 50.0"],
    "MatrixLookAt": [
        "MC3_A, MC3_B, MC3_C",
        "MC3_X, MC3_ZERO, MC3_X",
        "MC3_A, MC3_A, MC3_Y",
    ],
    "MatrixRotate": ["MC3_A, 1.25", "MC3_Y, -0.25", "MC3_ZERO, 0.6"],
    "QuaternionFromMatrix": [f"RL.MatrixRotate{axis}(2.6)" for axis in "XYZ"]
    + ["RL.MatrixRotateXYZ(MC3_C)", "RL.MatrixRotateY(0.5)"],
    "QuaternionFromVector3ToVector3": [
        "MC3_A, MC3_B",
        "MC3_X, Vector3 { x: -1.0, y: 0.0, z: 0.0 }",
        "MC3_Y, Vector3 { x: 0.0, y: -1.0, z: 0.0 }",
        "MC3_ZERO, MC3_A",
    ],
    "QuaternionEquals": [
        "MC4_A, MC4_B",
        "MC4_A, MC4_A",
        "MC4_A, Vector4 { x: -2.0, y: 3.25, z: -1.5, w: 4.0 }",
    ],
    "QuaternionSlerp": [
        "MC4_X, MC4_Y, 0.25",
        "MC4_X, MC4_X, 0.4",
        "MC4_X, Vector4 { x: -0.6, y: 0.8, z: 0.0, w: 0.0 }, 0.35",
        "MC4_X, Vector4 { x: 0.96, y: 0.28, z: 0.0, w: 0.0 }, 0.7",
    ],
    "QuaternionFromAxisAngle": ["MC3_A, 1.25", "MC3_ZERO, 0.5"],
    "QuaternionNlerp": [
        "MC4_A, MC4_B, 0.3",
        "MC4_X, MC4_Y, 0.45",
        "MC4_ZERO, MC4_ZERO, 0.5",
    ],
    "QuaternionToEuler": ["RL.QuaternionFromEuler(0.4, -0.7, 1.2)", "MC4_A", "MC4_C"],
    "QuaternionNormalize": ["MC4_A", "MC4_ZERO"],
    "QuaternionInvert": ["MC4_B", "MC4_ZERO"],
    "Vector3RotateByAxisAngle": ["MC3_A, MC3_B, 1.25", "MC3_A, MC3_ZERO, 0.5"],
    "Vector3Perpendicular": ["MC3_A", "MC3_C", "MC3_D"],
    "Vector3Unproject": [
        "MC3_A, MC_DENSE, MC_AFFINE",
        "MC3_C, RL.MatrixPerspective(1.2, 1.6, 0.1, 100.0), RL.MatrixLookAt(MC3_A, MC3_B, MC3_Y)",
    ],
}
for d in (2, 3, 4):
    v, p = f"MC{d}_", f"Vector{d}"
    CASES[p + "Normalize"] = [v + "A", v + "ZERO"]
    # Raymath squares first; math.try_normalize rescales before squaring.
    for magnitude in ("1.0e-30", "1.0e30"):
        fields = ", ".join(f"{k}: {magnitude}" for k in "xyzw"[:d])
        CASES[p + "Normalize"].append(f"{p} {{ {fields} }}")
    CASES[p + "Distance"] = [f"{v}A, {v}B", f"{v}C, {v}D", f"{v}A, {v}A"]
    CASES[p + "Lerp"] = [f"{v}A, {v}B, {t}" for t in ("0.0", "1.0", "2.5", "-0.5")] + [
        f"{v}C, {v}D, 3.25"
    ]
    CASES[p + "MoveTowards"] = [
        f"{v}A, {v}B, {x}" for x in ("0.75", "20.0", "-1.0")
    ] + [f"{v}A, {v}A, 0.5"]
    CASES[p + "Equals"] = [f"{v}A, {v}B", f"{v}A, {v}A"]
    for axis in "xyzw"[:d]:
        fields = ", ".join(f"{k}: {1.0 if k == axis else 0.0}" for k in "xyzw"[:d])
        CASES[p + "Equals"].append(f"{v}ZERO, {p} {{ {fields} }}")
    if d != 4:
        CASES[p + "Clamp"] = [f"{v}A, {v}ZERO, RL.{p}One()", f"{v}B, {v}ZERO, {v}X"]
        CASES[p + "ClampValue"] = [
            f"{v}A, {lo}, {hi}" for lo, hi in ((1.0, 2.0), (5.0, 9.0), (1.0, 9.0))
        ] + [f"{v}ZERO, 1.0, 2.0"]
        CASES[p + "Refract"] = [
            f"{v}X, {v}Y, 0.5",
            f"{v}X, {v}Y, 1.25",
            f"{v}X, {v}Y, 1.0",
        ]


def default_cases(params):
    if not params:
        return [""]
    cases = []
    for keys, numbers, mats in [
        ("ABCD", ("0.375", "-1.25", "2.5", "0.25", "0.625"), ("DENSE", "AFFINE")),
        ("CDAB", ("-0.75", "1.5", "3.25", "0.75", "0.125"), ("AFFINE", "DENSE")),
    ]:
        args = []
        for i, param in enumerate(params):
            ty = param["type"].removeprefix("const ")
            if ty == "float":
                args.append(numbers[i])
            elif ty == "Matrix":
                args.append("MC_" + mats[i])
            else:
                d = "4" if ty == "Quaternion" else ty[-1]
                args.append(f"MC{d}_{keys[i]}")
        cases.append(", ".join(args))
    return cases


# Buffer uses @ptr mutable slices. Compare both in/out vectors or all output
# slots against independent storage passed to the port's mut parameters.
POINTER_CASES = {
    "Vector3OrthoNormalize": [
        ("", "MC3_A", "MC3_B"),
        ("", "MC3_ZERO", "MC3_A"),
        ("", "MC3_X", "MC3_X"),
    ],
    "QuaternionToAxisAngle": [
        (q, "MC3_B", "5.0")
        for q in (
            "MC4_A",
            "Vector4 { x: 0.0, y: 0.0, z: 0.0, w: 1.0 }",
            "Vector4 { x: 0.5, y: -0.5, z: 0.5, w: 0.5 }",
        )
    ],
    "MatrixDecompose": [
        (m, "MC3_A", "MC4_A", "MC3_B")
        for m in ("MC_DENSE", "MC_AFFINE", "MC_MIRROR", "MC_ZERO")
    ],
}


def pointer_tests(name, params):
    types = [
        p["type"].removesuffix(" *").replace("Quaternion", "Vector4")
        for p in params
        if "*" in p["type"]
    ]
    for n, (value, *initial) in enumerate(POINTER_CASES[name]):
        args = [value] if value else []
        refs = args.copy()
        for i, (ty, start) in enumerate(zip(types, initial, strict=True)):
            slot = f"out{n}_{i}"
            blood = "f32" if ty == "float" else ty
            yield f"let {slot}: {blood} = {start}"
            yield f"let ref{slot}: [{blood}; 1] = [{start}]"
            args.append(f"mut {slot}")
            refs.append(f"mut ref{slot}")
        yield f"{name}({', '.join(args)})"
        yield f"Buffer.{name}({', '.join(refs)})"
        for i, ty in enumerate(types):
            slot = f"out{n}_{i}"
            yield f"assert mc_{ty}({slot}, ref{slot}[0])"


def generate(functions):
    yield "// Generated by tools/mathcheck.py. Do not edit."
    yield "namespace raylib\n"
    yield from fixtures()
    yield HELPERS
    yield from comparisons()
    for name, fn in functions.items():
        yield f'test "raymath {name}" {{'
        if fn["ret"] == "void":
            yield "    provide { Buffer } {"
            for line in pointer_tests(name, fn["params"]):
                yield "        " + line
        else:
            yield "    provide { RL } {"
            ty = fn["ret"].replace("Quaternion", "Vector4")
            for args in CASES.get(name) or default_cases(fn["params"]):
                call = f"{name}({args})"
                yield f"        assert mc_{ty}({call}, RL.{call})"
        yield "    }"
        yield "}\n"


if __name__ == "__main__":
    api = json.loads((ROOT / "api.json").read_text())
    functions = {n: f for n, f in api["functions"].items() if f["header"] == "raymath"}
    assert (
        len(functions) == 146
        and (CASES.keys() | POINTER_CASES.keys()) <= functions.keys()
    )
    (ROOT / "raymath_tests.blood").write_text("\n".join(generate(functions)))
