#!/usr/bin/env python3
"""Production Single-Video CLI for Frozen Phase 6AB Real2Sim Pipeline.

Wraps the frozen Phase 6AB Real2Sim pipeline verbatim (0 bytes modified in core
`real2sim/**/*.py`, verified by SHA-256 lock before and after execution) to reconstruct
physics-verified MuJoCo + Isaac Sim / USD assets from any single raw video
(`--video_mp4`) or RGB frame directory (`--rgb_dir`) plus a frame-0 16-bit depth
PNG (`--depth_png`) — with ZERO BOP ground-truth or `scoring_only/` dependencies.

Usage examples:
  # Stage-only dry run (CPU-only, verifies frozen Phase 6AB SHA-256 lock):
  python run_single_video.py --rgb_dir ./example/rgb --depth_png ./example/depth.png \\
      --depth_scale_mm 0.1 --out_dir ./example/out --stage_only

  # Full BOP-free single-video inference on CUDA:
  python run_single_video.py --video_mp4 ./example/video.mp4 --depth_png ./example/depth.png \\
      --depth_scale_mm 1.0 --out_dir ./example/out

  # Standalone QC report from a completed run directory (strictly read-only on run_dir):
  python run_single_video.py --report_only ./example/completed_run --out_dir ./example/report_out
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from real2sim.frozen_gates.verify_frozen_core import verify as verify_six_gates

# ---------------------------------------------------------------------------
# Frozen Phase 6AB Core Lock Manifest (ZERO algorithm edits permitted)
# ---------------------------------------------------------------------------
_CORE_LOCK = json.loads((Path(__file__).resolve().parents[2] / "configs/core_lock.json").read_text(encoding="utf-8"))
FROZEN_PHASE5B_CODE_ID = _CORE_LOCK["code_id"]
FROZEN_PROMPT_TEMPLATE_SHA256 = _CORE_LOCK["prompt_sha256"]
FROZEN_PHASE5B_FILES: dict[str, str] = _CORE_LOCK["files"]

TARGET_HEIGHT = 480
TARGET_WIDTH = 640
REQUIRED_PHASE5B_FRAMES = 11
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
STAGES = ("L0", "L1", "L2", "L3")
OPS = ("l0", "sg", "pose", "collision", "vlm", "export", "mj", "kit")
STAGE_TITLES = {
    "L0": "Detection & Tracking (DA3 + SAM + DINOv2)",
    "L1": "3D Mesh, Pose, CoACD & Support Pre-Settle",
    "L2": "VLM Physics Estimation (Qwen3.5-2B) & USD/XML Export",
    "L3": "Dual-Engine Simulation (MuJoCo + Isaac PhysX CPU)",
}
OP_TITLES = {
    "l0": "L0 Detect & Track",
    "sg": "L1 TripoSG Mesh Gen",
    "pose": "L1 Multi-View Pose + Carve",
    "collision": "L1 CoACD + Pre-Settle",
    "vlm": "L2 Qwen3.5-2B Physics",
    "export": "L2 USD/XML Export & Audit",
    "mj": "L3 MuJoCo Rest/Drop",
    "kit": "L3 Isaac PhysX Rest/Drop",
}
DEFAULT_CUDA_UPY = os.environ.get("R2S_UPSTREAM_PYTHON", sys.executable)
DEFAULT_PHASE5B_ROOT = str(Path(__file__).resolve().parents[2])


REASON_LABELS: dict[str, str] = {
    "coacd_timeout": "CoACD convex decomposition timeout (>180 s)",
    "coacd_invalid_output": "CoACD returned invalid output",
    "coacd_invalid_hulls": "Invalid convex hulls produced",
    "geometry_fragmented": "Dominant connected component < 85% of faces",
    "geometry_not_closed_positive_volume": "Mesh not closed or non-positive volume",
    "geometry_insufficient_color": "Too few observed vertex colors",
    "geometry_out_of_scale": "Reconstructed size outside [5, 600] mm",
    "geometry_invalid_ply": "Saved PLY failed color or volume validation",
    "cavity_blocked": "Cavity aperture/channel blocked for 3 drops",
    "cavity_no_floor": "No valid inner floor found for cavity",
    "vlm_invalid_json": "VLM output not valid JSON",
    "vlm_friction_range": "VLM friction out of range",
    "vlm_mass_range": "VLM mass out of range",
    "vlm_numeric_fields": "VLM numeric fields invalid/missing",
    "vlm_dry_density": "VLM dry content density outside [50, 1200] kg/m^3",
    "vlm_liquid_density": "VLM liquid content density outside [700, 1500] kg/m^3",
    "vlm_solid_density": "VLM solid content density mismatch with wall density",
    "vlm_density_range": "VLM density range invalid (min <= wall <= max)",
    "vlm_wall_thickness": "VLM wall thickness outside [0.3, 15] mm",
    "vlm_fill_fraction": "VLM fill fraction outside (0, 1]",
    "vlm_empty_fill": "VLM hollow/open shell had non-zero fill",
    "vlm_fields": "VLM JSON missing or extra keys",
    "vlm_internal_state": "VLM internal_state enum invalid",
    "physics_effective_density": "Effective density outside [10, 10000] kg/m^3",
    "asset_audit_failed": "Independent USD/XML audit failed",
    "asset_export_failed": "USD/XML asset export failed",
    "pose_invalid_transform": "Pose transform invalid",
    "pose_nonpositive_depth": "Estimated pose has non-positive depth",
    "pose_too_few_points": "Insufficient points for pose fitting",
    "scale_reference_invalid": "Insufficient valid sensor depth scale samples (<15)",
    "displacement": "Rest displacement > 10 mm",
    "tilt": "Rest tilt > 5 deg",
    "speed": "Final speed >= 20 mm/s",
    "object_table_penetration": "Table penetration > 1 mm",
    "penetration": "Table penetration > 1 mm",
    "no_table_support_in_tail": "No table support in final 0.5 s",
    "no_support": "No table support detected",
    "no_fall": "No initial fall observed",
    "missed_rim": "Drop cube missed container aperture",
    "escaped_in_tail": "Cube escaped container in final 0.5 s",
    "no_tail_retention": "Cube not retained in final 0.5 s",
    "no_contact": "No cube-container contact impulse in tail",
    "no_hull_force_in_tail": "No cube-hull contact force in tail",
    "through_bottom": "Cube tunneled through container floor",
    "hull_penetration": "Cube penetrated hull > 1 mm",
    "cube_table": "Drop cube touched tabletop",
    "table_touch": "Drop cube touched tabletop",
    "tipped": "Container tipped over during drop",
}


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------
def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(normalized, encoding="utf-8", newline="\n")
    tmp.replace(path)


def write_json_lf(path: Path, data: Any) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    write_text_lf(path, text)


def natural_sort_key(text: str) -> list[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", text)]


def compute_code_id(hashes: dict[str, str]) -> str:
    payload = json.dumps(hashes, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def human_reason(code: str) -> str:
    if not code:
        return ""
    for prefix, label in (
        ("mujoco_rest_", "MuJoCo rest: "),
        ("mujoco_drop_", "MuJoCo drop: "),
        ("physx_rest_", "PhysX rest: "),
        ("physx_drop_", "PhysX drop: "),
    ):
        if code.startswith(prefix):
            tail = code[len(prefix) :]
            return label + REASON_LABELS.get(tail, tail)
    return REASON_LABELS.get(code, code)


def fmt_duration(seconds: float | None) -> str:
    if seconds is None or not math.isfinite(seconds):
        return "—"
    if seconds < 60.0:
        return f"{seconds:.1f}s"
    mins, secs = divmod(seconds, 60.0)
    if mins < 60:
        return f"{int(mins)}m {secs:.1f}s"
    hrs, mins = divmod(mins, 60.0)
    return f"{int(hrs)}h {int(mins)}m {secs:.0f}s"


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.asarray(values, dtype=np.float64), p))


# ---------------------------------------------------------------------------
# Frozen Phase 6AB Core Copy & SHA-256 Lock Verification
# ---------------------------------------------------------------------------
def copy_and_verify_frozen_core(phase5b_root: Path, out_dir: Path) -> dict[str, Any]:
    """Copy the locked modular runtime files verbatim and verify SHA-256 checksums."""
    if not phase5b_root.is_dir():
        raise FileNotFoundError(f"Frozen Phase 6AB root not found: {phase5b_root}")
    verify_six_gates(target=phase5b_root / "real2sim/frozen_gates")

    file_records: dict[str, dict[str, Any]] = {}
    copied_hashes: dict[str, str] = {}
    py_count = 0
    sh_count = 0

    for rel, expected_sha in sorted(FROZEN_PHASE5B_FILES.items()):
        src_path = phase5b_root / rel
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing frozen Phase 6AB file: {src_path}")
        if src_path.is_symlink():
            raise ValueError(f"Frozen source must not be a symlink: {src_path}")

        raw_bytes = src_path.read_bytes()
        src_sha = hashlib.sha256(raw_bytes).hexdigest()
        if src_sha != expected_sha:
            raise ValueError(
                f"Frozen Phase 6AB checksum mismatch in source {rel}: "
                f"got {src_sha}, expected {expected_sha}"
            )
        if b"\r" in raw_bytes:
            raise ValueError(f"CRLF detected in frozen Phase 6AB file: {rel}")

        dst_path = out_dir / rel
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        dst_path.write_bytes(raw_bytes)
        dst_bytes = dst_path.read_bytes()
        dst_sha = hashlib.sha256(dst_bytes).hexdigest()
        if dst_sha != expected_sha or dst_bytes != raw_bytes:
            raise RuntimeError(f"Post-copy checksum verification failed for {rel}")

        if rel.endswith(".py"):
            compile(dst_bytes, rel, "exec")
            py_count += 1
        elif rel.endswith(".sh"):
            sh_count += 1
            if os.name == "posix":
                os.chmod(dst_path, 0o755)

        copied_hashes[rel] = dst_sha
        file_records[rel] = {
            "expected_sha256": expected_sha,
            "source_sha256": src_sha,
            "copied_sha256": dst_sha,
            "bytes": len(dst_bytes),
            "lf_only": True,
            "match": True,
        }

    recomputed_code_id = compute_code_id(copied_hashes)
    if recomputed_code_id != FROZEN_PHASE5B_CODE_ID:
        raise RuntimeError(
            f"Frozen Phase 6AB code_id mismatch: got {recomputed_code_id}, "
            f"expected {FROZEN_PHASE5B_CODE_ID}"
        )

    # The lock cannot contain its own digest. Copy it separately and include it
    # in the runtime run_config manifest, which is checked before execution.
    lock_copy = out_dir / "configs/core_lock.json"
    lock_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(phase5b_root / "configs/core_lock.json", lock_copy)

    # Double-check zero extra .py files exist in out_dir/real2sim
    actual_py = sorted(p.relative_to(out_dir).as_posix() for p in (out_dir / "real2sim").rglob("*.py"))
    expected_py = sorted(k for k in FROZEN_PHASE5B_FILES if k.startswith("real2sim/") and k.endswith(".py"))
    if actual_py != expected_py:
        raise RuntimeError(f"Unexpected python files in workspace real2sim/: {set(actual_py) ^ set(expected_py)}")

    check_report = {
        "verified_utc": utc_now(),
        "phase5b_root": str(phase5b_root),
        "code_id": recomputed_code_id,
        "expected_code_id": FROZEN_PHASE5B_CODE_ID,
        "code_id_match": True,
        "prompt_template_sha256": FROZEN_PROMPT_TEMPLATE_SHA256,
        "python_files_total": len(expected_py),
        "python_files_verified": py_count,
        "shell_files_verified": sh_count,
        "total_files_verified": len(file_records),
        "zero_byte_diff": True,
        "lf_only": True,
        "compile_ok": True,
        "files": file_records,
    }
    write_json_lf(out_dir / "frozen_core_check.json", check_report)
    verify_six_gates(target=out_dir / "real2sim/frozen_gates")
    return check_report


def verify_workspace_frozen_core(workspace: Path) -> dict[str, Any]:
    """Verify an already-staged workspace still has exact 0-byte-diff frozen Phase 6AB files."""
    hashes: dict[str, str] = {}
    mismatches: list[str] = []
    try:
        verify_six_gates(target=workspace / "real2sim/frozen_gates")
    except (OSError, ValueError):
        mismatches.append("six_gate_manifest:mismatch")
    for rel, expected_sha in sorted(FROZEN_PHASE5B_FILES.items()):
        p = workspace / rel
        if not p.is_file():
            mismatches.append(f"{rel}:missing")
            continue
        data = p.read_bytes()
        h = hashlib.sha256(data).hexdigest()
        hashes[rel] = h
        if h != expected_sha or b"\r" in data:
            mismatches.append(f"{rel}:sha_or_crlf")
    code_id = compute_code_id(hashes) if not mismatches else ""
    ok = (not mismatches) and (code_id == FROZEN_PHASE5B_CODE_ID)
    return {
        "ok": ok,
        "code_id": code_id,
        "expected_code_id": FROZEN_PHASE5B_CODE_ID,
        "verified_count": len(FROZEN_PHASE5B_FILES) - len(mismatches),
        "total_count": len(FROZEN_PHASE5B_FILES),
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# Input Frame Extraction & Depth Staging (BOP-Free)
# ---------------------------------------------------------------------------
def compute_uniform_indices(total_frames: int, num_frames: int) -> list[int]:
    if total_frames < 1:
        raise ValueError("Input contains 0 RGB frames.")
    if num_frames < 1:
        raise ValueError(f"--num_frames must be >= 1, got {num_frames}")
    if total_frames == 1:
        return [0] * num_frames
    if num_frames == 1:
        return [0]
    return np.rint(np.linspace(0, total_frames - 1, num_frames)).astype(int).tolist()


def save_rgb_frame_480x640(src_path: Path, dst_path: Path) -> dict[str, Any]:
    """Stage one RGB image as a (480, 640) 3-channel uint8 PNG (verbatim copy if already exact)."""
    with Image.open(src_path) as im:
        orig_w, orig_h = im.size
        orig_mode = im.mode
        is_exact_png = (
            src_path.suffix.lower() == ".png"
            and orig_w == TARGET_WIDTH
            and orig_h == TARGET_HEIGHT
            and orig_mode == "RGB"
        )
        if is_exact_png:
            arr = np.asarray(im)
            if arr.shape == (TARGET_HEIGHT, TARGET_WIDTH, 3) and arr.dtype == np.uint8:
                shutil.copyfile(src_path, dst_path)
                return {
                    "orig_hw": [orig_h, orig_w],
                    "staged_hw": [TARGET_HEIGHT, TARGET_WIDTH],
                    "resized": False,
                    "verbatim_copy": True,
                }
        rgb = im.convert("RGB")
        resized = (orig_w, orig_h) != (TARGET_WIDTH, TARGET_HEIGHT)
        if resized:
            resample = (
                Image.Resampling.LANCZOS
                if (orig_w >= TARGET_WIDTH and orig_h >= TARGET_HEIGHT)
                else Image.Resampling.BICUBIC
            )
            rgb = rgb.resize((TARGET_WIDTH, TARGET_HEIGHT), resample=resample)
        rgb.save(dst_path, format="PNG")
    return {
        "orig_hw": [orig_h, orig_w],
        "staged_hw": [TARGET_HEIGHT, TARGET_WIDTH],
        "resized": resized,
        "verbatim_copy": False,
    }


def extract_mp4_frames_via_cv2(
    video_path: Path,
    dst_dir: Path,
    num_frames: int,
) -> dict[str, Any]:
    """Extract `num_frames` uniformly sampled RGB PNGs (480x640) from an MP4 using cv2."""
    import cv2  # noqa: PLC0415

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video file: {video_path}")

    # Pass 1: determine exact decodable frame count cleanly (handles VFR/missing headers).
    reported_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    # Sequential read is fast for normal capture clips and guarantees exact frame-0 alignment.
    total_decodable = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if total_decodable == 0:
            orig_h, orig_w = frame.shape[:2]
        total_decodable += 1
    cap.release()

    if total_decodable < 1:
        raise ValueError(f"Video contains no decodable frames: {video_path}")

    indices = compute_uniform_indices(total_decodable, num_frames)
    needed = set(indices)
    cached: dict[int, np.ndarray] = {}

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to reopen video file: {video_path}")
    idx = 0
    while len(cached) < len(needed):
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if idx in needed:
            cached[idx] = frame
        idx += 1
    cap.release()

    missing = [i for i in indices if i not in cached]
    if missing:
        raise RuntimeError(f"Failed to decode sampled video frames: {missing}")

    resized_any = False
    for out_j, src_i in enumerate(indices):
        bgr = cached[src_i]
        h, w = bgr.shape[:2]
        if (w, h) != (TARGET_WIDTH, TARGET_HEIGHT):
            interp = cv2.INTER_AREA if (w >= TARGET_WIDTH and h >= TARGET_HEIGHT) else cv2.INTER_CUBIC
            bgr = cv2.resize(bgr, (TARGET_WIDTH, TARGET_HEIGHT), interpolation=interp)
            resized_any = True
        out_path = dst_dir / f"{out_j:02d}.png"
        ok = cv2.imwrite(str(out_path), bgr)
        if not ok:
            raise RuntimeError(f"Failed to write extracted PNG: {out_path}")

    return {
        "backend": "cv2",
        "reported_total_frames": reported_total,
        "total_source_frames": total_decodable,
        "fps": fps,
        "orig_hw": [orig_h, orig_w],
        "staged_hw": [TARGET_HEIGHT, TARGET_WIDTH],
        "resized": resized_any,
        "sampled_indices": indices,
    }


def extract_mp4_frames(video_path: Path, dst_dir: Path, num_frames: int) -> dict[str, Any]:
    """Extract frames from MP4 using local cv2, or fall back to CUDA da3_env cv2 if needed."""
    try:
        import cv2  # noqa: F401, PLC0415

        return extract_mp4_frames_via_cv2(video_path, dst_dir, num_frames)
    except ImportError:
        pass

    # Fallback on CUDA where main venv lacks cv2 but da3_env (UPY) provides cv2
    helper_py = os.environ.get("UPY", DEFAULT_CUDA_UPY)
    if helper_py and Path(helper_py).is_file():
        code = (
            "import json, sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, str(Path(sys.argv[1]).parents[2]))\n"
            "from real2sim.cli import run_single_video as rsv\n"
            "meta = rsv.extract_mp4_frames_via_cv2(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))\n"
            "meta['backend'] = 'cv2_via_upy'\n"
            "print(json.dumps(meta))\n"
        )
        proc = subprocess.run(
            [helper_py, "-B", "-c", code, str(Path(__file__).resolve()), str(video_path), str(dst_dir), str(num_frames)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip().splitlines()[-1])
        raise RuntimeError(
            f"MP4 extraction via UPY ({helper_py}) failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )

    raise RuntimeError(
        "OpenCV (cv2) is required to decode --video_mp4, but is not installed in this Python "
        "environment and no UPY fallback interpreter was found."
    )


def stage_depth_png(depth_png: Path, dst_path: Path, depth_scale_mm: float) -> dict[str, Any]:
    """Validate and stage frame-0 16-bit PNG depth at (480, 640) using nearest-neighbor resize."""
    if not depth_png.is_file():
        raise FileNotFoundError(f"Depth PNG not found: {depth_png}")
    if not math.isfinite(depth_scale_mm) or depth_scale_mm <= 0:
        raise ValueError(f"--depth_scale_mm must be positive and finite, got {depth_scale_mm}")

    with Image.open(depth_png) as im:
        arr = np.asarray(im)
        orig_mode = im.mode

    if arr.ndim != 2:
        raise ValueError(
            f"Depth PNG must be a single-channel 2D image, got shape {arr.shape} (mode={orig_mode})"
        )
    if np.issubdtype(arr.dtype, np.floating):
        raise ValueError(f"Depth PNG must be 16-bit integer depth, got floating dtype {arr.dtype}")

    orig_h, orig_w = arr.shape
    min_val = int(arr.min())
    max_val = int(arr.max())
    if min_val < 0 or max_val > 65535:
        raise ValueError(f"Depth values out of uint16 range [0, 65535]: [{min_val}, {max_val}]")

    arr_u16 = arr.astype(np.uint16, copy=False)
    # Note: Pillow decodes 16-bit grayscale PNGs as mode "I" (int32), so check PNG IHDR directly.
    with depth_png.open("rb") as f:
        hdr = f.read(26)
    is_png_u16_gray = (
        len(hdr) >= 26
        and hdr[:8] == b"\x89PNG\r\n\x1a\n"
        and hdr[12:16] == b"IHDR"
        and hdr[24] == 16
        and hdr[25] == 0
    )
    is_exact = (
        is_png_u16_gray
        and orig_h == TARGET_HEIGHT
        and orig_w == TARGET_WIDTH
    )
    if is_exact:
        shutil.copyfile(depth_png, dst_path)
        staged_arr = arr_u16
        resized = False
    else:
        if (orig_h, orig_w) != (TARGET_HEIGHT, TARGET_WIDTH):
            # Nearest-neighbor preserves sharp metric depth discontinuities without halo blending.
            ys = np.rint(np.linspace(0, orig_h - 1, TARGET_HEIGHT)).astype(int)
            xs = np.rint(np.linspace(0, orig_w - 1, TARGET_WIDTH)).astype(int)
            staged_arr = arr_u16[np.ix_(ys, xs)]
            resized = True
        else:
            staged_arr = arr_u16
            resized = False
        Image.fromarray(staged_arr, mode="I;16").save(dst_path, format="PNG")

    # Verify staged depth file reloads cleanly as (480, 640) 2D
    with Image.open(dst_path) as check_im:
        check_arr = np.asarray(check_im)
    if check_arr.shape != (TARGET_HEIGHT, TARGET_WIDTH):
        raise RuntimeError(f"Staged depth shape mismatch: {check_arr.shape}")

    # Preflight scale-grid diagnostic matching frozen detect.py lines 508-516
    gy, gx = np.mgrid[48:461:64, 64:589:80]
    depth_m_grid = check_arr[gy, gx].astype(np.float32) * (depth_scale_mm / 1000.0)
    valid_grid = int(((depth_m_grid > 0.1) & (depth_m_grid < 4.0)).sum())
    total_grid = int(depth_m_grid.size)
    depth_m_all = check_arr.astype(np.float32) * (depth_scale_mm / 1000.0)
    valid_all = depth_m_all[(depth_m_all > 0.1) & (depth_m_all < 4.0)]

    return {
        "source": str(depth_png),
        "orig_hw": [orig_h, orig_w],
        "orig_dtype": str(arr.dtype),
        "staged_hw": [TARGET_HEIGHT, TARGET_WIDTH],
        "staged_dtype": "uint16",
        "resized": resized,
        "verbatim_copy": is_exact,
        "depth_scale_mm": float(depth_scale_mm),
        "scale_grid_valid_samples": valid_grid,
        "scale_grid_total_samples": total_grid,
        "scale_grid_pass_ge_15": valid_grid >= 15,
        "valid_depth_fraction": float(len(valid_all) / check_arr.size),
        "median_valid_depth_m": float(np.median(valid_all)) if len(valid_all) else None,
    }


def stage_single_video_workspace(
    *,
    rgb_dir: Path | None,
    video_mp4: Path | None,
    depth_png: Path,
    out_dir: Path,
    depth_scale_mm: float,
    num_frames: int,
    scene_id: str,
    phase5b_root: Path,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Stage isolated BOP-free single-video workspace + verified frozen Phase 6AB core."""
    if not scene_id.isdigit():
        raise ValueError(
            f"--scene_id must consist only of digits (required by frozen dispatch.py `n.isdigit()`), "
            f"got {scene_id!r}"
        )
    if (rgb_dir is None) == (video_mp4 is None):
        raise ValueError("Specify exactly one of --rgb_dir or --video_mp4.")

    out_dir = out_dir.resolve()
    source_root = phase5b_root.resolve()
    if out_dir == source_root or out_dir in source_root.parents or source_root in out_dir.parents:
        raise ValueError("Output workspace must be outside the source repository")
    if out_dir.exists() and any(out_dir.iterdir()):
        if not overwrite:
            if (out_dir / "batch.json").exists() or (out_dir / "raw").exists():
                raise FileExistsError(
                    f"Output directory already contains a staged/completed run: {out_dir}. "
                    "Use a fresh --out_dir or pass --overwrite."
                )
        else:
            for item in ("raw", "real2sim", "configs", "scripts", "scenes", "inputs", "objects", "logs", "work", "exported_assets"):
                target = out_dir / item
                if target.exists():
                    shutil.rmtree(target)
            for fname in (
                "batch.json",
                "dev_set_manifest.json",
                "source_manifest.json",
                "run_config.json",
                "frozen_core_check.json",
                "single_video_manifest.json",
                "resource_usage.csv",
                "setup.sh",
                "start.sh",
            ):
                p = out_dir / fname
                if p.exists():
                    p.unlink()

    out_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("raw", "inputs", "objects", "logs", "scenes", "work"):
        (out_dir / sub).mkdir(exist_ok=True)

    # 1. Copy & SHA-256-verify frozen Phase 6AB core (modular runtime lock)
    frozen_check = copy_and_verify_frozen_core(phase5b_root, out_dir)

    # 2. Stage RGB frames into raw/<scene_id>/00.png .. (N-1).png
    raw_scene_dir = out_dir / "raw" / scene_id
    raw_scene_dir.mkdir(parents=True, exist_ok=True)
    depth_resolved = depth_png.resolve()

    files_entries: list[dict[str, Any]] = []
    if rgb_dir is not None:
        if not rgb_dir.is_dir():
            raise FileNotFoundError(f"--rgb_dir does not exist or is not a directory: {rgb_dir}")
        candidates = sorted(
            [
                p
                for p in rgb_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() in IMAGE_EXTS
                and p.resolve() != depth_resolved
                and p.name.lower() != "depth.png"
            ],
            key=lambda p: natural_sort_key(p.name),
        )
        if not candidates:
            raise ValueError(f"No RGB image files found in --rgb_dir: {rgb_dir}")
        indices = compute_uniform_indices(len(candidates), num_frames)
        rgb_meta_list = []
        for j, src_idx in enumerate(indices):
            src_img = candidates[src_idx]
            dst_img = raw_scene_dir / f"{j:02d}.png"
            info = save_rgb_frame_480x640(src_img, dst_img)
            rgb_meta_list.append(info)
            files_entries.append(
                {
                    "path": f"raw/{scene_id}/{j:02d}.png",
                    "source": f"rgb_dir/{src_img.name}",
                    "sha256": sha256_file(dst_img),
                }
            )
        input_summary: dict[str, Any] = {
            "input_mode": "rgb_dir",
            "input_path": str(rgb_dir.resolve()),
            "total_source_frames": len(candidates),
            "sampled_indices": indices,
            "sampled_files": [candidates[i].name for i in indices],
            "orig_hw": rgb_meta_list[0]["orig_hw"],
            "staged_hw": [TARGET_HEIGHT, TARGET_WIDTH],
            "any_resized": any(x["resized"] for x in rgb_meta_list),
            "all_verbatim_copy": all(x["verbatim_copy"] for x in rgb_meta_list),
        }
    else:
        assert video_mp4 is not None
        if not video_mp4.is_file():
            raise FileNotFoundError(f"--video_mp4 not found: {video_mp4}")
        vid_meta = extract_mp4_frames(video_mp4.resolve(), raw_scene_dir, num_frames)
        for j, src_idx in enumerate(vid_meta["sampled_indices"]):
            dst_img = raw_scene_dir / f"{j:02d}.png"
            files_entries.append(
                {
                    "path": f"raw/{scene_id}/{j:02d}.png",
                    "source": f"video:{video_mp4.name}#frame={src_idx}",
                    "sha256": sha256_file(dst_img),
                }
            )
        input_summary = {
            "input_mode": "video_mp4",
            "input_path": str(video_mp4.resolve()),
            **vid_meta,
        }

    # 3. Stage frame-0 depth PNG
    dst_depth = raw_scene_dir / "depth.png"
    depth_info = stage_depth_png(depth_resolved, dst_depth, depth_scale_mm)
    files_entries.append(
        {
            "path": f"raw/{scene_id}/depth.png",
            "source": f"depth_png/{depth_resolved.name}",
            "sha256": sha256_file(dst_depth),
        }
    )

    if not depth_info["scale_grid_pass_ge_15"]:
        print(
            f"[WARN] Depth preflight found only {depth_info['scale_grid_valid_samples']}/49 "
            f"valid samples in (0.1m, 4.0m) at depth_scale_mm={depth_scale_mm}. "
            "Frozen Phase 6AB detect.py requires >= 15 valid samples on the sparse scale grid.",
            file=sys.stderr,
        )

    # 4. Write raw/<scene_id>/frames.json
    frames_record = {
        "scene": scene_id,
        "depth_scale_mm": float(depth_scale_mm),
        "files": files_entries,
    }
    write_json_lf(raw_scene_dir / "frames.json", frames_record)

    # 5. Write BOP-free source_manifest.json and dev_set_manifest.json (ZERO scoring_only!)
    source_manifest = {
        "mode": "single_video_inference",
        "bop_gt_free": True,
        "dataset": "custom_single_video",
        "staged_utc": utc_now(),
        "input": input_summary,
        "depth": depth_info,
        "num_frames": num_frames,
        "phase5b_frame_count_compatible": num_frames == REQUIRED_PHASE5B_FRAMES,
        "scenes": [frames_record],
    }
    write_json_lf(out_dir / "source_manifest.json", source_manifest)

    dev_set_manifest = {
        "locked_utc": utc_now(),
        "mode": "single_video_inference",
        "bop_gt_free": True,
        "scenes": [scene_id],
        "source_sha256": sha256_file(out_dir / "source_manifest.json"),
        "count_scenes": 1,
        "dataset": "Single-video BOP-free real-world inference",
        "selection": (
            f"Single scene {scene_id}. {num_frames} uniformly sampled RGB frames (480x640) + "
            "frame-0 metric depth PNG. Zero BOP GT / zero scoring_only."
        ),
    }
    write_json_lf(out_dir / "dev_set_manifest.json", dev_set_manifest)

    # 6. Build run_config.json inheriting frozen Phase 6AB parameters + SHA-256 lock
    template_cfg_path = phase5b_root / "configs/runtime_template.json"
    if not template_cfg_path.is_file():
        raise FileNotFoundError(f"Frozen Phase 6AB run_config.json not found: {template_cfg_path}")
    base_cfg = read_json(template_cfg_path)
    run_cfg = {
        k: v
        for k, v in base_cfg.items()
        if k not in ("phase", "locked_utc", "sha256")
    }
    run_cfg["phase"] = "Phase6AB_single_video"
    run_cfg["locked_utc"] = utc_now()
    run_cfg["single_video_mode"] = {
        "bop_gt_free": True,
        "scene_id": scene_id,
        "num_frames": num_frames,
        "depth_scale_mm": float(depth_scale_mm),
        "input_mode": input_summary["input_mode"],
        "frozen_code_id": FROZEN_PHASE5B_CODE_ID,
    }
    tracked_for_dispatch = [
        *sorted(FROZEN_PHASE5B_FILES.keys()),
        "configs/core_lock.json",
        "source_manifest.json",
        "dev_set_manifest.json",
        "frozen_core_check.json",
    ]
    run_cfg["sha256"] = {rel: sha256_file(out_dir / rel) for rel in tracked_for_dispatch}
    assert not any("scoring_only" in k for k in run_cfg["sha256"]), "scoring_only must never appear"
    write_json_lf(out_dir / "run_config.json", run_cfg)

    # Confirm zero scoring_only directory exists
    scoring_only_exists = (out_dir / "scoring_only").exists()
    if scoring_only_exists:
        raise RuntimeError("BOP-free invariant violated: scoring_only/ exists in workspace.")

    single_video_manifest = {
        "created_utc": utc_now(),
        "workspace": str(out_dir),
        "scene_id": scene_id,
        "bop_gt_free": True,
        "scoring_only_present": False,
        "phase5b_root": str(phase5b_root),
        "frozen_code_id": FROZEN_PHASE5B_CODE_ID,
        "frozen_python_files_verified": frozen_check["python_files_verified"],
        "frozen_total_files_verified": frozen_check["total_files_verified"],
        "phase5b_frame_count_compatible": num_frames == REQUIRED_PHASE5B_FRAMES,
        "num_frames": num_frames,
        "depth_scale_mm": float(depth_scale_mm),
        "input": input_summary,
        "depth": depth_info,
        "run_config_sha256": sha256_file(out_dir / "run_config.json"),
    }
    write_json_lf(out_dir / "single_video_manifest.json", single_video_manifest)
    return single_video_manifest


# ---------------------------------------------------------------------------
# Live Pipeline Execution (BOP-free frozen Phase 6AB dispatch)
# ---------------------------------------------------------------------------
def run_frozen_phase5b_pipeline(out_dir: Path, num_frames: int) -> dict[str, Any]:
    """Execute frozen Phase 6AB `start.sh` -> `dispatch.py` cleanly without BOP GT."""
    if num_frames != REQUIRED_PHASE5B_FRAMES:
        raise ValueError(
            f"Frozen Phase 6AB real2sim/stages/l0_detect.py requires exactly {REQUIRED_PHASE5B_FRAMES} RGB frames "
            f"(INDICES=[0,2,4,6,8,10], len(files)==12), got --num_frames {num_frames}."
        )
    if os.name != "posix":
        raise RuntimeError(
            "Full GPU pipeline execution requires the Linux CUDA environment "
            "(use --stage_only or --report_only on Windows)."
        )
    if (out_dir / "scoring_only").exists():
        raise RuntimeError("Refusing to run: scoring_only/ must not exist in BOP-free inference mode.")

    # Pre-run SHA-256 verification of frozen core + run_config.json
    pre_check = verify_workspace_frozen_core(out_dir)
    if not pre_check["ok"]:
        raise RuntimeError(f"Pre-run frozen Phase 6AB SHA-256 check failed: {pre_check['mismatches']}")

    cfg = read_json(out_dir / "run_config.json")
    for rel, expected in cfg["sha256"].items():
        actual = sha256_file(out_dir / rel)
        if actual != expected:
            raise RuntimeError(f"Pre-run manifest hash mismatch for {rel}: {actual} != {expected}")

    print(f"[RUN] Launching frozen Phase 6AB pipeline in {out_dir} (code_id={FROZEN_PHASE5B_CODE_ID[:12]}...)", flush=True)
    env = os.environ.copy()
    project = Path(__file__).resolve().parents[2]
    defaults = {"R2S_UPSTREAM_DIR": "checkpoints/upstream", "R2S_VLM_MODEL": "checkpoints/Qwen3.5-2B",
                "R2S_ISAAC_PATH": "envs/isaacsim", "R2S_ISAAC_PYTHON": "envs/isaacsim/bin/python",
                "R2S_VLM_DEPS": "envs/vlm_lib"}
    for key, default in defaults.items():
        value = Path(env.get(key, project / default)).expanduser()
        env[key] = str(value.resolve())
    for key in ("R2S_UPSTREAM_PYTHON", "R2S_BASELINE_DIR"):
        if key in env:
            env[key] = str(Path(env[key]).expanduser().resolve())
    proc = subprocess.run(["bash", "start.sh"], cwd=str(out_dir), env=env, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Frozen Phase 6AB pipeline exited with code {proc.returncode}. "
            f"Check {out_dir / 'logs' / 'scheduler.log'} and {out_dir / 'logs' / 'process.log'}."
        )
    if (out_dir / "work" / "HALT").exists():
        reason = (out_dir / "work" / "HALT").read_text(encoding="utf-8", errors="replace").strip()
        raise RuntimeError(f"Pipeline halted by resource/OOM guard: {reason}")

    batch_path = out_dir / "batch.json"
    if not batch_path.is_file():
        raise RuntimeError(f"Missing batch.json after dispatch completion in {out_dir}")
    batch = read_json(batch_path)
    if "wall_s" not in batch or "end" not in batch:
        raise RuntimeError(f"Incomplete batch.json (missing end/wall_s): {batch}")

    # Post-run SHA-256 verification proving 0 bytes of frozen core changed during run
    post_check = verify_workspace_frozen_core(out_dir)
    if not post_check["ok"]:
        raise RuntimeError(f"Post-run frozen Phase 6AB SHA-256 check failed: {post_check['mismatches']}")

    return batch


# ---------------------------------------------------------------------------
# Passing Asset Collection
# ---------------------------------------------------------------------------
def collect_passing_assets(run_root: Path, export_root: Path, tracks: list[dict[str, Any]]) -> dict[str, Any]:
    """Copy all passing reconstructed assets into <export_root>/<track>/."""
    export_root.mkdir(parents=True, exist_ok=True)
    exported: list[dict[str, Any]] = []
    for rec in tracks:
        if not rec["accepted"]:
            continue
        name = rec["name"]
        src_obj = run_root / "objects" / name
        dst_obj = export_root / name
        dst_obj.mkdir(parents=True, exist_ok=True)

        bundle_names = [
            f"{name}.usd",
            f"{name}.xml",
            "visual.ply",
            "physics.json",
            "geometry.json",
            "tests.json",
            "physx.json",
        ]
        file_shas: dict[str, str] = {}
        for fn in bundle_names:
            src_f = src_obj / fn
            if not src_f.is_file():
                raise FileNotFoundError(f"Expected passing asset file missing: {src_f}")
            dst_f = dst_obj / fn
            shutil.copyfile(src_f, dst_f)
            file_shas[fn] = sha256_file(dst_f)

        exported.append(
            {
                "track": name,
                "scene": rec["scene"],
                "category": rec["category"],
                "material": rec["material"],
                "is_container": rec["is_container"],
                "mass_kg": rec["mass_kg"],
                "dimensions_m": rec["dimensions_m"],
                "hull_count": rec["hull_count"],
                "mujoco_drops": rec["mujoco_drops"],
                "physx_drops": rec["physx_drops"],
                "folder": name,
                "sha256": file_shas,
            }
        )

    manifest = {
        "exported_utc": utc_now(),
        "source_run": str(run_root),
        "total_exported": len(exported),
        "selection": "All tracks passing L0, L1, L2, L3 (both MuJoCo and PhysX rest, plus 3/3 drops if container).",
        "assets": exported,
    }
    write_json_lf(export_root / "manifest.json", manifest)
    return manifest


# ---------------------------------------------------------------------------
# Standalone QC Report Analysis & Rendering (Markdown + HTML + JSON)
# ---------------------------------------------------------------------------
def resolve_run_root(run_dir: Path) -> Path:
    run_dir = run_dir.resolve()
    if (run_dir / "objects").is_dir() or (run_dir / "scenes").is_dir():
        return run_dir
    if (run_dir / "workspace" / "objects").is_dir() or (run_dir / "workspace" / "scenes").is_dir():
        return run_dir / "workspace"
    raise FileNotFoundError(f"Could not locate Phase 6AB run outputs (objects/ or scenes/) under: {run_dir}")


def load_optional_json(path: Path) -> dict[str, Any]:
    if path.is_file():
        return read_json(path)
    return {}


def compute_track_processing_s(status: dict[str, Any]) -> float | None:
    ops = status.get("ops") or {}
    total = 0.0
    found = False
    for op_name, op_data in ops.items():
        if op_name == "l0":
            continue  # Scene-shared L0 accounted separately
        for att in op_data.get("attempts") or []:
            s, e = att.get("start"), att.get("end")
            if isinstance(s, (int, float)) and isinstance(e, (int, float)) and e >= s:
                total += e - s
                found = True
    return round(total, 3) if found else None


def analyze_run(run_dir: Path) -> dict[str, Any]:
    """Read-only inspection of a completed Phase 6AB (single-video or multi-scene) run directory."""
    run_root = resolve_run_root(run_dir)
    batch = load_optional_json(run_root / "batch.json")
    run_cfg = load_optional_json(run_root / "run_config.json")
    dev_manifest = load_optional_json(run_root / "dev_set_manifest.json")
    sv_manifest = load_optional_json(run_root / "single_video_manifest.json")
    frozen_check = load_optional_json(run_root / "frozen_core_check.json") or load_optional_json(
        run_root / "phase5b_code_check.json"
    )

    # Scene-level records
    scenes_dir = run_root / "scenes"
    scene_ids: list[str] = []
    if isinstance(dev_manifest.get("scenes"), list):
        scene_ids = [str(s) for s in dev_manifest["scenes"]]
    if scenes_dir.is_dir():
        for p in sorted(scenes_dir.glob("*.json")):
            stem = p.stem
            if stem.endswith("_status"):
                sid = stem[: -len("_status")]
            else:
                sid = stem
            if sid not in scene_ids:
                scene_ids.append(sid)
    scene_ids = sorted(set(scene_ids), key=natural_sort_key)

    scenes: list[dict[str, Any]] = []
    for sid in scene_ids:
        s_json = load_optional_json(scenes_dir / f"{sid}.json")
        s_stat = load_optional_json(scenes_dir / f"{sid}_status.json")
        l0_st = (s_stat.get("L0") or {}).get("status", "PASS" if s_json else "UNKNOWN")
        l0_reason = (s_stat.get("L0") or {}).get("reason", "")
        scenes.append(
            {
                "scene": sid,
                "l0_status": l0_st,
                "l0_reason": l0_reason,
                "tracks": len(s_json.get("names") or []),
                "scale": s_json.get("scale"),
                "scale_samples": s_json.get("samples"),
                "da3_s": s_json.get("da3_s"),
                "sam_s": s_json.get("sam_s"),
                "dino_s": s_json.get("dino_s"),
                "association_s": s_json.get("association_s"),
            }
        )

    # Track-level records
    objects_dir = run_root / "objects"
    track_dirs = (
        sorted([p for p in objects_dir.iterdir() if p.is_dir()], key=lambda p: natural_sort_key(p.name))
        if objects_dir.is_dir()
        else []
    )

    tracks: list[dict[str, Any]] = []
    op_durations: dict[str, list[float]] = {op: [] for op in OPS}
    seen_scene_l0: set[str] = set()
    infra_retries = 0

    for td in track_dirs:
        name = td.name
        st = load_optional_json(td / "status.json")
        if not st:
            continue
        scene = name.split("_")[0].lstrip("s") if "_" in name else ""
        stage_status = {s: (st.get(s) or {}).get("status", "UNKNOWN") for s in STAGES}
        stage_reason = {s: (st.get(s) or {}).get("reason", "") for s in STAGES}

        # First failure
        first_failure = ""
        failure_reason = ""
        for s in STAGES:
            if stage_status[s] in ("FAIL", "INFRA_ERROR"):
                first_failure = s
                failure_reason = stage_reason[s]
                break

        # Collect op timings (including stability-fallback primary_* attempts)
        ops_map = st.get("ops") or {}
        for raw_op, op_info in ops_map.items():
            if not isinstance(op_info, dict):
                continue
            op = raw_op.removeprefix("primary_")
            if op not in op_durations:
                continue
            if op == "l0":
                if scene in seen_scene_l0:
                    continue
                seen_scene_l0.add(scene)
            infra_retries += int(op_info.get("retries") or 0)
            for att in op_info.get("attempts") or []:
                s_t, e_t = att.get("start"), att.get("end")
                if isinstance(s_t, (int, float)) and isinstance(e_t, (int, float)) and e_t >= s_t:
                    op_durations[op].append(float(e_t - s_t))

        geom = load_optional_json(td / "geometry.json") or load_optional_json(td / "geometry_pre.json")
        phys = load_optional_json(td / "physics.json")
        audit = load_optional_json(td / "audit.json")
        vlm = load_optional_json(td / "vlm.json")
        mj = load_optional_json(td / "tests.json")
        px = load_optional_json(td / "physx.json")

        is_container = geom.get("is_container")
        cav = geom.get("cavity") or {}
        adj = geom.get("support_adjustment") or {}
        mj_rest = mj.get("rest") or {}
        px_rest = px.get("rest") or {}

        def fmt_drops(sim_rec: dict[str, Any], container_flag: Any) -> str:
            if sim_rec.get("drop_success") is not None:
                return f"{sim_rec['drop_success']}/3"
            if container_flag is True:
                return "NOT_TESTED"
            return "N/A"

        accepted = (
            all(stage_status[s] == "PASS" for s in STAGES)
            and bool(audit.get("pass"))
            and bool(mj.get("pass"))
            and bool(px.get("pass"))
        )

        # Fallback VLM metadata if export failed after VLM succeeded
        vlm_res = vlm.get("result") or {}
        category = phys.get("category") or vlm_res.get("category") or ""
        material = phys.get("material") or vlm_res.get("material") or ""
        internal_state = phys.get("internal_state") or vlm_res.get("internal_state") or ""

        tracks.append(
            {
                "name": name,
                "scene": scene,
                "accepted": accepted,
                "L0": stage_status["L0"],
                "L1": stage_status["L1"],
                "L2": stage_status["L2"],
                "L3": stage_status["L3"],
                "first_failure": first_failure,
                "reason": failure_reason,
                "reason_human": human_reason(failure_reason),
                "category": category,
                "material": material,
                "internal_state": internal_state,
                "dimensions_m": geom.get("dimensions_m"),
                "volume_m3": geom.get("volume_m3"),
                "hull_count": geom.get("hull_count"),
                "coacd_s": geom.get("coacd_s"),
                "is_container": bool(is_container) if is_container is not None else False,
                "cavity_radius_m": cav.get("radius_m"),
                "cavity_depth_m": (
                    float(cav["rim_z_m"] - cav["floor_z_m"])
                    if cav.get("rim_z_m") is not None and cav.get("floor_z_m") is not None
                    else None
                ),
                "support_adjust_status": adj.get("status", "not_reached"),
                "support_adjust_deg": adj.get("support_adjust_deg"),
                "mass_kg": phys.get("mass_kg"),
                "effective_density_kg_m3": phys.get("effective_density_kg_m3"),
                "mu_static": phys.get("mu_static"),
                "mu_dynamic": phys.get("mu_dynamic"),
                "restitution": phys.get("restitution"),
                "audit_pass": audit.get("pass"),
                "mujoco_pass": mj.get("pass"),
                "mujoco_rest_pass": mj_rest.get("pass"),
                "mujoco_max_tilt_deg": mj_rest.get("max_tilt_deg"),
                "mujoco_max_disp_m": mj_rest.get("max_displacement_m"),
                "mujoco_final_speed_m_s": mj_rest.get("final_speed_m_s"),
                "mujoco_drops": fmt_drops(mj, is_container),
                "mujoco_reason": mj.get("reason", ""),
                "physx_pass": px.get("pass"),
                "physx_rest_pass": px_rest.get("pass"),
                "physx_max_tilt_deg": px_rest.get("max_tilt_deg"),
                "physx_max_disp_m": px_rest.get("max_displacement_m"),
                "physx_final_speed_m_s": px_rest.get("final_speed_m_s"),
                "physx_drops": fmt_drops(px, is_container),
                "physx_reason": px.get("reason", ""),
                "processing_s": compute_track_processing_s(st),
                "has_usd": (td / f"{name}.usd").is_file(),
                "has_xml": (td / f"{name}.xml").is_file(),
                "has_ply": (td / "visual.ply").is_file(),
            }
        )

    # Funnel counts across all tracks
    total_tracks = len(tracks)
    funnel: dict[str, dict[str, int]] = {}
    for s in STAGES:
        counts = Counter(t[s] for t in tracks)
        skipped = counts.get("SKIPPED_UPSTREAM_FAILURE", 0)
        funnel[s] = {
            "entered": total_tracks - skipped,
            "passed": counts.get("PASS", 0),
            "failed": counts.get("FAIL", 0),
            "infra_error": counts.get("INFRA_ERROR", 0),
            "skipped": skipped,
        }

    failure_counter = Counter(
        (t["first_failure"], t["reason"])
        for t in tracks
        if t["first_failure"] and t[t["first_failure"]] in ("FAIL", "INFRA_ERROR")
    )
    failure_breakdown = [
        {
            "stage": stg,
            "code": code,
            "human": human_reason(code),
            "count": cnt,
        }
        for (stg, code), cnt in failure_counter.most_common()
    ]

    # Resource telemetry summary (optional)
    res_summary: dict[str, Any] = {}
    res_csv = run_root / "resource_usage.csv"
    if res_csv.is_file():
        gpu_used, gpu_util, cpu_cores, ram_rss = [], [], [], []
        with res_csv.open("r", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    gu = float(row["gpu_used_mib"])
                    if gu >= 0:
                        gpu_used.append(gu)
                    ut = float(row["gpu_util_pct"])
                    if ut >= 0:
                        gpu_util.append(ut)
                    cpu_cores.append(float(row["cpu_cores"]))
                    ram_rss.append(float(row["ram_rss_shmem_gib"]))
                except (KeyError, ValueError):
                    continue
        if gpu_used or cpu_cores:
            res_summary = {
                "samples": max(len(gpu_used), len(cpu_cores)),
                "peak_gpu_mib": round(max(gpu_used), 1) if gpu_used else None,
                "mean_gpu_util_pct": round(statistics.mean(gpu_util), 1) if gpu_util else None,
                "peak_cpu_cores": round(max(cpu_cores), 2) if cpu_cores else None,
                "peak_ram_rss_gib": round(max(ram_rss), 2) if ram_rss else None,
            }

    # Per-op timing summary
    op_stats: list[dict[str, Any]] = []
    for op in OPS:
        vals = op_durations[op]
        if vals:
            op_stats.append(
                {
                    "op": op,
                    "label": OP_TITLES[op],
                    "count": len(vals),
                    "total_s": round(sum(vals), 2),
                    "mean_s": round(statistics.mean(vals), 2),
                    "p50_s": round(statistics.median(vals), 2),
                    "p95_s": round(percentile(vals, 95) or 0.0, 2),
                }
            )

    passed_tracks = [t for t in tracks if t["accepted"]]
    containers = [t for t in tracks if t["is_container"]]
    containers_passed = [
        t for t in containers if t["accepted"] and t["mujoco_drops"] == "3/3" and t["physx_drops"] == "3/3"
    ]
    wall_s = batch.get("wall_s")
    throughput_per_hr = (
        round(len(passed_tracks) / (wall_s / 3600.0), 2)
        if isinstance(wall_s, (int, float)) and wall_s > 0
        else None
    )

    # Live check of the modular runtime; a failed live check overrides an old receipt.
    live_core = verify_workspace_frozen_core(run_root) if (run_root / "real2sim").is_dir() else None
    code_id = (
        (live_core or {}).get("code_id")
        or frozen_check.get("code_id")
        or ""
    )

    return {
        "generated_utc": utc_now(),
        "run_root": str(run_root),
        "phase": run_cfg.get("phase", "Phase5B"),
        "bop_gt_free": bool(
            sv_manifest.get("bop_gt_free")
            or dev_manifest.get("bop_gt_free")
            or not (run_root / "scoring_only").exists()
        ),
        "code_id": code_id,
        "frozen_core_verified": bool(live_core["ok"] if live_core is not None else frozen_check.get("code_id") == FROZEN_PHASE5B_CODE_ID),
        "frozen_core_detail": live_core or {
            "code_id": frozen_check.get("code_id"),
            "python_files": frozen_check.get("python_files") or frozen_check.get("python_files_verified"),
        },
        "batch": {
            "start_utc": batch.get("utc"),
            "finish_utc": batch.get("finish_utc"),
            "wall_s": round(wall_s, 2) if isinstance(wall_s, (int, float)) else None,
            "throughput_assets_per_hr": throughput_per_hr,
            "infra_retries": infra_retries,
        },
        "summary": {
            "scenes_count": len(scenes),
            "total_tracks": total_tracks,
            "passed_tracks": len(passed_tracks),
            "failed_tracks": total_tracks - len(passed_tracks),
            "pass_rate_pct": round(100.0 * len(passed_tracks) / total_tracks, 1) if total_tracks else 0.0,
            "containers_detected": len(containers),
            "containers_both_3_of_3": len(containers_passed),
            "l0_passed": funnel["L0"]["passed"],
            "l1_passed": funnel["L1"]["passed"],
            "l2_passed": funnel["L2"]["passed"],
            "l3_passed": funnel["L3"]["passed"],
        },
        "funnel": funnel,
        "failure_breakdown": failure_breakdown,
        "scenes": scenes,
        "tracks": tracks,
        "op_stats": op_stats,
        "resources": res_summary,
    }


def render_qc_markdown(report: dict[str, Any], export_manifest: dict[str, Any] | None = None) -> str:
    s = report["summary"]
    b = report["batch"]
    lines: list[str] = [
        "# Real2Sim Phase 6AB — Standalone Quality Control Report",
        "",
        f"- **Generated (UTC)**: `{report['generated_utc']}`",
        f"- **Source Run**: `{report['run_root']}`",
        f"- **Pipeline Phase**: `{report['phase']}` | **BOP GT-Free Mode**: `{'Yes' if report['bop_gt_free'] else 'No (offline benchmark dir)'}`",
        f"- **Frozen Core Lock (`code_id`)**: `{report['code_id'] or 'N/A'}` (`{'VERIFIED 0-byte diff' if report['frozen_core_verified'] else 'UNVERIFIED'}`)",
        f"- **Total Wall-Clock Time**: **{fmt_duration(b['wall_s'])}** (`{b['wall_s']} s`)"
        + (f" | **Throughput**: **{b['throughput_assets_per_hr']} assets/hr**" if b["throughput_assets_per_hr"] is not None else ""),
        f"- **Overall Yield**: **{s['passed_tracks']}/{s['total_tracks']}** anonymous tracks passed all layers + dual-engine verification (**{s['pass_rate_pct']:.1f}%**) across **{s['scenes_count']}** scene(s)",
        f"- **Open Containers**: **{s['containers_detected']}** detected, **{s['containers_both_3_of_3']}** passed 3/3 drops in both MuJoCo & PhysX",
        "",
        "## 1. Pipeline Stage Funnel",
        "",
        "| Stage | Description | Entered | Passed | Failed | Infra Err | Skipped |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for stg in STAGES:
        f = report["funnel"][stg]
        lines.append(
            f"| **{stg}** | {STAGE_TITLES[stg]} | {f['entered']} | {f['passed']} | "
            f"{f['failed']} | {f['infra_error']} | {f['skipped']} |"
        )

    lines.extend(["", "## 2. First-Failure Breakdown", ""])
    if report["failure_breakdown"]:
        lines.extend(
            [
                "| Stage | Reason Code | Description | Count |",
                "|---|---|---|---:|",
            ]
        )
        for item in report["failure_breakdown"]:
            lines.append(
                f"| {item['stage']} | `{item['code']}` | {item['human']} | {item['count']} |"
            )
    else:
        lines.append("No algorithmic or simulation failures recorded.")

    lines.extend(
        [
            "",
            "## 3. Reconstructed Objects Summary",
            "",
            "| Track | Scene | Verdict | Category | Dimensions (mm) | Mass (g) | Material (`μ_s / μ_d`) | Hulls | Container | MuJoCo (Rest / Drops) | PhysX (Rest / Drops) | Work (s) | Notes |",
            "|---|---|---|---|---|---:|---|---:|---|---|---|---:|---|",
        ]
    )

    def fmt_sim_cell(rest_pass: Any, max_tilt: Any, drops: str) -> str:
        r_str = "PASS" if rest_pass is True else "FAIL" if rest_pass is False else "—"
        if isinstance(max_tilt, (int, float)) and rest_pass is not None:
            r_str += f" ({max_tilt:.2f}°)"
        if drops not in ("N/A", ""):
            return f"{r_str} · {drops}"
        return r_str

    for t in report["tracks"]:
        verdict = "**PASS**" if t["accepted"] else f"FAIL ({t['first_failure']})"
        dims = (
            " × ".join(f"{x * 1e3:.1f}" for x in t["dimensions_m"])
            if t["dimensions_m"]
            else "—"
        )
        mass = f"{t['mass_kg'] * 1e3:.1f}" if isinstance(t["mass_kg"], (int, float)) else "—"
        if t["material"] and isinstance(t["mu_static"], (int, float)) and isinstance(t["mu_dynamic"], (int, float)):
            mat_str = f"{t['material']} ({t['mu_static']:.2f}/{t['mu_dynamic']:.2f})"
        else:
            mat_str = t["material"] or "—"
        hulls = str(t["hull_count"]) if t["hull_count"] is not None else "—"
        if t["is_container"]:
            r_mm = f"{t['cavity_radius_m'] * 1e3:.1f}" if t["cavity_radius_m"] else "?"
            d_mm = f"{t['cavity_depth_m'] * 1e3:.1f}" if t["cavity_depth_m"] else "?"
            cont = f"Yes (r={r_mm}, d={d_mm} mm)"
        else:
            cont = "No"
        mj_cell = fmt_sim_cell(t["mujoco_rest_pass"], t["mujoco_max_tilt_deg"], t["mujoco_drops"])
        px_cell = fmt_sim_cell(t["physx_rest_pass"], t["physx_max_tilt_deg"], t["physx_drops"])
        proc_s = f"{t['processing_s']:.1f}" if isinstance(t["processing_s"], (int, float)) else "—"
        notes = t["reason_human"].replace("|", "/") if t["reason"] else (t["internal_state"] or "—")
        lines.append(
            f"| `{t['name']}` | {t['scene']} | {verdict} | {t['category'] or '—'} | {dims} | {mass} | "
            f"{mat_str} | {hulls} | {cont} | {mj_cell} | {px_cell} | {proc_s} | {notes} |"
        )

    if report["scenes"]:
        lines.extend(
            [
                "",
                "## 4. Scene-Level Telemetry",
                "",
                "| Scene | L0 Status | Tracks | Metric Scale | Scale Samples | DA3 (s) | SAM+DINO (s) | Assoc (s) |",
                "|---|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for sc in report["scenes"]:
            sc_scale = f"{sc['scale']:.4f}" if isinstance(sc["scale"], (int, float)) else "—"
            sc_da3 = f"{sc['da3_s']:.2f}" if isinstance(sc["da3_s"], (int, float)) else "—"
            sc_sam = f"{sc['sam_s']:.2f}" if isinstance(sc["sam_s"], (int, float)) else "—"
            sc_ass = f"{sc['association_s']:.2f}" if isinstance(sc["association_s"], (int, float)) else "—"
            lines.append(
                f"| `{sc['scene']}` | {sc['l0_status']} | {sc['tracks']} | {sc_scale} | "
                f"{sc['scale_samples'] if sc['scale_samples'] is not None else '—'} | "
                f"{sc_da3} | {sc_sam} | {sc_ass} |"
            )

    if report["op_stats"]:
        lines.extend(
            [
                "",
                "## 5. Operation Timing & Resource Summary",
                "",
                "| Operation | Runs | Total Work (s) | Mean (s) | P50 (s) | P95 (s) |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for op in report["op_stats"]:
            lines.append(
                f"| {op['label']} (`{op['op']}`) | {op['count']} | {op['total_s']:.2f} | "
                f"{op['mean_s']:.2f} | {op['p50_s']:.2f} | {op['p95_s']:.2f} |"
            )

    if report["resources"]:
        r = report["resources"]
        lines.extend(
            [
                "",
                f"- **Telemetry Samples**: {r.get('samples')} | **Peak GPU VRAM**: {r.get('peak_gpu_mib')} MiB | "
                f"**Mean GPU Util**: {r.get('mean_gpu_util_pct')}% | **Peak CPU**: {r.get('peak_cpu_cores')} cores | "
                f"**Peak RAM (RSS+shmem)**: {r.get('peak_ram_rss_gib')} GiB",
            ]
        )

    if export_manifest is not None:
        lines.extend(
            [
                "",
                "## 6. Exported Asset Bundles",
                "",
                f"Collected **{export_manifest['total_exported']}** passing asset bundle(s) under `exported_assets/<track>/` "
                "(each containing `<track>.usd`, `<track>.xml`, `visual.ply`, `physics.json`, `geometry.json`, `tests.json`, `physx.json`).",
                "",
            ]
        )
        for a in export_manifest["assets"]:
            lines.append(
                f"- `exported_assets/{a['folder']}/` — {a['category'] or 'object'} "
                f"({a['mass_kg'] * 1e3:.1f} g, {a['hull_count']} hulls, container={a['is_container']})"
            )

    lines.extend(
        [
            "",
            "---",
            "_Notes: Masses, materials, and friction coefficients are single-pass offline VLM estimates (Qwen3.5-2B) validated for effective density bounds, tetrahedral inertia consistency, and dual-engine (MuJoCo + PhysX CPU) physical stability. Frozen Phase 6AB thresholds: rest tilt <= 5 deg, rest displacement <= 10 mm, table penetration <= 1 mm, final speed < 20 mm/s; open containers require 3/3 drop retention in both engines._",
            "",
        ]
    )
    return "\n".join(lines)


def render_qc_html(report: dict[str, Any], export_manifest: dict[str, Any] | None = None) -> str:
    """Render a self-contained publication-grade HTML QC report (zero external CDN deps)."""
    s = report["summary"]
    b = report["batch"]
    total = max(1, s["total_tracks"])

    # Build inline SVG horizontal funnel chart
    svg_rows = []
    colors = {"L0": "#2563eb", "L1": "#0891b2", "L2": "#7c3aed", "L3": "#059669"}
    for idx, stg in enumerate(STAGES):
        passed = report["funnel"][stg]["passed"]
        pct = 100.0 * passed / total if s["total_tracks"] else 0.0
        bar_w = max(2.0, 4.2 * pct)
        y = 14 + idx * 38
        svg_rows.append(
            f'<text x="0" y="{y + 16}" font-size="13" font-weight="600" fill="#1e293b">{stg}</text>'
            f'<rect x="38" y="{y}" width="420" height="24" rx="5" fill="#e2e8f0" />'
            f'<rect x="38" y="{y}" width="{bar_w:.1f}" height="24" rx="5" fill="{colors[stg]}" />'
            f'<text x="468" y="{y + 16}" font-size="12" fill="#334155">'
            f'{passed}/{s["total_tracks"]} ({pct:.1f}%)</text>'
        )
    funnel_svg = (
        '<svg viewBox="0 0 580 172" width="100%" style="max-width:580px;display:block" '
        'xmlns="http://www.w3.org/2000/svg">'
        + "".join(svg_rows)
        + "</svg>"
    )

    def badge(text: str, cls: str) -> str:
        return f'<span class="badge {cls}">{html.escape(text)}</span>'

    def sim_html(rest_pass: Any, tilt: Any, disp: Any, drops: str) -> str:
        if rest_pass is None:
            return '<span class="muted">—</span>'
        b_html = badge("PASS", "pass") if rest_pass else badge("FAIL", "fail")
        details = []
        if isinstance(tilt, (int, float)):
            details.append(f"{tilt:.2f}°")
        if isinstance(disp, (int, float)):
            details.append(f"{disp * 1e3:.2f}mm")
        sub = f'<div class="sub">{" · ".join(details)}</div>' if details else ""
        if drops not in ("N/A", ""):
            sub += f'<div class="sub">Drops: <strong>{html.escape(drops)}</strong></div>'
        return b_html + sub

    table_rows = []
    for t in report["tracks"]:
        status_cls = "pass" if t["accepted"] else "fail"
        status_txt = "PASS" if t["accepted"] else f"FAIL @ {t['first_failure']}"
        dims = (
            " × ".join(f"{x * 1e3:.1f}" for x in t["dimensions_m"])
            if t["dimensions_m"]
            else "—"
        )
        mass = f"{t['mass_kg'] * 1e3:.1f}" if isinstance(t["mass_kg"], (int, float)) else "—"
        fric = (
            f"{t['mu_static']:.2f} / {t['mu_dynamic']:.2f}"
            if isinstance(t["mu_static"], (int, float)) and isinstance(t["mu_dynamic"], (int, float))
            else "—"
        )
        mat_cell = (
            f"{html.escape(t['material'] or '—')}"
            f"<div class='sub'>μ: {fric} · {html.escape(t['internal_state'] or '—')}</div>"
        )
        hulls = str(t["hull_count"]) if t["hull_count"] is not None else "—"
        cont_html = badge("Container", "info") if t["is_container"] else '<span class="muted">Solid</span>'
        if t["is_container"] and t["cavity_radius_m"] and t["cavity_depth_m"]:
            cont_html += (
                f"<div class='sub'>r={t['cavity_radius_m']*1e3:.1f}mm, "
                f"d={t['cavity_depth_m']*1e3:.1f}mm</div>"
            )
        proc_s = f"{t['processing_s']:.1f}s" if isinstance(t["processing_s"], (int, float)) else "—"
        note = html.escape(t["reason_human"] if t["reason"] else "Dual-engine verified")
        row_attrs = (
            f'data-pass="{"1" if t["accepted"] else "0"}" '
            f'data-container="{"1" if t["is_container"] else "0"}"'
        )
        table_rows.append(
            f"<tr {row_attrs}>"
            f"<td><code>{html.escape(t['name'])}</code><div class='sub'>Scene {html.escape(t['scene'])}</div></td>"
            f"<td>{badge(status_txt, status_cls)}</td>"
            f"<td>{html.escape(t['category'] or '—')}</td>"
            f"<td class='num'>{dims}</td>"
            f"<td class='num'>{mass}</td>"
            f"<td>{mat_cell}</td>"
            f"<td class='num'>{hulls}</td>"
            f"<td>{cont_html}</td>"
            f"<td>{sim_html(t['mujoco_rest_pass'], t['mujoco_max_tilt_deg'], t['mujoco_max_disp_m'], t['mujoco_drops'])}</td>"
            f"<td>{sim_html(t['physx_rest_pass'], t['physx_max_tilt_deg'], t['physx_max_disp_m'], t['physx_drops'])}</td>"
            f"<td class='num'>{proc_s}</td>"
            f"<td>{note}</td>"
            f"</tr>"
        )

    fail_rows = []
    for item in report["failure_breakdown"]:
        fail_rows.append(
            f"<tr><td>{html.escape(item['stage'])}</td>"
            f"<td><code>{html.escape(item['code'])}</code></td>"
            f"<td>{html.escape(item['human'])}</td>"
            f"<td class='num'>{item['count']}</td></tr>"
        )
    fail_section = (
        "<table><thead><tr><th>Stage</th><th>Code</th><th>Description</th><th class='num'>Count</th></tr></thead>"
        f"<tbody>{''.join(fail_rows)}</tbody></table>"
        if fail_rows
        else "<p class='muted'>No algorithmic or simulation failures recorded.</p>"
    )

    op_rows = []
    for op in report["op_stats"]:
        op_rows.append(
            f"<tr><td>{html.escape(op['label'])} <code>{html.escape(op['op'])}</code></td>"
            f"<td class='num'>{op['count']}</td><td class='num'>{op['total_s']:.2f}s</td>"
            f"<td class='num'>{op['mean_s']:.2f}s</td><td class='num'>{op['p50_s']:.2f}s</td>"
            f"<td class='num'>{op['p95_s']:.2f}s</td></tr>"
        )
    op_section = (
        "<table><thead><tr><th>Operation</th><th class='num'>Count</th><th class='num'>Total</th>"
        "<th class='num'>Mean</th><th class='num'>P50</th><th class='num'>P95</th></tr></thead>"
        f"<tbody>{''.join(op_rows)}</tbody></table>"
        if op_rows
        else "<p class='muted'>No per-operation timing logs found.</p>"
    )

    export_note = ""
    if export_manifest is not None:
        export_note = (
            f"<section class='card'><h2>Exported Passing Assets ({export_manifest['total_exported']})</h2>"
            "<p>Passing tracks collected under <code>exported_assets/&lt;track&gt;/</code> with "
            "<code>*.usd</code>, <code>*.xml</code>, <code>visual.ply</code>, <code>physics.json</code>, "
            "<code>geometry.json</code>, <code>tests.json</code>, <code>physx.json</code>.</p></section>"
        )

    lock_badge = (
        badge("FROZEN CORE VERIFIED (0-BYTE DIFF)", "pass")
        if report["frozen_core_verified"]
        else badge("CORE UNVERIFIED", "fail")
    )
    bop_badge = (
        badge("BOP GT-FREE INFERENCE", "info")
        if report["bop_gt_free"]
        else badge("BENCHMARK ARCHIVE AUDIT", "neutral")
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Real2Sim Phase 6AB — Standalone QC Report</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --ink: #0f172a; --muted: #64748b;
    --border: #e2e8f0; --accent: #2563eb; --pass-bg: #dcfce7; --pass-ink: #166534;
    --fail-bg: #fee2e2; --fail-ink: #991b1b; --info-bg: #dbeafe; --info-ink: #1e40af;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          background: var(--bg); color: var(--ink); line-height: 1.5; }}
  .wrap {{ max-width: 1460px; margin: 0 auto; padding: 28px 24px 56px; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start;
            gap: 16px; margin-bottom: 24px; }}
  h1 {{ margin: 0 0 6px; font-size: 1.65rem; letter-spacing: -0.02em; }}
  h2 {{ margin: 0 0 14px; font-size: 1.12rem; color: #1e293b; }}
  .meta {{ font-size: 0.86rem; color: var(--muted); }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.75rem;
            font-weight: 700; letter-spacing: 0.02em; white-space: nowrap; }}
  .badge.pass {{ background: var(--pass-bg); color: var(--pass-ink); }}
  .badge.fail {{ background: var(--fail-bg); color: var(--fail-ink); }}
  .badge.info {{ background: var(--info-bg); color: var(--info-ink); }}
  .badge.neutral {{ background: #e2e8f0; color: #334155; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }}
  .kpi .label {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  .kpi .val {{ font-size: 1.55rem; font-weight: 700; margin-top: 4px; }}
  .kpi .sub {{ font-size: 0.8rem; color: var(--muted); margin-top: 2px; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 16px; margin-bottom: 20px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px 20px; margin-bottom: 18px; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }}
  .btn {{ border: 1px solid var(--border); background: #fff; color: var(--ink); padding: 6px 12px;
          border-radius: 6px; font-size: 0.82rem; font-weight: 600; cursor: pointer; }}
  .btn.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .search {{ margin-left: auto; border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px;
             font-size: 0.85rem; min-width: 220px; }}
  .tbl-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
  th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 600; color: #334155; position: sticky; top: 0; }}
  tr:hover td {{ background: #f8fafc; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .sub {{ font-size: 0.75rem; color: var(--muted); margin-top: 2px; }}
  .muted {{ color: var(--muted); }}
  code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 0.82em; }}
  footer {{ margin-top: 24px; font-size: 0.8rem; color: var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Real2Sim Phase 6AB — Standalone QC Report</h1>
      <div class="meta">
        Run: <code>{html.escape(report['run_root'])}</code> ·
        Code ID: <code>{html.escape(report['code_id'][:16] or 'N/A')}</code> ·
        Generated: {html.escape(report['generated_utc'])}
      </div>
    </div>
    <div class="badges">{lock_badge}{bop_badge}</div>
  </header>

  <div class="kpis">
    <div class="kpi">
      <div class="label">Dual-Engine Yield</div>
      <div class="val">{s['passed_tracks']} / {s['total_tracks']}</div>
      <div class="sub">{s['pass_rate_pct']:.1f}% passing across {s['scenes_count']} scene(s)</div>
    </div>
    <div class="kpi">
      <div class="label">Open Containers</div>
      <div class="val">{s['containers_both_3_of_3']} / {s['containers_detected']}</div>
      <div class="sub">Passed 3/3 drops in MuJoCo &amp; PhysX</div>
    </div>
    <div class="kpi">
      <div class="label">Wall-Clock Time</div>
      <div class="val">{html.escape(fmt_duration(b['wall_s']))}</div>
      <div class="sub">{f"{b['throughput_assets_per_hr']} passing assets/hr" if b['throughput_assets_per_hr'] is not None else "Timing unavailable"}</div>
    </div>
    <div class="kpi">
      <div class="label">Stage Funnel</div>
      <div class="val">{s['l0_passed']}→{s['l1_passed']}→{s['l2_passed']}→{s['l3_passed']}</div>
      <div class="sub">L0 → L1 → L2 → L3</div>
    </div>
  </div>

  <div class="grid2">
    <section class="card">
      <h2>Pipeline Stage Funnel</h2>
      {funnel_svg}
    </section>
    <section class="card">
      <h2>First-Failure Breakdown</h2>
      {fail_section}
    </section>
  </div>

  <section class="card">
    <h2>Reconstructed Objects ({s['total_tracks']})</h2>
    <div class="toolbar">
      <button class="btn active" onclick="filterRows('all', this)">All ({s['total_tracks']})</button>
      <button class="btn" onclick="filterRows('pass', this)">Passing ({s['passed_tracks']})</button>
      <button class="btn" onclick="filterRows('fail', this)">Failed ({s['failed_tracks']})</button>
      <button class="btn" onclick="filterRows('container', this)">Containers ({s['containers_detected']})</button>
      <input class="search" id="q" type="search" placeholder="Filter track, category, material..." oninput="applyFilter()">
    </div>
    <div class="tbl-wrap">
      <table id="tracks">
        <thead>
          <tr>
            <th>Track</th><th>Verdict</th><th>Category</th><th class="num">Dimensions (mm)</th>
            <th class="num">Mass (g)</th><th>Material &amp; Friction</th><th class="num">Hulls</th>
            <th>Container</th><th>MuJoCo</th><th>PhysX</th><th class="num">Work</th><th>Notes</th>
          </tr>
        </thead>
        <tbody>
          {''.join(table_rows)}
        </tbody>
      </table>
    </div>
  </section>

  {export_note}

  <section class="card">
    <h2>Operation Timings</h2>
    {op_section}
  </section>

  <footer>
    Frozen Phase 6AB core (<code>{html.escape(FROZEN_PHASE5B_CODE_ID)}</code>) · Dual-engine gates:
    rest displacement &le; 10 mm, tilt &le; 5°, penetration &le; 1 mm, speed &lt; 20 mm/s; containers require 3/3 drops in both MuJoCo and PhysX CPU.
  </footer>
</div>
<script>
let mode = 'all';
function filterRows(m, btn) {{
  mode = m;
  document.querySelectorAll('.toolbar .btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  applyFilter();
}}
function applyFilter() {{
  const q = (document.getElementById('q').value || '').toLowerCase();
  document.querySelectorAll('#tracks tbody tr').forEach(tr => {{
    const p = tr.dataset.pass === '1';
    const c = tr.dataset.container === '1';
    const okMode = (mode === 'all') || (mode === 'pass' && p) || (mode === 'fail' && !p) || (mode === 'container' && c);
    const okText = !q || tr.innerText.toLowerCase().includes(q);
    tr.style.display = (okMode && okText) ? '' : 'none';
  }});
}}
</script>
</body>
</html>
"""


def generate_qc_reports(
    run_dir: Path,
    out_dir: Path,
    *,
    collect_assets: bool = False,
) -> dict[str, Any]:
    """Generate QC_REPORT.md, QC_REPORT.html, and qc_summary.json into out_dir."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    report = analyze_run(run_dir)
    run_root = Path(report["run_root"])

    export_manifest = None
    if collect_assets:
        export_manifest = collect_passing_assets(run_root, out_dir / "exported_assets", report["tracks"])
        report["exported_assets_count"] = export_manifest["total_exported"]

    md_text = render_qc_markdown(report, export_manifest)
    html_text = render_qc_html(report, export_manifest)

    write_text_lf(out_dir / "QC_REPORT.md", md_text)
    write_text_lf(out_dir / "QC_REPORT.html", html_text)
    write_json_lf(out_dir / "qc_summary.json", report)
    return report


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="run_single_video.py",
        description="BOP-format-free single-video CLI wrapper for the frozen Phase 6AB Real2Sim pipeline.",
    )
    src_group = p.add_mutually_exclusive_group()
    src_group.add_argument(
        "--rgb_dir",
        type=Path,
        default=None,
        help="Directory of RGB frames (PNG/JPG/etc.) ordered sequentially; frame 0 aligns to --depth_png.",
    )
    src_group.add_argument(
        "--video_mp4",
        type=Path,
        default=None,
        help="Input RGB video file (e.g., .mp4); frames uniformly sampled with frame 0 aligned to --depth_png.",
    )
    p.add_argument(
        "--depth_png",
        type=Path,
        default=None,
        help="Frame-0 16-bit PNG depth map aligned to the first RGB frame.",
    )
    p.add_argument(
        "--out_dir",
        type=Path,
        required=True,
        help="Isolated output directory (workspace, exported_assets/, QC_REPORT.{md,html}).",
    )
    p.add_argument(
        "--depth_scale_mm",
        type=float,
        default=1.0,
        help="Millimeters per raw depth unit (default: 1.0 for mm uint16; 0.1 for YCB-V 0.1mm depth).",
    )
    p.add_argument(
        "--num_frames",
        type=int,
        default=REQUIRED_PHASE5B_FRAMES,
        help="Number of uniformly sampled RGB frames (default: 11; frozen Phase 6AB requires 11).",
    )
    p.add_argument(
        "--scene_id",
        type=str,
        default="001",
        help="Numeric scene ID string (default: 001; digits only, required by frozen dispatch.py).",
    )
    p.add_argument(
        "--pipeline_root", "--phase5b_root", dest="phase5b_root",
        type=Path,
        default=Path(DEFAULT_PHASE5B_ROOT),
        help=f"Read-only path to frozen Phase 6AB artifact root (default: {DEFAULT_PHASE5B_ROOT}).",
    )
    p.add_argument(
        "--stage_only",
        action="store_true",
        help="Prepare isolated BOP-free workspace, verify frozen Phase 6AB SHA-256 lock, and exit before GPU run.",
    )
    p.add_argument(
        "--report_only",
        type=Path,
        default=None,
        metavar="RUN_DIR",
        help="Read-only mode: generate standalone QC_REPORT.{md,html} from an existing completed run directory into --out_dir.",
    )
    p.add_argument(
        "--collect_assets",
        action="store_true",
        help="When combined with --report_only, also copy passing assets into <out_dir>/exported_assets/.",
    )
    p.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow overwriting an existing staged workspace inside --out_dir.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.report_only is not None:
        if args.rgb_dir is not None or args.video_mp4 is not None or args.stage_only:
            parser.error("--report_only cannot be combined with --rgb_dir, --video_mp4, or --stage_only.")
        run_dir = args.report_only.resolve()
        out_dir = args.out_dir.resolve()
        # Safety: never write reports into frozen reference directories
        if out_dir == run_dir:
            parser.error(f"Refusing to write into protected frozen run directory: {out_dir}")
        report = generate_qc_reports(run_dir, out_dir, collect_assets=args.collect_assets)
        s = report["summary"]
        print(
            f"[REPORT_ONLY] Generated QC_REPORT.md & QC_REPORT.html in {out_dir} "
            f"({s['passed_tracks']}/{s['total_tracks']} passing, {s['scenes_count']} scene(s), "
            f"wall={fmt_duration(report['batch']['wall_s'])})"
        )
        return 0

    if args.rgb_dir is None and args.video_mp4 is None:
        parser.error("One of --rgb_dir or --video_mp4 is required (unless --report_only is used).")
    if args.depth_png is None:
        parser.error("--depth_png is required for staging/running a single video.")

    manifest = stage_single_video_workspace(
        rgb_dir=args.rgb_dir,
        video_mp4=args.video_mp4,
        depth_png=args.depth_png,
        out_dir=args.out_dir,
        depth_scale_mm=args.depth_scale_mm,
        num_frames=args.num_frames,
        scene_id=args.scene_id,
        phase5b_root=args.phase5b_root,
        overwrite=args.overwrite,
    )
    print(
        f"[STAGE] Ready: {manifest['workspace']} | scene={manifest['scene_id']} | "
        f"frames={manifest['num_frames']} | locked_runtime={manifest['frozen_python_files_verified']} py "
        f"({manifest['frozen_total_files_verified']} total, code_id={manifest['frozen_code_id'][:12]}...) | "
        f"bop_gt_free={manifest['bop_gt_free']}"
    )

    if args.stage_only:
        return 0

    batch = run_frozen_phase5b_pipeline(args.out_dir.resolve(), args.num_frames)
    report = generate_qc_reports(args.out_dir.resolve(), args.out_dir.resolve(), collect_assets=True)
    s = report["summary"]
    print(
        f"[DONE] Completed scene {args.scene_id} in {fmt_duration(batch.get('wall_s'))}: "
        f"{s['passed_tracks']}/{s['total_tracks']} tracks passed dual-engine verification; "
        f"exported to {args.out_dir.resolve() / 'exported_assets'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
