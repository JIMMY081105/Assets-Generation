# Subagent 2B Delivery Report — Visual Evidence & Dual-Engine Video Rendering

> **Scope**: `[LOCAL_PATH]`\
> **Source Release**: `rcs-real2sim-assets-v2` (35 unique dual-engine verified assets across 60 locked BOP targets; 33 Phase 5B + 2 historical union: `ycbv_id01_s048_t02` [Phase 5A], `hb_id02_s002_t01` [Phase 4 Frozen])\
> **Compute**: 100% Local workstation hardware GPU (`ModernGL 5.12.0` OpenGL 3.3 Core, 8× MSAA, 2048×2048 PCF shadow maps) + local `ffmpeg 7.1` (`libx264`, `-crf 20`, `-pix_fmt yuv420p`)\
> **Iron Law Compliance**: `0` A100 GPU usage · `0` writes to frozen paths · `100%` authentic CSV rigid-body trajectory replay · `15.72 MB` total disk footprint (`< 350 MB` limit, `tmp/` cleaned, zero uncompressed frame dumps)

---

## 1. Deliverable 1 — 35-Asset Panorama Comparison Grids & Interactive Gallery

Every single one of the **35 verified assets** (`14 YCB-V + 12 HB + 9 TYO-L`) was SHA-256 matched (`35/35` exact match) between `[LOCAL_PATH]<folder>\visual.ply` and its corresponding read-only source artifact directory (`phase5b_{ycbv,hb,tyol}`, `phase5a_ycbv`, `gen_hb_p4`).

For each asset, a 3-panel triptych was rendered:
1. **RGB Input Crop**: original `vlm_input.png` from the source run.
2. **3D Visual Mesh**: smooth vertex-colored `visual.ply` rendered with 3-point studio lighting, adaptive dark-albedo visibility lift, soft PCF shadows on a studio floor, and 8× MSAA.
3. **CoACD Convex Hulls**: all `hulls/*.obj` rendered from the **exact same perspective camera matrix** as `visual.ply`, flat-shaded with a perceptually separated 24-color palette so convex decomposition boundaries are unmistakable.

Gold `3/3 DUAL-ENGINE CONTAINER` highlight borders and badges mark both cross-dataset container champions (`ycbv_id14_s048_t00` and `tyol_id19_s019_t00`). Summary banners and tables match frozen `WEDNESDAY_BATTLE_REPORT.md` figures exactly.

| Deliverable File | Dimensions | Size (MB) | Assets | SHA-256 |
|---|---:|---:|---:|---|
| `panorama_ycbv_14.png` | `2072 × 3300` | `2.046` | 14 YCB-V | `bec058cc5b628936302063c127e8ea298d0da4d8fe93ed71656fc5761b7fd90e` |
| `panorama_hb_12.png` | `2072 × 2868` | `1.441` | 12 HB | `ad73f47ab0d54c8a6178999cea50d00a3fabff23959d5473a83780ce49a0dd79` |
| `panorama_tyol_9.png` | `2072 × 2436` | `1.245` | 9 TYO-L (+ breakthrough card) | `ece23c27b452efac137a41cefff959dd9574614cccdced44da9612c4b68927ba` |
| `panorama_all_35_assets.png` | `3740 × 3072` | `2.930` | All 35 (+ 3-dataset ablation table) | `981d901b1e2fa2e8666fcc946442266bc133ef721decff2139b5cc440d6c93ee` |
| `gallery.html` + `thumbs/*.jpg` (35 files) | Responsive + `720 × 240` thumbs | `0.642` | Interactive filter / search / sort / lightbox | `606b3a5755282cd30986d9ec962c9da23cf0658ece57898fbe78a33b0b4aed89` |

---

## 2. Deliverable 2 — Dual-Engine 3/3 Container Drop-Test HD Videos (`1920×1080`, `30 fps`, H.264)

### Rendering & Broadcast Design
- **Side-by-Side Synchronization**: Left viewport replays **MuJoCo 4.2.0** (`dt = 0.25 ms`, `8,001` logged states from `drop_{0,1,2}.csv`); Right viewport replays **NVIDIA PhysX 5.1 / omni.physx CPU** (`dt = 1.0 ms`, `2,000` logged states from `physx_drop_{0,1,2}.csv`).
- **Sequential 3-Trial Verification**: `Trial 1: dx = 0 mm` → `Trial 2: dx = -10 mm` → `Trial 3: dx = +10 mm`, each replaying the exact `2.00 s` trajectory (`60` frames at `30 fps`) flanked by concise title/verdict holds and a final `3/3 DUAL-ENGINE PASS` banner.
- **Studio Camera + Live Cavity Cross-Section PiP**: Elevated 3/4 studio camera over a matte checkerboard table at `z = 0` with real-time PCF soft shadows and teal aperture rim ring, paired with an inset **Live Cavity Cross-Section** (fragment-shader clip plane at `y_local = cavity_center_y` with `z = 0 table` and `rim` guide lines) so viewers can watch the royal-blue `20 mm / 8 g` cube enter the aperture, hit the inner bottom wall, bounce inside the cavity, and settle with clear floor clearance above `z = 0` — even inside the 152 mm-deep unseen TYO-L ID 19 ceramic mug.
- **Streaming Pipeline**: Frames piped directly as raw RGB24 to `ffmpeg` (`libx264 -preset medium -crf 20 -pix_fmt yuv420p -movflags +faststart`) with zero intermediate PNG writes.

### `ffprobe` Stream Validation Summary

| Video File | Codec / Profile / PixFmt | Resolution @ FPS | Frames | Duration (s) | Size (MB) | SHA-256 |
|---|---|---|---:|---:|---:|---|
| `ycbv_id14_s048_t00_dual_engine_3of3.mp4` | `h264` / High / `yuv420p` | `1920×1080` @ `30/1` | `375` | `12.500` | `0.912` | `bc62da942a7e36ec855b0016f3f0afc6a7d4561643449422b0d630e0d5cb0f5c` |
| `tyol_id19_s019_t00_dual_engine_3of3.mp4` | `h264` / High / `yuv420p` | `1920×1080` @ `30/1` | `375` | `12.500` | `0.784` | `0ee275713013a2a01fa05d638aba1fde3dac8a5877d746c672417e596a8c3139` |
| `dual_engine_containers_highlight.mp4` | `h264` / High / `yuv420p` | `1920×1080` @ `30/1` | `942` | `31.400` | `1.994` | `cd6b2468817ca003163a2f1fec4cb30322279836431aac7849504261095fb361` |

---

## 3. Authentic Physics & CSV Pose Alignment Verification Proof

Rigid-body pose conventions were cross-verified directly against frozen `phase4_staging/src/sim.py` (MuJoCo) and `phase4_staging/src/kit.py` (PhysX):
- **World Frame**: Right-handed Z-up, meters, tabletop plane strictly at `z = 0`.
- **Quaternion Order**: Both `drop_{0,1,2}.csv` and `physx_drop_{0,1,2}.csv` log `(qw, qx, qy, qz)` body-to-world quaternions where `p_world = R(q) @ p_local + pos`.
- **Probe Cube**: `0.02 m` edge (`±0.01 m` half-extents), `0.008 kg` (`8 g`), released `0.05 m` above container rim at `(cavity_cx + dx, cavity_cy)`.
- **Quantitative Automated Cross-Check**: Before rendering, `render_drop_videos.py` transformed both container hull vertices and all 8 probe cube corners using `renderer_gl.quat_to_mat_wxyz` across 60 evenly spaced timestamps per trace (12 traces = 720 pose verifications) and asserted agreement against all 5 logged geometric columns (`object_min_z`, `cube_min_z_world`, `cube_min_z_local`, `cube_max_z_local`, `cube_max_radius_local`):

| Container | Engine | Trace | Offset `dx` | Logged Steps | First Hull Contact | Final Cube Gap Above `z=0` | Max Alignment Error (m) |
|---|---|---|---:|---:|---:|---:|---:|
| `ycbv_id14_s048_t00` | MuJoCo 4.2 | `drop_0.csv` | `0 mm` | `8,001` | `0.164 s` | `6.98 mm` | `2.78e-16 m` |
| `ycbv_id14_s048_t00` | MuJoCo 4.2 | `drop_1.csv` | `-10 mm` | `8,001` | `0.164 s` | `7.51 mm` | `2.78e-16 m` |
| `ycbv_id14_s048_t00` | MuJoCo 4.2 | `drop_2.csv` | `+10 mm` | `8,001` | `0.164 s` | `7.30 mm` | `3.05e-16 m` |
| `ycbv_id14_s048_t00` | PhysX 5.1 | `physx_drop_0.csv` | `0 mm` | `2,000` | `0.165 s` | `6.84 mm` | `2.79e-10 m` |
| `ycbv_id14_s048_t00` | PhysX 5.1 | `physx_drop_1.csv` | `-10 mm` | `2,000` | `0.165 s` | `7.47 mm` | `4.76e-11 m` |
| `ycbv_id14_s048_t00` | PhysX 5.1 | `physx_drop_2.csv` | `+10 mm` | `2,000` | `0.165 s` | `6.55 mm` | `1.18e-10 m` |
| `tyol_id19_s019_t00` | MuJoCo 4.2 | `drop_0.csv` | `0 mm` | `8,001` | `0.202 s` | `12.05 mm` | `2.78e-16 m` |
| `tyol_id19_s019_t00` | MuJoCo 4.2 | `drop_1.csv` | `-10 mm` | `8,001` | `0.203 s` | `11.57 mm` | `2.78e-16 m` |
| `tyol_id19_s019_t00` | MuJoCo 4.2 | `drop_2.csv` | `+10 mm` | `8,001` | `0.202 s` | `11.19 mm` | `2.78e-16 m` |
| `tyol_id19_s019_t00` | PhysX 5.1 | `physx_drop_0.csv` | `0 mm` | `2,000` | `0.203 s` | `11.70 mm` | `1.38e-10 m` |
| `tyol_id19_s019_t00` | PhysX 5.1 | `physx_drop_1.csv` | `-10 mm` | `2,000` | `0.203 s` | `11.50 mm` | `2.19e-10 m` |
| `tyol_id19_s019_t00` | PhysX 5.1 | `physx_drop_2.csv` | `+10 mm` | `2,000` | `0.203 s` | `11.21 mm` | `3.03e-10 m` |

*(MuJoCo matches to float64 machine epsilon `≤ 3.05e-16 m`; PhysX matches to float32 quaternion precision `≤ 3.03e-10 m`, i.e., `0.3 nm`.)*

---

## 4. Visual QA & Catch-and-Fix Audit Log

All 4 panorama PNGs and 12 video keyframes (`previews/*.jpg`) were directly inspected:
1. **Multi-Context WGL Viewport Bug (Caught in Prototype)**: Two simultaneous `moderngl` standalone contexts caused WGL viewport clipping; refactored `renderer_gl.py` to a single OpenGL context with multi-size FBO target caching (`_get_target(w, h)`).
2. **Windows Font Glyph Verification (Caught in Visual QA)**: `segoeuib.ttf` lacked `★`/`✓` glyphs (rendered `.notdef` boxes); verified glyph coverage programmatically and replaced with clean typography, then re-rendered all 4 panoramas and all 3 MP4s.
3. **Header & Timeline Overlap Fix (Caught in Visual QA)**: Shortened `tyol_id19_s019_t00` header subtitle and spaced timeline `0.00 s (Release)` / `Impact ~0.20 s` markers; visually re-verified zero overlaps across all final preview keyframes.

---

## 5. File Inventory & Disk Budget Audit

- **Total Directory Size**: **`15.72 MB`** (`< 350 MB` cap; `tmp/` deleted).
- **Reproducible Scripts**: `renderer_gl.py`, `build_panoramas.py`, `render_drop_videos.py`.
- **Machine-Readable Manifest**: `manifest_2b.json` & `alignment_proof.json`.
- **Inspection Keyframes**: `previews/` (12 compact JPGs covering start, mid-drop, settled, verdict, intro, and closing slates).
