# blood-raylib

Native raylib bindings for Blood, imported as `raylib`. The implementation is the
upstream C library, not a port. The fully replay-tested target is **Linux x86-64-v3**
with GLFW/X11 and OpenGL 3.3. See [native targets](#native-targets) for other platforms. Blood is pre-alpha. Pin both ends:

* [Blood 0.0.19](https://github.com/anomalyco/blood/releases/tag/v0.0.19). First-party `math` and test-only `verify` are pinned in `package.lock`.
* [raylib 6.5-dev, 19358c40](https://github.com/raysan5/raylib/tree/19358c40d7bd5bccc1e89676cd445aa78e94795b), default desktop configuration. `make` checks the full commit before building. Don't substitute system headers or a differently configured archive.

## Use the Blood package

**The repository root is the `raylib` library.** It uses Blood's `--lib` layout:
`package.blood` declares the package and its native link, `lib.blood` contains the
ownership API, and `raw.blood` contains the generated bindings. No staging,
Make, Python, system raylib or precompiled archive is needed to use the package.
Blood compiles the pinned desktop sources in `native/` with Clang.

On Linux, install Blood 0.0.19 (keep `std-store` beside `blood`), Git, Clang 16+, OpenGL and
X11 development headers (Xrandr, Xi, Xcursor, Xinerama). See `tools/docker/Dockerfile`
for Ubuntu packages and the pinned compiler download. If GNU ld reports a TLS
mismatch, see the LLD note below.

From this checkout:

```sh
blood pkg fetch                 # math plus test-only verify
blood check
blood test
blood run app.main              # headless package consumer
blood build showcase.main -o showcase
```

The library itself has no `main`. The development `workspace.blood` also lists
`tools/consumer/`, `tools/showcase/` and `tools/oracle/`. Only the last package
uses the external test framework and native comparison routines.

To use a Git checkout from another Blood app, run this **from the app** after
committing the library to Git (replace the placeholders with a real URL and revision):

```sh
blood pkg add <git-url> --rev <40-character-commit> --name raylib --allow-ffi
blood run
```

Alternatively, put this checkout and your app side by side in a workspace. The
member path can be `ray-blood` even though the package name is `raylib`.
Run `blood pkg lock` and `blood run app.main` from their parent directory.

```blood
// workspace.blood
Workspace { members: ["ray-blood", "app"] }
```
```blood
// app/package.blood
Package {
    name: "app"
    entry: "app.main"
    deps: [Dep { name: "raylib", allow_ffi: true }]
}
```
```blood
// app/main.blood
namespace app

pub fn main() {
    provide { raylib.RL } {
        raylib.RL.InitWindow(800, 450, c"Blood + raylib")
        raylib.RL.SetTargetFPS(60)
        while !raylib.RL.WindowShouldClose() {
            raylib.RL.BeginDrawing()
            raylib.RL.ClearBackground(raylib.RAYWHITE)
            raylib.RL.DrawText(c"Hello, Blood!", 300, 210, 24, raylib.MAROON)
            raylib.RL.EndDrawing()
        }
        raylib.RL.CloseWindow()
    }
}
```

## Interactive examples

[Browse all 227 desktop examples](GALLERY.md) or read the [porting and replay notes](EXAMPLES.md).
After installing the prerequisites, run from this checkout:

```sh
make deps
python3 tools/gallery/run.py play core_input_keys
python3 tools/gallery/run.py play shapes_bouncing_ball
python3 tools/gallery/run.py play models_geometric_shapes
```

All 227 programs are maintained as Blood source. No example-specific C file is
compiled into any port. They still call native raylib (and, where used, the
original raygui, GLFW, OpenGL and GIF libraries). The replay tool builds a
**separate** C reference for comparison. See [EXAMPLES.md](EXAMPLES.md) for the
audio processing differences and exactly what is tested.

## Raymath in Blood

`raymath.blood` implements all 146 functions in the pinned `raymath.h` in Blood.
51 functions delegate to Blood’s first-party [`math`](https://github.com/anomalyco/blood/tree/v0.0.19/pkg/math)
package via component-wise conversions. These include vector arithmetic, lengths,
distances, dot products, the 3D cross product and linear interpolation. Quaternion
addition, scaling and linear interpolation use `math.Vec4` because Raymath treats
them as component operations. Quaternion multiplication is a Hamilton product,
not component-wise multiplication.

Blood resolves `math` automatically as a dependency of `raylib`. No additional
import, FFI call, service provider or unsafe cast is needed to use the math API:

```blood
let v = raylib.Vector2 { x: 3.0, y: 4.0 }
assert raylib.Vector2Length(v) == 5.0
let unit = raylib.Vector2Normalize(v)
```

The functions retain Raymath names and conventions. Quaternions use `Vector4`;
`Vector3OrthoNormalize`, `QuaternionToAxisAngle` and `MatrixDecompose` take `mut`
outputs rather than raw pointers. We keep Raymath's normalization algorithm:
squaring a very small or very large input can underflow or overflow, whereas
`math` rescales before squaring. The tests cover both cases. Matrix operations
also retain Raymath conventions: `math` column storage is **not** the native
layout of raylib's Matrix
(`m0, m4, m8, m12` first). `MatrixToFloatV` exports `m0` through `m15` in order.

`raylib.RL.Vector2Length` and the other raw C bindings remain available for ABI
compatibility and as independent test oracles. `tools/raymath.py` converts the
pinned algorithms to Blood. `tools/mathcheck.py` generates one differential test
per function against `RL` or `Buffer`, including output parameters. See
`raymath_tests.blood` for cases and tolerances. These are sampled comparisons,
not a claim of bit identity for all floats, singularities or exceptional inputs.

## API and ownership

* `raw.blood` contains `RL` with the C names, `@repr(C)` records, fixed arrays,
  enum values as integer constants, colors and numeric macros. `api.json` records
  exact C signatures, aliases and callback types. Blood has no plain C-style
  typedef here: use `Texture` for `Texture2D`/`TextureCubemap`, `RenderTexture` for
  `RenderTexture2D`, `Camera3D` for `Camera`, `Vector4` for `Quaternion` and a
  pointer for `ModelAnimPose`. `type` fields use `r#type`. Cast flags to the width
  expected by the operation. Opaque audio internals are never dereferenced.
* `int`/`unsigned` are i32/u32, `char` maps to i8 and `bool` to C bool.
  `GetFileModTime` is the only C `long` result. The bridge widens it to i64
  with sign extension on Win64, where `long` is 32 bits. This does not extend
  the timestamp range supported by the underlying C function.
  C aggregate inputs **require `move` in the extern declaration**. Without it,
  Blood emits a borrowed pointer, not an ABI value (`Vector2Length(3,4)` returned
  4 rather than 5 in the initial probe). This is a binding convention, not a
  reason to pass addresses to native by-value functions. Raw descriptors derive
  Copy for C value calls. **Copying a descriptor only aliases its resources**;
  it is not a deep copy and does not create an owner. Never unload both aliases.
* Pair successful loads with their matching unloads. For example, unload image
  pixels after uploading a texture; unload the texture before closing the window.
  Don't unload borrowed default fonts, shader internals, or embedded textures
  separately. Use `MemFree` only where upstream prescribes it. Use the same
  thread for the graphics context. Close sounds before the audio device.
* `lib.blood` is the opt-in linear layer: `solid` yields `OwnedImage`; `pixel`
  and `upload` borrow it; `release_image(move image)` consumes it. `upload`
  creates a separate `OwnedTexture`; `draw` borrows it and
  `release_texture(move texture)` consumes it. These operations need `{ RL }`.
  See `tools/showcase/main.blood` for the complete lifetime. This layer doesn't validate all
  sizes, device states or allocation failures. Other resources use raw cleanup.
* `const char *` inputs take `std.ffi.CStr` (`c"..."` or arena-backed
  `CStr.from_str`). Don't let temporary buffers outlive their arena. Other
  pointer slots are `Option<std.ffi.Ptr<u8>>` / `Option<std.ffi.MutPtr<u8>>`:
  `.None` encodes NULL, `.Some(p)` requires a non-null pointer. Pointee types,
  pointer depth, alignment, capacity and valid lifetime are the caller's
  responsibility. Pointer fields hold the raw pointer, not an Option. Returned
  strings may alias the input or static buffers; copy before reuse if needed.
  `Nullable` provides raw-pointer forms for nullable shader paths/source and
  `LoadAutomationEventList`. A borrowed C string is not writable storage.
* `Buffer` offers additional synchronous `@ptr` slice forms, e.g.
  `Buffer.CameraMoveUp(mut cameras, 5.0)` with a one-element array. Supply at
  least one element and correct explicit counts; **no count is inferred**. See
  `ptr_tests.blood` for mutable storage, nulls and out parameters. Blood 0.0.19
  rejected both `@ptr mut [Image]` and `mut Image` at native lowering with
  `unsupported effects`. Image/Wave pointer variants therefore stay raw; the
  tested `ImageColorInvert` example allocates aligned native descriptor storage,
  reads back the updated descriptor and frees storage separately from pixels.
* Callback slots erase to pointer-sized addresses on this ABI. Only use a C
  function of exactly the signature in `api.json`, not a closure. Keep the code
  and context live until all calls finish and detach before freeing. See
  `tools/oracle/differential_tests.blood` and `tools/oracle/reference.c` for a static `@c_fn` and
  registration, use after the registering function returns, and `.None` reset.
  No automatic trampoline or thread entry: audio-thread callbacks into Blood and
  direct Blood handling of `va_list` are **not verified**. Use native callbacks
  for these cases. The two variadic APIs `TraceLog` and `TextFormat` accept
  literal text only: `native/bridge.c` uses `"%s"`; format on the Blood side.

## Native targets

[Native package CI](https://github.com/nhlmg93/blood-raylib/actions/workflows/native.yml)
is separate from [Linux replay](https://github.com/nhlmg93/blood-raylib/actions/workflows/linux.yml).

| Target | Native build | Scope |
|---|---|---|
| Linux x86-64-v3 | X11, OpenGL, Clang | Package tests and full gallery replay |
| Linux ARM64 | X11, OpenGL, Clang | Native workspace tests and headless consumer |
| macOS ARM64 | Cocoa, OpenGL, Apple Clang | Experimental native package job; `rglfw.m` is the upstream `rglfw.c` compiled as Objective-C |
| Windows x86-64 | Win32, OpenGL, Clang/MSVC SDK | Experimental; CI first bootstraps the Windows compiler from the pinned Blood source |

Run `python3 tools/native_ci.py` with Blood 0.0.19 and Clang on PATH to
compare C layouts, run the typed C doubles, test both build modes and seeded
cases, run the headless consumer, and build the showcase. These checks do not
open a window. Windows needs a compiler built following the upstream
[bootstrap guide](https://github.com/anomalyco/blood/blob/v0.0.19/docs/windows-bootstrap.md);
there is no published Windows archive in this release. The Docker images,
Makefile generation and gallery tooling remain Linux x86-64 specific. The
OpenGL 4.3 compute example exceeds Apple's native OpenGL 4.1 limit.

## Docker verification

From the project root, on an x86-64-v3 Docker host with network access:

```sh
tools/docker/run.sh ubuntu:24.04
tools/docker/run.sh debian:trixie-slim
```

These are the two jobs in `.github/workflows/linux.yml`. Each runs `make verify gallery-verify`
as a non-root user with a fresh source tree, a fresh raylib build, Xvfb, Mesa
llvmpipe and a PulseAudio null sink. No host display, GPU, audio device, Blood
installation or compiler cache is mounted. The container checks that regeneration
leaves the manifest, generated bindings, math, tests, coverage and lockfile
byte-identical, then exits. Docker retains the toolchain image for reuse.

Tested on Ubuntu 24.04 (Clang 18, glibc 2.39) and Debian 13 (Clang 19, glibc
2.41). Both default GNU linkers rejected a TLS/non-TLS mismatch for
`__blood_heap_allocs` in Blood 0.0.19's precompiled standard library during the
consumer link. The Docker images select LLVM LLD as `ld` instead; no host linker
is changed. For a native build with that error, put a private `ld` symlink to
`ld.lld` first on PATH. These runs test different Linux userlands, not different
kernels, CPU architectures or physical graphics/audio devices.

## Verification and scope

Maintainer tasks also need GNU Make, GCC, Python 3.10+ and the upstream checkout fetched by `make deps`. Run from the repository root:

```sh
make package     # workspace app and fresh Git dependency smoke test
make generate    # regenerate bindings, math, coverage, ABI and differential tests
make signatures  # compile/link against all five headers, then Blood -> C doubles
make test        # blood test (dev, release, 256 seeds), check, lint, build
make verify      # all of the above, package consumer and six C/Blood comparisons
make gallery-build   # build all 227 interactive programs
make gallery-verify  # compare all 227 with upstream under a virtual display
```

The frame tests need ImageMagick, a working X11 display at 1× scale and an audio
backend. CI uses Xvfb, software Mesa and a PulseAudio null sink. `make verify`
uses temporary capture directories. Running `./showcase` directly replaces six
PNGs in the working directory. See [EXAMPLES.md](EXAMPLES.md) for replay,
`rexm` analysis, and the maximum allowed per-channel delta of 1/255. Audio checks
cover loading and playing muted WAV/OGG, **not** sample equality.

| Header | Functions | Records | Resolution |
|---|---:|---:|---|
| raylib.h | 620 | 35 | 618 direct, 2 fixed-arity adapters |
| raymath.h | 146 | 2 | native Blood functions plus raw C bindings |
| rlgl.h | 164 | 3 | desktop GL configuration |
| rcamera.h | 12 | 0 | plus shared camera API in raylib.h |
| rgestures.h | 1 | 1 | `UpdateGestures`; public queries already in raylib.h |
| **Total** | **943** | **41** | **191 fields** |

`tools/scan.py` reads Clang's C11 AST and the official `rlparser` JSON. Generation
checks every core name, result and parameter type for drift. A compiled C probe
supplies `sizeof`, alignment, offsets and field sizes; native Blood tests read
marker bytes through union overlays. C prototype assignments and a forced link
check symbol coverage. `tools/calls.py` substitutes typed C doubles for all 943
RL operations and checks values, field transport and null pointer slots without
passing invented handles to real raylib. This **does not** test the behavior of
943 native calls. [COVERAGE.md](COVERAGE.md) lists every function and its real
call sites separately. Additional slice/nullable conveniences are not part of
the 943-call sweep.

Native seeded tests use direct scalar C oracles for vectors, rotation, collisions,
colors and allocated images. `verify.property` and `verify.compare` exercise
round trips and shrinking differential blend tests. Rotation allows 0.0001
absolute error per component for fused operations; other differential checks
are exact. `blood test --asan` is an additional host diagnostic, not a fully
instrumented build of the native code. Lint can advise about large Copy ABI
records and test unions. No support claim for WebAssembly, non-default feature flags or arbitrary C preprocessor macros.

The generated bindings and adapted examples derive from raylib by Ramon
Santamaria and contributors; see `RAYLIB-LICENSE`. The native dependency retains
its upstream license and third-party notices in `native/` and `RAYLIB-LICENSE`.
Blood disables GNU inline assembly when compiling a Git dependency. The three
header adaptations in `tools/blood-ffi.patch` use Linux cache-size queries,
SSE2 intrinsics and CPU detection fallbacks in stb_image_resize2, miniaudio and
dr_mp3. `tools/check_package.py` compares native sources to the pinned checkout
and checks the exact FFI symbol list. The gallery uses the upstream archive for
both sides of replay, not the package's modified headers; the consumer, workspace
tests and six-example showcase exercise the package build.
