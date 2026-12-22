# Phase 6 Sprint — Division 2A Report: Single-Video CLI Architect

- **Subagent**: 2A (Single-Video CLI Architect)
- **Workspace**: `[LOCAL_PATH]`
- **Target Pipeline**: Frozen Phase 5B Real2Sim (`code_id: 3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c`)
- **Status**: **COMPLETE & 100% LOCALLY VERIFIED (8/8 PASS)** — Ready for CEO-scheduled A100 smoke slot.

---

## 1. Iron Law Compliance Verification

| Iron Law | Status | Evidence |
|---|---|---|
| **1. ZERO A100 GPU Usage** | **PASS** | Zero GPU processes launched on A100. Only read-only CPU SSH inspection of `start.sh`, `setup.sh`, `raw/048/`, venv package probes, and `bash -n` syntax validation. |
| **2. ZERO Writes to Frozen Paths** | **PASS** | All writes strictly confined to `[LOCAL_PATH]`. Read-only access only to `[LOCAL_PATH]`. |
| **3. ZERO Algorithm Edits** | **PASS** | `run_single_video.py` copies all `24/24` frozen Phase 5B `src/*.py` + `setup.sh` + `start.sh` + `src/finish.sh` (`27/27` files) byte-for-byte, verifies every SHA-256 + `code_id` pre- and post-run, and records `frozen_core_check.json` (`0 bytes` modified). |
| **4. Local Python, Disk < 100 MB, Pure LF** | **PASS** | Tested with `[LOCAL_PATH]`. Total disk under `2A_single_video/`: **22.09 MB** (< 100 MB limit). Pure LF (`\n`) verified across all scripts & docs. |

---

## 2. Key Architectural Findings & Design Decisions

Inspecting the frozen Phase 5B source code (`src/detect.py`, `src/dispatch.py`, `src/freeze.py`, `src/geom.py`, `src/props.py`, `src/sim.py`, `src/kit.py`, `setup.sh`, `start.sh`) and A100 runtime environments revealed five critical production requirements that `run_single_video.py` handles cleanly without touching a single byte of frozen core code:

1. **BOP-Free Bypass of `src/freeze.py` without Editing `start.sh`**:
   - Frozen `start.sh` executes `if [[ ! -f run_config.json ]]; then python -B src/freeze.py; fi` before `exec python -B -u src/dispatch.py`.
   - `src/freeze.py` is the only script in the launch path that reads `scoring_only/targets.json`. Frozen `src/dispatch.py` and all worker stages (`l0`, `sg`, `pose`, `collision`, `vlm`, `export`, `mj`, `kit`) **never read `scoring_only/`** — `dispatch.py` only validates `run_config.json["sha256"]`, reads `dev_set_manifest.json["scenes"]`, and reads `raw/<scene_id>/frames.json`.
   - Therefore, `run_single_video.py` pre-generates BOP-free `source_manifest.json`, `dev_set_manifest.json` (`scenes: [scene_id]`, zero `scoring_only` / `targets_sha256`), `frozen_core_check.json`, and `run_config.json` (inheriting all frozen Phase 5B parameters + SHA-256 lock map). Frozen `start.sh` then launches `dispatch.py` cleanly in pure real-world inference mode.
2. **Numeric `scene_id` Constraint**:
   - Frozen `dispatch.py` uses `n.isdigit()` to differentiate scenes (`"001"`, `"048"`) from tracks (`"s001_t00"`). `run_single_video.py` validates `scene_id.isdigit()` up front with a clear error message.
3. **Resolution `(480, 640)` & 11-Frame Contract + PNG IHDR Verbatim Copy**:
   - Frozen `detect.py` asserts `len(meta["files"]) == 12` (`11` RGB + `depth.png`) and `im.shape[:2] == (480, 640)`.
   - `run_single_video.py` automatically samples `num_frames` uniformly (anchored at frame `0` aligned to `--depth_png`), resizes arbitrary resolutions to `(480, 640)` (`LANCZOS`/`BICUBIC` for RGB; `NEAREST` for 16-bit depth to avoid boundary blending), and copies bytes verbatim when inputs are already `(480, 640)` RGB or 16-bit grayscale PNGs (checked via PNG `IHDR` bit-depth=16, color-type=0 since Pillow decodes 16-bit PNGs to `int32`).
   - Also runs a preflight diagnostic on frozen `detect.py`'s 49-point sparse depth scale grid (`(0.1m, 4.0m)`) and warns early if `< 15` valid samples are found.
4. **A100 Main Venv Compatibility (`cv2`-Free Top-Level + Automatic `UPY` Fallback)**:
   - Read-only inspection of the A100 environments showed that `$OLD/work/venv/bin/python` has `PIL` + `numpy` but **not** `cv2`, while `$OLD/work/upstream/da3_env/bin/python` (`UPY`) has `cv2` + `PIL` + `numpy`.
   - `run_single_video.py` imports only stdlib + `numpy` + `PIL` at top level (`--rgb_dir` and `--report_only` run natively in any venv), and for `--video_mp4` tries local `cv2.VideoCapture` first with automatic subprocess fallback to `UPY` (`da3_env`) when invoked from the A100 main venv.
5. **Standalone Dual-Format QC Reporting (`--report_only`) & Asset Bundling**:
   - Collects all dual-engine passing tracks into `<out_dir>/exported_assets/<track>/{<track>.usd, <track>.xml, visual.ply, physics.json, geometry.json, tests.json, physx.json}` plus `exported_assets/manifest.json` (SHA-256 verified).
   - Generates `QC_REPORT.md`, self-contained offline interactive `QC_REPORT.html` (embedded SVG funnel chart, pass/fail/container filters, search box), and machine-readable `qc_summary.json` (including stability-fallback `primary_*` op accounting matching frozen `performance.md`).

---

## 3. Deliverables & SHA-256 Checksums

All files under `[LOCAL_PATH]` use pure LF (`\n`) line endings and passed `py_compile` / `bash -n`:

| Deliverable | Size (bytes) | LF Only | Syntax Check | SHA-256 |
|---|---:|---|---|---|
| `run_single_video.py` | 83,964 | Yes | `py_compile` OK | `e8cf70a4052048293653cce9dace3d5858513805d7fca3abc564901bf819fcd9` |
| `test_single_video_cli.py` | 19,769 | Yes | `py_compile` OK | `f15f7b9c6f63ef41734be0836472b75658517eace8a515c3e142c2a511cfa5cd` |
| `run_a100_smoke.sh` | 5,395 | Yes | `bash -n` OK | `9a7f01f977b802c30ddd00120aca08353ab88f3d823dce2c79aa1d32078585bb` |
| `README_CLI.md` | 7,293 | Yes | Markdown OK | `57508f698e451d1da936fd0728b322a38fa6a13b293d150de3bc3b6c7c0fc4e9` |

### Frozen Phase 5B Core Lock Verified (`27/27` files, `0` bytes changed)
- **Locked `code_id`**: `3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c`
- **Locked `prompt_template_sha256`**: `b640f6f57a9b765a8a0f0973097dcf7636b2b610590a3cfa861da144f405ab70`
- **Core Python modules verified (`24/24`)**: `b_orientation.py`, `c_selftest.py`, `collision.py`, `d_audit.py`, `d_html.py`, `d_mass_eval.py`, `d_report.py`, `detect.py`, `dispatch.py`, `freeze.py`, `geom.py`, `kit.py`, `mask_review.py`, `pack.py`, `perf.py`, `prepare.py`, `props.py`, `provenance.py`, `review.py`, `score.py`, `score_lock.py`, `sim.py`, `support_adjust.py`, `worker.py`
- **Shell scripts verified (`3/3`)**: `setup.sh`, `start.sh`, `src/finish.sh`

---

## 4. Local Unit & Integration Test Results (`8/8 PASS`)

Executed with `[LOCAL_PATH] -B test_single_video_cli.py` (runtime: **7.37s**):

| Test Case | Coverage | Result |
|---|---|---|
| `test_01_lf_line_endings_and_syntax` | Pure LF (`\n`) check & `compile()` across all deliverables | **PASS** |
| `test_02_rgb_dir_staging_resize_and_uniform_sampling` | 25-frame 720p RGB folder + 720p depth -> uniform 11-frame sampling, `(480, 640)` resize, `49/49` depth scale grid, `24/24` frozen SHA-256 lock, zero `scoring_only/` | **PASS** |
| `test_03_video_mp4_auto_extraction_and_staging` | Synthetic 20-frame MP4 (`cv2.VideoWriter`) -> automatic `cv2.VideoCapture` extraction, uniform sampling `[0,2,4,6,8,10,11,13,15,17,19]`, `(480, 640)` resize, monotonic temporal frame verification | **PASS** |
| `test_04_verbatim_480x640_ycbv_scale_bop_free_staging` | Native `(480, 640)` RGB + 0.1 mm uint16 PNG depth -> bit-exact verbatim copy (0 re-encoding, identical SHA-256 via PNG IHDR check) | **PASS** |
| `test_05_validation_guards_and_tamper_detection` | Rejects non-digit `--scene_id`; rejects 1-byte tampered `src/detect.py` via SHA-256 lock | **PASS** |
| `test_06_report_only_against_frozen_phase5b` | Read-only `--report_only` on frozen `[LOCAL_PATH]` -> writes `test_out/phase5b_report/QC_REPORT.{md,html}` & `qc_summary.json`; verifies exact agreement with Phase 5B metrics: `61` anonymous tracks, `61 -> 48 -> 47 -> 39` funnel, `1997.19s` wall-clock, op counts `{l0:8, sg:67, pose:67, collision:67, vlm:48, export:47, mj:47, kit:47}`, `s048_t00` container `3/3` + `3/3` (`152.4g`, `48` hulls), `s050_t01` (`1437.1g`), `s048_t02` (`coacd_timeout`), `s050_t02` (`physx_rest_tilt`) | **PASS** |
| `test_07_asset_collection_single_scene_bundle` | Verifies `exported_assets/<track>/` contains all 7 required files (`*.usd`, `*.xml`, `visual.ply`, `physics.json`, `geometry.json`, `tests.json`, `physx.json`) + SHA-256 `manifest.json` | **PASS** |
| `test_08_disk_budget_under_100mb` | Total `2A_single_video/` footprint = **22.08 MB** (< 100 MB budget) | **PASS** |

---

## 5. Ready-to-Run A100 Smoke Test (For CEO-Scheduled GPU Slot)

Scene `048` is the ideal single-video smoke target because it contains **8 anonymous tracks** including both solids (`s048_t01`, `s048_t03`, `s048_t04`) and a verified **open container** (`s048_t00`, 48 CoACD hulls, 3/3 MuJoCo + 3/3 PhysX drop tests), plus realistic L1/L3 failure paths — completing end-to-end in ~5–7 minutes on A100.

### Upload & Execute Commands (Once GPU Lock Is Released to Div 2A)

```powershell
# 1. Upload CLI + smoke script to A100 (Windows PowerShell)
$SshArgs = @('-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-i',"$HOME\.ssh\[REDACTED_PRIVATE_IDENTIFIER]_ed25519",'-i',"$HOME\.ssh\[REDACTED_PRIVATE_IDENTIFIER]",'-p','[REDACTED_PRIVATE_PORT]','root@[PRIVATE_ENDPOINT]')
$ScpArgs = @('-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-i',"$HOME\.ssh\[REDACTED_PRIVATE_IDENTIFIER]_ed25519",'-i',"$HOME\.ssh\[REDACTED_PRIVATE_IDENTIFIER]",'-P','[REDACTED_PRIVATE_PORT]')
ssh @SshArgs 'mkdir -p [RUNTIME_PATH]'
scp @ScpArgs '[LOCAL_PATH]' '[LOCAL_PATH]' 'root@[PRIVATE_ENDPOINT]:[RUNTIME_PATH]'

# 2. Optional CPU-only stage dry-run on A100 (safe anytime, 0 GPU)
ssh @SshArgs 'chmod +x [RUNTIME_PATH] && bash [RUNTIME_PATH] --stage-only'

# 3. Full BOP-free single-video A100 smoke run (ONLY when Div 2A holds GPU_LOCK)
ssh @SshArgs 'tmux new-session -d -s "r2s_2a_smoke" "bash [RUNTIME_PATH] 2>&1 | tee [RUNTIME_PATH]"'
```

Expected smoke outputs in `[RUNTIME_PATH]`:
- `frozen_core_check.json` (`24/24` Python files verified, `0` bytes changed, `code_id == 3b23db1d...`)
- `single_video_manifest.json` (`bop_gt_free: true`, `scoring_only_present: false`)
- `exported_assets/<track>/{*.usd, *.xml, visual.ply, physics.json, geometry.json, tests.json, physx.json}` + `exported_assets/manifest.json`
- `QC_REPORT.md`, `QC_REPORT.html`, `qc_summary.json`
