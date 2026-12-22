# Track 1 completion report

UTC: 2026-12-22T17:12:49.034787+00:00

Status: SUCCESS for local implementation, historical distillation, CPU rendering and offline tests. Real VLM checkpoint inference and actual reconstruction/dual-engine execution: UNVERIFIED (not run in this local-only track).

## Delivered

All five requested Python modules, two initialized JSON files, shared serialization utilities, explicit safety/runtime configuration, README integration contracts, and validation artifacts are in this directory. No SSH, remote jobs or GPU workloads were run. No protected pipeline module was edited.

## Historical first failures

Read 4918 requested historical artifacts across 15 runs. 300 locked evaluations, 140 first failures, 898 candidate/run diagnostic instances. All results/scored/breakdown cross-checks agree.

Each row has 20 locked evaluations. T=topology, S=scale/pose, C=CoACD/cavity, M=MuJoCo rest, P=PhysX rest, D=drop.

| Phase/dataset | Failures | L0 | T | S | C | L2 | M | P | D |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phase4/ycbv | 7 | 2 | 0 | 0 | 1 | 0 | 1 | 3 | 0 |
| phase4/tyol | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| phase4/hb | 13 | 10 | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| phase5a/ycbv | 6 | 1 | 1 | 0 | 1 | 0 | 0 | 3 | 0 |
| phase5a/tyol | 12 | 2 | 0 | 0 | 5 | 0 | 0 | 2 | 3 |
| phase5a/hb | 9 | 2 | 1 | 2 | 0 | 1 | 3 | 0 | 0 |
| phase5b/ycbv | 7 | 1 | 1 | 0 | 2 | 0 | 0 | 3 | 0 |
| phase5b/tyol | 11 | 2 | 0 | 0 | 5 | 0 | 0 | 2 | 2 |
| phase5b/hb | 9 | 2 | 1 | 2 | 0 | 1 | 3 | 0 | 0 |
| phase6a/ycbv | 7 | 1 | 0 | 0 | 2 | 0 | 1 | 2 | 1 |
| phase6a/tyol | 10 | 2 | 0 | 0 | 4 | 0 | 1 | 1 | 2 |
| phase6a/hb | 6 | 2 | 1 | 0 | 0 | 0 | 3 | 0 | 0 |
| phase6ab/ycbv | 7 | 1 | 0 | 0 | 2 | 0 | 1 | 2 | 1 |
| phase6ab/tyol | 10 | 2 | 0 | 0 | 4 | 0 | 1 | 1 | 2 |
| phase6ab/hb | 6 | 2 | 1 | 0 | 0 | 0 | 3 | 0 | 0 |
| **Total** | **140** | 52 | 7 | 5 | 26 | 2 | 18 | 19 | 11 |

## Diagnostic taxonomy and rules

Counts are unique candidate/run memberships within each cluster. Clusters overlap; observations repeated across phases are not new independent objects. They include candidates outside the locked evaluation set. Per-phase/dataset distributions and aggregate source-content hashes are in historical_failure_evidence.json.

| Cluster | Observed instances |
|---|---:|
| appearance_vertex_color_blur | 0 |
| aspect_collapse_or_topology_genus | 143 |
| cavity_visibility_boundary | 485 |
| drop_clearance_or_rim_failure | 12 |
| rest_base_instability | 174 |
| scale_depth_underfit | 92 |
| view_occlusion_or_border_truncation | 29 |

| Rule | Support | Initial confidence |
|---|---:|---:|
| R01_border_truncation_view_switch | 29 | 0.5 |
| R02_geometry_collapse_or_topology_retry | 143 | 0.5 |
| R03_texture_fidelity_or_blur_retry | 0 | 0.0 |
| R04_cavity_visibility_boundary_guard | 485 | 0.5 |
| R05_rest_instability_geometry_retry | 174 | 0.5 |
| R06_container_drop_clearance_retry | 12 | 0.5 |

All six rules have zero online attempts, zero verified wins and empty verified episode lists. Mock wins were committed only to temporary memory copies. R03 remains an unsupported proposal: no appearance measurements were available. Rest failures are not proof of warped-base causation; scale enlargements are sensor-depth observations, not known ground-truth errors. Phase 6 local snapshots contain no l0.json or triposg.json; missing data are explicit, never imputed.

## Verification

- 27 tests passed, zero failures/errors, 16.13 seconds total in the prescribed local Python environment.
- Covered deterministic history reproduction, strict redline audit with negative controls, UV bilinear orientation, text contrast, external texture loading, z-buffer occlusion, mask frame indexing, strict VLM JSON, model-cache/fallback test double and seed/greedy/non-thinking settings.
- Cases A/B/C, upstream geometry/rest retries, actual CPU renderer + mock gate + loop integration, exact round selection, exceptions, frozen-policy rejection, atomic replace failure, concurrent commits and episode idempotence passed.
- R03/R06 decline retrieval when measured sharpness/opening visibility is missing; no substitute score is invented.
- Standalone --mock-vlm CLI passed and emitted visual_gate.json.
- Initial external-texture regression failed because a generated default texture masked the external image. The loader was corrected and the regression passes.

| Rendering measurement | Faces | Seconds |
|---|---:|---:|
| Real read-only historical PLY | 37974 | 1.311 |
| CPU benchmark | 30000 | 1.057 |
| Embedded UV GLB plus reference composite | 12 | 1.487 |

Timings include loading and PNG output; Python interpreter startup is excluded. The 30,000-face benchmark meets 2.5 s, both required real/UV tests meet 3 s. Rendered images were inspected visually: UV text is upright and readable, and the real four-view sheet is nonempty. No EGL, X11, OpenGL or CUDA renderer was used.

The specifically supplied demonstration asset path was absent. A real Phase 5B PLY was selected deterministically from the configured read-only historical source glob instead; its hash was unchanged after rendering:
`510403f625ab1a95a602c72c0e501762f0f80f8fa1491b4d24e0c5e0582fe66f`

Artifacts: [UV sheet](validation/uv_render/render_4view.png), [reference composite](validation/uv_render/vlm_gate_sheet.png), [real sheet](validation/real_render/render_4view.png), [test measurements](validation/test_results.json), [mock trace](validation/case_b_trace.json).

## Integration limits and handoff

The engine provides the requested callback boundary and executes the visual gate before downstream physics. Actual reconstruction and frozen simulator adapters must supply results bound to each round; this task does not claim that a mock pass is real physical verification. Main memory remains pristine. See README.md for exact callback signatures, L0 telemetry and frame semantics, unavailable-data behavior, frozen policy and write-back accounting.

The local VLM backend follows the [official Qwen non-thinking template setting](https://huggingface.co/Qwen/Qwen3.5-9B); backend contract tests used a test double, not model weights. Linux behavior is designed without graphics dependencies but was not executed on Linux in this track.

## Interaction archive

Archive append was not executed: the F: drive and its annotate script were unavailable. The local archive_summary.md records the work for later authorized import. No monthly archive is claimed to have been written.
