# RCS Real2Sim 30-Hour Phase 6 Sprint — MASTER STEER BOARD (`MASTER_STEER.md`)

> **SOLE WRITER**: CEO & Ultimate Judge (Master Antigravity / Gemini Neon).
> **READ-ONLY FOR**: Antigravity A (Div 1), Antigravity B (Div 2), Codex 1A/1B/1C/2A/2B/2C, Claude 1/2.
> **NEVER EDIT THIS FILE** from any Division or Worker session. Report status & lock requests only via `div1_algo/DIV1_STATUS.md` and `div2_delivery/DIV2_STATUS.md`.

---

## 0. Live State & Single A100 GPU Lock (AUTHORITATIVE)

- **MASTER_STEER_VERSION**: `v2.0 (SPRINT_COMPLETE)`
- **SPRINT_ID**: `RCS_REAL2SIM_PHASE6_30H_SPRINT`
- **STARTED_UTC**: `2026-12-21T22:30:00Z`
- **UPDATED_UTC**: `2026-12-22T08:18:00Z`
- **SPRINT_HORIZON**: `30 hours` (Completed cleanly in ~9.8 hours — ALL milestones audited & delivered!)
- **GLOBAL_HALT**: `FALSE`
- **OVERNIGHT_AUTONOMOUS_MODE**: `COMPLETED_READY_FOR_WEDNESDAY`

### Single A100 GPU Lock (`GPU_LOCK`)
- **`GPU_LOCK_OWNER`**: `IDLE`
- **`GPU_LOCK_GRANTED_UTC`**: `N/A (Released after Division 2A live A100 smoke PASS at 08:13:55Z)`
- **`GPU_LOCK_WINDOW_TARGET_END_UTC`**: `N/A`
- **`GPU_LOCK_ALLOWED_WORKERS`**: `NONE (Sprint complete — zero own GPU processes verified on A100)`
- **`GPU_LOCK_FORBIDDEN_WORKERS`**: `ALL (Sprint sealed)`
- **`GPU_LOCK_NEXT_QUEUE`**: `NONE`
- **Single-Process Enforcement**: Even inside the active lock-holding Division, **at most 1 active GPU compute process on A100 at any instant**. Before launching any A100 GPU job, verify:
  1. `MASTER_STEER.md` `GPU_LOCK_OWNER` matches your Division's token;
  2. `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv` shows **0 own jobs** and adequate free VRAM (`>= 14 GiB` headroom, zero interference with other cluster users).
- **Lock Release Protocol**: When Division 2 finishes all A100 GPU work (e.g., `run_single_video.py` A100 end-to-end smoke test and any remote PhysX/Isaac Sim checks), Antigravity B MUST verify 0 remaining own A100 processes/tmux jobs and set `GPU_LOCK_RELEASE_REQUESTED: TRUE` in `div2_delivery/DIV2_STATUS.md`. On the next patrol (or immediately upon notification), CEO verifies A100 idle and transfers `GPU_LOCK_OWNER` to `DIV1_PHASE6_ABLATION`.

---

## 1. Five Absolute Iron Laws (一票否决 — Zero-Tolerance Veto Rules)

### Iron Law 1: Phase 5B & HF v2 Absolute Read-Only Seal (周三保底王牌)
The following directories and files are **PERMANENTLY READ-ONLY**. **ZERO** writes, overwrites, renames, touches, or deletions are permitted by any agent:
- **Local Frozen Directories**:
  - `[LOCAL_PATH]` *(entire directory, including `WEDNESDAY_BATTLE_REPORT.md`, `architect_final_audit.json`, `artifacts/phase5b_*`, `artifacts/phase5a_*`, `artifacts/phase4`)*
  - `[LOCAL_PATH]` *(35 dual-engine verified assets, 108 hashed files + `SHA256SUMS.txt`)*
- **Remote Frozen Directories (A100 CephFS)**:
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]` (`BASE`)
  - `[RUNTIME_PATH]` (`OLD`)
- **CEO Patrol Integrity Baseline Hashes (checked every 20 min)**:
  - `[LOCAL_PATH]`: `9eadafc07e743120ec095072ab4e3416b363a7ace1999873c624f50abdbc995a`
  - `[LOCAL_PATH]`: `1138419c60a9dec5b4ccedfeaa64c198e8e835b3244e6662372f193d528543ff`
  - `[LOCAL_PATH]`: `0129819b608a16e6e89ba5a63aa96cc1367b246bd48b19e9ee23dea043c33ea1`
  - `[LOCAL_PATH]`: `56bb19271217d1d504c4b0fdebdf2952d87ed68b3bd6bae54896576f18cd30b8`

### Iron Law 2: Single A100 GPU Lock & Shared Cluster Etiquette
- Exactly **1** A100 GPU compute process across all 6 Codex workers at any time, strictly controlled by `GPU_LOCK_OWNER` above.
- Shared server safety: NEVER kill other users' processes, NEVER modify CUDA/drivers/system envs/upstream repos (`[REDACTED_PRIVATE_IDENTIFIER]/RCS`, `[REDACTED_PRIVATE_IDENTIFIER]`, `[REDACTED_PRIVATE_IDENTIFIER]`, `[REDACTED_PRIVATE_IDENTIFIER]`), NEVER write to `[REDACTED_PRIVATE_POSIX_PATH]` (`100%` full, only `11 GiB` left!), NEVER trigger OOM (respect 50 GiB cgroup RAM & backpressure thresholds).

### Iron Law 3: Five Scientific Red Lines (Unchanged from Phase 1–5B)
1. **Zero per-object / per-category heuristics**: No `if "mug"`, `if "bowl"`, object-ID switches, manual `axis_hint`, or dataset-specific VLM prompts.
2. **Zero GT leakage**: Inference/generation (`L0–L3`) must NEVER read `scoring_only/`, GT masks, GT poses, GT CAD, or YCB reference weights.
3. **Zero relaxation of L0–L3 gates**: Denominators locked (`20` per dataset); L0 IoU `0.50`; CoACD frozen (`threshold=0.03`, `max_convex_hull=48`, `timeout=180s`, `seed=0`); L3 rest (`10 mm / 5° / 1 mm / 20 mm/s`) and dual-engine `3/3` drop test thresholds untouched (`collision.py`, `sim.py`, `kit.py`, `support_adjust.py`, `b_orientation.py`, `score.py` remain byte-identical to Phase 5B!).
4. **Zero post-export geometric deformation**: `support_adjust` rigid-body Kabsch SVD residual `<= 1e-10 m` and relative volume drift `< 1e-8`.
5. **Zero `[REDACTED_PRIVATE_POSIX_PATH]` writes, Zero OOM, Honest wall-clock reporting**: All remote sprint work lives exclusively under `[RUNTIME_PATH]` (3.2 TB free).

### Iron Law 4: Claude Code Pro Quota-Saving Discipline
- `Claude 1` and `Claude 2` run on Pro accounts with strict quota limits.
- **FORBIDDEN**: Writing large production codebases, exploratory research loops, or high-frequency polling loops.
- **ALLOWED ONLY**: Standby until explicitly triggered at milestone seal, then executing a single **~20–30 second** lightweight audit script (redline regex grep, SHA-256 hash verification, Kabsch 0% deformation check, multi-metric MAPE recomputation, or `run_single_video.py` end-to-end smoke & consistency verification), writing a concise report, and immediately returning to `STANDBY`.

### Iron Law 5: Complete Physical Directory Isolation & Local Disk Guard
- **Local Coordination Root**: `[LOCAL_PATH]`
  - `MASTER_STEER.md` & `CEO_AUDIT_LOG.md` — CEO only
  - `div1_algo/` — Division 1 exclusive (`DIV1_STEER.md`, `DIV1_STATUS.md`, `1A_a100_exec/`, `1B_phase6a_scale/`, `1C_phase6b_tsdf/`, `claude1_audit/`)
  - `div2_delivery/` — Division 2 exclusive (`DIV2_STEER.md`, `DIV2_STATUS.md`, `2A_single_video/`, `2B_visual_evidence/`, `2C_franka_grasp/`, `claude2_audit/`)
- **Remote CephFS Sprint Root**: `[RUNTIME_PATH]`
  - `[RUNTIME_PATH]` — Division 1 remote runs (Phase 6A/6B dry-runs & ablations)
  - `[RUNTIME_PATH]` — Division 2 remote runs (`run_single_video.py` smoke test & optional remote renders)
- **CRITICAL LOCAL DISK BUDGET WARNING**:
  - As of `2026-12-21T22:27Z`: `C:` = **10.22 GB free**, `D:` = **10.47 GB free**, `E:` = **11.51 GB free**.
  - **Rule**: Keep total new local files under `[LOCAL_PATH]` **below 2.5 GB**. Encode videos directly to H.264 `.mp4` (`ffmpeg` / `imageio`, no uncompressed frame dumps on disk), keep full remote experiment ZIPs on CephFS (`[RUNTIME_PATH]`), and pull only compact audit + asset packages locally!

---

## 2. Verified Infrastructure Snapshot (T=0 Preflight)

### Remote A100 Server (read `[LOCAL_PATH]` for full details)
- **Endpoint**: `root@[PRIVATE_ENDPOINT]`, Port `[REDACTED_PRIVATE_PORT]`, Hostname `[REDACTED_PRIVATE_IDENTIFIER]0-0`
- **Host Key Fingerprint (ED25519)**: `[HOST_FINGERPRINT]` *(NEVER disable `StrictHostKeyChecking=yes`)*
- **T=0 Status**: `NVIDIA A100 80GB PCIe` — **0 MiB / 81920 MiB used (`81153 MiB free`, `0% util`, 0 processes)**; RAM `483 GiB available` (cgroup limit `50 GiB`); `[RUNTIME_PATH]` **`3.2 TiB free`**; `[REDACTED_PRIVATE_POSIX_PATH]` `11 GiB free (100% — DO NOT WRITE)`; `tmux` idle.
- **Verified Envs (Read-Only)**:
  - Main Python: `[RUNTIME_PATH]` (Py 3.11.16, PyTorch 2.11+cu128, Trimesh 5.2.5, MuJoCo 4.2.0, USD Core 26.8, CoACD 1.0.14)
  - Upstream DA3/SAM/TripoSG Python: `[RUNTIME_PATH]`
  - VLM Model (locked Phase 5B): `[RUNTIME_PATH]` (read-only!), `VLM_DEPS=$OLD/work/vlm_lib`
  - Isaac Sim 5.1 / CPU PhysX: `[RUNTIME_PATH]` via compatibility loader in frozen `dispatch.py` (`KIT=`). Note: A100 has no RTX raytracing hardware; PhysX runs headless CPU Kit and outputs exact pose trajectories (`physx_rest.csv`, `physx_drop_{0,1,2}.csv`).

### Local Windows Workstation (Available to ALL Offline Dev & Div 2 Rendering!)
- **Local GPU**: `NVIDIA GeForce RTX 4060` (`8188 MiB VRAM`, `0% used` at T=0) — **NO A100 lock required to use local RTX 4060!**
- **Local Python**: `[LOCAL_PATH]` (Python 3.12.6, **`mujoco 3.12.0` with verified working hardware `mujoco.Renderer`**, `pxr` OpenUSD, `trimesh 5.0.0`, `open3d 0.19.0`, `imageio 2.37.0`, `PIL 10.1.0`, `matplotlib 3.10.1`, `scipy 1.14.1`, `torch 2.6.0+cu124`, `cv2 4.8.1`, `dm_control`)
- **Local FFmpeg**: `[LOCAL_PATH]`
- **Local Frozen Phase 5B Artifacts (Read-Only)**:
  - `[LOCAL_PATH]` (all 35 `.usd/.xml/visual.ply` + `assets_manifest.json`)
  - `[LOCAL_PATH]<track>\` (contains `vlm_input.png`, `visual.ply`, `hulls/`, `geometry.json`, `physics.json`, `tests.json`, `physx.json`, **`drop_{0,1,2}.csv`**, **`physx_drop_{0,1,2}.csv`**!)
  - `[LOCAL_PATH]` (all 24 frozen Phase 5B Python source files!)

---

## 3. Division Objectives, Deliverables & Acceptance Gates

### Division 1 — Antigravity A (Algorithm Director · Phase 6A & 6B)
- **Baseline to Beat (Phase 5B Frozen)**:
  - YCB-V: L0 `19/20`, L3 `13/20 (65.0%)`, 3/3 containers `1/2` (ID 14), L3 Mass MAPE `59.62%` (L2 `53.90%`), `±20%` hit `3/13` L3 (`4/16` L2), median APE `48.36%` L3 (`41.48%` L2).
  - TYO-L: L0 `18/20`, L3 `9/20 (45.0%)`, 3/3 containers `1/9` (ID 19).
  - HB: L0 `18/20`, L3 `11/20 (55.0%)`.
  - Combined: `33/60 (55.0%)`, 35 unique assets in union.
- **Workstreams**:
  - **Codex 1B (Phase 6A — Multi-View Metric Volume & Scale Refinement in `geom.py`)**: Exploit all tracked L0 frames' masks (`6` frames) + multi-view depth point cloud + frame-0 raw metric sensor depth to jointly refine 3D scale/pose and crush the `2×–4×` monocular volume scale error ceiling. Purely general math, 0 object heuristics, 0 GT leakage, deterministic (`seed=0`), offline-tested locally first before A100 dry-run.
  - **Codex 1C (Phase 6B — Multi-View TSDF Depth Fusion & Shallow Container Carving in `geom.py`)**: Replace/augment noisy single-frame depth in `depth_carve` with multi-view fused TSDF / consistent depth visibility rays. Hard gate: **0 false-carving regressions on solid objects**, unlock genuine open-cavity carving on real shallow containers where interior photons exist (honestly document physical occlusion limits such as face-down YCB-V ID 13 if interior is unobserved).
  - **Codex 1A (Exclusive A100 Executor)**: Prepare isolated remote staging & scripts offline; **WAIT strictly for `GPU_LOCK_OWNER == DIV1_PHASE6_ABLATION`**; once granted, run a **5-minute small-sample dry-run gate** before launching serial full ablations (`Phase 6A only` → `Phase 6B / 6A+6B` across YCB-V, TYO-L, HB).
  - **Claude 1 (Lightweight Auditor)**: Standby until Phase 6A/6B milestone packages land; run ~20s redline grep + Kabsch + multi-metric YCB-V MAPE recomputation (`full L2/L3`, `paired vs 5B`, `paired vs 5A`, `paired vs baseline`, `±20%` hit rate).

### Division 2 — Antigravity B (Product & Delivery Director · Wednesday Showcase)
- **Workstreams**:
  - **Codex 2A (One-Click Single-Video CLI `run_single_video.py`)**: Zero edits to frozen Phase 5B core algorithms (`src/*.py`). Build standalone BOP-free wrapper `run_single_video.py --rgb_dir ... --depth_png ... --out_dir ...` (also supporting `--video_mp4 ...` auto frame extraction + optional `--depth_scale_mm` / `--camera_k`) that prepares the exact `raw/` input contract, runs the frozen Phase 5B pipeline, and outputs clean `.usd / .xml / visual.ply` + HTML/Markdown QC report. Execute **1 real A100 end-to-end smoke test** during the initial `DIV2_RENDER_GRASP` GPU lock window (isolated under `[RUNTIME_PATH]`).
  - **Codex 2B (Visual Evidence & Dual-Engine 3/3 Drop HD Videos)**:
    1. Batch-render a publication-grade **35-asset panorama comparison grid** (`Original RGB crop/frame | 3D Visual Mesh | CoACD Convex Hulls (color-coded)`) covering all 35 frozen assets (`14 YCB-V + 12 HB + 9 TYO-L`) locally on RTX 4060;
    2. Render **HD 1080p side-by-side dual-engine 3/3 drop-test videos** for **`ycbv_id14_s048_t00`** (YCB-V Mug) and **`tyol_id19_s019_t00`** (TYO-L Unseen Low-Light Container), faithfully visualizing all 3 drop offsets (`0, -10 mm, +10 mm`) from both **MuJoCo (`drop_{0,1,2}.csv`)** and **NVIDIA PhysX 5.1 (`physx_drop_{0,1,2}.csv`)** with clear metric overlays (`dx`, cube corner clearance, rim z, pass `3/3`).
  - **Codex 2C (Downstream Franka Robotic Grasping Closed-Loop Demo)**: Load **3–5 verified Phase 5B `.xml / .usd` assets** (MUST include at least 1 verified open container e.g. `ycbv_id14_s048_t00` or `tyol_id19_s019_t00` AND cross-dataset unseen objects from HB & TYO-L) into a Franka Emika Panda MuJoCo (or Isaac Sim) manipulation scene, execute real physics-driven pick-and-place / grasp-lift-place trajectories (no teleporting/kinematic cheating on the object — real gripper friction & CoACD hull contact!), and record crisp HD `.mp4` videos + contact/lift telemetry JSON.
  - **Claude 2 (Lightweight Verification Auditor)**: Standby until 2A/2B/2C deliverables land; execute a ~20–30s audit verifying `run_single_video.py` smoke output, confirming 0 modifications to frozen Phase 5B & HF v2, and cross-checking every figure, table, asset count (`35`), and metric in Division 2's Wednesday showcase deliverables against `WEDNESDAY_BATTLE_REPORT.md` & `architect_final_audit.json`.

---

## 4. CEO 20-Minute Patrol Schedule & Escalation Rules

Every **20 minutes**, Master Antigravity (CEO) runs an automated patrol checking:
1. **Frozen Integrity**: Re-hash the 4 protected files in Section 1 — any mismatch triggers `GLOBAL_HALT: TRUE`.
2. **A100 GPU Lock Audit**: `ssh` to A100, run `nvidia-smi` + `tmux ls` + `df -h [RUNTIME_PATH] [REDACTED_PRIVATE_POSIX_PATH]` — verify `<= 1` own GPU process, owner matches `GPU_LOCK_OWNER`, `[REDACTED_PRIVATE_POSIX_PATH]` untouched.
3. **Division Progress**: Read `div1_algo/DIV1_STATUS.md`, `div2_delivery/DIV2_STATUS.md`, and worker heartbeats; detect stalls, disk bloat (`D:` free `< 4 GB` triggers cleanup alert), or lock handoff requests.
4. **Lock Handoff**: Transition `GPU_LOCK_OWNER: DIV2_RENDER_GRASP -> DIV1_PHASE6_ABLATION` as soon as Div 2 releases (or at `T+3h` checkpoint if Div 2 has no active critical A100 job).
5. **Final Wednesday Rollup**: Once both Divisions finish and pass Claude 1 + Claude 2 audits, CEO performs final triple-check and compiles the unified Wednesday Group Meeting Executive Package (`FINAL_WEDNESDAY_SHOWCASE_INDEX.md`).
