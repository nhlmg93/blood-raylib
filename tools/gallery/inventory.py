"""Static counts of explicit calls, never a runtime coverage claim."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATH = set(
    re.findall(r"^pub fn (\w+)\(", (ROOT / "raymath.blood").read_text(), re.MULTILINE)
)


def calls(text):
    native = set(re.findall(r"\b(?:RL|Buffer|Nullable|Fragment)\.(\w+)\s*\(", text))
    math = MATH.intersection(re.findall(r"(?<![\w.])(\w+)\s*\(", text))
    return native, math
