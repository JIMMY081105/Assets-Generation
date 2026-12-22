#!/usr/bin/env python3
"""Fail-closed CPU acceptance checks for the modular repository. No bytecode writes."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))


def run(*args):
    result = subprocess.run([sys.executable, "-B", *args], cwd=ROOT,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        # Detailed tool output may contain local paths; do not publish it in receipts.
        raise RuntimeError("Subprocess failed: " + args[0] + " (exit " + str(result.returncode) + ")")
    return result.stdout + result.stderr


def syntax():
    files = sorted(ROOT.rglob("*.py"))
    for path in files:
        compile(path.read_bytes(), path.relative_to(ROOT).as_posix(), "exec")
    return {"compiled_files": len(files), "bytecode_written": False}


def frozen():
    from real2sim.frozen_gates.verify_frozen_core import verify, HERE
    result = verify()
    with tempfile.TemporaryDirectory(prefix="gate_check_", dir=ROOT) as directory:
        target = Path(directory)
        for name in result["sha256"]:
            (target / name).write_bytes((HERE / name).read_bytes())
        verify(target=target)
        (target / "collision.py").write_bytes((target / "collision.py").read_bytes() + b"\n")
        try:
            verify(target=target)
        except ValueError:
            pass
        else:
            raise ValueError("Frozen verifier accepted a byte change")
    return {"verified": len(result["sha256"]), "tamper_negative_control": "PASS"}


def imports():
    names = []
    for path in sorted((ROOT / "real2sim").rglob("*.py")):
        name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        if name.endswith(".__init__"):
            name = name[:-9]
        importlib.import_module(name)
        names.append(name)
    return {"imported_modules": len(names)}


def runtime_lock():
    record = json.loads((ROOT / "configs/core_lock.json").read_text(encoding="utf-8"))
    for relative, digest in record["files"].items():
        if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != digest:
            raise ValueError("Runtime lock mismatch: " + relative)
    expected = hashlib.sha256(json.dumps(record["files"], sort_keys=True).encode()).hexdigest()
    if record["code_id"] != expected:
        raise ValueError("Runtime code identity mismatch")
    return {"files": len(record["files"]), "code_id": expected}


def rsi():
    output = run("-m", "unittest", "tests.test_rsi_offline", "-v")
    if not re.search(r"Ran 27 tests\b", output) or not re.search(r"^OK$", output, re.M):
        raise ValueError("Expected exactly 27 successful RSI tests with no skips")
    if "skipped=" in output:
        raise ValueError("RSI tests were skipped")
    return {"tests": 27, "failures": 0, "snapshot_replay_is_not_raw_history_rerun": True}


def cli_smoke(scratch):
    import numpy as np
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="cli_verify_", dir=scratch) as directory:
        temp = Path(directory)
        rgb = temp / "rgb"
        rgb.mkdir()
        for index in range(11):
            Image.new("RGB", (640, 480), (index * 20, 110, 160)).save(rgb / f"{index:02d}.png")
        Image.fromarray(np.full((480, 640), 1000, np.uint16)).save(temp / "depth.png")
        out = temp / "run"
        run("-m", "real2sim.cli.run_single_video", "--rgb_dir", str(rgb), "--depth_png",
            str(temp / "depth.png"), "--out_dir", str(out), "--stage_only")
        manifest = json.loads((out / "single_video_manifest.json").read_text(encoding="utf-8"))
        if not manifest["bop_gt_free"] or manifest["num_frames"] != 11 or (out / "scoring_only").exists():
            raise ValueError("BOP-free staging invariant failed")
        before = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in out.rglob("*") if p.is_file()}
        report = temp / "report"
        run("-m", "real2sim.cli.run_single_video", "--report_only", str(out), "--out_dir", str(report))
        after = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in out.rglob("*") if p.is_file()}
        if before != after or not all((report / name).is_file() for name in ("QC_REPORT.md", "QC_REPORT.html", "qc_summary.json")):
            raise ValueError("Report-only output or source immutability failed")
    return {"frames": 11, "bop_gt_free": True, "source_read_only": True, "gpu_executed": False}


def layout():
    if (ROOT / "src").exists() or (ROOT / "rsi").exists():
        raise ValueError("Legacy duplicate module tree remains")
    figures = sum(p.stat().st_size for p in (ROOT / "docs/figures").rglob("*") if p.is_file())
    if figures >= 5_000_000:
        raise ValueError("Figure directory exceeds publication budget")
    for path in ROOT.rglob("*"):
        if path.name == "__pycache__" or path.suffix in {".pyc", ".pyo"}:
            raise ValueError("Bytecode artifact exists")
    return {"figure_bytes": figures, "legacy_trees": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch-dir", type=Path, default=ROOT.parent / "reports",
                        help="Existing writable directory outside the source checkout for isolated CLI fixtures")
    args = parser.parse_args()
    scratch = args.scratch_dir.resolve()
    if scratch == ROOT or scratch.is_relative_to(ROOT):
        parser.error("CLI scratch must be outside the source checkout")
    scratch.mkdir(parents=True, exist_ok=True)
    checks = {}
    actions = [("syntax", syntax), ("frozen_gates", frozen), ("imports", imports),
               ("runtime_lock", runtime_lock), ("rsi_offline", rsi),
               ("single_video_cli", lambda: cli_smoke(scratch)),
               ("benchmarks", lambda: {"result": run("scripts/eval_ablation_summary.py", "--check-readme").splitlines()[-1]}),
               ("layout", layout),
               ("sanitization", lambda: json.loads(run("scripts/sanitize_audit.py", "--root", ".", "--fail-on-hit")))]
    for name, action in actions:
        try:
            checks[name] = {"status": "PASS", "details": action()}
        except Exception as exc:
            checks[name] = {"status": "FAIL", "error_type": type(exc).__name__}
        print(name + ": " + checks[name]["status"], flush=True)
    passed = all(check["status"] == "PASS" for check in checks.values())
    print(json.dumps({"status": "PASS" if passed else "FAIL", "checks": checks}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
