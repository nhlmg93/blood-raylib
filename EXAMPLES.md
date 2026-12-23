# Raylib examples: interactive gallery and replay tests

Browse the **[227 interactive ports](GALLERY.md)**. Each has its own `pub fn main()` in
`examples/<category>/<name>.blood`. They are separate programs, not modules to link
together. From the repository root:

```sh
make deps
python3 tools/gallery/run.py play shapes_bouncing_ball
python3 tools/gallery/run.py play models_billboard_rendering
python3 tools/gallery/run.py play shaders_texture_waves
python3 tools/gallery/run.py play audio_music_stream
```

`play` compiles a fresh native executable using the actual binding declarations,
then launches it with normal input, timing and sound. Close it like the C example.
Its working directory is `.deps/gallery/<name>/play/`, with `resources` linked to
the pinned upstream assets. Examples that save files, change display modes, read
the clipboard, capture the cursor or play audio **really do so**. For automated
runs prefer the isolated Docker jobs in [README.md](README.md).

## What runs

The pinned `examples_list.txt` contains 223 programs and `others/` adds four.
The empty template outside the categories is not an application. The 227
`examples/<category>/<name>.blood` files are the editable sources, not build
artifacts. Each program owns its entry point and logic. **No example-specific C
files or expression helpers remain.** The initial translation used Clang’s AST;
the one-time translator and generated C fallbacks have been retired. Edit the
Blood directly. The `examples/package.blood` boundary keeps their independent
`main` functions out of the root library.

The runner stages a disposable Blood package with `raw.blood`, `raymath.blood`,
the same first-party `math` dependency as the library, the selected program
and any shared modules it uses:

* `examples/formatting.blood` — number and string formatting, with an arena for
  the temporary NUL-terminated strings passed to raylib.
* `examples/easing.blood` — 28 easing functions translated from `reasings.h`.
* `examples/lights.blood` — light setup and shader updates adapted from `rlights.h`.
* `examples/gui.blood` — bindings to the pinned raygui controls.

“Blood only” refers to the programs, not a replacement renderer. The ports link
native raylib, including the package’s fixed-arity logging/text bridge. The GUI
examples use the original raygui library; the screen recorder uses the original
`msf_gif.h` encoder. The runner builds those unmodified headers directly. Some
examples also call GLFW, OpenGL or fixed-arity libc functions through FFI.
The original `.c` programs are only built as separate replay references.
`play` uses normal input, not replay hooks. Assets are loaded from the upstream
checkout; their licenses can differ from the source license.

## Behavioral differences

`audio_stream_callback`, `audio_stream_effects` and `audio_mixed_processor`
produce and process blocks on the Blood side before `UpdateAudioStream`. Blood
0.0.19’s capturing FFI closures cannot safely carry state into a retained
callback on the native mixer thread. These ports therefore do **not** test
mixer-thread registration, equivalent latency or sample-for-sample output.
`audio_spectrum_visualizer` retains an upstream quirk: the source supplies zero
alpha to `ImageDrawPixel`, which ignores transparent colors. Its shader frame
alone does not establish that the FFT is correct. `core_window_web` exercises
the desktop branch, not a browser build.

## How to verify

```sh
make gallery-build            # all interactive executables, no display required
# With an X display, Mesa/OpenGL and an audio backend:
python3 tools/gallery/run.py verify core_input_keys shaders_rlgl_compute
make gallery-verify           # all C/Blood frame pairs; GALLERY_JOBS=6 by default
python3 tools/gallery/catalog.py   # replace GALLERY.md with local results
```

The gallery needs GNU `objcopy`, `clang`, and the dependencies in `README.md`.
The runner keeps executables, logs and `result.json` in `.deps/gallery/<name>/`.
`build` records compilation only. `verify` separately compiles an instrumented
Blood executable and a reference from the original C file. It fails for a build
error, nonzero exit, timeout, missing or uniformly colored capture, dimension
mismatch, or any absolute difference over **1/255 in any RGBA channel**. There is
no pixel masking, image alignment, or comparison to pre-recorded screenshots.
Use `tools/docker/run.sh debian:trixie-slim` or `tools/docker/run.sh ubuntu:24.04`
to run the binding tests and the whole gallery headlessly. The report can also
be generated from successful Docker logs with `python3 tools/gallery/catalog.py
--logs <log1> <log2>`.

Both executables use the same replay harness (`tools/gallery/replay.c`). It
renames selected native symbols in a temporary copy of the archive, fixes the
clock and random seeds, centers the mouse, mutes playback and hides variable
FPS overlays. The upstream camera code uses the replay clock. Each pair runs
exclusively on the display so parallel windows do not steal focus. The test
captures the third frame before swap, except `shapes_logo_raylib_anim` (frame 18,
when the first blinking square is visible). `core_input_keys` gets Right down/up;
`textures_sprite_explosion` and `shaders_rlgl_compute` get a left click. Close
confirmation gets Y. The runner builds separate archives for custom frame control
and GL 4.3 compute; the remaining ports use the default desktop archive. GPU
skinning is enabled on both sides. Standalone GLFW uses its own swap hook.

One matched frame is a rendering regression check, **not** evidence that all
branches or peripherals work. Browser builds, manual file drops, multi-monitor
moves, touch, controllers, headset hardware, long-running simulations, hot reload,
audio sample equality and interactive cleanup paths are not exhaustively verified.
The source-based API counts in `COVERAGE.md` are not execution traces.

## Earlier six-example smoke test

From the package root with `.deps/raylib` built, a working desktop GL 3.3 display
at 1× scale and a playback device available to raylib:

```sh
blood build showcase.main -o showcase
python3 tools/frames.py ./showcase
```

The comparison needs Python 3, `cc` and ImageMagick (`magick` or `convert`). It opens
short-lived windows; avoid pressing keys during replay. For a visual inspection,
run `./showcase` directly from the package root. This **writes or replaces**
the six `<example>.png` files there. The comparison script instead runs in a
fresh temporary directory, so it cannot pass using old captures.

`tools/showcase/examples.blood` adapts the following sources by Ramon Santamaria, under
raylib's zlib/libpng license (`.deps/raylib/LICENSE`). Paths below are relative
to `.deps/raylib/examples/`. These are deterministic excerpts, not interactive
replacements. Each opens and closes its own window in one Blood process.

| Upstream source | What is exercised |
| --- | --- |
| `core/core_basic_window.c` | Window creation, clear, default font and text |
| `core/core_input_keys.c` | Twelve updates, held keys and releases, 2D vector drawing |
| `core/core_3d_camera_mode.c` | Camera, solid cube, wireframe and grid; omit the variable FPS counter on both sides |
| `textures/textures_logo_raylib.c` | Load PNG, center from texture dimensions, draw and release |
| `shaders/shaders_shapes_textures.c` | Default and grayscale rendering of geometry and the Fudesumi sprite by Eiden Marsal. Blood supplies upstream `base.vs` rather than passing a null vertex filename to a C-string parameter. |
| `audio/audio_sound_loading.c` | Initialize, decode WAV and OGG, play muted, verify playing state, unload and close. The frame checks the UI, **not** PCM equivalence or speaker output. |

## Oracle and tolerance

`tools/frames.c` includes each **original C source** at compile time. It replaces
the loop condition and wraps `EndDrawing` to capture the last frame. The script
links the reference against upstream `libraylib.a` and the Blood showcase against the root package’s native sources. It gives each the original
category's `resources` directory. Each case runs one frame except keyboard input.
Blood omits the 60 Hz wait; updates depend on frame count, not elapsed time.

Both paths call `PlayAutomationEvent` before the input queries. Press Right
at frame 0, press Up at 4, release Right at 8, and release Up at 11. The ball must move
from (400,225) to (416,211). The audio example presses Space and Enter together
and releases them after the playback queries. The event type numbers are from
`AutomationEventType` in the pinned `src/rcore.c`; replay is immediate, not
scheduled via the event's frame field.

A full-window scissor begin/end flushes queued primitives before `TakeScreenshot`
and before the buffer swap. `tools/frames.py` rejects missing, blank or non-800×450
images and compares decoded 8-bit RGBA. **Every channel of every pixel must
differ by at most 1/255**, allowing a one-step rounding difference, with no
outlier allowance or image alignment. This is a same-driver comparison, not a
portable golden screenshot. An unavailable audio device is not a pass.

## Why not rexm?

The pinned `tools/rexm/rexm.c` is an upstream C example manager. Its desktop
`OP_TEST` temporarily rewrites source files, runs `make`, restores the originals
and invokes binaries with `--frames 2` to gather logs. Its injected argument
parser tests `strcmp(argv[1], "--frames") != 0`, so the advertised flag leaves
the requested count at zero. Log processing does not compare rendered pixels
or run Blood. The include wrapper borrows the finite-loop idea without modifying
the checkout, and adds replay, capture and a failing pixel comparison.
