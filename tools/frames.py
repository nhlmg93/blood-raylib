"""Run upstream C and Blood against the same resources and GL driver."""

import shutil
import subprocess as sp
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RAY = ROOT / ".deps/raylib"
CASES = [
    "core_basic_window",
    "core_input_keys",
    "core_3d_camera_mode",
    "textures_logo_raylib",
    "shaders_shapes_textures",
    "audio_sound_loading",
]


def reference(folder, case):
    category = case.split("_")[0]
    resources = RAY / "examples" / category / "resources"
    if resources.exists():
        (folder / "resources").symlink_to(resources)
    flags = {
        "core_input_keys": ["-DKEYS", "-DCOUNT=12"],
        "audio_sound_loading": ["-DAUDIO", "-DCOUNT=1"],
    }
    sp.run(
        [
            "cc",
            "-I",
            RAY / "src",
            "-I",
            RAY / "examples",
            "-DPLATFORM_DESKTOP",
            f'-DEXAMPLE="{category}/{case}.c"',
            *flags.get(case, ["-DCOUNT=1"]),
            ROOT / "tools/frames.c",
            RAY / "src/libraylib.a",
            "-lGL",
            "-lX11",
            "-lm",
            "-lpthread",
            "-ldl",
            "-o",
            folder / "reference",
        ],
        check=True,
    )
    sp.run([folder / "reference"], cwd=folder, check=True, timeout=30)
    return folder / "reference.png"


def pixels(path):
    identify = ["magick", "identify"] if shutil.which("magick") else ["identify"]
    size = sp.check_output([*identify, "-format", "%wx%h", path])
    if size != b"800x450":
        raise ValueError(f"Unexpected dimensions {size!r}: {path}")
    data = sp.check_output(
        [shutil.which("magick") or "convert", path, "-depth", "8", "RGBA:-"]
    )
    if len(data) != 800 * 450 * 4 or data == data[:4] * (800 * 450):
        raise ValueError(f"Invalid or blank capture: {path}")
    return data


def run(folder, command):
    (folder / ".deps").symlink_to(ROOT / ".deps")
    sp.run(command, cwd=folder, check=True, timeout=60)
    failures = []
    for case in CASES:
        work = folder / case
        work.mkdir()
        c = pixels(reference(work, case))
        blood = pixels(folder / (case + ".png"))
        delta = max(abs(x - y) for x, y in zip(c, blood))
        print(f"{case}: max absolute RGBA difference = {delta}/255", flush=True)
        if delta > 1:
            failures.append(case)
    if failures:
        sys.exit("Frame mismatch: " + ", ".join(failures))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python3 tools/frames.py PATH_TO_BINARY [ARGS...]")
    with TemporaryDirectory() as tmp:
        run(Path(tmp), [Path(sys.argv[1]).resolve(), *sys.argv[2:]])
