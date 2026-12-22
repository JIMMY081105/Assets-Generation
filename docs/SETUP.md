# Runtime and deployment contract

The repository contains the sanitized Phase 6AB implementation and a CPU-only
publication audit. It does not bundle model weights, datasets, generated assets,
robot models, or Isaac Sim. Python 3.11+ is required. Install `requirements.txt`
for geometry and report tooling; provision CUDA-compatible PyTorch and the
upstream model packages separately in their compatible environments.

| Variable | Default relative to repository | Purpose |
|---|---|---|
| `R2S_UPSTREAM_DIR` | `./checkpoints/upstream` | DA3, SAM, DINOv2 and TripoSG code/weights |
| `R2S_UPSTREAM_PYTHON` | upstream `da3_env/bin/python` for workers | Upstream model interpreter |
| `R2S_VLM_MODEL` | `./checkpoints/Qwen3.5-2B` | Local VLM checkpoint |
| `R2S_VLM_DEPS` | `./envs/vlm_lib` | Compatible Transformers dependencies |
| `R2S_ISAAC_PATH` | `./envs/isaacsim` | Licensed Isaac installation with `kit/`, `exts/`, `extscache/` |
| `R2S_ISAAC_PYTHON` | `./envs/isaacsim/bin/python` | Interpreter able to load Isaac/PhysX |
| `R2S_ISAAC_COMMAND_JSON` | unset | Optional JSON argv array for a custom Isaac launcher |
| `R2S_BASELINE_DIR` | `./results/baseline` | Optional offline mass-comparison baseline |

The single-video launcher resolves path variables before entering the output
workspace. If `R2S_ISAAC_COMMAND_JSON` is set, each executable/path argument is
the caller's responsibility. Existing public upstream layout expectations are
preserved: `sg-model`, `image_encoder_dinov2` beneath it, `sam`, `src`, `sg_lib`,
and the model paths referenced by `detect.py`. Models run offline; weights must
already be available. See [Depth Anything 3](https://github.com/ByteDance-Seed/Depth-Anything-3),
[SAM](https://github.com/facebookresearch/segment-anything),
[DINOv2](https://github.com/facebookresearch/dinov2), and
[TripoSG](https://github.com/VAST-AI-Research/TripoSG) for upstream setup/licensing.

Full inference uses Linux/POSIX process management (`fcntl`, passed file
descriptors, Bash), a CUDA GPU, and the preserved **cgroup v1** memory/cpuacct
monitor interface. A generic desktop or cgroup v2 host needs a separately tested
deployment adapter. Windows supports staging and reporting. The inherited
resource guards also require at least 14 GiB free GPU memory and 5 GiB free disk
at dispatch time. The scaffold has not been validated for full inference on a
new machine; requirements ranges are not a reproducible environment lock.

`configs/pipeline_default.yaml` documents both implemented settings and pending
Phase 7 contracts. It is not read as a runtime override by the preserved core.
The CLI copies `configs/runtime_template.json` into a fresh runtime manifest and
verifies the 27-file sanitized core lock before and after a run. That lock is
distinct from the historical Phase 5B lock. Core function/class ASTs were checked
against the supplied Phase 6AB source; deployment defaults and packaging changed.

## CPU staging and report commands

```bash
python src/run_single_video.py --video_mp4 ./examples/clip.mp4 --depth_png ./examples/depth.png --out_dir ../single_video_run --stage_only
python src/run_single_video.py --report_only ../completed_run --out_dir ../qc_report
```

Use aligned frame-0 depth as uint16 PNG with `--depth_scale_mm` (default 1.0).
Eleven equidistant frames are required by the core. Outputs must be outside this
source repository. Reports contain input locations and runtime environment
details; audit them separately before any publication.

## Attribution and scope

The project integrates upstream tracking, depth, segmentation, reconstruction,
convex decomposition and simulation libraries. Its evaluated changes concern
metric fitting, conservative cavity processing, structural mass inference and
verification. It does not claim ownership of those upstream algorithms.
Third-party code, weights and datasets retain their respective licenses.
Franka images show a simulated Panda from MuJoCo Menagerie (Apache-2.0);
the robot assets themselves are not redistributed here.
