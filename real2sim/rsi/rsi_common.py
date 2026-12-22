"""Shared serialization and explicit data-boundary checks."""
import json
import math
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
POLICY = json.loads((ROOT / "safety_policy.json").read_text(encoding="utf-8"))


def output_path(path):
    path = Path(path).resolve()
    workspace = Path(os.environ.get("P7_ROOT", "./workspace/phase7")).resolve()
    run_root = workspace / "work" / "phase7_10obj"
    smoke_root = workspace / "smoke_test" / "check1"
    if not any(path.is_relative_to(base) for base in (ROOT, run_root, smoke_root, workspace / "rsi", workspace / "visual_gate")):
        raise ValueError("Output must remain inside the RSI workspace")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def input_path(path):
    path = Path(path).resolve()
    if any(part.lower() in POLICY["forbidden_input_parts"] for part in path.parts):
        raise ValueError("Evaluation-only input refused")
    return path


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def guard_text(value, decisions=False):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True, allow_nan=False)
    terms = POLICY["forbidden_terms"] + (POLICY["historical_dataset_labels"] if decisions else [])
    patterns = POLICY["forbidden_patterns"] + [r"(?i)(?<![a-z0-9])(?:" + "|".join(map(re.escape, terms)) + r")(?![a-z0-9])"]
    if any(re.search(pattern, text) for pattern in patterns):
        raise ValueError("Redline audit rejected identifying or category-specific content")


def atomic_json(path, data, sanitize=False):
    path = output_path(path)
    def encode(value):
        if isinstance(value, Path):
            return str(value)
        raise TypeError("Artifact contains an unsupported non-JSON value")
    payload = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False, default=encode) + "\n"
    if sanitize:
        guard_text(payload)
    temporary = path.with_suffix(path.suffix + ".part")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
