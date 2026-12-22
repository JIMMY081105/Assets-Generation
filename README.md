# Assets-Generation

### Zero-Touch Dual-Engine Verified Real-to-Sim Asset Generation

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![MuJoCo](https://img.shields.io/badge/Physics-MuJoCo-169E89)
![Isaac Sim / PhysX 5.1](https://img.shields.io/badge/Isaac_Sim-PhysX_5.1-76B900)
![OpenUSD](https://img.shields.io/badge/Export-OpenUSD-222222)
![PBR + RSI](https://img.shields.io/badge/PBR_%2B_RSI-Phase_7_Active-brightgreen)

**Release status:** sanitized Phase 6AB + Phase 7 (PBR UV + RSI) research release.
All Phase 4–6AB benchmark results (`37/60 = 61.7%` single-run L3, `42` unique dual-engine
verified assets), the full Track 1 **Recursive Self-Improvement (RSI)** suite (`real2sim/rsi/`,
4,918-file historical failure distillation + `Qwen3.5-9B` visual gate + closed-loop
memory), the Track 2 **Hunyuan3D 2.1 PBR UV export upgrade** (`UsdPreviewSurface +
UsdUVTexture` and MuJoCo `<texture> + <material>`), and initial live A100 Phase 7
A/B comparisons (**2/2 completed solid targets passing dual-engine verification**
before remote GPU container preemption during target #4) are included with full
evidence and honest partial-batch disclosure.

## Abstract and motivation

**Visual fidelity ≠ physical affordance.** An appealing single-image 3D mesh does
not establish metric scale, watertightness, resting stability, a usable hollow
interior, or realistic mass. These properties determine whether an asset can
support contact-rich robotic interaction. We study zero-touch generation from
an RGB sequence and aligned sensor depth, coupling multi-view tracking and
reconstruction with metric fitting, conservative cavity processing, structural
material/mass inference, and independent MuJoCo and NVIDIA PhysX 5.1 checks.

On a custom locked protocol of 60 BOP targets, Phase 6A/6AB reaches **37/60
(61.7%)** end-to-end passes, compared with **33/60 (55.0%)** in Phase 5B.
The planned upgrade adds high-resolution PBR UV reconstruction and an RSI
reflect–retrieve–retry loop to connect visual assessment with physical failures.
Only verified experiences may enter its memory. The study reports failure
cases, unequal evaluation slices and visibility limits alongside improvements.

## System architecture

```mermaid
flowchart TD
    A[RGB sequence + aligned metric depth] --> B[L0: Multi-view track and depth]
    B --> C[L1: 3D reconstruction]
    C --> P[Phase 7: PBR UV reconstruction + VLM visual gate]
    P -. rejected candidate .-> R[RSI: Reflect - Retrieve - Retry / max 2 rounds]
    R -. revised candidate .-> P
    P --> D[Phase 6A: Multi-view metric scale]
    C -->|Current Phase 6AB route| D
    D --> E[Phase 6B: Conservative multi-view TSDF]
    E --> F[Frozen CoACD + rigid pre-settle]
    F --> G[L2: VLM structural physics + USD/XML export]
    G --> Q[Phase 7: PBR material export]
    Q --> H[L3: MuJoCo + NVIDIA PhysX 5.1 verification]
    G -->|Current export| H
    H -. failed candidate / Phase 7 .-> R
    H -->|Both engines pass / Phase 7| M[Verified experience memory write-back]
    M -. retrieval .-> R
    classDef active fill:#e8f7ee,stroke:#169e89,stroke-width:2px
    class P,R,Q,M active
```

Green nodes mark the **Phase 7 PBR + RSI modules** (`real2sim/stages/l1_reconstruct_pbr.py`,
`real2sim/stages/pbr_export.py`, `real2sim/stages/l2_physics_p7.py`, `real2sim/rsi/vlm_visual_gate.py`, `real2sim/rsi/rsi_loop.py`),
upgrading upstream reconstruction from vertex-colored TripoSG to **Hunyuan3D 2.1**
(`1024×1024` sRGB Base Color + linear Roughness + linear Metallic UV atlases) while
keeping all six downstream physics & gate modules (`collision.py`, `support_adjust.py`,
`b_orientation.py`, `sim.py`, `kit.py`, `score.py`) byte-locked to the sanitized
public release baseline (`f568d44`: four files byte-identical to the internal
cluster originals; `collision.py` adds spaces around `@` and `kit.py` replaces
a private default fallback path with `./envs/isaacsim`, with zero physics or
threshold changes — see [baseline record](reports/audits_and_verification/frozen_baseline_conflict.json)).
CoACD remains fixed at **0.03 / 48 hulls / 180 s / seed 0**. The
physical gate requires resting displacement ≤10 mm, tilt ≤5°, penetration
≤1 mm and final speed <20 mm/s in **both** engines. Open containers must retain
a 20 mm, 8 g cube in all three offset trials in each engine. Geometry is rigidly
reoriented/pre-settled; acceptance thresholds are unchanged across ablations.

## Quantitative benchmarks and cross-phase ablations

The [protocol](configs/datasets_bop_protocol.yaml) fixes 20 targets each in
YCB-Video, TYO-L and HomebrewedDB. Labels/masks are scoring-only; generation
uses RGB, first-frame sensor depth and its unit. Missing, failed and skipped
targets remain in the denominator. This is an asset-generation protocol on
[public BOP datasets](https://bop.felk.cvut.cz/datasets/), not an official BOP
pose-estimation leaderboard result. “Unseen” denotes held-out evaluation in
this pipeline study, not a guarantee about upstream model pretraining.

<!-- BENCHMARK_TABLE_START -->
| Variant | YCB-V (/20) | TYO-L (/20) | HB (/20) | Combined |
|---|---:|---:|---:|---:|
| Baseline | 5/20 (25.0%) | — | — | Not evaluated |
| Phase 4 | 13/20 (65.0%) | 0/20 (0.0%) | 7/20 (35.0%) | 20/60 (33.3%) |
| Phase 5A | 14/20 (70.0%) | 8/20 (40.0%) | 11/20 (55.0%) | 33/60 (55.0%) |
| Phase 5B | 13/20 (65.0%) | 9/20 (45.0%) | 11/20 (55.0%) | 33/60 (55.0%) |
| Phase 6A | 13/20 (65.0%) | 10/20 (50.0%) | 14/20 (70.0%) | 37/60 (61.7%) |
| Phase 6AB | 13/20 (65.0%) | 10/20 (50.0%) | 14/20 (70.0%) | 37/60 (61.7%) |
<!-- BENCHMARK_TABLE_END -->

**Reconciliation:** the archived algorithm report listed Phase 5A as 32/60
(TYO-L 7/20), while the showcase index listed 33/60. Recounting the sealed
per-target scores gives **14 + 8 + 11 = 33**. This table follows the scores;
the preserved source hashes and sanitized target records are in
[scored_targets.json](docs/evidence/scored_targets.json). Some intermediate
stage counts also differ from the narrative reports; target records take precedence.

| Evidence endpoint | Phase 5B | Phase 6A / 6AB | Interpretation |
|---|---:|---:|---|
| TYO-L dual-engine 3/3 containers | 1/9 | 2/9 | IDs 07 and 19 in Phase 6 |
| Cross-dataset 3/3 containers in one variant | 2 | 2 | Phase 6 gains TYO-L 07 but loses YCB-V 14 |
| Unique accepted asset union | 35 | 42 | Historical union; **not** a single 42/60 run |
| Containers in the historical union | 2 | 3 | YCB-V 14, TYO-L 19 and TYO-L 07 |
| Solid false-carve events | 0 reported | 0 across 376 audited track executions | Six runs, two variants; not 376 unique solids |

HB improves **55.0% → 70.0%**; TYO-L improves **45.0% → 50.0%**. The
Phase 6A and 6AB pass sets are identical on this protocol. The Phase 6B audit
records **zero applied carves** in these real runs: equality of L3 scores does
not demonstrate improved real-scene hollowing. The earlier offline study
reported 9/9 synthetic shallow-container successes, 27/27 MuJoCo drops, and
0/157 false carves (80 synthetic solids + 77 real replays). Those offline counts
are historical report evidence, not reruns by this scaffold.

### Mass accuracy and failure boundaries

Reference weights follow Calli et al. [2015, Table II](https://doi.org/10.1109/MRA.2015.2448951)
and [2017, Table 1](https://doi.org/10.1177/0278364917700714). For each evaluated
object, APE = 100 × |predicted mass − reference mass| / reference mass; MAPE
averages these errors. Full slices include all targets reaching the indicated
stage; paired slices use the intersection of passing IDs. Missing predictions
are retained in the target records and excluded only from mass-error arithmetic.

<!-- MASS_TABLE_START -->
| Slice | Variant | n | MAPE (%) | Median APE (%) | Max APE (%) | Within ±20% |
|---|---|---:|---:|---:|---:|---:|
| Full L2 | Phase 4 | 17 | 126.37 | 46.51 | 1147.71 | 5/17 (29.41%) |
| Full L2 | Phase 5A | 17 | 129.43 | 46.51 | 1283.35 | 5/17 (29.41%) |
| Full L2 | Phase 5B | 16 | 53.90 | 41.48 | 249.65 | 4/16 (25.00%) |
| Full L2 | Phase 6A | 17 | 58.14 | 46.28 | 171.46 | 5/17 (29.41%) |
| Full L2 | Phase 6AB | 17 | 58.14 | 46.28 | 171.46 | 5/17 (29.41%) |
| Paired L2 | Phase 5B | 16 | 53.90 | 41.48 | 249.65 | 4/16 (25.00%) |
| Paired L2, excluding ID 06 | Phase 5B | 15 | 56.01 | 42.39 | 249.65 | 4/15 (26.67%) |
| Paired L2 | Phase 6AB | 16 | 56.29 | 45.92 | 171.46 | 5/16 (31.25%) |
| Paired L2, excluding ID 06 | Phase 6AB | 15 | 48.61 | 45.57 | 158.43 | 5/15 (33.33%) |
| Full L3 | Phase 4 | 13 | 143.41 | 48.21 | 1147.71 | 4/13 (30.77%) |
| Full L3 | Phase 5A | 14 | 149.53 | 50.63 | 1283.35 | 4/14 (28.57%) |
| Full L3 | Phase 5B | 13 | 59.62 | 48.36 | 249.65 | 3/13 (23.08%) |
| Full L3 | Phase 6A | 13 | 66.88 | 65.99 | 171.46 | 3/13 (23.08%) |
| Full L3 | Phase 6AB | 13 | 66.88 | 65.99 | 171.46 | 3/13 (23.08%) |
| Paired L3 | Phase 5B | 11 | 61.01 | 48.36 | 249.65 | 3/11 (27.27%) |
| Paired L3 | Phase 6AB | 11 | 66.92 | 65.99 | 171.46 | 3/11 (27.27%) |
<!-- MASS_TABLE_END -->

The paired L2 ±20% rate rises from **25.0% to 31.25% (≈31.3%)**, with APE
improving for 10/16 targets. However, paired MAPE **worsens from 53.90% to
56.29%**. A frozen 2B VLM changes the tuna can interpretation from filled
liquid to solid aluminum despite only a −0.6% volume change: estimated mass
209.2 g → 464.2 g against a 171 g reference. Excluding that case is a labeled
diagnostic, not the headline result. Underestimated drill and small-can scale
remain failures. The YCB-V mug improves mass error but regresses from 3/3 to
1/3 PhysX drops while MuJoCo remains 3/3.

Oblique or face-down views often provide no observed free space inside a
container. Conservative TSDF processing rejects those cases rather than
inventing cavities. Observed zero false-carve events do not establish universal
safety. PBR quality likewise cannot substitute for physical verification.

### Phase 7: PBR UV Upgrade + RSI Closed Loop (Live A100 Verification & Partial 10-Object Roster)

<!-- PHASE7_10OBJ_RSI_TABLE_START -->
**Live verification status:** Track 1 (RSI historical distillation across **15 runs / 4,918 artifacts / 300 locked evaluations / 140 first failures** → **6 strictly general, category-free rules `R01–R06`**, 27/27 offline tests PASS) and Track 2 (**Hunyuan3D 2.1** PBR Shape+Paint deployment, OpenUSD `UsdPreviewSurface + UsdUVTexture`, MuJoCo `<texture> + <material> + texcoord`, verified across MuJoCo 4.2.0 / 3.12.0 & Isaac Sim 5.1 PhysX with **6/6 byte-identical frozen core modules**) are **100% implemented and verified**.

On the locked 10-object A/B roster, **3 objects completed** and object #4 was interrupted mid-flight when the remote GPU container was preempted by the cluster scheduler. All completed results, failed attempts, and pending targets are reported transparently below (machine-readable receipt: [`docs/evidence/phase7_10obj_summary.json`](docs/evidence/phase7_10obj_summary.json)):

| # | Target ID | Object | Phase 6A (TripoSG · Vertex Color) | Phase 7 (Hunyuan3D 2.1 PBR UV + RSI) | Dual-Engine L3 | RSI Loop & Notes |
|---:|---|---|---|---|---|---|
| 1 | `ycbv_id15_s050_t03` | Power Drill | `110.5 cc` · `121.6 g` (`86.4%` APE) · 23 hulls · flattened stick | **`239.0 cc`** · **`262.9 g` (`70.6%` APE, `-15.8 pp`)** · **48 hulls** · **`1024×1024` PBR UV** | **PASS → PASS** (MuJoCo + PhysX) | `Qwen3.5-9B` `4/5` geom + `4/5` tex; R2 (`R02` view-8/seed-1) rejected on topology → R1 safely retained (0 false memory write-back) |
| 2 | `ycbv_id03_s049_t01` | Domino Sugar Box | `233.1 cc` · `174.8 g` (`66.0%` APE) · `29.1 mm` squashed | **`608.7 cc`** · **`388.0 g` (`24.5%` APE, `-41.5 pp`)** · `41.3 mm` crisp box · **`1024×1024` PBR UV** | **PASS → PASS** (MuJoCo + PhysX) | **Round 1 full PASS** (`watertight`, `genus=0`, `Qwen3.5-9B` `4/5 + 4/5`, Laplacian sharpness `600.6`) |
| 3 | `ycbv_id14_s048_t00` | Red Mug (Container) | `112.4 cc` · `106.8 g` (`9.5%` APE) · MuJoCo 3/3, PhysX 1/3 | Reconstructed raw PBR & maps, rejected pre-pose (`non-watertight` after quadric decimation) | FAIL (pre-pose) | Diagnosed `fast_simplification` thin-wall pinch → general `pymeshlab` topology-preserving fallback (`preservetopology=True`) implemented in `real2sim/stages/l1_reconstruct_pbr.py` |
| 4–10 | `ycbv_id08/01/02/05/11`, `tyol_id07`, `hb_id04` | 7 Remaining Targets | All 7 Phase 6A baselines rendered & verified | **Pending next GPU window** (container preempted mid-object #4) | Pending | Inputs, baselines, `python -B -m real2sim.stages.l1_reconstruct_pbr --serve` & topology fix staged for immediate resume |

**Verified Live A/B Visual Comparisons (RTX 4060 ModernGL PBR Studio Renderer, Shared Camera):**

![Phase 6A vs Phase 7 PBR + RSI — Power Drill](docs/figures/phase7_comparison/compare_p6a_vs_p7_ycbv_id15_s050_t03.jpg)

![Phase 6A vs Phase 7 PBR + RSI — Domino Sugar Box](docs/figures/phase7_comparison/compare_p6a_vs_p7_ycbv_id03_s049_t01.jpg)

![Phase 7 10-Object Locked Roster Overview (Honest Partial Snapshot)](docs/figures/phase7_comparison/overview_10obj_p6a_vs_p7.jpg)
<!-- PHASE7_10OBJ_RSI_TABLE_END -->

## Visual and downstream manipulation evidence

![35 historically verified assets: input, visual mesh and collision decomposition](docs/figures/panorama_35_assets.jpg)

**Historical 35-asset collection:** 14 YCB-V, 12 HB and 9 TYO-L assets; 33 from
Phase 5B plus two earlier accepted assets. The panorama preserves historical
panel annotations. The tables above define the current comparison and mass slices.
This figure is not a Phase 7 PBR evaluation or the full 42-asset union.

![MuJoCo and PhysX recorded container drop verdicts](docs/figures/dual_engine_drop_proof.jpg)

Two Phase 5B containers pass **3/3 in each engine**. Each row retains the original
side-by-side views and cavity inset. Frames at 13.6 s and 27.0 s were extracted
from the verified trajectory replay; they are illustrations of recorded checks,
not an additional simulation trial. The source overlay labels MuJoCo 4.2.0;
the separate manipulation telemetry below reports MuJoCo 3.12.0.

![Franka Panda rim grasp, bottle grasp, held-out tool lift and cross-dataset insertion](docs/figures/franka_closed_loop_showcase.jpg)

**5/5 recorded contact-physics manipulation scenarios pass** in MuJoCo, using
six historical assets. This is simulation evidence, not hardware robot execution
or a large-sample grasp-success estimate. The 2×2 montage shows four representative
keyframes; all five trials are retained in [telemetry](docs/evidence/grasp_telemetry.json).

| Scenario | Lift z (cm) | Lateral transport (cm) | Minimum bilateral hold force (N) | Result |
|---|---:|---:|---:|---|
| YCB-V mug, concave rim grasp | 14.38 | 27.64 | 16.33 | PASS |
| YCB-V mustard bottle | 14.27 | 28.08 | 27.29 | PASS |
| Held-out HB cobalt tool | 12.31 | 24.59 | 17.57 | PASS |
| Held-out HB hand tool | 13.90 | 27.79 | 20.90 | PASS |
| YCB-V gelatin box → held-out TYO-L container | 26.78 | 29.71 | 17.10 | PASS; inside verified |

Each trial records bilateral finger contact for **170/170 hold steps**, zero
airborne table contacts, and no weld/mocap attachment. Minimum hold forces span
**16.3–27.3 N**; transport minima are a different slice (as low as 16.23 N).
The cross-dataset insertion uses a container reconstructed from low-light TYO-L
capture; the manipulation rendering itself uses studio lighting.

## Quick start

```bash
python -B -m pip install -e .
python -B -m real2sim.cli.run_single_video --video_mp4 ./examples/clip.mp4 --depth_png ./examples/depth.png --out_dir ../single_video_run
```

Supply your own RGB video and aligned uint16 frame-0 depth. There are no bundled
example inputs. Use `--depth_scale_mm 0.1` for depth stored in tenths of a
millimeter; the default is 1.0. Set up the upstream checkpoints, compatible model
environments and licensed Isaac installation first, following [SETUP](docs/SETUP.md).
Full inference requires Linux, CUDA and the inherited cgroup v1 monitoring
interface. On Windows, append `--stage_only` for CPU staging. The current scaffold
was checked locally for staging/reporting, not rerun through GPU inference.

Recompute and validate the publication evidence without models or a GPU:

```bash
python -B scripts/eval_ablation_summary.py --check-readme
python -B scripts/sanitize_audit.py --root . --fail-on-hit
```

**RSI offline verification, visual gate, and Phase 7 PBR export commands:**

```bash
# 1. Verify RSI distillation schema, redline neutrality (0 category/ID rules), and 27 offline tests
python -B -m unittest tests.test_rsi_offline -v

# 2. Verify all 6 frozen downstream physics/gate modules remain byte-identical
python -B -m real2sim.frozen_gates.verify_frozen_core

# 3. Run standalone headless 4-view visual gate (use --mock-vlm offline, or local Qwen3.5-9B on GPU)
python -B -m real2sim.rsi.vlm_visual_gate <mesh.glb> --crop <crop.png> --out-dir ./visual_gate_out --mock-vlm

# 4. Run Phase 7 PBR + RSI 10-object batch (requires GPU + Hunyuan3D-2.1 + local Qwen3.5 + Isaac Sim)
python -B -m real2sim.cli.run_phase7_batch
```

See [`real2sim/rsi/README.md`](real2sim/rsi/README.md) for the exact `RSIEngine` callback contract, Beta(1,1) posterior memory write-back rules, and category-free redline policy.

## Repository structure

```text
real2sim/
  cli/                  Single-video CLI, Phase 7 batch, dispatcher and workers
  stages/               L0 detection/staging, Phase 6/7 geometry and physics, PBR export
  frozen_gates/         Six locked physics/gate files and strict SHA-256 verifier
  rsi/                  Distillation, four-view renderer, visual gate and RSI memory
  eval/                 Independent audits, mass/scoring tools and comparison renderer
configs/                Runtime lock, target rosters, protocol and deployment template
reports/                Categorized current Markdown reports and JSON receipts
past/reports/           Historical executive reports and phase logs
scripts/                Refactor verifier, publication audit and benchmark validator
tests/                  27 RSI offline tests and a real reconstruction render fixture
docs/evidence/          Validated target-level evidence retained for table reproducibility
docs/figures/           Compressed publication figures (less than 5 MB total)
pyproject.toml          real2sim-assets package and CLI entry points
setup.sh, start.sh      Configurable Linux launch environment
```

Use package commands (`python -B -m real2sim...`) from an editable checkout.
The frozen-gate adapter exposes the legacy intra-gate imports and binds simulation
workspace paths without editing a frozen file or any physics threshold. Runtime
snapshots use the same modular layout. `configs/core_lock.json` locks all staged
runtime files; `scripts/update_runtime_lock.py` regenerates this separate lock
only after reviewed edits and never updates the six-gate baseline.

Current reports mix narrative and machine-readable evidence by purpose:

| Category | Contents |
|---|---|
| [executive](reports/README.md) | Phase 7 final report, showcase index, aggregate and final audit receipts |
| [benchmarks_and_ablations](reports/benchmarks_and_ablations/DIV1_FINAL_REPORT.md) | Phase 6 ablations, scored targets, mass errors and accepted-asset union |
| [audits_and_verification](reports/audits_and_verification/CEO_AUDIT_LOG.md) | Audit logs, verification receipts, frozen hashes and copy provenance |
| [visual_and_manipulation](reports/visual_and_manipulation/REPORT_2C_franka_grasp.md) | Single-video smoke, render alignment, grasp telemetry and figure provenance |
| [rsi](reports/rsi/RSI_TRACK1_REPORT.md) | Historical distillation, category-free rules and three sanitized live traces |
| [past/reports](past/reports/README.md) | Phase 1–5B narratives and receipts, plus the historical Phase 6 planning bridge |

See the [current report index](reports/README.md) for every file. Reports are
sanitized copies; their historical assertions are preserved and are not new
experiment runs. Where narrative counts disagree, the validated target records
and benchmark tables above take precedence.

## Asset and media distribution

Large assets and media are distributed in the [RCS-Assets dataset](https://huggingface.co/datasets/Jimmyi/RCS-Assets)
(reorganized under `current/` and `past/` at commit `34b3c66`, verified with 319 audited files and zero privacy hits):

| Collection | Assets | Pictures | Videos | Reports |
|---|---|---|---|---|
| Current | [assets](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/current/assets) | [pictures](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/current/pictures) | [videos](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/current/videos) | [reports](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/current/reports) |
| Past | [assets](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/past/assets) | [pictures](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/past/pictures) | [videos](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/past/videos) | [reports](https://huggingface.co/datasets/Jimmyi/RCS-Assets/tree/main/past/reports) |

## Refactor acceptance

```bash
python -B scripts/verify_refactor.py
```

The verifier compiles without writing bytecode, imports every package module,
checks both source locks, runs exactly 27 RSI tests, stages a BOP-free single video,
checks read-only QC reporting, validates benchmark tables, and runs the full
publication auditor. CLI smoke fixtures stay outside the source checkout and
are removed afterwards. RSI history tests replay the published aggregate snapshot;
raw-history recomputation requires separately supplied read-only run data.
The real-mesh rasterizer fixture has explicit [provenance](tests/fixtures/provenance.json).
GPU model inference and dual-engine physics are not rerun by this CPU verifier.

The publication auditor scans all worktree files (including ignored files), index
blobs, staged and unstaged diffs, local Git configuration and historical blobs.
It fails on policy hits, unreadable state, bytecode, files over 5 MB and total
clone size at least 20 MB including Git data. Image metadata is scanned; the six
publication figures were also visually reviewed. Regex checks cannot prove the
absence of arbitrary unknown secrets.

## Attribution and citation

We build on DA3, SAM, DINOv2, TripoSG, Hunyuan3D-2.1, Qwen3.5, CoACD, OpenUSD, MuJoCo, Isaac Sim/PhysX
and the BOP/YCB datasets. See [setup and attribution](docs/SETUP.md) for scope and
third-party licensing. MIT applies to this project's code, not third-party
weights, datasets or robot models.

```bibtex
@misc{assetsgeneration2026,
  author       = {JIMMY081105},
  title        = {Assets-Generation: Zero-Touch Dual-Engine Verified Real-to-Sim Asset Generation with PBR UV Synthesis and Recursive Self-Improvement},
  year         = {2026},
  howpublished = {GitHub repository},
  url          = {https://github.com/JIMMY081105/Assets-Generation},
  note         = {Phase 1-6AB verified benchmarks + Phase 7 Hunyuan3D-2.1 PBR & RSI implementation}
}
```
