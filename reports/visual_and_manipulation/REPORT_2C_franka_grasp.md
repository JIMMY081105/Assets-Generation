# Subagent 2C Report — Franka Emika Panda Closed-Loop Real2Sim Manipulation Showcase

**Delivery Root:** `[LOCAL_PATH]`\
**Physics Engine:** Local MuJoCo `3.12.0` (`Newton` solver, `implicitfast` integrator, `elliptic` friction cone, `dt = 0.00025 s` / `4000 Hz`, gravity `(0, 0, -9.81) m/s²`, zero A100 GPU usage)\
**Compliance Status:** **5 / 5 PASS** · **100% Real Physics Contact Grasping** · **79.3 MB / 350 MB Disk Budget** · **Zero Writes to Frozen Paths**

---

## 1. Authentic Franka Emika Panda MJCF Provenance

- **Source Repository:** `google-deepmind/mujoco_menagerie` (`franka_emika_panda`, Apache-2.0 license), fetched via sparse checkout into `robot/franka_emika_panda/` (pristine `panda.xml`, `LICENSE`, `CHANGELOG.md`, and all official visual/collision link and fingertip pad meshes preserved untouched).
- **Scene-Ready Variant (`robot/franka_emika_panda/panda_grasp.xml`):** Generated programmatically from pristine `panda.xml` by `stage_assets_and_scenes.py` with exactly two minimal, physically realistic additions:
  1. Added `<site name="grasp_tcp" pos="0 0 0.103"/>` inside `body="hand"` at the exact geometric center of the parallel-jaw fingertip pads (`z = 0.0584 + 0.0445 = 0.1029 m`) and explicit names (`left_finger_pad_1..5`, `right_finger_pad_1..5`) for per-finger contact-force auditing.
  2. Upgraded `actuator8` (`tendon="split"`, `0.5 * finger_joint1 + 0.5 * finger_joint2`) from Menagerie's soft position servo (`kp = 100 N/m`, which generates only `~1.5 N` per finger at 30 mm opening) to a critically/overdamped realistic Franka Hand gripping impedance controller (`kp = 1000`, `kd = 60`, `ctrlrange = -0.04..0.04`, `forcerange = -90..90 N`), delivering up to `45 N` per finger — strictly within the official Franka Emika Panda Hand **70 N continuous gripping force** specification (140 N max).
- **Closed-Loop Controller (`franka_grasp_demo.py`):** 200 Hz Damped Least-Squares (DLS) Jacobian IK with nullspace home-posture regulation, smooth $C^2$ minimum-jerk Cartesian waypoints, SO(3) geodesic orientation SLERP, and exact MuJoCo gravity/Coriolis feedforward (`data.qfrc_bias[:7] / kp_arm`) driving authentic Panda torque-limited actuators `actuator1..7`.

---

## 2. Selected Verified Phase 5B Real2Sim Assets (6 Assets Across All 3 Datasets)

All 6 assets were read strictly **read-only** from `[LOCAL_PATH]`. Every asset's `<freejoint/>`, `<inertial>` (exact mass, CoM, orientation, diagonal inertia tensor), and CoACD convex hull collision `<geom>` tags (`priority="1"`, `solref="0.0008 1"`, `solimp="0.98 0.999 0.001"`, `friction="0.3 0.001 0.0001"` / `"0.35 0.001 0.0001"`) were copied **100% verbatim** into each scene XML. For photorealistic studio rendering in MuJoCo (which lacks a native `.ply` vertex-color decoder), `stage_assets_and_scenes.py` baked each frozen `visual.ply`'s per-vertex RGB colors into a zero-bleed 4×4 texel-block UV-mapped `.obj` + `.png` visual mesh (`contype="0" conaffinity="0" group="2"`) verified to `0.00–1.07 mm` alignment against the frozen CoACD hulls.

| # | Asset Folder | Dataset | Phase 5B Category | Mass (kg) | CoACD Hulls | Frozen Friction ($\mu_s, \mu_t, \mu_r$) | Role in Showcase |
| :-: | :--- | :--- | :--- | --: | --: | :--- | :--- |
| 1 | `ycbv_id14_s048_t00` | **YCB-V** | **3/3 Dual-Engine Open Container** (Red Mug) | `0.1524` | `48` | `0.3 0.001 0.0001` | Scenario 1 — **Concave Rim-Grasp** (1 finger inside hollow cavity, 1 outside rim wall) |
| 2 | `ycbv_id05_s050_t00` | **YCB-V** | Solid Object (Yellow Mustard Bottle) | `0.5298` | `9` | `0.3 0.001 0.0001` | Scenario 2 — **Angled Waist Pick & Place** (upright 180 mm tall bottle) |
| 3 | `hb_id09_s003_t01` | **Unseen HB** | Unseen Object (Cobalt-Blue Tool) | `0.3629` | `19` | `0.3 0.001 0.0001` | Scenario 3 — **Overhang-Aware CoM-Vicinity Pick & Place** |
| 4 | `hb_id12_s005_t06` | **Unseen HB** | Unseen Object (Hand Tool) | `0.4198` | `8` | `0.3 0.001 0.0001` | Scenario 4 — **Principal-Axis CoM Pick & Place** |
| 5 | `ycbv_id08_s058_t01` | **YCB-V** | Solid Object (Jell-O Gelatin Box) | `0.1002` | `14` | `0.3 0.001 0.0001` | Scenario 5 — **Grasped Payload** dropped into unseen TYO-L open container |
| 6 | `tyol_id19_s019_t00` | **Unseen TYO-L** | **3/3 Dual-Engine Open Container** (Ceramic Mug) | `1.6725` | `48` | `0.35 0.001 0.0001` | Scenario 5 — **Receiving Open Container** (101.8 mm inner cavity diameter, 154 mm deep) |

---

## 3. 100% Real-Physics Contact Telemetry (Verified from `grasp_telemetry.json`)

Every trial satisfies **all** real-physics Iron Law criteria with zero welds, zero mocap/kinematic attachments, zero teleporting, zero friction overrides (`priority="1"` on frozen CoACD hulls enforces exact frozen $\mu = 0.30$), and gravity `(0, 0, -9.81)` active throughout:

- **Bilateral finger normal force during mid-air hold:** `16.33 N – 27.29 N` minimum on **both** left and right fingers (`>> 0.5 N` threshold) across **170 / 170** (`100%`) hold steps.
- **Airborne zero-table-contact verification:** **0 / 170** table contacts during mid-air hold across all 5 scenarios.
- **Vertical lift height:** `12.31 cm – 26.78 cm` (`>= 10.0 cm` threshold).
- **Lateral transport displacement:** `24.59 cm – 29.71 cm` (`>= 15.0 cm` threshold).
- **Airborne slip during hold & transport:** `0.1 mm – 0.8 mm` (sub-millimeter zero-slip friction lock).
- **Post-release stability (1.1 s settle):** `0.00000 – 0.00032 m/s` final linear speed (`< 0.02 m/s`).
- **Cross-dataset container insertion verification (Scenario 5):** `inside_container_verified = True` (YCB-V Jell-O box CoM settled squarely inside the unseen TYO-L ceramic mug's concave CoACD cavity, below rim Z and above cavity floor Z, at `0.00002 m/s`).

| Scenario | Asset(s) | Dataset | Task Type | Auto Grasp Width | Max Lift $z$ | Lateral Shift | Min Bilateral $F_n$ (Hold) | Min Bilateral $F_n$ (Transp.) | L/R Contact Steps | Table Contacts (Hold) | Airborne Slip | Final Speed | Container Verified | Result |
| :--- | :--- | :--- | :--- | --: | --: | --: | --: | --: | :-: | :-: | --: | --: | :-: | :-: |
| `ycbv_mug_rim_grasp` | `ycbv_id14_s048_t00` | YCB-V | `pick_and_place` (Rim) | `7.41 mm` | `14.38 cm` | `27.64 cm` | `16.33 N` | `16.23 N` | `170/170` | `0` | `0.2 mm` | `0.00000 m/s` | N/A | **PASS** |
| `ycbv_mustard_pick_place` | `ycbv_id05_s050_t00` | YCB-V | `pick_and_place` (Side) | `57.67 mm` | `14.27 cm` | `28.08 cm` | `27.29 N` | `26.91 N` | `170/170` | `0` | `0.1 mm` | `0.00000 m/s` | N/A | **PASS** |
| `hb_cobalt_tool_pick_place` | `hb_id09_s003_t01` | HomebrewedDB | `pick_and_place` (Top) | `18.69 mm` | `12.31 cm` | `24.59 cm` | `17.57 N` | `17.50 N` | `170/170` | `0` | `0.8 mm` | `0.00022 m/s` | N/A | **PASS** |
| `hb_handtool_pick_place` | `hb_id12_s005_t06` | HomebrewedDB | `pick_and_place` (Top) | `28.08 mm` | `13.90 cm` | `27.79 cm` | `20.90 N` | `20.85 N` | `170/170` | `0` | `0.2 mm` | `0.00032 m/s` | N/A | **PASS** |
| `ycbv_jello_into_tyol_mug` | `ycbv_id08_s058_t01` → `tyol_id19_s019_t00` | YCB-V + TYO-L | `pick_and_drop_into_container` | `30.50 mm` | `26.78 cm` | `29.71 cm` | `17.10 N` | `17.05 N` | `170/170` | `0` | `0.3 mm` | `0.00002 m/s` | **True** | **PASS** |

---

## 4. Verified 1080p Studio Videos (`ffprobe` + Visual Keyframe QA)

All 6 H.264 MP4 deliverables were streamed directly to `ffmpeg` (`libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart`, zero intermediate frame dumps), verified via `ffprobe`, and visually audited across saved keyframe JPGs (`keyframes/*_01_grasp.jpg`, `*_02_lifted.jpg`, `*_03_placed.jpg`):

| Deliverable | Path | Codec / PixFmt | Resolution | FPS | Duration | Frames | Size |
| :--- | :--- | :--- | :-: | :-: | --: | --: | --: |
| **Combined Highlight Reel** | `franka_real2sim_closed_loop_highlight.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `49.20 s` | `1476` | `9.50 MB` |
| Scenario 1 Clip | `videos/franka_ycbv_mug_rim_grasp.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `9.37 s` | `281` | `1.93 MB` |
| Scenario 2 Clip | `videos/franka_ycbv_mustard_pick_place.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `9.23 s` | `277` | `2.03 MB` |
| Scenario 3 Clip | `videos/franka_hb_cobalt_tool_pick_place.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `9.37 s` | `281` | `2.06 MB` |
| Scenario 4 Clip | `videos/franka_hb_handtool_pick_place.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `9.37 s` | `281` | `1.99 MB` |
| Scenario 5 Clip | `videos/franka_ycbv_jello_into_tyol_mug.mp4` | `h264 / yuv420p` | `1920x1080` | `30` | `9.37 s` | `281` | `1.87 MB` |

**Visual QA Highlights:**
- Architectural matte-slate studio tabletop with 3-point lighting, crisp real-time contact shadows, zero Z-fighting on pick/place pads, dynamic live-tracking close-up PiP window, and broadcast HUD showing live phase, lift height $z$, lateral shift, left/right finger normal forces, bilateral grip lock, and `REAL PHYSICS CONTACT · PASS` badge.
- Confirmed visually across keyframes: Panda inner finger enters `ycbv_id14_s048_t00`'s concave CoACD cavity cleanly during rim-grasp; yellow French's Mustard bottle stays strictly vertical in mid-air and stands upright on target bullseye; vivid cobalt-blue HB tool and dark HB hand tool lift cleanly and rest stably on target; readable red/white YCB-V "JELL-O" box clears `tyol_id19_s019_t00`'s 16.5 cm rim and rests visibly inside the unseen TYO-L ceramic mug's concave cavity.

---

## 5. Disk Usage & Reproducibility

- **Total Directory Size (`2C_franka_grasp/`):** `79.3 MB` (well within `< 350 MB` limit): `robot/` `35.77 MB`, `staged_assets/` `19.70 MB`, `videos/` `9.88 MB`, highlight reel `9.50 MB`, `keyframes/` `3.33 MB`, `scenes/` `0.97 MB`, scripts & telemetry `0.08 MB`.
- **Reproduce End-to-End:**
  ```powershell
  [LOCAL_PATH] [LOCAL_PATH]
  [LOCAL_PATH] [LOCAL_PATH] --render
  ```
