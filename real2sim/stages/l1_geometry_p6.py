"""TripoSG (persistent) and no-hint multi-view alignment in camera 0."""
import gc
import hashlib
import itertools
import json
import os
from pathlib import Path
import time

import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import binary_erosion
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from real2sim.frozen_gates.b_orientation import camera_up, basis_from_mesh


UP = Path(os.environ.get("R2S_UPSTREAM_DIR",
          "./checkpoints/upstream"))
PIPE = RELEASE = None
CONFIG = dict(num_inference_steps=50, guidance_scale=7., dense_octree_depth=6,
              hierarchical_octree_depth=8, num_tokens=2048, use_flash_decoder=False)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, record):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(record, indent=2, allow_nan=False, default=lambda x: x.tolist()),
                   encoding="utf8")
    tmp.replace(path)


def load_sg():
    global PIPE, RELEASE
    if PIPE is None:
        import torch
        from triposg.pipelines.pipeline_triposg import TripoSGPipeline
        start = time.monotonic()
        w = UP / "sg-model"
        RELEASE = json.loads((w / "release.json").read_text(encoding="utf8"))
        for key, value in RELEASE["files"].items():
            if sha(w / key) != value:
                raise OSError("TripoSG weight mismatch: " + key)
        net = TripoSGPipeline.from_pretrained(
            str(w), torch_dtype=torch.float16, local_files_only=True,
            low_cpu_mem_usage=True, use_safetensors=True)
        net.set_progress_bar_config(disable=True)
        net = net.to("cuda:0")
        net.vae.embedder.register_forward_hook(
            lambda m, x, out: out.to(dtype=net.vae.decoder.proj_query.weight.dtype))
        PIPE = net
        print("Loaded TripoSG", torch.cuda.get_device_name(0), time.monotonic() - start, flush=True)
    return PIPE


def view_topology(mesh):
    from real2sim.frozen_gates.collision import components
    if mesh is None or len(mesh.faces)<=200 or not np.isfinite(mesh.vertices).all() or min(mesh.extents)<=0:
        raise ValueError("sg_invalid_mesh")
    largest,_ = components(mesh)
    part = mesh.submesh([largest], append=True, repair=False)
    wt = bool(part.is_watertight)
    if wt and not part.is_volume:
        part.fix_normals(multibody=False)
    return dict(valid=True, faces=len(mesh.faces), lg_frac=float(largest.mean()),
                lg_wt=wt, lg_vol=bool(part.is_volume),
                genus=int((2-part.euler_number)//2) if wt else 999999)


def view_key(r):
    good = r["valid"] and r["lg_frac"]>=.85 and r["lg_wt"] and r["lg_vol"]
    return good, r["genus"]<=10, -r["genus"], r["lg_frac"], r["is_primary"]


def view_inputs(d, meta):
    # The original crop always remains the only L2 image.
    from io import BytesIO
    primary = meta["crop_idx"]
    indices = meta["indices"]
    if (sha(d/"crop.png")!=meta["crop_sha"] or sha(d/"masks.npz")!=meta["mask_sha"]
            or len(indices)!=len(meta["quality"]) or primary not in indices):
        raise OSError("sg_input_mismatch")
    yield primary,(d/"crop.png").read_bytes()
    from real2sim.stages.l0_detect import crop
    with np.load(d/"masks.npz",allow_pickle=False) as z:
        if z["indices"].tolist()!=indices:
            raise OSError("sg_mask_indices")
        masks = z["mask"].astype(bool)
    with np.load(Path("scenes")/(meta["scene"]+".npz"),allow_pickle=False) as z:
        rgb = z["rgb"]
    for j in sorted(range(len(indices)),key=lambda j:-meta["quality"][j]):
        idx = indices[j]
        if idx!=primary:
            buf = BytesIO()
            crop(rgb[idx],masks[j]).save(buf,format="PNG")
            yield idx,buf.getvalue()


def select_views(d, meta, infer):
    best = None
    records = []
    cap = json.loads((d/"stability_request.json").read_bytes()) if (d/"stability_request.json").is_file() else None
    for idx, image in view_inputs(d,meta):
        if cap and idx!=cap["view_idx"]:
            continue
        start = time.monotonic()
        primary = idx==meta["crop_idx"]
        entry = dict(view_idx=idx,is_primary=primary,crop_sha=hashlib.sha256(image).hexdigest(),
                     valid=False,faces=0,lg_frac=0.,lg_wt=False,lg_vol=False,genus=999999,error=None)
        mesh = None
        try:
            mesh = infer(image)
            entry.update(view_topology(mesh))
        except (AttributeError,ValueError,RuntimeError,IndexError,FloatingPointError) as exc:
            if isinstance(exc, MemoryError) or any(k in str(exc).lower() for k in
                    ("out of memory","outofmemory","out_of_memory","cuda error","cublas_status_alloc_failed")):
                raise
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["seconds"] = time.monotonic()-start
        records.append(entry)
        if entry["valid"]:
            key = view_key(entry)
            if best is None or key>best[0]:
                best = key,entry,mesh,image
            if key[0] and entry["genus"] <= (10 if primary else 1):
                break
        del mesh
    evidence = dict(primary_view_idx=meta["crop_idx"],primary_healthy=len(records)==1 and best is not None,
                    fallback_triggered=len(records)>1,attempts=records)
    if cap:
        if len(records)!=1 or records[0]["is_primary"]:
            raise ValueError("stability_view_invalid")
        evidence.update(stability_view=cap["view_idx"],primary_healthy=False,fallback_triggered=True)
    if best is None:
        save(d/"triposg_failure.json",dict(evidence,selected_view_idx=None,seed=0,params=CONFIG))
        raise ValueError("sg_empty_mesh")
    _,r,winner,image = best
    evidence.update(selected_view_idx=r["view_idx"],crop_sha=r["crop_sha"])
    if evidence["fallback_triggered"]:
        # Includes the primary when it still wins after the alternatives.
        (d/"triposg_crop.png").write_bytes(image)
    return winner,evidence


def sg(n):
    from io import BytesIO
    import torch
    d = Path("inputs") / n
    f = d / "triposg.glb"
    meta = json.loads((d/"l0.json").read_bytes())
    pipe = load_sg()
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    def infer(image):
        arr = np.array(Image.open(BytesIO(image)).convert("RGB"))
        arr[np.all(arr == 127, axis=2)] = 255
        torch.manual_seed(0)
        np.random.seed(0)
        with torch.inference_mode():
            mesh = pipe(image=Image.fromarray(arr),
                        generator=torch.Generator(device="cuda:0").manual_seed(0), **CONFIG).meshes[0]
        torch.cuda.synchronize()
        return mesh
    mesh,ev = select_views(d,meta,infer)
    mesh.export(f)
    save(d/"triposg.json",dict(ev, seconds=time.monotonic()-start, weights=RELEASE, params=CONFIG,
                                seed=0, output_sha=sha(f), faces=len(mesh.faces),
                                watertight=bool(mesh.is_watertight), device=torch.cuda.get_device_name(0),
                                peak_MiB=torch.cuda.max_memory_allocated()/2**20))
    del mesh
    gc.collect()
    torch.cuda.empty_cache()


# --- PHASE 6A START ---
# Phase 6A. Internal lengths are metres when the scene scale is available.
# The only transform applied to the export mesh maps input vertices to camera 0.
P6A_DIRS = 16
P6A_LOG_LIMIT = .36
P6A_AXIS_LIMIT = .03
P6A_SAMPLES = 4608


def normalize(x):
    x = np.asarray(x, float)
    c = x.mean(axis=0)
    r = np.sqrt(np.mean(np.sum((x-c)**2, axis=1)))
    if not np.isfinite(r) or r < 1.e-8:
        raise ValueError("pose_degenerate_points")
    y = (x-c)/r
    return c, r, y, np.linalg.eigh(y.T @ y)[1]


def p6a_inner(m):
    # Do not erode a thin projected edge out of existence.
    for n in (2, 1):
        inner = binary_erosion(m, iterations=n)
        if inner.sum() >= 64:
            return inner
    return m.astype(bool)


def p6a_raw(raw_dir, indices, scale, masks, depth):
    """Estimate a bounded local sensor/DA3 ratio using only paired interior pixels."""
    rec = dict(used=False, valid_pixels=0, inliers=0, factor=1., reason="unavailable",
               bounds=[.75, 1.35])
    if scale is None or raw_dir is None or indices is None or 0 not in indices:
        return None, rec
    path, meta = Path(raw_dir)/"depth.png", Path(raw_dir)/"frames.json"
    if not path.is_file() or not meta.is_file():
        return None, rec
    try:
        unit = float(json.loads(meta.read_bytes())["depth_scale_mm"])*.001
        with Image.open(path) as image:
            sensor = np.array(image, dtype=float)*unit
        if sensor.ndim != 2 or not np.isfinite(unit) or unit <= 0:
            raise ValueError("invalid_sensor_depth")
    except (OSError, KeyError, TypeError, ValueError):
        rec.update(reason="invalid_sensor")
        return None, rec
    rec.update(depth_sha256=sha(path), frames_sha256=sha(meta), unit_m=unit,
               reason="insufficient_valid_pixels")
    j = list(indices).index(0)
    y, x = np.nonzero(p6a_inner(masks[j]))
    H, W = sensor.shape
    h, w = masks[j].shape
    u, v = np.rint((np.column_stack((x, y))+.5)*[W/w, H/h]-.5).astype(int).T
    r = sensor[v.clip(0, H-1), u.clip(0, W-1)]
    z = np.asarray(depth[j][y, x], float)*scale
    valid = np.isfinite(z) & (z > 0) & (r > .1) & (r < 4.)
    rec["valid_pixels"] = n = int(valid.sum())
    if n < max(40, .15*len(z)):
        return None, rec
    logq = np.log(r[valid])-np.log(z[valid])
    center = np.median(logq)
    mad = float(np.median(abs(logq-center)))
    keep = abs(logq-center) <= np.clip(3.5*mad, .015, .085)
    if not keep.any():
        rec.update(reason="inconsistent_depth")
        return None, rec
    q = float(np.exp(np.median(logq[keep])))
    rec.update(log_mad=mad, inliers=int(keep.sum()), median_ratio=q)
    if not (.68 <= q <= 1.45 and mad < .055 and keep.sum() >= max(36, .65*n)):
        rec.update(reason="inconsistent_depth")
        return None, rec
    gain = float(np.clip(q, *rec["bounds"]))
    rec.update(used=True, factor=gain, clipped=gain != q, reason="accepted")
    aligned = np.zeros((h, w), float)
    y, x, r = y[valid][keep], x[valid][keep], r[valid][keep]
    # Bound the absolute observation consistently when the gain hits its limit.
    aligned[y, x] = r*(gain/q)
    return aligned, rec


def p6a_views(E, K, depth, mask, E0, scale, raw_dir, indices):
    factor = 1. if scale is None else float(scale)
    if not np.isfinite(factor) or factor <= 0:
        raise ValueError("pose_invalid_scale")
    if not (len(E) == len(K) == len(depth) == len(mask)) or (
            indices is not None and len(indices) != len(E)):
        raise ValueError("pose_bad_views")
    sensor, raw = p6a_raw(raw_dir, indices, scale, mask, depth)
    inv0 = np.linalg.inv(E0[:3, :3])
    angle = np.arange(P6A_DIRS)*(2*np.pi/P6A_DIRS)
    dirs = np.column_stack((np.cos(angle), np.sin(angle)))
    views = []
    for j, (e, k, d, m) in enumerate(zip(E, K, depth, mask)):
        frame = int(indices[j]) if indices is not None else j
        m = np.asarray(m, bool)
        y, x = np.where(m)
        if len(x) < 16:
            continue
        # Silhouette tangent planes. Trim isolated speckles, retain thin edges.
        uv = np.column_stack((x, y))
        proj = uv @ dirs.T
        high = -1-len(uv)//10000
        support = np.partition(proj, high, axis=0)[high] + .5
        width = support + np.roll(support, P6A_DIRS//2)
        center = (support[:P6A_DIRS//2:P6A_DIRS//4] -
                  support[P6A_DIRS//2::P6A_DIRS//4])*.5
        ray = np.linalg.solve(k, np.r_[center, 1.])
        A = e[:3, :3] @ inv0
        b = (e[:3, 3]-A @ E0[:3, 3])*factor
        f = np.sqrt(k[0, 0]*k[1, 1])
        y, x = np.where(p6a_inner(m))
        # The paired ratio calibrates observations only. Neither camera
        # translations nor the exported scene-wide depth samples are rescaled.
        z = np.asarray(d[y, x], float)*factor*raw["factor"]
        measured = np.zeros(len(z), bool)
        if frame == 0 and sensor is not None:
            measured = sensor[y, x] > 0
            z[measured] = sensor[y[measured], x[measured]]
        good = np.isfinite(z) & (z > 0)
        if good.sum() < 16:
            continue
        mid = np.median(z[measured]) if measured.any() else np.median(z[good])
        span = width.max()*mid/f
        if not np.isfinite(span) or span <= 0:
            continue
        good &= np.abs(z-mid) < max(.75*span, .015*mid)
        if good.sum() < 16:
            continue
        x, y, z, measured = x[good], y[good], z[good], measured[good]
        front = float(np.quantile(z, .025))
        span3 = np.hypot(span, np.quantile(z, .92)-front)
        image = np.zeros(m.shape, float)
        image[y, x] = z
        is_raw = np.zeros(m.shape, bool)
        is_raw[y, x] = measured
        points = np.column_stack((x, y, np.ones(len(x)))) @ np.linalg.inv(k).T
        inv = np.linalg.inv(A)
        points = (points*z[:, None]-b) @ inv.T
        anchor = inv @ (ray*mid-b)
        planes = np.column_stack((dirs, -support)) @ k / f
        views.append(dict(frame=frame, A=A, b=b, K=k, f=f, P=planes, width=width,
                          ray=ray, anchor=anchor, span=span3, mid=mid, front=front,
                          image=image, raw=is_raw, sensor=bool(measured.any()), pts=points))
    count = sum(len(v["pts"]) for v in views)
    if count <= 180:
        raise ValueError("pose_too_few_points")
    # A moving object or erroneous extrinsics can make back-projected clouds
    # mutually incompatible. Keep their angular size without pooling positions.
    L = float(np.median([v["span"] for v in views]))
    centers = np.stack([v["anchor"] for v in views])
    dist = np.linalg.norm(centers[:, None]-centers[None, :], axis=2)/L
    affinity = 1./(1.+(dist/.32)**4)
    votes = affinity.sum(axis=1)
    ref = int(np.argmax(votes))
    # Prefer a sensor anchor unless a strong separate consensus contradicts it.
    for i, v in enumerate(views):
        if v["sensor"] and votes[ref] <= votes[i]+2.:
            ref = i
    weights = affinity[ref].copy()
    if views[ref]["sensor"]:
        weights[ref] *= 1.7
    for v, w, a in zip(views, weights, affinity[ref]):
        v.update(weight=float(w), agreement=float(a))
    return views, count, factor, raw, ref


def p6a_system(views, ref):
    # Signed distances to tangent planes in camera 0. A second set operates
    # on opposite support pairs and is invariant to track translation.
    W = np.array([v["weight"] for v in views])
    spans = np.array([v["span"] for v in views])
    L = float(np.average(np.minimum(spans, 1.5*np.median(spans)), weights=W+.1))
    N = np.vstack([v["P"] @ v["A"] for v in views])
    B = np.concatenate([v["P"] @ v["b"] for v in views])
    Z = np.array([-v["A"][2] for v in views])
    F = np.array([v["front"]-v["b"][2] for v in views])
    widths = np.concatenate([v["width"][:P6A_DIRS//2]*(v["mid"]+.12*L)/v["f"]
                             for v in views])
    side = np.arange(len(N)).reshape(-1, P6A_DIRS)[:, :P6A_DIRS//2].ravel()
    # Width-only views have limited influence even if most poses disagree.
    wd = np.array([1-v["agreement"] for v in views])
    wd *= min(.32, .48*sum(W)/max(wd.sum(), 1.e-8))
    sigma = np.array([max(1.6*v["mid"]/v["f"], .018*L) for v in views])
    tau = np.array([max(.004*v["mid"], .026*L) for v in views])
    center = np.average([v["anchor"] for v in views], axis=0, weights=W)
    return dict(L=L, C=center, N=N, B=B, Z=Z, F=F, widths=widths, side=side,
                w=np.repeat(W, P6A_DIRS), wd=np.repeat(wd, P6A_DIRS//2), W=W,
                sig=np.repeat(sigma, P6A_DIRS), tau=tau, ref=ref)


def p6a_resolution(views, model, size):
    # If the narrow dimension of the proposed model is below twice the
    # contour uncertainty, test the result against independently observed
    # surface spans. Only repeated evidence can resolve this ambiguity.
    widths = np.sort(np.ptp(model["hull"], axis=0))
    spans = []
    for v in views:
        p = v["pts"]
        axes = np.linalg.eigh(np.cov(p.T))[1]
        spans.append(np.sort(np.ptp(np.quantile(p @ axes, [.03, .97], axis=0), axis=0)))
    lower = np.quantile(spans, .25, axis=0)
    sigma = float(np.median([1.6*v["mid"]/v["f"] for v in views]))
    ratio = lower/np.maximum(widths*size, 1.e-10)
    unresolved = len(views) >= 3 and widths[0]*size < 2*sigma and min(ratio[:2]) > 1.55
    return min(float(ratio[0]), 2.5) if unresolved else 1., lower


def p6a_model(mesh):
    # Use intrinsic mesh axes, independent of world/camera orientation.
    points, idx = trimesh.sample.sample_surface(mesh, P6A_SAMPLES, seed=0)
    normals = np.asarray(mesh.face_normals)[idx]
    axes = normalize(points)[3]
    if np.linalg.det(axes) < 0:
        axes[:, 0] *= -1
    local = np.asarray(mesh.vertices) @ axes
    c = .5*(local.min(0)+local.max(0))
    local -= c
    # Extremes in uniformly distributed directions give a small support proxy.
    # No decimation or topology changes are made to the actual mesh.
    i = np.arange(384)+.5
    z = 1.-2*i/len(i)
    a = i*(np.pi*(3.-np.sqrt(5.)))
    dirs = np.column_stack((np.cos(a)*np.sqrt(1-z*z), np.sin(a)*np.sqrt(1-z*z), z))
    from scipy.spatial import ConvexHull, QhullError
    outer = local
    if len(local) > 2048:
        # Linear support extrema lie on the convex hull. Preserve input
        # ordering for ties and keep the direct path for degenerate data.
        try:
            outer = local[np.sort(ConvexHull(local).vertices)]
        except QhullError:
            pass
    sel = np.unique(np.concatenate([(outer @ d.T).argmax(axis=0)
                                    for d in np.array_split(dirs, 16)]))
    hull = outer[sel]
    diameter = float(np.max(np.linalg.norm(hull[:, None]-hull[None, :], axis=2)))
    if not np.isfinite(diameter) or diameter <= 1.e-8:
        raise ValueError("pose_degenerate_points")
    return dict(axes=axes, c=c, diameter=diameter, hull=hull/diameter,
                samples=(points @ axes-c)/diameter, normals=normals @ axes)


def p6a_transform(model, state, factor):
    R, t, s = state
    M = np.eye(4)
    linear = (R*s)/(model["diameter"]*factor)
    M[:3, :3] = linear @ model["axes"].T
    M[:3, 3] = t/factor-linear @ model["c"]
    return M


def p6a_pair(a, sys):
    i = sys["side"]
    return a[i]+a[i+P6A_DIRS//2]


def p6a_loss(r):
    return 2*(np.hypot(1., r)-1.)


def align(model, views, sys):
    # The spread of the partial cloud only proposes *directions*. For each
    # proper permutation solve jointly for scale and translation from measured
    # angular spans and near-depth planes, with a weak observed-diameter prior.
    L, N, Z, W = (sys[k] for k in ("L", "N", "Z", "W"))
    centered = []
    for v in views:
        p = v["pts"]
        p = p[::max(1, len(p)//900)]
        centered.append((p-np.mean(p, axis=0))*np.sqrt(v["weight"]/len(p)))
    bases = [normalize(np.vstack(centered))[3],
             normalize(views[sys["ref"]]["pts"])[3]]
    proposals = []
    for basis in bases:
        for order in itertools.permutations(range(3)):
            for signs in itertools.product((-1., 1.), repeat=3):
                R = basis[:, order]*signs
                if np.linalg.det(R) < 0:
                    continue
                V = model["hull"] @ R.T
                h = (V @ N.T).max(0)
                front = (V @ Z.T).max(0)
                J = np.vstack((np.column_stack((N, h)),
                               np.column_stack((Z, front)),
                               np.column_stack((np.zeros((len(sys["side"]), 3)),
                                                p6a_pair(h, sys))), np.eye(4)))
                target = np.r_[-sys["B"], -sys["F"], sys["widths"], sys["C"], L]
                sigma = np.r_[sys["sig"], sys["tau"], sys["sig"][sys["side"]]*2,
                              L*np.array([.4, .4, .4, .25])]
                weight = np.r_[sys["w"], 16*W, sys["wd"]*2, np.ones(4)*W.sum()]
                x = np.r_[sys["C"], L]
                for _ in range(3):
                    q = weight/(sigma**2*np.hypot(1, (J @ x-target)/sigma))
                    H = J.T @ (q[:, None]*J)
                    rhs = J.T @ (q*target)
                    x = np.linalg.solve(H, rhs)
                    x[3] = np.clip(x[3], .72*L, 1.45*L)
                    x[:3] = np.linalg.solve(H[:3, :3], rhs[:3]-H[:3, 3]*x[3])
                score = weight @ p6a_loss((J @ x-target)/sigma)
                proposals.append((score, (R, x[:3], np.full(3, x[3]))))
    return [state for _, state in sorted(proposals, key=lambda p: p[0])[:5]]


def p6a_jac(points, normals, R, L, anisotropic):
    J = np.empty((len(points), 9 if anisotropic else 7))
    J[:, :3] = np.cross(points, normals)
    J[:, 3:6] = normals*L
    if anisotropic:
        J[:, 6:] = (points @ R)*(normals @ R)
    else:
        J[:, 6] = np.einsum("ij,ij->i", points, normals)
    return J


def p6a_visible(X, normals, t, v, tau):
    # Projective ICP with a sampled front z-buffer. Only the closest sample
    # per cell can vote, with grazing and back-facing samples rejected.
    A, k, img = v["A"], v["K"], v["image"]
    pc = X @ A.T + (A @ t + v["b"])
    z = pc[:, 2]
    uvw = pc @ k.T
    x, y = np.rint(uvw[:, :2]/np.maximum(z[:, None], 1.e-10)).astype(np.int64).T
    h, w = img.shape
    idx = np.flatnonzero((x >= 0) & (x < w) & (y >= 0) & (y < h) & (z > 0))
    x, y = x[idx], y[idx]
    cell = (y//2)*((w+1)//2)+x//2
    buf = np.full(((h+1)//2)*((w+1)//2), np.inf)
    np.minimum.at(buf, cell, z[idx])
    seen = (z[idx] == buf[cell]) & (img[y, x] > 0)
    i, x, y = idx[seen], x[seen], y[seen]
    # Optical Z derivative for local ray/plane intersection, not a distance
    # between a visible sample and the centroid of the entire closed shape.
    ray_dot = np.einsum("ij,ij->i", normals[i] @ A.T, pc[i])/z[i]
    keep = ray_dot < -.22
    i, x, y, ray_dot = i[keep], x[keep], y[keep], ray_dot[keep]
    measured = v["raw"][y, x]
    std = tau*np.where(measured, .65, 1.)
    err = z[i]-img[y, x]
    wt = np.minimum(ray_dot**2, 1.)*np.where(measured, 1.5, 1.)
    wt *= 20*v["weight"]/max(24., float(wt.sum()))
    return i, normals[i]/ray_dot[:, None], err, std, wt, measured


def p6a_evaluate(model, views, sys, state, anisotropic, details=False):
    R, t, s = state
    L, N, Z = sys["L"], sys["N"], sys["Z"]
    V = model["hull"] @ (R*s).T
    X = model["samples"] @ (R*s).T
    normals = model["normals"] @ (R/s).T
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1.e-12)
    S = V[(V @ N.T).argmax(0)]
    q = np.einsum("ij,ij->i", N, S)
    sil = q + N @ t + sys["B"]
    H = V[(V @ Z.T).argmax(0)]
    # A weak lower-envelope term keeps the fit observable during non-overlap.
    front = np.einsum("ij,ij->i", Z, H+t) + sys["F"]
    width = p6a_pair(q, sys)-sys["widths"]
    J = p6a_jac(S, N, R, L, anisotropic)
    Jw = p6a_pair(J, sys)
    Jw[:, 3:6] = 0.
    blocks = [(sil, sys["sig"], sys["w"], J),
              (width, sys["sig"][sys["side"]]*2, sys["wd"]*2, Jw),
              (front, sys["tau"], sys["W"]*1.5, p6a_jac(H, Z, R, L, anisotropic))]
    trace, px, penalty = [], [], 0.
    for j, v in enumerate(views):
        i, n, err, std, wt, raw = p6a_visible(X, normals, t, v, sys["tau"][j])
        blocks.append((err, std, wt, p6a_jac(X[i], n, R, L, anisotropic)))
        # Do not reward a missed projection with zero depth loss.
        penalty += max(0., 20*v["weight"]-wt.sum())*p6a_loss(3.)
        if details:
            z = float((v["A"] @ t+v["b"])[2])
            r = sil[j*P6A_DIRS:(j+1)*P6A_DIRS]*v["f"]/max(1.e-9, z)
            px.extend(abs(r))
            trace.append(dict(frame=v["frame"], weight=v["weight"], agreement=v["agreement"],
                              valid_points=len(v["pts"]), visible=len(i), raw_visible=int(raw.sum()),
                              front_z=v["front"], center_z=z, silhouette_mae_px=float(np.mean(abs(r))),
                              visible_median_abs_z=float(np.median(abs(err))) if len(i) else None,
                              raw_median_abs_z=float(np.median(abs(err[raw]))) if raw.any() else None))
    residual = np.concatenate([r/std for r, std, _, _ in blocks])
    w = np.concatenate([wt for _, _, wt, _ in blocks])
    D = np.vstack([J/std[:, None] for _, std, _, J in blocks])
    data = (w @ p6a_loss(residual)+penalty)/sys["W"].sum()
    robust = w/np.hypot(1., residual)/sys["W"].sum()
    normal = D.T @ (robust[:, None]*D)
    grad = D.T @ (robust*residual)
    # Isotropic log-size prior plus a separate zero-mean log-aspect penalty.
    logs = np.log(s/L) if anisotropic else np.array([np.log(s[0]/L)])
    P = np.ones((len(logs), len(logs)))/len(logs)
    prior = P/(len(logs)*.24**2)+(np.eye(len(logs))-P)/.09**2
    normal[6:, 6:] += prior
    grad[6:] += prior @ logs
    score = float(data + logs @ prior @ logs)
    return dict(score=score, data=float(data), H=normal, g=grad, trace=trace,
                px=float(np.mean(px)) if px else None)


def optimize(model, views, sys, state, anisotropic=False, steps=9, fixed=False):
    result = p6a_evaluate(model, views, sys, state, anisotropic)
    best = (result["score"], state, result["data"])
    L = sys["L"]
    for _ in range(steps):
        R, t, s = state
        H = result["H"]
        update = np.zeros(len(H))
        n = 6 if fixed else len(H)
        A = H[:n, :n]
        update[:n] = -np.linalg.solve(A+.003*np.diag(np.diag(A)+1.), result["g"][:n])
        update *= min(.85, .22/max(np.linalg.norm(update[:3]), 1.e-9),
                      .10/max(np.linalg.norm(update[3:6]), 1.e-9),
                      .12/max(np.max(abs(update[6:])), 1.e-9))
        if np.linalg.norm(update) < .0003:
            break
        logs = np.log(s/L)+update[6:]
        mean = logs.mean()
        shape = logs-mean
        shape *= min(1., P6A_AXIS_LIMIT/max(np.max(abs(shape)), 1.e-9))
        if not fixed:
            s = L*np.exp(np.clip(mean, -P6A_LOG_LIMIT, P6A_LOG_LIMIT)+shape)
        R = Rotation.from_rotvec(update[:3]).as_matrix() @ R
        t = t + L*update[3:6]
        if np.linalg.norm(t-sys["C"]) > .8*L or t[2] <= 0:
            break
        state = R, t, s
        result = p6a_evaluate(model, views, sys, state, anisotropic)
        if result["score"] < best[0]:
            best = result["score"], state, result["data"]
    return best

def p6a_depth_stat(trace):
    valid = [(x["visible_median_abs_z"], x["weight"]) for x in trace
             if x["visible"] >= 12 and x["agreement"] > .5]
    if not valid:
        return None
    return float(np.average([z for z, _ in valid], weights=[w for _, w in valid]))



def p6a_solve(mesh, E, K, depth, mask, E0, scale, raw_dir, indices, allow_axes=False):
    views, count, factor, raw, ref = p6a_views(E, K, depth, mask, E0, scale, raw_dir, indices)
    sys = p6a_system(views, ref)
    model = p6a_model(mesh)
    candidates = align(model, views, sys)
    coarse = candidates[0]
    ranked = sorted(candidates, key=lambda a: p6a_evaluate(model, views, sys, a, False)["score"])
    # Avoid picking a sign ambiguity from the initial PCA ranking alone.
    modes = [optimize(model, views, sys, start) for start in ranked[:4]]
    iso = min(modes, key=lambda r: r[0])
    gain, spans = p6a_resolution(views, model, float(iso[1][2][0]))
    if gain > 1.:
        s = iso[1][2]
        iso = min((optimize(model, views, sys, (r, u, s*gain), fixed=True)
                   for _, (r, u, _), _ in modes), key=lambda result: result[0])
    axes = optimize(model, views, sys, iso[1], anisotropic=True) if gain == 1. else iso
    iso_eval = p6a_evaluate(model, views, sys, iso[1], False, True)
    trial = p6a_evaluate(model, views, sys, axes[1], True, True)
    di, da = p6a_depth_stat(iso_eval["trace"]), p6a_depth_stat(trial["trace"])
    extents = np.sort(np.ptp(model["hull"], axis=0))
    distinct = bool(np.all(np.diff(extents) > .08*extents[1:]))
    trusted = [v for v in views if v["agreement"] > .5]
    rays = np.array([v["ray"] @ v["A"] for v in trusted])
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    spread = float(np.degrees(np.arccos(np.clip((rays @ rays.T).min(), -1., 1.))))
    # Preserve circular cross sections and require both modalities to agree.
    use = bool(allow_axes and gain == 1. and distinct and len(trusted) >= 3
               and spread >= 15. and axes[0] < .97*iso[0] and trial["px"] < .99*iso_eval["px"]
               and da is not None and di is not None and da < .99*di
               and sum(x["visible"] for x in trial["trace"]) >=
               .95*sum(x["visible"] for x in iso_eval["trace"]))
    state = axes[1] if use else iso[1]
    initial = p6a_evaluate(model, views, sys, coarse, False, True)
    final = trial if use else iso_eval
    M = p6a_transform(model, coarse, factor)
    T = p6a_transform(model, state, factor)
    if not (np.isfinite(T).all() and np.linalg.det(T[:3, :3]) > 0 and
            (np.asarray(mesh.vertices) @ T[2, :3]+T[2, 3]).min() > 0):
        raise ValueError("pose_invalid_transform")
    s = state[2]
    mean = float(np.mean(np.log(s/(sys["L"]*gain))))
    shape = s/np.exp(np.mean(np.log(s)))
    rec = dict(method="multi_view_visible_depth", seed=0, units="m" if scale is not None else "DA3",
               modes=[m[0] for m in modes], raw=raw, local_factor=raw["factor"], global_scale=float(factor),
               resolution_gain=gain, extent_q25=spans.tolist(), distinct_axes=distinct,
               iso_depth=di, trial_depth=da, iso_px=iso_eval["px"], trial_px=trial["px"],
               reference_frame=views[ref]["frame"], trusted_views=len(trusted),
               view_span_deg=spread, input_views=len(mask), used_views=len(views),
               observed_diameter=sys["L"], log_size_limit=P6A_LOG_LIMIT,
               log_size_shift=mean, at_size_bound=abs(mean) >= P6A_LOG_LIMIT-1.e-6,
               relative_axis_limit=P6A_AXIS_LIMIT, axis_factors=shape.tolist(),
               isotropic_score=iso[0], anisotropic_score=axes[0],
               isotropic_data=iso[2], anisotropic_data=axes[2], anisotropic_used=use,
               iso_transform=p6a_transform(model, iso[1], factor).tolist(),
               candidate_transform=p6a_transform(model, axes[1], factor).tolist(),
               volume_ratio_to_coarse=float(np.prod(s/coarse[2])),
               initial=initial["trace"], final=final["trace"])
    mesh.apply_transform(T)
    return dict(cloud_points=count, coarse=M, refined=T, prior_px=initial["px"],
                posterior_px=final["px"], scale_refine=rec)


def fit(mesh, E, K, depth, mask, E0, *, scale=None, raw_dir=None, indices=None):
    # Keep the deployed transform a similarity, including for asymmetric
    # shapes with a circular recess. The bounded trial remains diagnostic.
    return p6a_solve(mesh, E, K, depth, mask, E0, scale, raw_dir, indices, allow_axes=False)
# --- PHASE 6A END ---


def topology(mesh):
    # Use the same edge graph as the collision gate, including isolated faces.
    from real2sim.frozen_gates.collision import components
    count = len(mesh.faces)
    if not count or not np.isfinite(mesh.vertices).all():
        raise ValueError("invalid_decimation_candidate")
    _, sizes = components(mesh)
    good = mesh.nondegenerate_faces(height=1e-9)
    return dict(faces=count, watertight=bool(mesh.is_watertight),
                is_volume=bool(mesh.is_volume), largest_frac=float(sizes.max()/count),
                components=len(sizes), degenerate_faces=int(count-good.sum()),
                nondegenerate_frac=float(good.mean()), euler_number=int(mesh.euler_number))


def guarded_decimation(mesh):
    raw = topology(mesh)
    diag = {"raw_" + k: v for k, v in raw.items()}
    diag.update(decimation_attempted=raw["faces"] > 38000, decimation_kept=False,
                fallback_reason=None, candidate=None, selected=raw)
    if not diag["decimation_attempted"]:
        return mesh, diag
    diag["decimation_trials"] = []
    for limit in ([38000,100000] if raw["faces"]>120000 else [38000]):
        try:
            trial = mesh.copy().simplify_quadric_decimation(face_count=limit)
            candidate = topology(trial)
            reasons = decimation_reasons(raw,candidate)
        except (ValueError, RuntimeError, IndexError, FloatingPointError) as exc:
            if "out of memory" in str(exc).lower():
                raise
            candidate = None
            reasons = [f"{type(exc).__name__}: {exc}"]
        diag["candidate"] = candidate
        diag["decimation_trials"].append(dict(target=limit,candidate=candidate,rejected=reasons))
        if not reasons:
            diag.update(decimation_kept=True,selected=candidate,fallback_reason=None)
            return trial,diag
        diag["fallback_reason"] = ",".join(reasons)
    return mesh,diag


def decimation_reasons(raw,candidate):
    reasons = []
    if raw["watertight"] and not candidate["watertight"]:
        reasons.append("lost_watertight")
    if raw["is_volume"] and not candidate["is_volume"]:
        reasons.append("lost_volume")
    if raw["watertight"] and raw["euler_number"] != candidate["euler_number"]:
        reasons.append("changed_euler")
    if candidate["largest_frac"] < .85 or candidate["largest_frac"] < raw["largest_frac"] - .01:
        reasons.append("fragmentation")
    if candidate["nondegenerate_frac"] < .99:
        reasons.append("degenerate_faces")
    return reasons


def voxel_remesh(mesh, scale, evidence):
    from real2sim.frozen_gates.collision import components
    selected = next(a for a in evidence["attempts"] if a["view_idx"]==evidence["selected_view_idx"])
    before = selected["genus"]
    rec = dict(attempted=False, applied=False, pitch_m=.0015, closing_iterations=2,
               genus_before=before, genus_after=before, faces_before=len(mesh.faces),
               faces_after=len(mesh.faces), reason="not_triggered")
    if not evidence["fallback_triggered"] or before<=5:
        return mesh,rec
    from scipy.ndimage import binary_closing, binary_fill_holes
    from skimage.measure import marching_cubes
    largest,_ = components(mesh)
    part = mesh.submesh([largest], append=True, repair=False)
    prior = int((2-part.euler_number)//2) if part.is_watertight else 999999
    if prior!=before:
        raise ValueError("mesh_genus_inconsistent")
    pitch = .0015/scale
    rec.update(pitch_da3=pitch,extent_voxels=float(max(part.extents)/pitch))
    if rec["extent_voxels"]>450:
        rec["reason"]="extent_limit"
        return mesh,rec
    rec.update(attempted=True, reason="candidate_rejected")
    try:
        vg = part.voxelized(pitch=pitch)
        occ = np.pad(vg.matrix,4,constant_values=False)
        occ = binary_closing(occ,iterations=2)
        occ = binary_fill_holes(occ)
        v,f,_,_ = marching_cubes(occ.astype(np.float32),level=.5,spacing=(pitch,)*3)
        remesh = trimesh.Trimesh(vertices=v+(vg.transform[:3,3]-4*pitch),faces=f,process=False)
        keep,_ = components(remesh)
        cand = remesh.submesh([keep],append=True,repair=False)
        cand.fix_normals(multibody=False)
        after = int((2-cand.euler_number)//2) if cand.is_watertight else 999999
        rec.update(genus_after=after, faces_after=len(cand.faces), largest_frac=float(keep.mean()),
                   closed=bool(cand.is_watertight), positive_volume=bool(cand.is_volume))
        if rec["closed"] and rec["positive_volume"] and rec["largest_frac"]>=.85 and after<before:
            rec.update(applied=True, reason="improved")
            return cand,rec
    except (ValueError,RuntimeError,IndexError,FloatingPointError) as exc:
        if "out of memory" in str(exc).lower():
            raise
        rec.update(reason="remesh_error",error=repr(exc))
    return mesh,rec


# --- PHASE 6B START ---
CARVE = dict(pitch_m=.0015, delta_m=.008, erosion_px=3, protection_layers=4,
             max_extent_voxels=450, min_da3_views=2, min_fraction=.05, max_fraction=.75,
             tau_m=.024, anchor_m=.018, bias_cap_m=.012, min_anchors=24, noise_m=.010,
             anchor_fraction=.30, min_confidence=.35, min_weight=1.4, free_share=.60,
             veto_m=.005, min_rim_support=.25, min_component=.85, min_parallax_deg=3.,
             face_limits=[1200,1800,2800,4200], level=.475, sigma_voxels=1.,
             median_px=5, robust_m=.012, max_std_m=.010, plane_radius_m=.023,
             opening_width=5, floor_core_m=.015, floor_quantile=.90, rim_sectors=24)


def packed_hash(mesh):
    h = hashlib.sha256()
    h.update(np.asarray(mesh.vertices, dtype="<f4").tobytes())
    h.update(np.asarray(mesh.faces, dtype="<i4").tobytes())
    return h.hexdigest()


def center_grid(vertices, faces, pitch):
    """Scan-convert oriented triangles at voxel centres, without dilating the input."""
    size = np.ceil(np.ptp(vertices, axis=0) / pitch - 1.e-9).astype(int)
    # Sub-micron offset avoids coincident grid rays at shared edges.
    origin = vertices.min(0) + (np.ptp(vertices, axis=0)-(size-1)*pitch)/2
    origin += pitch * np.array([1.3e-6, 2.7e-6, 0.])
    v = (vertices-origin)/pitch
    return p6b_raster(v,faces,size), origin


def p6b_raster(v, faces, size):
    events = np.zeros(tuple(size + [0,0,1]), np.int16)
    for start in range(0,len(faces),8192):
        tri = v[faces[start:start+8192]]
        lo = np.maximum(np.ceil(tri[:,:,:2].min(1)).astype(int), 0)
        hi = np.minimum(np.floor(tri[:,:,:2].max(1)).astype(int), size[:2]-1)
        nx, ny = np.maximum(0, hi-lo+1).T
        lengths = nx*ny
        # Chunk by projected footprint as well as triangle count.
        ends = np.cumsum(lengths)
        for first in range(0,int(ends[-1]),100000):
            offsets = np.arange(first, min(first+100000, ends[-1]))
            idx = np.searchsorted(ends, offsets, side="right")
            pos = offsets - (ends[idx]-lengths[idx])
            x = lo[idx,0] + pos//ny[idx]
            y = lo[idx,1] + pos%ny[idx]
            a,b,c = tri[idx].transpose(1,0,2)
            bx,by,bz = (b-a).T
            cx,cy,cz = (c-a).T
            dx,dy = x-a[:,0],y-a[:,1]
            det = bx*cy-by*cx
            den = np.where(abs(det)>1.e-12,det,1.)
            u,w = (dx*cy-dy*cx)/den,(dy*bx-dx*by)/den
            ok = (abs(det)>1.e-12)&(u>=0)&(w>=0)&(u+w<=1)
            height = np.ceil((a[:,2]+bz*u+cz*w)[ok]).astype(int).clip(0,size[2])
            np.add.at(events,(x[ok],y[ok],height),np.where(det[ok]<0,1,-1))
    np.cumsum(events, axis=2, out=events)
    if events[:,:,-1].any() or events.min()<0:
        raise ValueError("inconsistent_grid_winding")
    return events[:,:,:-1]>0


def raw_observation(directory, indices, rec):
    if 0 not in indices or not (directory/"depth.png").is_file():
        return None
    meta = directory/"frames.json"
    path = directory/"depth.png"
    unit = float(json.loads(meta.read_bytes())["depth_scale_mm"]) * .001
    with Image.open(path) as img:
        depth = np.asarray(img).astype(float)*unit
    if depth.ndim != 2 or not np.isfinite(unit) or unit<=0:
        raise ValueError("invalid_sensor_depth")
    rec.update(raw_depth_sha256=sha(path), frames_sha256=sha(meta), raw_unit_m=unit)
    return depth


def p6b_project(ref, R, t, k, shape):
    cam = ref @ R.T + t
    q = cam @ k.T
    uv = q[:, :2] / np.maximum(q[:, 2:], 1.e-10)
    x, y = np.rint(uv).astype(int).T
    h, w = shape
    valid = (cam[:, 2] > 0) & (x >= 0) & (x < w) & (y >= 0) & (y < h)
    return cam[:, 2], uv, x.clip(0, w-1), y.clip(0, h-1), valid


def p6b_samples(projected, depth, confidence, raw):
    z, uv, x, y, inside = projected
    h, w = confidence.shape
    H, W = depth.shape
    if raw:
        u, v = np.rint((uv+.5)*[W/w, H/h]-.5).astype(int).T
        inside = inside & (u >= 0) & (u < W) & (v >= 0) & (v < H)
        obs = depth[v.clip(0, H-1), u.clip(0, W-1)]
        inside &= (obs > .1) & (obs < 4.)
    else:
        obs = depth[y, x]
    ok = inside & (confidence[y, x] > 0) & np.isfinite(obs) & (obs > 0)
    return np.where(ok, obs-z, 0.), ok, confidence[y, x]


def p6b_calibrate(projected, depth, confidence, raw):
    # One foremost occupied surface centre per eroded image pixel. Only near
    # matches may calibrate a view. A large pose error cannot become a bias fix.
    z, _, x, y, inside = projected
    sdf, ok, _ = p6b_samples(projected, depth, confidence, raw)
    pixel = y*confidence.shape[1]+x
    front = np.full(confidence.size, np.inf)
    np.minimum.at(front, pixel[inside], z[inside])
    hit = ok & (z == front[pixel])
    anchors = sdf[hit & (abs(sdf) <= CARVE["anchor_m"])]
    n = len(anchors)
    bias = mad = quality = 0.
    if n >= CARVE["min_anchors"]:
        bias = float(np.clip(np.median(anchors), -CARVE["bias_cap_m"], CARVE["bias_cap_m"]))
        mad = float(np.median(abs(anchors-bias)))
        coverage = min(1., n/(CARVE["anchor_fraction"]*int(hit.sum())))
        quality = coverage/(1.+(mad/CARVE["noise_m"])**2+(bias/CARVE["anchor_m"])**2)
    return dict(front_pixels=int(hit.sum()), anchors=n, bias_m=bias, mad_m=mad, weight=quality)


def free_space(occ, origin, basis, scale, E, E0, K, D, masks, indices, sensor, rec):
    """Fuse optical-Z distances in metres. A camera contributes at most one vote."""
    from scipy.ndimage import median_filter
    p = CARVE
    def reference(ix):
        grid = np.column_stack(np.unravel_index(ix, occ.shape))
        return (grid*p["pitch_m"]+origin) @ basis

    boundary = reference(np.flatnonzero(occ & ~binary_erosion(occ)))
    inv = np.linalg.inv(E0[:, :3])
    views, diag, directions = [], [], []
    center = (origin+.5*(np.array(occ.shape)-1)*p["pitch_m"]) @ basis
    for j, (e, k, mask, d) in enumerate(zip(E, K, masks, D)):
        R = e[:, :3] @ inv
        t = scale*(e[:, 3]-R@E0[:, 3])
        inner = binary_erosion(mask, iterations=p["erosion_px"])
        confidence = .65*inner+.35*binary_erosion(inner, iterations=p["erosion_px"])
        proj = p6b_project(boundary, R, t, k, mask.shape)
        sources = []
        for raw, depth in [(False, d.astype(float)*scale), (True, sensor)]:
            if raw and (indices[j] != 0 or depth is None):
                continue
            stats = p6b_calibrate(proj, depth, confidence, raw)
            diag.append(dict(stats, index=int(indices[j]), sensor=raw))
            filtered = median_filter(np.where(np.isfinite(depth), depth, 0.),
                                     size=p["median_px"], mode="nearest")
            sources.append((raw, depth, filtered, stats["weight"], stats["bias_m"]))
        direction = -np.linalg.solve(R, t)-center
        directions.append(direction/max(1.e-12, np.linalg.norm(direction)))
        views.append((R, t, k, confidence, sources))
    del boundary
    # Co-located predictions alone cannot establish a multi-view recess.
    separated = np.asarray(directions) @ np.asarray(directions).T < np.cos(np.deg2rad(p["min_parallax_deg"]))
    free = np.zeros_like(occ)
    supported = np.zeros_like(occ)
    raw_points = raw_free = vetoed = overrides = uncertain = 0
    counts = np.zeros(len(E), dtype=int)
    histogram = np.zeros(len(E)+1, dtype=int)
    total_w = total_tsdf = 0.
    for start in range(0, occ.size, 65536):
        ix = np.flatnonzero(occ.ravel()[start:start+65536])+start
        if not len(ix):
            continue
        ref = reference(ix)
        wt, num, pos, sq = np.zeros((4, len(ix)))
        votes = np.zeros((len(E), len(ix)), bool)
        surfaces = np.zeros_like(votes)
        behind = np.zeros_like(votes)
        blocked = np.zeros(len(ix), bool)
        contributions = []
        predicted = np.full(votes.shape, np.inf)
        for j, (R, t, k, confidence, sources) in enumerate(views):
            proj = p6b_project(ref, R, t, k, confidence.shape)
            samples = [(*p6b_samples(proj, d, confidence, raw), raw, quality, bias)
                       for raw, d, filtered, quality, bias in sources]
            # Correlated depth sources share one camera's influence, including
            # when both incorrectly report an occluder over the same aperture.
            share = 1.
            if len(samples) == 2:
                share = np.where(samples[0][1] & samples[1][1],
                                 max(s[4] for s in samples)/max(1.e-12, sum(s[4] for s in samples)), 1.)
            for (residual, ok, edge, raw, quality, bias), source in zip(samples, sources):
                filtered, valid, _ = p6b_samples(proj, source[2], confidence, raw)
                sdf = np.where(valid, filtered, residual)-bias
                w = edge*ok*quality*share
                # Calibration may suppress a biased positive, never create one.
                measured = ok & (residual > p["delta_m"])
                clear = measured & (sdf > p["delta_m"]) & valid & (abs(residual-filtered) <= p["tau_m"])
                val = np.clip(sdf, -p["tau_m"], p["tau_m"])
                contributions.append((val, w, clear))
                reliable = ok & (quality >= p["min_confidence"])
                surfaces[j] |= reliable & (abs(sdf) <= p["veto_m"])
                behind[j] |= reliable & (sdf <= p["veto_m"])
                if raw:
                    raw_points += int(ok.sum())
                    raw_free += int(measured.sum())
                    blocked |= ok & ~measured
                else:
                    counts[j] += int(measured.sum())
                    votes[j] = reliable & clear
                    predicted[j, reliable] = val[reliable]
        # Lower median over reliable cameras. A coherent second surface
        # still vetoes a cut even if its Cauchy weight becomes small.
        rank = np.maximum(np.isfinite(predicted).sum(0)-1, 0)//2
        median = np.sort(predicted, axis=0)[rank, np.arange(len(ix))]
        median[~np.isfinite(median)] = 0.
        for val, weight, clear in contributions:
            w = weight/(1.+((val-median)/p["robust_m"])**2)
            wt += w
            num += w*val
            sq += w*val*val
            pos += w*clear
        tsdf = num/np.maximum(wt, 1.e-12)
        nv = votes.sum(0)
        histogram += np.bincount(nv, minlength=len(histogram))
        total_w += float(wt.sum())
        total_tsdf += float(tsdf.sum())
        stereo = np.zeros(len(ix), bool)
        for a, b in zip(*np.nonzero(np.triu(separated, 1))):
            stereo |= votes[a] & votes[b]
        valid = (stereo & (nv >= p["min_da3_views"]) & (wt >= p["min_weight"])
                 & (pos >= p["free_share"]*wt) & (tsdf > p["delta_m"]))
        # The sensor and frame zero share a viewpoint, including in the veto.
        wall = surfaces.sum(0) >= p["min_da3_views"]
        occluded = behind.sum(0) >= p["min_da3_views"]
        inconsistent = sq/np.maximum(wt,1.e-12)-tsdf**2 > p["max_std_m"]**2
        vetoed += int((valid & occluded).sum())
        uncertain += int((valid & ~occluded & inconsistent).sum())
        accepted = valid & ~occluded & ~inconsistent
        free.flat[ix] = accepted
        supported.flat[ix] = wall
        overrides += int((accepted & blocked).sum())
    n = int(occ.sum())
    rec.update(raw_depth_used=raw_points > 0, raw_valid_voxels=raw_points,
               raw_free_voxels=raw_free, da3_free_voxels=counts.tolist(),
               free_voxels=int(free.sum()), occupied_voxels=n, view_calibration=diag,
               support_histogram=histogram.tolist(), surface_veto_voxels=vetoed,
               variance_veto_voxels=uncertain, supported_voxels=int(supported.sum()), raw_disagreement_free_voxels=overrides,
               mean_weight=total_w/max(1, n), mean_tsdf_m=total_tsdf/max(1, n))
    return free, supported


def protected_cut(occ, free, supported, axis, sign):
    """Peel only contiguous top-facing columns. Keep the sides and the far wall intact."""
    from scipy.ndimage import minimum_filter1d, binary_dilation
    n = CARVE["protection_layers"]
    # Local z increases towards the opening. Require solid material below
    # and around every cut, including the corners of the retained base.
    def orient(x):
        return np.moveaxis(x,axis,2)[:,:,::sign]
    body = orient(occ)
    keep = body & ~orient(free)
    exposed = ~np.logical_or.accumulate(keep[:,:,::-1],axis=2)[:,:,::-1]
    safe = minimum_filter1d(body,2*n+1,axis=0,mode="constant",cval=0)
    safe = minimum_filter1d(safe,2*n+1,axis=1,mode="constant",cval=0)
    safe = minimum_filter1d(safe,n+1,axis=2,origin=n//2,mode="constant",cval=0)
    # Never excavate behind an uncut surface or create an internal void.
    cut = body & exposed & safe
    cut &= ~np.logical_or.accumulate((body & ~cut)[:,:,::-1],axis=2)[:,:,::-1]
    # An anti-extensive opening suppresses narrow stair-steps. Clip the
    # deepest columns to a robust interior floor, never extend a short ray.
    from scipy.ndimage import binary_opening, distance_transform_edt
    width = CARVE["opening_width"]
    cut &= binary_opening(cut, structure=np.ones((width,width,1), bool))
    cut &= ~np.logical_or.accumulate((body & ~cut)[:,:,::-1],axis=2)[:,:,::-1]
    distance = distance_transform_edt(cut.any(2))*CARVE["pitch_m"]
    core = distance >= CARVE["floor_core_m"]
    if core.any():
        floor = int(np.ceil(np.quantile(cut.argmax(2)[core], CARVE["floor_quantile"])))
        # Use the shallowest confirmed floor within the broad interior.
        flat = distance >= CARVE["plane_radius_m"]
        if flat.any():
            floor = max(floor, int(cut.argmax(2)[flat].max()))
        # Account for the off-axis clearance at the base, not just the lip.
        # Only retreat into the already measured free region. Retain two
        # additional voxel pitches beyond the 20 mm drop + 3 mm floor screen.
        present = cut.any(2)
        xy = np.argwhere(present)
        radial = np.linalg.norm(xy-xy.mean(0),axis=1)*CARVE["pitch_m"]
        # Allow half the planar opening kernel as the transition to a side wall.
        inner = radial <= CARVE["plane_radius_m"] + .5*width*CARVE["pitch_m"]
        if inner.any():
            ii,jj = xy[inner].T
            plane = int(cut.argmax(2)[ii,jj].max())
            deepest = int(np.median(cut.sum(2)[ii,jj]+cut.argmax(2)[ii,jj]))
            headroom = int(np.ceil(CARVE["plane_radius_m"]/CARVE["pitch_m"]))+2
            floor = max(floor,min(plane,deepest-headroom))
        cut[:,:,:floor] = False
        # If the free footprint surrounds an unobserved column, support
        # thin standing structures before the continuous reconstruction.
        # This guard can only *reduce* the measured visible cut.
        from scipy.ndimage import binary_fill_holes, maximum_filter
        present = cut.any(2)
        islands = binary_fill_holes(present) & ~present
        if islands.any():
            bottom = np.where(islands,cut.shape[2],cut.argmax(2))
            peaks = np.where(bottom>floor+CARVE["protection_layers"],bottom,0)
            bound = maximum_filter(peaks,size=3)
            cut &= np.arange(cut.shape[2])>=bound[:,:,None]
    footprint = cut.any(2)
    # Avoid fabricating a lip solely from the thickness guard on a biased depth map.
    rim = binary_dilation(footprint,iterations=n) & ~footprint
    near_top = (np.cumsum(body[:,:,::-1],axis=2,dtype=np.int16)[:,:,::-1]<=n)
    observed = (near_top & body & orient(supported) & ~orient(free)).any(2)
    evidence = float((observed & rim).sum()/max(1,rim.sum()))
    if evidence >= CARVE["min_rim_support"]:
        row, col = (np.argwhere(observed & rim)-np.argwhere(footprint).mean(0)).T
        sectors = CARVE["rim_sectors"]
        az = np.floor((np.arctan2(row,col)+np.pi)*sectors/(2*np.pi)).astype(int)%sectors
        if np.unique(az).size < sectors:
            return np.zeros_like(occ), evidence
    return np.moveaxis(cut[:,:,::sign],2,axis), evidence


def p6b_cover(vertices, faces, missing):
    """Expand nearby faces to preserve missed solid centres before packing."""
    triangles = vertices[faces]
    lower = triangles.min(1)-1.5
    upper = triangles.max(1)+1.5
    margins = np.zeros(len(faces))
    for start in range(0,len(missing),96):
        pts = missing[start:start+96]
        ids, tri = np.nonzero(np.all((pts[:,None] >= lower) & (pts[:,None] <= upper),axis=2))
        if len(ids):
            nearest = trimesh.triangles.closest_point(triangles[tri],pts[ids])
            distance = np.linalg.norm(nearest-pts[ids],axis=1)
            best = np.full(len(pts),np.inf)
            np.minimum.at(best,ids,distance)
            near = distance<=best[ids]+1.e-7
            np.maximum.at(margins,tri[near],distance[near]+.05)
    normals = np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    normals /= np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1.e-15)
    move = np.zeros_like(vertices)
    np.add.at(move,faces.ravel(),np.repeat(normals*margins[:,None],3,axis=0))
    return vertices+move/np.maximum(1.,np.linalg.norm(move,axis=1,keepdims=True)/.6)


def p6b_surface(remaining, origin, basis, scale, trial):
    """Re-rasterize the float32 proposal. No uncut centre may be lost."""
    from skimage.measure import marching_cubes
    from scipy.ndimage import gaussian_filter
    try:
        from fast_simplification import simplify
    except ImportError:
        simplify = None
    pitch = CARVE["pitch_m"]
    extent = np.array(remaining.shape)
    solid = np.pad(remaining,3)
    field = gaussian_filter(solid.astype("f4"),CARVE["sigma_voxels"],mode="constant")
    v,f,_,_ = marching_cubes(field,level=CARVE["level"])
    dense = trimesh.Trimesh(v.astype(float)-3.,f,process=False)
    dense.fix_normals(multibody=False)
    trial["dense_faces"] = len(f)
    for limit in CARVE["face_limits"]:
        if simplify is None or limit>=len(f):
            vertices,faces = dense.vertices.copy(),dense.faces.copy()
        else:
            vertices,faces = simplify(np.asarray(dense.vertices),dense.faces.astype("i4"),target_count=limit)
        candidate = trimesh.Trimesh(vertices,faces,process=False)
        if not (candidate.is_volume and candidate.euler_number==dense.euler_number
                and candidate.nondegenerate_faces().all()):
            continue
        for step in range(7):
            packed = ((vertices*pitch+origin)@basis/scale).astype("f4").astype(float)
            local = (packed@basis.T*scale-origin)/pitch
            try:
                inside = p6b_raster(local,faces,extent)
            except ValueError:
                break
            missing = np.argwhere(remaining & ~inside)
            if len(missing)==0:
                proposal = trimesh.Trimesh(local,faces,process=False)
                drift = float(proposal.volume/remaining.sum()-1.)
                if (proposal.is_volume and proposal.nondegenerate_faces().all() and abs(drift)<.05
                        and np.max(abs(proposal.bounds-dense.bounds))<1.):
                    trial.update(target_faces=limit,corrections=step,retained_centres=int(remaining.sum()),
                                 added_centres=int((inside & ~remaining).sum()),grid_volume_drift=drift)
                    return trimesh.Trimesh(packed,faces,process=False)
                break
            if len(missing)>2500:
                break
            vertices = p6b_cover(vertices,faces,missing)
    return None


def carve_candidate(remaining, origin, basis, scale, up, input_volume, trial):
    from real2sim.frozen_gates.collision import components
    from real2sim.frozen_gates.b_orientation import clearance
    mesh = p6b_surface(remaining,origin,basis,scale,trial)
    if mesh is None:
        trial.update(closed=False,positive_volume=False,largest_frac=0.,genus=None,
                     reason="candidate_geometry")
        return None
    keep,_ = components(mesh)
    cand = mesh.submesh([keep],append=True,repair=False)
    cand.fix_normals(multibody=False)
    # Run the gate on exactly the vertex values that will be packed.
    cand.vertices = np.asarray(cand.vertices,dtype="f4").astype(float)
    genus = int((2-cand.euler_number)//2) if cand.is_watertight else None
    frac = 1.-float(cand.volume)/input_volume
    trial.update(closed=bool(cand.is_watertight), positive_volume=bool(cand.is_volume),
                 largest_frac=float(keep.mean()), genus=genus, faces=len(cand.faces),
                 volume_fraction=frac)
    if not (cand.is_volume and cand.is_watertight and keep.all() and genus in (0,1)
            and CARVE["min_fraction"]<=frac<=CARVE["max_fraction"]):
        trial["reason"] = "candidate_geometry"
        return None
    B, result = basis_from_mesh(cand,scale,up)
    probe = result["candidates"][result["index"]]["opening"]
    trial.update(opening=probe["reason"], reason="no_new_opening")
    if not (probe["detected"] and probe["reason"]=="enclosed_recess"):
        return None
    # Require a solid floor and room at the unchanged collision screen height.
    trial["reason"] = "visual_clearance"
    points = np.asarray(cand.vertices) @ B.T * scale
    points -= np.r_[.5*(points.min(0)+points.max(0))[:2],points[:,2].min()]
    z = probe["rim_z_m"]-.020
    if (probe["floor_visual_z_m"] < .005 or probe["floor_visual_z_m"]+.003 >= z
            or B[2] @ basis[trial["axis"]]*trial["sign"] < .95):
        return None
    radius = clearance(points[cand.faces],probe["center_xy_m"],z)
    trial["radius_m"] = radius
    if radius<=.023 or trial["rim_support"]<CARVE["min_rim_support"]:
        return None
    trial["reason"] = "enclosed_recess"
    return cand


def depth_carve(mesh, scale, up, basis, orientation, E, E0, K, D, masks, indices, raw_dir):
    """Only a proven new opening may replace the input, including its floaters."""
    from real2sim.frozen_gates.collision import components
    initial = orientation["candidates"][orientation["index"]]["opening"]
    closed = bool(mesh.is_watertight and mesh.is_volume)
    genus = int((2-mesh.euler_number)//2) if closed else None
    h = packed_hash(mesh)
    rec = dict(attempted=False, applied=False, reason="not_closed", params=CARVE.copy(),
               raw_depth_used=False, carved_vol_frac=0., component_isolated=False,
               faces_before=len(mesh.faces), faces_after=len(mesh.faces),
               genus_before=genus, genus_after=genus, closed_before=closed,
               opening_before=initial["reason"], before_sha256=h, after_sha256=h, trials=[])
    source = mesh
    probe = initial
    if not mesh.is_watertight:
        largest, sizes = components(mesh)
        part = mesh.submesh([largest], append=True, repair=False)
        rec["component"] = dict(count=len(sizes), faces=len(part.faces),
                                discarded_faces=int((~largest).sum()),
                                largest_frac=float(largest.mean()), sha256=packed_hash(part),
                                watertight=bool(part.is_watertight), is_volume=bool(part.is_volume))
        if largest.mean() >= CARVE["min_component"] and part.is_watertight and part.is_volume:
            source = part
            basis, view = basis_from_mesh(part, scale, up)
            probe = view["candidates"][view["index"]]["opening"]
            rec.update(component_isolated=True, component_opening=probe["reason"])
    points = (np.asarray(source.vertices) @ basis.T)*scale
    extent = float(max(np.ptp(points,axis=0).max(),source.extents.max()*scale)/CARVE["pitch_m"])
    rec["extent_voxels"] = extent
    if not (closed or rec["component_isolated"]):
        return mesh,rec,{}
    if initial["detected"] or probe["detected"]:
        rec["reason"] = "already_open"
        return mesh,rec,{}
    if extent > CARVE["max_extent_voxels"]:
        rec["reason"] = "extent_limit"
        return mesh,rec,{}
    rec.update(attempted=True, reason="no_accepted_recess")
    try:
        sensor = raw_observation(raw_dir,indices,rec)
        occ,origin = center_grid(points,source.faces,CARVE["pitch_m"])
        free,supported = free_space(occ,origin,basis,scale,E,E0,K,D,masks,indices,sensor,rec)
        rec.update(grid_shape=list(occ.shape), grid_origin_m=origin, grid_basis=basis,
                   volume_before_m3=float(source.volume)*scale**3)
        if not occ.any() or not free.any():
            rec["reason"] = "no_free_space"
            return mesh,rec,{}
        for axis in range(3):
            for sign in (1,-1):
                cut,rim = protected_cut(occ,free,supported,axis,sign)
                removed = int(cut.sum())
                trial = dict(axis=axis,sign=sign,removed=removed,rim_support=rim,reason="cut_fraction")
                rec["trials"].append(trial)
                if not CARVE["min_fraction"]<=removed/rec["occupied_voxels"]<=CARVE["max_fraction"]:
                    continue
                candidate = carve_candidate(occ & ~cut,origin,basis,scale,up,float(source.volume),trial)
                if candidate is not None:
                    rec.update(applied=True,reason=trial["reason"],faces_after=trial["faces"],
                               genus_after=trial["genus"],carved_vol_frac=trial["volume_fraction"],
                               after_sha256=packed_hash(candidate))
                    proof = dict(carve_occupied=np.packbits(occ), carve_cut=np.packbits(cut),
                                 carve_source_v=np.asarray(mesh.vertices, dtype="<f8"),
                                 carve_source_f=np.asarray(mesh.faces, dtype="<i4"))
                    return candidate,rec,proof
    except (ValueError,RuntimeError,IndexError,FloatingPointError) as exc:
        if "out of memory" in str(exc).lower():
            raise
        rec.update(reason="carve_error",error=repr(exc))
    return mesh,rec,{}
# --- PHASE 6B END ---


def pose(n):
    start = time.monotonic()
    np.random.seed(0)
    d = Path("inputs") / n
    scene = Path("scenes") / (n.split("_")[0][1:] + ".npz")
    model, masks_file = d / "triposg.glb", d / "masks.npz"
    if sha(model) != json.loads((d / "triposg.json").read_text())["output_sha"]:
        raise OSError("TripoSG output hash changed")
    mesh = trimesh.load(model, force="mesh", process=False)
    with np.load(scene, allow_pickle=False) as z, np.load(masks_file, allow_pickle=False) as q:
        masks = q["mask"].astype(bool)
        idx = q["indices"].astype(int)
        if len(idx) < 3 or len(idx) != len(masks) or not np.all(np.diff(idx) > 0):
            raise ValueError("pose_bad_views")
        full_E = z["E"].astype(float)[:, :3, :4]
        full_K = z["K"].astype(float)
        full_D = z["depth"]
        E0, E = full_E[0], full_E[idx]
        K, D, rgb = full_K[idx], full_D[idx], z["rgb"][idx]
        a, b = z["scale_a"].astype(float), z["scale_b"].astype(float)
        if len(a) < 15 or not (np.isfinite(a/b).all() and a.min() > 0 and b.min() > 0):
            raise ValueError("pose_invalid_scale")
        scale = float(np.median(a / b))
        up, plane = camera_up(full_D[0], full_K[0], scale)
    info = fit(mesh, E, K, D, masks, E0, scale=scale, raw_dir=Path("raw")/scene.stem, indices=idx)
    mesh, info["voxel_remesh"] = voxel_remesh(mesh,scale,json.loads((d/"triposg.json").read_bytes()))
    mesh, decimation = guarded_decimation(mesh)
    info.update(decimation)
    save(d / "pose.json", info)  # preserve topology evidence even if orientation fails
    basis, orientation = basis_from_mesh(mesh, scale, up)
    mesh, info["depth_carve"], proof = depth_carve(
        mesh,scale,up,basis,orientation,E,E0,K,D,masks,idx,Path("raw")/scene.stem)
    if info["depth_carve"]["applied"]:
        basis, orientation = basis_from_mesh(mesh, scale, up)
    track = d / "track.npz"
    np.savez_compressed(track, v=np.asarray(mesh.vertices, dtype="f4"),
                        f=np.asarray(mesh.faces, dtype="i4"), rgb=np.where(masks[..., None], rgb, 0),
                        depth=np.where(masks, D, 0), K=K, E=E, E0=E0, mask=masks, indices=idx,
                        basis=basis, scale_a=a, scale_b=b, **proof)
    dims = np.ptp((mesh.vertices @ basis.T) * scale, axis=0)
    info.update(seconds=time.monotonic()-start, depth_samples=len(a), scale=scale, indices=idx,
                depth_median_relative_residual=float(np.median(abs((a-b*scale)/a))),
                camera_to_asset_rotation=basis, track_sha256=sha(track), packed_triangles=len(mesh.faces),
                size_m=dims, input_sha=sha(model), masks_sha256=sha(masks_file), scene_sha256=sha(scene),
                orientation=orientation, plane=plane, reference_camera_index=0)
    save(d / "pose.json", info)
