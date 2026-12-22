"""Fail closed if any Phase 6A frozen core byte differs."""
import argparse
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_BASE = Path(os.environ.get("R2S_FROZEN_BASELINE_SRC", str(HERE)))


def verify(baseline=None, target=HERE):
    expected = json.loads((HERE / "frozen_core_sha256.json").read_text(encoding="utf-8-sig"))
    required = {"collision.py", "support_adjust.py", "b_orientation.py", "sim.py", "kit.py", "score.py"}
    if set(expected) != required:
        raise ValueError("Frozen manifest must contain exactly six gate modules")
    results = {}
    for name, digest in expected.items():
        if baseline is not None:
            actual_baseline = hashlib.sha256((Path(baseline) / name).read_bytes()).hexdigest()
            if actual_baseline != digest:
                raise ValueError("baseline changed: " + name)
        actual = hashlib.sha256((Path(target) / name).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError("frozen core changed: " + name)
        results[name] = actual
    return {"pass": True, "baseline_checked": baseline is not None, "sha256": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASE if DEFAULT_BASE.exists() else None)
    parser.add_argument("--target", type=Path, default=HERE)
    args = parser.parse_args()
    print(json.dumps(verify(args.baseline, args.target), indent=2))
