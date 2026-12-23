"""Summarize the pinned upstream examples and local gallery results, without running them."""

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

from inventory import calls as source_calls

EXAMPLES = Path(".deps/raylib/examples")
LIST = EXAMPLES / "examples_list.txt"
RESULTS = Path(".deps/gallery")
STATUSES = (
    "match",
    "different",
    "built",
    "runtime-error",
    "build-error",
    "translation-error",
    "reference-error",
    "blank",
)


def inventory():
    # Category directories only: examples_template.c is scaffolding, not a demo.
    files = set(EXAMPLES.glob("*/*.c"))
    if len({p.stem for p in files}) != len(files):
        raise ValueError("Duplicate example stems would share a result directory")
    with LIST.open(encoding="utf-8-sig", newline="") as data:
        rows = csv.reader(
            (line for line in data if line.strip() and not line.startswith("#")),
            delimiter=";",
        )
        for category, name, stars, first, last, _, _, author, handle in rows:
            path = EXAMPLES / category / (name + ".c")
            if path not in files:
                raise ValueError(f"Missing or duplicate example in {LIST}: {path}")
            files.remove(path)
            yield path, stars, first, last, f"{author} ({handle})"
    # The four examples in others/ are not in examples_list.txt.
    for path in sorted(files):
        text = path.read_text(encoding="utf-8")
        versions = re.findall(r"with raylib ([\d.]+)", text)
        stars = re.search(r"\[([★☆]+)\]", text)
        yield (
            path,
            stars[1] if stars else "",
            versions[0] if versions else "—",
            versions[1] if len(versions) > 1 else "—",
            "",
        )


def result(stem):
    path = RESULTS / stem / "result.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or record.get("status") not in STATUSES:
            raise ValueError("unknown or missing status")
        if "calls" in record and not (
            isinstance(record["calls"], list)
            and all(isinstance(s, str) for s in record["calls"])
        ):
            raise ValueError("invalid calls list")
        return record
    except FileNotFoundError:
        return {"status": "unreported"}
    except (OSError, ValueError) as exc:
        return {"status": "invalid-result", "detail": str(exc)}


def cell(text):
    s = escape(" ".join(str(text).split()), quote=False)
    return re.sub(r"([\\|`*\[\]])", r"\\\1", s)


def load_matrix(paths):
    # Docker containers are disposable; use the real runner output, not a
    # local cache. Reject partial runs or unrecognised inputs.
    expected = {p.stem for p in EXAMPLES.glob("*/*.c")}
    matrix = {}
    for path in paths:
        log = path.read_text(errors="replace")
        results = {
            name: int(delta)
            for name, delta in re.findall(r"^(\w+) match (\d+)$", log, re.MULTILINE)
        }
        if (
            results.keys() != expected
            or max(results.values()) > 1
            or f"{{'match': {len(expected)}}}" not in log
        ):
            raise ValueError(
                f"{path}: incomplete or failed run; missing matches: {sorted(expected - results.keys())}"
            )
        label = next(
            line
            for line in log.splitlines()
            if line.startswith(("Ubuntu 24.", "Debian GNU/Linux "))
        )
        if label in matrix:
            raise ValueError(f"Duplicate result log for {label}")
        matrix[label] = results
    return matrix


def render(matrix=None):
    pin = re.search(
        r"^RAYLIB\s*:?=\s*([0-9a-f]{40})\b", Path("Makefile").read_text(), re.MULTILINE
    )[1]
    upstream = f"https://github.com/raysan5/raylib/blob/{pin}"
    sections = defaultdict(list)
    counts = defaultdict(Counter)
    total = Counter()
    names = set()
    math_names = set()
    listed = 0
    for path, stars, first, last, author in inventory():
        text = path.read_text(encoding="utf-8")
        notice = re.search(r"Copyright \(c\) [^\r\n]+", text)[0].strip()
        if author:
            listed += 1
            if author not in notice:
                notice += f" (listed: {author})"
        category, stem = path.parent.name, path.stem
        local = Path("examples") / category / (stem + ".blood")
        native, math = source_calls(local.read_text())
        names.update(native)
        math_names.update(math)
        if matrix:
            data = {"status": "match", "delta": max(r[stem] for r in matrix.values())}
        else:
            data = result(stem)
        status = data["status"]
        counts[category][status] += 1
        total[status] += 1
        command = f"python3 tools/gallery/run.py play {stem}"
        link = (
            f"[`{stem}`]({local}) · [upstream]({upstream}/examples/{category}/{stem}.c)"
        )
        detail = cell(data.get("detail", ""))
        if len(detail) > 180:
            detail = detail[:177].rstrip("\\") + "…"
        sections[category].append(
            f"| {link} | `{status}` | {cell(data.get('delta', '—'))} | {len(native)} | {len(math)} | "
            f"{stars} {first} → {last} | {cell(notice)} | `{command}` | {detail} |"
        )

    n = sum(total.values())
    summary = "This is a snapshot of local `result.json` files, not a fresh run."
    if matrix:
        summary = (
            "Maximum per-channel error across these Docker runs: "
            + "; ".join(
                f"{label}: {sum(v == 0 for v in r.values())} exact, {sum(v == 1 for v in r.values())} within 1/255"
                for label, r in matrix.items()
            )
            + "."
        )
    lines = [
        "# Raylib example gallery",
        "",
        f"**{total['match']}/{n} reported matches.** {summary}",
        "",
        (
            f"Upstream [raylib `{pin[:12]}`]({upstream}/examples/README.md): {listed} entries in "
            f"[display order]({upstream}/examples/examples_list.txt) plus {n - listed} unlisted sources. "
            "`examples_template.c` is excluded. Names link to the Blood port. All application logic is in Blood; native library dependencies remain. See [the replay protocol](EXAMPLES.md)."
        ),
        "",
        "```sh",
        "make deps",
        "python3 tools/gallery/run.py play core_basic_window",
        "python3 tools/gallery/run.py verify core_basic_window core_input_keys",
        "python3 tools/gallery/run.py verify  # all examples",
        "python3 tools/gallery/catalog.py    # refresh this file only",
        "```",
        "",
        (
            "Run from the project root. Per-row play commands are provided even for examples that may fail. "
            "Inspect `.deps/gallery/NAME/result.json` for the full diagnostic. Cached records may be stale after a source or environment change."
        ),
        "",
        "## Results by category",
        "",
    ]
    columns = [*STATUSES, "unreported"]
    if total["invalid-result"]:
        columns.append("invalid-result")
    lines += [
        "| Category | Total | " + " | ".join(columns) + " |",
        "|---|" + "---:|" * (len(columns) + 1),
    ]
    for category, group in [*counts.items(), ("All", total)]:
        label = f"[{category}](#{category})" if category != "All" else "**All**"
        lines.append(
            f"| {label} | {sum(group.values())} | "
            + " | ".join(str(group[s]) for s in columns)
            + " |"
        )
    lines += [
        "",
        (
            "`match` and `different` describe the runner’s frame comparison only. `built` is not a visual check. "
            "`blank` is not a match. Errors identify the failed stage; `unreported` means no result file. "
            "Malformed records are counted separately. Δ is the recorded frame delta; a dash means unavailable."
        ),
        "",
        (
            f"**RL** counts distinct explicit RL/Buffer/Nullable/Fragment calls ({len(names)} names overall). "
            f"**Raymath** counts direct calls to Blood math functions ({len(math_names)} names overall). "
            "These are source counts in each entry file, not runtime traces or calls inside shared helpers."
        ),
        "",
        (
            "A matching capture cannot validate every input path, timing, audio output or hardware feature. "
            "In particular, `shaders_rlgl_compute` needs OpenGL 4.3 compute support, `core_custom_frame_control` expects custom frame control, "
            "`rlgl_standalone` uses GLFW directly, and `core_window_web` also has a desktop branch. A desktop run does not validate the browser build."
        ),
        "",
        "## Credits and license",
        "",
        (
            "Stars and raylib versions (creation → last update) come from the list or, for unlisted sources, their headers. "
            "The credit column preserves source copyright lines. The examples are under the [zlib/libpng license](RAYLIB-LICENSE); "
            f"see also the [upstream notice]({upstream}/LICENSE). The adaptations are not original upstream versions. "
            "Assets may have separate terms. For example, `shaders_basic_pbr` credits Renafox’s [Old Rusty Car](https://skfb.ly/LxRy) "
            "under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)."
        ),
    ]
    for category, rows in sections.items():
        lines += [
            "",
            f"## {category}",
            "",
            "| Source | Result | Δ | RL | Raymath | Versions | Credit | Run | Detail |",
            "|---|---|---:|---:|---:|---|---|---|---|",
            *rows,
        ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--logs",
        type=Path,
        nargs="+",
        help="complete successful Docker logs instead of local result.json files",
    )
    logs = parser.parse_args().logs
    Path("GALLERY.md").write_text(
        render(load_matrix(logs) if logs else None), encoding="utf-8"
    )
