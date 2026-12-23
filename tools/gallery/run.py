"""Build Blood examples, play one, or compare deterministic C/Blood frames."""

import argparse
import json
import os
import re
import shutil
import signal
import struct
import subprocess as sp
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

from inventory import MATH, calls

# One X server cannot give two windows focus at once. Native builds can
# overlap, but a C/port capture pair has exclusive use of the display.
DISPLAY_LOCK = Lock()


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / ".deps/raylib/src"
EXAMPLES = SRC.parent / "examples"
GALLERY = ROOT / ".deps/gallery"
REPLAY = Path(__file__).with_name("replay.c").resolve()
ARCHIVE = SRC / "libraylib.a"
LIBS = ["GL", "X11", "m", "pthread", "dl"]
FLAGS = ["-DPLATFORM_DESKTOP", "-DSUPPORT_GPU_SKINNING=1"]


# These are compile-time features, not switches a running port can enable.
VARIANTS = {
    "shaders_rlgl_compute": "GRAPHICS=GRAPHICS_API_OPENGL_43",
    "core_custom_frame_control": "CUSTOM_CFLAGS=-DSUPPORT_CUSTOM_FRAME_CONTROL=1",
}


def archive_for(name, tmp):
    folder = tmp / name / "src"
    shutil.copytree(SRC, folder, ignore=shutil.ignore_patterns("*.o", "*.a", "*.so"))
    sp.run(
        ["make", "-j4", "-C", folder, "PLATFORM=PLATFORM_DESKTOP", VARIANTS[name]],
        check=True,
        stdout=sp.DEVNULL,
    )
    return folder / "libraylib.a"


def wrapped(archive, dest):
    names = re.findall(r"^// WRAP:\s*(.*)$", REPLAY.read_text(), re.MULTILINE)
    if not names:
        raise ValueError("missing // WRAP: symbols in replay.c")
    args = [f"--redefine-sym={n}=real_{n}" for n in " ".join(names).split()]
    sp.run(["objcopy", *args, archive, dest], check=True)
    return dest


def link(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, dest)
    except OSError:
        shutil.copyfile(source, dest)


def port_source(source):
    return ROOT / "examples" / source.parent.name / (source.stem + ".blood")


def build(source, folder, archive, replay, log):
    # Each compiler store can take 75+ MB. Keep only the generated sources,
    # diagnostics and executable; never reuse a stale manifest or native cache.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        for file in [
            ROOT / "raw.blood",
            ROOT / "raymath.blood",
            ROOT / "native/bridge.c",
        ]:
            shutil.copyfile(file, work / file.name)
        sources = ["bridge.c"]
        main = port_source(source)
        shutil.copyfile(main, work / "main.blood")
        text = main.read_text()
        for filename, marker in [
            ("formatting", "gallery"),
            ("gui", "Gui.Gui"),
            ("easing", "Ease"),
            ("lights", "createLight("),
        ]:
            support = ROOT / "examples" / (filename + ".blood")
            if marker in text and support.exists():
                shutil.copyfile(support, work / support.name)
        if replay:
            shutil.copyfile(REPLAY, work / "replay.c")
            sources.append("replay.c")
        inc = work / "include"
        for header in [*SRC.glob("*.h"), *source.parent.glob("*.h")]:
            link(header, inc / header.name)
        if source.parent.name == "others":
            for header in (source.parent / "resources").glob("*.h"):
                link(header, inc / "resources" / header.name)
            for header in (SRC / "external/glfw/include/GLFW").glob("*.h"):
                link(header, inc / "GLFW" / header.name)
            link(SRC / "external/glad.h", inc / "glad.h")
        # Build unmodified single-header dependencies only when used. The
        # applications and all custom logic are Blood. Never append to a
        # hard-linked archive shared by the reference or another example.
        deps = []
        if "Gui.Gui" in text:
            deps.append(("raygui", "RAYGUI_IMPLEMENTATION"))
        if source.stem == "core_screen_recording":
            deps.append(("msf_gif", "MSF_GIF_IMPL"))
        local = work / "lib/libraylib.a"
        if deps:
            local.parent.mkdir()
            shutil.copyfile(archive, local)
            for name, define in deps:
                execute(
                    [
                        "clang",
                        "-x",
                        "c",
                        "-Iinclude",
                        *FLAGS,
                        "-D" + define,
                        "-c",
                        "include/" + name + ".h",
                        "-o",
                        name + ".o",
                    ],
                    work,
                    log,
                    60,
                )
                execute(["ar", "rcs", local, name + ".o"], work, log, 60)
        else:
            link(archive, local)
        flags = FLAGS + (
            ["-DGRAPHICS_API_OPENGL_33"] if source.stem == "rlgl_standalone" else []
        )
        (work / "package.blood").write_text(
            """Package {{
    name: "raylib"
    entry: "raylib.main"
    deps: [Dep {{ name: "math", source: .Blood }}]
    ffi: Ffi {{ symbols: ["*"], linux: Link {{
        include_dirs: ["include"]
        lib_dirs: ["lib"]
        c_sources: {}
        c_flags: {}
        libs: {}
    }} }}
}}
""".format(*tuple(map(json.dumps, [sources, flags, ["raylib", *LIBS]])))
        )
        execute(["blood", "pkg", "lock"], work, log, 60)
        execute(["blood", "build", "--dev", "-o", "port"], work, log, 120)
        (work / "port").replace(folder / ("replay-port" if replay else "port"))


def reference(source, folder, archive, log):
    includes = [SRC, SRC / "external", SRC / "external/glfw/include", source.parent]
    clang = ["clang", "-std=gnu11", *FLAGS, *(f"-I{d}" for d in includes)]
    standalone = source.stem == "rlgl_standalone"
    replay_flags = ["-DREPLAY_GLFW_ONLY"] if standalone else []
    execute([*clang, *replay_flags, "-c", REPLAY, "-o", "replay.o"], folder, log, 60)
    flags = ["-DGRAPHICS_API_OPENGL_33"] if standalone else []
    execute(
        [
            *clang,
            *flags,
            source,
            "replay.o",
            archive,
            *(f"-l{x}" for x in LIBS),
            "-o",
            "reference",
        ],
        folder,
        log,
        60,
    )


def execute(args, cwd, log, timeout, env=None):
    with log.open("ab") as stream:
        proc = sp.Popen(
            args,
            cwd=cwd,
            env=env,
            stdout=stream,
            stderr=sp.STDOUT,
            start_new_session=True,
        )
        try:
            code = proc.wait(timeout=timeout)
        except sp.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise RuntimeError(
                f"{Path(args[0]).name} timed out after {timeout}s"
            ) from None
    if code:
        lines = log.read_text(errors="replace").splitlines()
        message = next(
            (
                l
                for l in lines
                if re.search("error:|rejected |refused |trap:", l, re.IGNORECASE)
            ),
            lines[-1] if lines else "",
        )
        raise RuntimeError(
            f"{Path(args[0]).name} exited {code}: {message[:400]} (see {log.name})"
        )


def resources(source, cwd):
    path = source.parent / "resources"
    if path.is_dir():
        (cwd / "resources").symlink_to(path, target_is_directory=True)


def capture(source, folder, executable, log, timeout):
    # core_directory_files renders the working directory itself. Use the same
    # path in both processes, but give each run an empty, isolated tree.
    cwd = folder / "scene"
    cwd.mkdir()
    try:
        resources(source, cwd)
        env = os.environ.copy()
        env["REPLAY_DEMO"] = source.stem
        if source.stem == "core_input_keys":
            env["REPLAY_RIGHT"] = "1"
        execute([folder / executable], cwd, log, timeout, env)
        frame = cwd / "frame.rgba"
        if not frame.exists():
            raise RuntimeError(f"{executable} produced no frame (see {log.name})")
        with frame.open("rb") as data:
            header = data.read(8)
            w, h = struct.unpack("<ii", header) if len(header) == 8 else (0, 0)
            if min(w, h) <= 0 or frame.stat().st_size != 8 + 4 * w * h:
                raise ValueError(f"invalid framebuffer {w}x{h}")
            return (w, h), data.read()
    finally:
        shutil.rmtree(cwd)


def compare(a, b):
    if a[0] != b[0]:
        return {"status": "different", "detail": f"C {a[0]}, Blood {b[0]}"}
    x, y = a[1], b[1]
    if x == x[:4] * (len(x) // 4) or y == y[:4] * (len(y) // 4):
        return {"status": "blank", "detail": "uniform framebuffer"}
    delta = 0 if x == y else max(abs(p - q) for p, q in zip(x, y, strict=True))
    return {"status": "match" if delta <= 1 else "different", "delta": delta}


def run(source, args, archive):
    folder = GALLERY / source.stem
    folder.mkdir(exist_ok=True)
    status = "translation-error"
    result = {"calls": []}
    replay = args.mode == "verify"
    try:
        path = port_source(source)
        main = path.read_text()
        if path.with_suffix(".c").exists() or re.search(
            r"\b(?:brg_\w+|Native\.)", main
        ):
            raise ValueError("example-specific C support is not allowed")
        direct, math = calls(main)
        result["calls"] = sorted(direct)
        result["math"] = sorted(math)
        if set(re.findall(r"\bRL\.(\w+)\(", main)) & MATH:
            raise ValueError("use the native Blood raymath functions in examples")
        status = "build-error"
        log = folder / "build.log"
        log.write_text("")
        build(source, folder, archive, replay, log)
        result["status"] = "built"
        if replay:
            status = "reference-error"
            log = folder / "reference.log"
            log.write_text("")
            reference(source, folder, archive, log)
            with DISPLAY_LOCK:
                a = capture(source, folder, "reference", log, args.timeout)
                status = "runtime-error"
                log = folder / "port.log"
                log.write_text("")
                b = capture(source, folder, "replay-port", log, args.timeout)
            result.update(compare(a, b))
        elif args.mode == "play":
            status = "runtime-error"
            cwd = folder / "play"
            cwd.mkdir(exist_ok=True)
            if not (cwd / "resources").exists():
                resources(source, cwd)
            sp.run([folder / "port"], cwd=cwd, check=True)
    except (ValueError, RuntimeError, OSError, sp.SubprocessError) as exc:
        result.update(status=status, detail=str(exc))
    if args.mode != "play":
        (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["build", "play", "verify"])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--jobs", "-j", type=int, default=6)
    parser.add_argument(
        "--timeout", type=int, default=25, help="seconds per replay executable"
    )
    args = parser.parse_intermixed_args()
    if args.mode == "play" and len(args.names) != 1:
        parser.error("play requires exactly one example name")
    if args.jobs < 1 or args.timeout < 1:
        parser.error("jobs and timeout must be positive")
    examples = {p.stem: p for p in sorted(EXAMPLES.glob("*/*.c"))}
    if not examples or not ARCHIVE.is_file():
        parser.error("run make deps first")
    names = list(dict.fromkeys(args.names or examples))
    if bad := set(names) - examples.keys():
        parser.error(f"unknown examples: {sorted(bad)}")
    GALLERY.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with (
        tempfile.TemporaryDirectory(dir=GALLERY) as tmp,
        ThreadPoolExecutor(args.jobs) as pool,
    ):
        archive = (
            wrapped(ARCHIVE, Path(tmp) / "wrapped.a")
            if args.mode == "verify"
            else ARCHIVE
        )
        archives = {}
        for name in VARIANTS.keys() & set(names):
            lib = archive_for(name, Path(tmp))
            archives[name] = (
                wrapped(lib, Path(tmp) / (name + ".a"))
                if args.mode == "verify"
                else lib
            )
        futures = {
            pool.submit(run, examples[name], args, archives.get(name, archive)): name
            for name in names
        }
        for future in as_completed(futures):
            result = future.result()
            counts[result["status"]] += 1
            print(
                futures[future],
                result["status"],
                result.get("detail", result.get("delta", "")),
                flush=True,
            )
    print(dict(counts))
    return int(counts["built"] + counts["match"] != len(names))


if __name__ == "__main__":
    raise SystemExit(main())
