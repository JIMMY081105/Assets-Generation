# Phase 7 Renderer Readiness

Status: SUCCESS

- GPU actually selected: NVIDIA GeForce RTX 4060 Laptop GPU/PCIe/SSE2.
- MSAA: 8 samples; PCF shadow map: 2048 square.
- Full subprocess CLI, including Python startup: 4.526579600002151 seconds (required < 5 seconds).
- UV orientation: asymmetric fiducial/text comparison against upright, mirrored, flipped and rotated controls; see `selftest_evidence/test_results.json`.
- Embedded vs external maps, independent roughness/metallic effects, unknown physics, supported layouts, sanitization and write boundary checked.
- Synthetic sugar-box fixture is not a real Phase 7 result. No physics simulations were run.
- Temporary pipeline outputs removed: True.

## Usage

Run with the authorized local Python executable, with `-B`, from this directory:

```text
build_phase7_comparison.py --p6a-dir p6a_baseline --p7-dir ../remote_mirror/runs/phase7_10obj --rsi-memory ../rsi/experience_memory.json --out-dir output_pack --zip-out Phase7_10Obj_RSI_Comparison.zip
```

Add `--allow-partial` for missing-input previews; optionally `--assets ycbv_id03_s049_t01` for a single-object test. Full mode requires all ten complete input sets. Output paths outside comparison (including Downloads) are rejected by the explicit write boundary.

Materials support base color, metallic and roughness (including packed glTF G/B channels), material factors, multi-primitive scene transforms and vertex colors. Ambient illumination is an approximation; transmission, normal maps, alpha blending and texture-transform extensions are not implemented.

The glTF importer converts top-origin V to bottom-origin V. PIL rows are flipped exactly once during upload. Front and front+145-degree cameras are shared without phase-specific geometry rescaling; inputs must already share the stated Z-up canonical frame.

Local reference code examined: `renderer_gl.py` (camera, MSAA, shadow and GPU resource handling) and `build_inspection_pack.py` (layout, metrics, front azimuth). Installed trimesh glTF import/export UV code and RSI trace/visual gate schemas were also examined.

GPU selection uses process-local NVIDIA driver initialization before WGL; the renderer rejects any GL_RENDERER other than RTX 4060. NVIDIA's [Optimus rendering policy](https://developer.download.nvidia.com/devzone/devcenter/gamegraphics/files/OptimusRenderingPolicies.pdf) describes driver/library selection mechanisms; actual selection is checked, not presumed.

## Current ten-object delivery

All ten Phase 6A inputs were loaded in locked priority order. The supplied Phase 7 mirror is currently empty. `output_pack` and `Phase7_10Obj_RSI_Comparison.zip` are therefore explicitly PARTIAL previews, with no invented Phase 7 metrics. The ZIP contains 10 plates, one 2000px overview, the summary and sanitized experience memory (13 members), totaling 2948428 bytes. Exact ZIP/file equality, all image widths, roster order, missing-result semantics and JSON sanitization passed.

ZIP quality fallback (92 to 88) and rejection after a forced oversized result were tested using lower test-only limits. UV-seam topology welding, scene node transforms and strict missing-input rejection also passed. See `selftest_evidence/final_pack_verification.json`.

Visual inspection confirmed that FRONT TOP 123 and TOP / RIGHT are upright and unmirrored; the comparison plate and ten-row overview were also visually examined.

Archive note: `ARCHIVE_PENDING.md` records the work locally. The monthly F-drive annotation was NOT EXECUTED because the current task explicitly permits writes only inside comparison.
