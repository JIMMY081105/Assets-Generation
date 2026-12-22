# Phase 7 Track 1

Local, CPU-tested RSI components. No remote jobs or downstream threshold changes are made by these modules. Write destinations are restricted to the package RSI directory or the configured Phase 7 workspace RSI, visual-gate, batch and smoke directories.

## Commands

Run from the repository checkout:

```bash
python -B -m unittest tests.test_rsi_offline -v
python -B -m real2sim.rsi.distill_history --evidence real2sim/rsi/historical_failure_evidence.json --out-dir workspace/phase7/rsi/replayed
python -B -m real2sim.rsi.vlm_visual_gate mesh.glb --crop crop.png --out-dir workspace/phase7/visual_gate --mock-vlm
```

The public checkout verifies a supplied historical aggregate snapshot and reseeds
its rules. This is not a rerun of the underlying historical experiments. Raw
recomputation requires explicit `--base` and `--config` inputs containing
`history_sources`. The distiller refuses to replace memory with online attempts.
The tests retain 27 cases, use a real reconstruction fixture and a synthetic
30,000-face speed fixture, and remove their temporary render outputs.

## Integration contract

`RSIEngine.run_object_loop(context, reconstruct_fn, visual_gate_fn, downstream_physics_fn, max_rounds=2)` is the integration boundary. Callbacks are synchronous and receive distinct round directories:

```python
context = {
    "out_dir": "validation/new_episode",
    "l0_telemetry": {
        "primary_view_index": 7,
        "views": [
            {"view_index": 7, "quality": 0.9, "border_touch_ratio": 0.1},
            {"view_index": 19, "quality": 0.8, "border_touch_ratio": 0.0},
        ],
    },
}
# reconstruct_fn(context, strategy, round_dir) -> JSON-compatible artifact dict
# visual_gate_fn(artifacts, context, round_dir) -> evaluate(...) result
# downstream_physics_fn(artifacts, context, round_dir) -> physics dict below
```

The reconstruction adapter must apply `strategy.action_type` and its parameters: view index, deterministic seed, optional conditioning views, clean matte/padding and PBR regeneration. A plan is an instruction to this adapter; the engine does not install or invoke a reconstruction model. R02 falls back to available conditioning frames and seed 1 when a new eligible view is unavailable. With only one available frame this is a seed retry, not a claim of multi-view coverage.

The downstream adapter must invoke the frozen CoACD, PBR/export audit, MuJoCo and PhysX pipeline and return the actual engine artifacts, including per-engine `pass`, `rest`, and `drops`. Compact `mujoco_pass`/`physx_pass` booleans are also accepted for adapters and offline tests; strings and integers do not count as true. The adapter is responsible for binding those results to this round's reconstructed asset. The engine cannot independently establish that an arbitrary callback actually ran a simulator. No production reconstruction or simulator adapter has been run in this local-only task.

```json
{
  "mujoco": {"pass": true, "rest": {"pass": true}, "drops": []},
  "physx": {"pass": true, "rest": {"pass": true}, "drops": []},
  "open_vessel": false,
  "drop_pass_count": 0
}
```

For detected open geometry, supply `open_vessel: true`, all three drops per engine, and success counts. Rest failures take priority over drop retries. Absence of either engine pass is a failure to verify. Every round runs visual evaluation before downstream physics, including a visually catastrophic baseline. Exceptions are recorded and preserve any completed prior round. Final selection is a pointer to an immutable round directory; artifacts are never copied over the baseline. Ties keep Round 1.

The `frozen_policy` passed to adapters pins CoACD to `0.03 / 48 / 180 s / seed 0`, forbids forced hollowing and requires unchanged downstream/support-adjust gates. It is a contract, not evidence of external simulator execution. `no_free_space` and `no_accepted_recess` record a visibility boundary without inventing a cavity or triggering forced carving. Zero false-carve is maintained for this preservation action; the task does not estimate a system-wide false-carve rate against unavailable ground truth.

## L0 and visual inputs

`masks_path` in `l0_telemetry` supports historical `mask` plus `indices` arrays, or `masks`. Quality may come from the NPZ, aligned `indices`/`quality` arrays, or `views`. Frame indices are original image indices, not NPZ row positions. Border touch is foreground pixels on the image border divided by foreground pixels, with corners counted once. Empty masks are excluded from view retrieval. Views explicitly marked `occluded: true` are excluded; the module does not infer occlusion from identity. The normal L0 quality ranking is `quality * (1 - border_touch_ratio)`.

R03 and R06 require measured `sharpness` and `opening_visibility` scores respectively on candidate frames. Without these telemetry fields no corresponding retry plan is returned; the trace records that a retry was unavailable. They do not substitute another score or invent opening or sharpness measurements. Mask quality is a separate normalized `mask_quality` field or explicit `low_mask_quality` flag, not the historically unbounded combined quality score.

The renderer assumes Z-up geometry, uses orthographic viewpoints and directional diffuse shading, and preserves scene transforms. Embedded PBR base-color images, external `base_color.png`, and PLY vertex colors are supported. UV seams are welded only in a separate diagnostic mesh. UVs are sampled bilinearly with the image-row/UV vertical conversion tested numerically. It is not an environment-lit metallic/roughness renderer. No OpenGL/EGL/X11 or CUDA is required.

Production visual decisions combine strict VLM JSON with topology sanity checks. Extent ratios and texture Laplacian variance are measurements, not category-based production cutoffs. Explicit `--mock-vlm` alone uses synthetic aspect/texture thresholds. RGB crops with no mask or alpha return an unknown border ratio, not a fabricated zero.

Local model paths are in `runtime_config.json`; `RSI_VLM_MODEL` overrides the primary candidate. Only existing local checkpoints are loaded; there are no downloads. The resident model uses seed 0, greedy decoding and `enable_thinking=False`; a failing primary load/inference falls back to the configured smaller checkpoint. Invalid JSON or unavailable inference fails closed. See the [official Qwen model documentation](https://huggingface.co/Qwen/Qwen3.5-9B) for the non-thinking template setting. Local checkpoint compatibility and real VLM outputs remain unverified here; backend tests use a test double.

## Memory and evidence boundaries

`safety_policy.json` contains explicit audit vocabulary and input exclusions; `runtime_config.json` contains source locations and model paths. Neither supplies identity-specific decision rules. All Python modules and both required aggregate JSON files are scanned against the policy. Decision fields also reject historical dataset labels. Online modules consume only supplied reconstruction, L0 and physics telemetry; the historical reader is a separate offline CLI.

`RSIMemoryStore` validates before writing, uses a writer lock and flushed `.part` replacement, and rejects prohibited identifiers/category words throughout memory. Concurrent verified commits merge from the latest memory and duplicate episode IDs are idempotent. Only strictly improving dual-engine wins increment either online counter, as requested. Failed retry counts remain in traces, so memory confidence is explicitly **not** an unbiased success-rate estimate. Initial confidence is a neutral 0.5 for supported diagnostic rules and 0 for the unsupported texture proposal; committed confidence is `(wins + 1) / (committed attempts + 2)`.

Mock episodes are labeled and must use a separate memory copy; the engine refuses mock commits to the main initialized memory. All actual Phase 7 online counters and episode lists remain zero/empty after tests. A stale writer lock is not silently removed; recover it only after establishing that no writer is alive.

Historical stage totals are first failures on 20 locked evaluations per run. Diagnostic counts are unique candidate/run memberships across a larger candidate pool, may overlap, and are not causal explanations or independent new objects across phases. `geometry_out_of_scale` contributes to stage failure counts; accepted scale enlargement is separately counted as a diagnostic, not a proven ground-truth scale failure. Missing Phase 6 L0/reconstruction-attempt files and the absence of direct texture measurements are recorded in the evidence.
