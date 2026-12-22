"""Resident image-to-PBR adapter. Model output is validated, never synthesized."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(os.environ.get("P7_ROOT", "./workspace/phase7")).resolve()


def configure():
    paths = {"TMPDIR": "tmp", "TEMP": "tmp", "TMP": "tmp", "HF_HOME": "cache/hf",
             "TORCH_HOME": "cache/torch", "PIP_CACHE_DIR": "cache/pip", "XDG_CACHE_HOME": "cache/xdg",
             "CONDA_PKGS_DIRS": "cache/conda", "CUDA_CACHE_PATH": "cache/cuda",
             "TORCH_EXTENSIONS_DIR": "cache/torch_extensions", "U2NET_HOME": "cache/rembg",
             "HOME": "home", "XDG_CONFIG_HOME": "home/config", "XDG_DATA_HOME": "home/data",
             "XDG_STATE_HOME": "home/state"}
    for name, suffix in paths.items():
        path = ROOT / suffix
        path.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(path)
    os.environ.update(HF_ENDPOINT="https://huggingface.co", MAX_JOBS="4",
                      PIP_INDEX_URL="https://pypi.org/simple",
                      PIP_TRUSTED_HOST="pypi.org", PYTHONDONTWRITEBYTECODE="1",
                      HF_HUB_DISABLE_XET="1")
    os.environ.setdefault("ATTN_BACKEND", "xformers")
    os.environ.setdefault("SPARSE_ATTN_BACKEND", "xformers")


def gpu_guard(resident=False):
    rows = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.free", "--format=csv,noheader,nounits"], text=True).strip().splitlines()
    if len(rows) != 1 or "A100" not in rows[0] or int(rows[0].rsplit(",", 1)[1]) < 30 * 1024:
        raise RuntimeError("A100 guard: require one A100 with >=30 GiB free")
    active = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader,nounits"], text=True)
    pids = [int(x.strip()) for x in active.splitlines() if x.strip().isdigit()]
    own_pids = {os.getpid()}
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("NSpid:"):
            own_pids.update(map(int, line.split()[1:]))
    if any(pid not in own_pids or not resident for pid in pids):
        raise RuntimeError("A100 guard: another GPU process is active")
    return rows[0]


def topology_diagnostic(mesh):
    """Apply the same dominant-shell validity checks used by final extraction."""
    import numpy as np
    import trimesh
    geom = trimesh.Trimesh(mesh.vertices.copy(), mesh.faces.copy(), process=True, validate=True)
    parts = geom.split(only_watertight=False)
    dominant = max(parts, key=lambda x: len(x.faces)) if len(parts) else geom
    fraction = len(dominant.faces) / max(1, len(geom.faces))
    dominant.fix_normals(multibody=False)
    if not dominant.is_watertight:
        trimesh.repair.fill_holes(dominant)
    counts = np.bincount(dominant.edges_unique_inverse)
    return dict(valid=bool(fraction >= .85 and dominant.is_volume and dominant.is_watertight),
                dominant_fraction=fraction, watertight=bool(dominant.is_watertight),
                is_volume=bool(dominant.is_volume), boundary_edges=int((counts == 1).sum()),
                nonmanifold_edges=int((counts > 2).sum()))


def simplify_checked(mesh, target):
    import numpy as np
    import trimesh
    import fast_simplification
    if len(mesh.faces) <= target:
        return mesh, dict(method='none', result=topology_diagnostic(mesh))
    vertices, faces = fast_simplification.simplify(
        np.asarray(mesh.vertices), np.asarray(mesh.faces), target_count=target)
    candidate = trimesh.Trimesh(vertices, faces, process=True)
    diagnostic = topology_diagnostic(candidate)
    if diagnostic['valid']:
        return candidate, dict(method='fast_simplification', result=diagnostic)
    # Edge collapse without topology preservation can create nonmanifold edges.
    # Retry the same original geometry with an explicit topology-preserving filter.
    import pymeshlab
    ms = pymeshlab.MeshSet()
    ms.add_mesh(pymeshlab.Mesh(vertex_matrix=np.asarray(mesh.vertices),
                              face_matrix=np.asarray(mesh.faces, dtype=np.int32)))
    ms.meshing_decimation_quadric_edge_collapse(targetfacenum=target, preservetopology=True,
        preserveboundary=True, preservenormal=True, autoclean=True)
    current = ms.current_mesh()
    candidate = trimesh.Trimesh(current.vertex_matrix(), current.face_matrix(), process=True, validate=True)
    result = topology_diagnostic(candidate)
    if not result['valid']:
        raise ValueError('topology-preserving simplification failed unchanged geometry validity checks')
    return candidate, dict(method='topology_preserving_quadric_fallback',
                           rejected_fast_candidate=diagnostic, result=result)


class Engine:
    def __init__(self, engine, shape_required=True):
        import torch
        self.torch, self.name = torch, engine
        self.load_s = time.monotonic()
        if engine == "trellis2":
            self.repo = "microsoft/TRELLIS.2-4B"
            sys.path.insert(0, str(ROOT / "repos/TRELLIS.2"))
            from trellis2.pipelines import Trellis2ImageTo3DPipeline
            self.pipe = Trellis2ImageTo3DPipeline.from_pretrained(self.repo)
            self.pipe.cuda()
        else:
            self.repo = "tencent/Hunyuan3D-2.1"
            self.directory = ROOT / "repos/Hunyuan3D-2.1"
            sys.path[:0] = [str(self.directory / "hy3dshape"), str(self.directory / "hy3dpaint")]
            import torchvision.transforms.functional as functional
            sys.modules.setdefault("torchvision.transforms.functional_tensor", functional)
            from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline
            from textureGenPipeline import Hunyuan3DPaintPipeline, Hunyuan3DPaintConfig
            self.pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(self.repo) if shape_required else None
            conf = Hunyuan3DPaintConfig(6, 512)
            conf.realesrgan_ckpt_path = str(self.directory / "hy3dpaint/ckpt/RealESRGAN_x4plus.pth")
            conf.multiview_cfg_path = str(self.directory / "hy3dpaint/cfgs/hunyuan-paint-pbr.yaml")
            conf.custom_pipeline = str(self.directory / "hy3dpaint/hunyuanpaintpbr")
            self.paint = Hunyuan3DPaintPipeline(conf)
        self.load_s = time.monotonic() - self.load_s

    def generate(self, image, out, seed, size, target, resume_shape=None):
        from PIL import Image
        import numpy as np
        import trimesh
        torch = self.torch
        image = Image.open(image)
        image.load()
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA")
        torch.manual_seed(seed)
        np.random.seed(seed)
        if self.name == "trellis2":
            if resume_shape:
                raise ValueError('Saved Hunyuan shape recovery is not a TRELLIS request')
            import o_voxel
            # Upstream consumes genuine alpha directly, premultiplying its masked RGB.
            result = self.pipe.run(image, seed=seed)[0]
            result.simplify(16777216)
            mesh = o_voxel.postprocess.to_glb(vertices=result.vertices, faces=result.faces,
                attr_volume=result.attrs, coords=result.coords, attr_layout=result.layout,
                voxel_size=result.voxel_size, aabb=[[-.5, -.5, -.5], [.5, .5, .5]],
                decimation_target=target, texture_size=size, remesh=True,
                remesh_band=1, remesh_project=0, verbose=True)
            mesh.export(out / "mesh_pbr.glb")
        else:
            if image.mode != "RGBA" or np.all(np.asarray(image)[..., 3] == 255):
                raise ValueError("A genuine L0 alpha mask is required; background inference is disabled")
            image.save(out / "masked_input.png")
            if resume_shape:
                source = Path(resume_shape).resolve()
                if not source.is_relative_to(ROOT.resolve()) or source.name != 'shape_raw.glb':
                    raise ValueError('Recovery requires an existing Phase 7 raw shape')
                previous = Image.open(source.parent / 'masked_input.png')
                if previous.mode != image.mode or not np.array_equal(np.asarray(previous), np.asarray(image)):
                    raise ValueError('Saved shape conditioning image mismatch')
                command = json.loads((source.parent.parent / 'logs/reconstruct.state.json').read_text())['command']
                if int(command[command.index('--seed') + 1]) != seed:
                    raise ValueError('Saved shape seed mismatch')
                mesh = trimesh.load(source, force='mesh', process=False)
                (out / 'shape_recovery.json').write_text(json.dumps(dict(
                    source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    seed=seed, new_shape_inference=False), indent=2))
            else:
                mesh = self.pipe(image=image, generator=torch.Generator(device="cuda").manual_seed(seed))[0]
            mesh.export(out / "shape_raw.glb")
            mesh, simplification = simplify_checked(mesh, target)
            (out / 'simplification.json').write_text(json.dumps(simplification, indent=2))
            mesh.export(out / "shape.glb")
            # Upstream save_mesh(..., downsample=True) halves the baked atlas.
            # Bake at twice the requested size so the saved maps are native size.
            self.paint.config.texture_size = size * 2
            self.paint.render.set_default_texture_resolution(size * 2)
            self.paint.models["multiview_model"].seed = seed
            white = Image.new("RGBA", image.size, (255, 255, 255, 255))
            white.alpha_composite(image)
            white.convert("RGB").save(out / "paint_input.png")
            old = Path.cwd()
            try:
                os.chdir(self.directory)
                self.paint(mesh_path=str(out / "shape.glb"), image_path=str(out / "paint_input.png"),
                           output_mesh_path=str(out / "mesh_pbr.obj"), use_remesh=False)
            finally:
                os.chdir(old)


def extract(out, texture_size):
    import numpy as np
    import trimesh
    from PIL import Image
    from real2sim.stages.pbr_export import load_mesh, check_uv, check_textures, material
    mesh = load_mesh(out / "mesh_pbr.glb")
    uv = check_uv(mesh)
    mat = mesh.visual.material
    if getattr(mat, "baseColorTexture", None) is None or getattr(mat, "metallicRoughnessTexture", None) is None:
        raise ValueError("engine did not generate full PBR maps")
    color = mat.baseColorTexture.convert("RGB")
    orm = np.asarray(mat.metallicRoughnessTexture.convert("RGB"))
    if min(color.size) < texture_size or min(orm.shape[:2]) < texture_size:
        raise ValueError("engine texture resolution below requested size; upscaling is not validation")
    factor = getattr(mat, "baseColorFactor", None)
    if factor is not None:
        f = np.asarray(factor)[:3].astype(float)
        if f.max() > 1:
            f /= 255
        # Factors apply to linear RGB, while image texels are sRGB.
        srgb = np.asarray(color, float) / 255.
        lin = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055)**2.4) * f
        srgb = np.where(lin <= .0031308, lin * 12.92, 1.055 * lin**(1/2.4) - .055)
        color = Image.fromarray(np.uint8(np.clip(srgb * 255, 0, 255)))
    textures = out / "textures"
    textures.mkdir(exist_ok=True)
    color.save(textures / "base_color.png")
    for name, channel, attr in (("roughness", 1, "roughnessFactor"), ("metallic", 2, "metallicFactor")):
        scalar = getattr(mat, attr, None)
        factor = 1. if scalar is None else float(scalar)
        Image.fromarray(np.uint8(np.clip(orm[..., channel].astype(float) * factor, 0, 255))).save(textures / (name + ".png"))
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=material(textures))
    mesh.export(out / "mesh_pbr.glb")
    geom = trimesh.Trimesh(mesh.vertices.copy(), mesh.faces.copy(), process=True, validate=True)
    parts = geom.split(only_watertight=False)
    if len(parts) > 1:
        dominant = max(parts, key=lambda x: len(x.faces))
        if len(dominant.faces) / len(geom.faces) < .85:
            raise ValueError("no dominant geometry shell")
        geom = dominant
    geom.fix_normals(multibody=False)
    if not geom.is_watertight:
        trimesh.repair.fill_holes(geom)
    if not geom.is_volume or not geom.is_watertight:
        raise ValueError("engine geometry is not cleanly repairable")
    if np.max(np.abs(geom.bounds - mesh.bounds)) > 1e-5:
        raise ValueError("geometry cleanup changed PBR frame/bounds")
    geom.export(out / "mesh_geom.glb")
    specs = check_textures(textures)
    return mesh, geom, specs


def reconstruct(engine, request):
    import numpy as np
    from real2sim.stages.pbr_export import digest
    out = Path(request["out_dir"]).resolve()
    if not out.is_relative_to(ROOT.resolve()):
        raise ValueError("output must stay inside P7_ROOT")
    size = int(request.get("texture_size", 1024))
    target, seed = int(request.get("decimate_target", 40000)), int(request["seed"])
    if size < 1024 or target < 1000:
        raise ValueError("texture_size >=1024 and decimate_target >=1000 required")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "reconstruct_meta.json").exists():
        raise FileExistsError("completed output exists; select a new output directory")
    gpu_guard(resident=True)
    torch = engine.torch
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    with torch.inference_mode():
        engine.generate(request["image"], out, seed, size, target, request.get('resume_shape'))
    torch.cuda.synchronize()
    mesh, geom, specs = extract(out, size)
    rec = dict(engine="TRELLIS.2-4B" if engine.name == "trellis2" else "Hunyuan3D-2.1",
               model_repo=engine.repo, seed=seed, elapsed_s=time.monotonic()-start,
               model_load_s=engine.load_s, peak_vram_mib=torch.cuda.max_memory_allocated()/2**20,
               vertices=len(mesh.vertices), faces=len(mesh.faces), watertight=bool(geom.is_watertight),
               has_uv=True, texture_res=specs["base_color"]["size"],
               textures_extracted=list(specs), texture_specs=specs,
               output_sha256={n:digest(out/n) for n in ("mesh_pbr.glb", "mesh_geom.glb")},
               input_sha256=digest(request["image"]))
    for key in ('simplification', 'shape_recovery'):
        path = out / (key + '.json')
        if path.exists(): rec[key] = json.loads(path.read_text())
    (out / "reconstruct_meta.json").write_text(json.dumps(rec, indent=2, allow_nan=False))
    return rec


@contextlib.contextmanager
def logs_to_stderr():
    sys.stdout.flush()
    backup = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(backup, 1)
        os.close(backup)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image")
    parser.add_argument("--out_dir")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--texture_size", type=int, default=1024)
    parser.add_argument("--decimate_target", type=int, default=40000)
    parser.add_argument("--resume-shape", help="Reuse a verified same-image, same-seed raw shape after a technical failure")
    parser.add_argument("--engine", choices=["trellis2", "hunyuan3d21"], default=os.environ.get("P7_PBR_ENGINE", "hunyuan3d21"))
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    if not args.serve and not (args.image and args.out_dir):
        parser.error("--image and --out_dir are required without --serve")
    if args.resume_shape and args.serve:
        parser.error('Raw shape recovery is a single-request operation')
    configure()
    # Held for the lifetime of the resident model, including model loading.
    import fcntl
    lock = open(ROOT / "tmp/pbr_gpu.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with logs_to_stderr():
        gpu_guard()
        engine = Engine(args.engine, shape_required=not bool(args.resume_shape))
    if args.serve:
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                req = json.loads(line)
                with logs_to_stderr():
                    result = reconstruct(engine, req)
                print(json.dumps({"ok": True, "result": result}), flush=True)
            except Exception as exc:
                print(json.dumps({"ok": False, "error": str(exc), "type": type(exc).__name__}), flush=True)
                if "out of memory" in str(exc).lower():
                    raise
    else:
        with logs_to_stderr():
            result = reconstruct(engine, vars(args))
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
