#!/usr/bin/env python3
"""Explicitly regenerate the refactored runtime lock after reviewed source edits.

This does not change or authorize a different six-file frozen gate baseline.
"""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    files = sorted(p for p in (ROOT / "real2sim").rglob("*")
                   if p.is_file() and p.suffix in {".py", ".json"}
                   and not any(part.startswith("validation") for part in p.parts))
    files += [ROOT / name for name in ("setup.sh", "start.sh", "scripts/finish.sh",
                                       "configs/runtime_template.json")]
    hashes = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in files}
    tree = ast.parse((ROOT / "real2sim/stages/l2_physics_p6.py").read_text(encoding="utf-8"))
    prompt = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  and any(getattr(t, "id", "") == "PROMPT" for t in n.targets))
    record = {"variant": "modular_phase6ab_phase7", "baseline_commit": "f568d44",
              "code_id": hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
              "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "files": hashes}
    (ROOT / "configs/core_lock.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Updated runtime lock:", len(hashes), "files; six-file baseline unchanged")


if __name__ == "__main__":
    main()
