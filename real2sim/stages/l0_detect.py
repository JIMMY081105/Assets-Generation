"""Unprompted multi-view segmentation and anonymous object tracking."""

import hashlib
import json
import os
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

U = Path(os.environ.get("R2S_UPSTREAM_DIR", "./checkpoints/upstream"))
PARAMS = {
    "points_per_side": 24,
    "points_per_batch": 24,
    "pred_iou_thresh": 0.78,
    "stability_score_thresh": 0.86,
    "box_nms_thresh": 0.76,
    "crop_n_layers": 0,
    "min_mask_region_area": 65,
}
INDICES = [0, 2, 4, 6, 8, 10]
PLANAR_MODE = "filter"
PLANAR_TAU_M = 0.010
RADIUS_RATIO_MIN = 0.50
TRACK_LIMIT = 8
DINO_DTYPE = os.environ.get("L0_DINO_DTYPE", "fp16")
NET = GEN = None


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(p, x):
    p = Path(p)
    q = p.with_suffix(".tmp")
    q.write_text(json.dumps(x, indent=2, allow_nan=False, default=lambda y: y.tolist()))
    q.replace(p)


def prepare(s):
    meta = json.loads((Path("raw") / s / "frames.json").read_text())
    assert len(meta["files"]) == 12 and meta["scene"] == s
    for f in meta["files"]:
        assert sha(f["path"]) == f["sha256"]
        im = cv2.imread(f["path"], -1)
        assert im.shape[:2] == (480, 640)
    return meta


def load():
    global NET, GEN
    if NET is not None and GEN is not None:
        return
    import torch
    from depth_anything_3.api import DepthAnything3

    cv2.setNumThreads(1)
    np.random.seed(0)
    torch.manual_seed(0)
    torch.set_num_threads(2)
    print(torch.__version__, torch.cuda.get_device_name(0))
    w = U / "DA3-LARGE-1.1"
    wh = sha(w / "model.safetensors")
    assert wh == json.loads((w / "info.json").read_text())["siblings"][-1]["lfs"]["sha256"]
    NET = DepthAnything3.from_pretrained(str(w)).to("cuda:0").eval()
    GEN = load_sam()


def load_sam():
    import torch
    from segment_anything import SamAutomaticMaskGenerator, sam_model_registry

    w = U / "sam/sam_vit_b_01ec64.pth"
    assert sha(w) == json.loads((w.parent / "weight.json").read_text())["sha256"]
    model = sam_model_registry["vit_b"](checkpoint=None)
    model.load_state_dict(torch.load(w, map_location="cpu", weights_only=True))
    return SamAutomaticMaskGenerator(model.eval().to("cuda:0"), **PARAMS)


def normalize_light(im):
    lab = cv2.cvtColor(im, cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def load_encoder():
    import torch
    from transformers import Dinov2Model

    path = U / "sg-model/image_encoder_dinov2"
    dtype = {"fp16": torch.float16, "bf16": torch.bfloat16}[DINO_DTYPE]
    model = Dinov2Model.from_pretrained(str(path), local_files_only=True, torch_dtype=dtype)
    assert model.config.patch_size == 14 and model.config.hidden_size == 1024
    return model.eval().to("cuda:0")


def dense_tokens(model, rgb):
    import torch

    # Preserve the aspect ratio, rounding to the closest full patches.
    frames = np.stack(
        [cv2.resize(rgb[i], (518, 392), interpolation=cv2.INTER_CUBIC) for i in INDICES]
    )
    x = torch.from_numpy(frames).to(device="cuda:0", dtype=torch.float32) / 255
    x = (x - x.new_tensor([0.485, 0.456, 0.406])) / x.new_tensor([0.229, 0.224, 0.225])
    x = x.permute(0, 3, 1, 2).contiguous().to(dtype=model.dtype)
    tokens = model(pixel_values=x).last_hidden_state[:, 1:, :]
    assert tokens.shape == (len(INDICES), 28 * 37, 1024) and torch.isfinite(tokens).all()
    return tokens.cpu().numpy()


def pool(rows, tokens):
    if not rows:
        return
    masks = np.stack(
        [
            cv2.resize(a["mask"].astype(np.float32), (37, 28), interpolation=cv2.INTER_AREA).ravel()
            for a in rows
        ]
    )
    # A coherent foreground tends to differ from the two-patch exterior ring.
    # A fragment embedded in a larger region often has the same appearance.
    kernel = np.ones((5, 5), np.uint8)
    rings = np.stack([cv2.dilate(m.reshape(28, 37), kernel).ravel() - m for m in masks])
    x = tokens.astype(np.float32)

    def normalized(weights):
        vectors = weights @ x
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)

    for a, vec, outer in zip(rows, normalized(masks), normalized(rings)):
        a["embedding"] = vec
        a["contrast"] = float(np.clip(1.0 - vec @ outer, 0.0, 1.0))


def table_plane(depth, E, K, scale):
    pts = []
    yy, xx = np.mgrid[0 : depth.shape[1] : 4, 0 : depth.shape[2] : 4]
    for f in INDICES:
        z = depth[f][yy, xx].ravel().astype(np.float64)
        pts.append(
            (
                np.c_[xx.ravel(), yy.ravel(), np.ones(z.size)]
                @ np.linalg.inv(K[f].astype(np.float64)).T
                * z[:, None]
                - E[f][:, 3].astype(np.float64)
            )
            @ np.linalg.inv(E[f][:, :3].astype(np.float64)).T
            * scale
        )
    P = np.concatenate(pts)
    rng = np.random.default_rng(0)
    best, best_n = None, -1
    for _ in range(2000):
        a, b, c = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n /= nn
        d = -n @ a
        cnt = int((np.abs(P @ n + d) < 0.005).sum())
        if cnt > best_n:
            best, best_n = (n, d), cnt
    n, d = best
    inl = P[np.abs(P @ n + d) < 0.005]
    cen = inl.mean(0)
    n = np.linalg.svd(inl - cen, full_matrices=False)[2][2]
    d = -n @ cen
    C = np.array(
        [
            (-np.linalg.inv(E[f][:, :3].astype(np.float64)) @ E[f][:, 3].astype(np.float64)) * scale
            for f in INDICES
        ]
    )
    if (C @ n + d).mean() < 0:
        n, d = -n, -d
    return n, float(d)


def feature(rec, im, d, e, k, scale, plane=None):
    mask = rec["segmentation"]
    y, x = np.nonzero(mask)
    area = len(x)
    if area < 400 or area > 0.30 * mask.size:
        return
    bw, bh = np.ptp(x) + 1, np.ptp(y) + 1
    if min(bw, bh) < 14 or area / (bw * bh) < 0.15:
        return
    z = d[y, x]
    points = (
        (np.c_[x, y, np.ones(len(x))] @ np.linalg.inv(k).T * z[:, None] - e[:, 3])
        @ np.linalg.inv(e[:, :3]).T
        * scale
    )
    center = np.median(points, axis=0)
    radius = float(np.percentile(np.linalg.norm(points - center, axis=1), 80))
    if radius < 0.007 or radius > 0.235:
        return
    hist = (
        cv2.calcHist([im], [0, 1, 2], mask.astype("uint8"), [6] * 3, [0, 256] * 3).flatten() / area
    )
    border = bool(x.min() < 2 or y.min() < 2 or x.max() > 445 or y.max() > 333)
    score = float(rec["predicted_iou"] * 0.6 + rec["stability_score"] * 0.4)
    out = {
        "mask": mask,
        "area": area,
        "border": border,
        "score": score,
        "center": center,
        "radius": radius,
        "hist": hist,
    }
    h, w = mask.shape
    out["fill"] = float(area / (bw * bh))
    out["centrality"] = float(1 - np.hypot(x.mean() / w - 0.5, y.mean() / h - 0.5))
    out["edge_fraction"] = float(((x < 6) | (x >= w - 6) | (y < 6) | (y >= h - 6)).mean())
    if plane is not None:
        p = (
            (
                np.c_[x, y, np.ones(len(x))]
                @ np.linalg.inv(k.astype(np.float64)).T
                * z.astype(np.float64)[:, None]
                - e[:, 3].astype(np.float64)
            )
            @ np.linalg.inv(e[:, :3].astype(np.float64)).T
            * scale
        )
        out["height"] = float(np.percentile(p @ plane[0] + plane[1], 90))
    return out


def overlap(a, b):
    return (a["mask"] & b["mask"]).sum() / min(a["area"], b["area"])


def needs_light(im, group):
    """Add a second SAM pass only when proposal support and illumination are poor."""
    if len(group) >= 16:
        return False
    gray = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
    return gray.std() < 50 or gray.mean() < 110 or (gray < 48).mean() > 0.20


def merge_light(group, extra):
    # The original proposal wins near-duplicates. Keep distinct scales.
    merged = list(group)
    for b in extra:
        for a in merged:
            if ratio(a["area"], b["area"]) < 0.80:
                continue
            inter = np.count_nonzero(a["mask"] & b["mask"])
            if inter >= 0.80 * (a["area"] + b["area"] - inter):
                break
        else:
            merged.append(b)
    return merged


def ratio(x, y):
    return min(x, y) / max(x, y)


def metric(a, b):
    """Every feature depends only on the two observations."""
    r_rat = ratio(a["radius"], b["radius"])
    size = ratio(a["area"], b["area"])
    dist = float(
        np.linalg.norm(a["center"] - b["center"]) / (0.012 + 0.5 * (a["radius"] + b["radius"]))
    )
    color = float(np.sqrt(a["hist"] * b["hist"]).sum())
    cosine = float(a["embedding"] @ b["embedding"])
    return cosine, r_rat, size, color, dist


def affinity(pair, context):
    cosine, r_rat, size, color, dist = pair
    appearance = 0.75 * cosine + 0.25 * context
    # A close 3-D center supplies extra evidence. Large drift adds zero.
    return (
        0.54 * appearance
        + 0.125 * r_rat
        + 0.075 * size
        + 0.04 * color
        + 0.22 * np.exp(-dist * dist)
    )


def link(groups):
    tracks = []
    for j, group in enumerate(groups):
        for a in group:
            a["frame"] = j
        active = [t for t in tracks if j - t[-1]["frame"] <= 2]
        weights = np.zeros((len(active), len(group)))
        for i, t in enumerate(active):
            a = t[-1]
            avg = np.mean([r["embedding"] for r in t], axis=0)
            for k, b in enumerate(group):
                if ratio(a["radius"], b["radius"]) < RADIUS_RATIO_MIN:
                    continue
                sim = affinity(metric(a, b), float(avg @ b["embedding"]))
                # Zero benefit for an unmatched row prevents a marginal pair
                # from displacing a much stronger one in the assignment.
                weights[i, k] = max(0.0, sim - 0.45)
        used = set()
        for i, k in zip(*linear_sum_assignment(weights, maximize=True)):
            if weights[i, k] > 0:
                active[i].append(group[k])
                used.add(k)
        tracks.extend([[a] for k, a in enumerate(group) if k not in used])
    return tracks


def stitch(tracks, history):
    """Greedy disjoint merges using endpoints and all-view appearance."""
    import heapq

    queue = []
    live = set(range(len(tracks)))
    summary = {}

    def add(i):
        t = tracks[i]
        summary[i] = (
            {a["frame"] for a in t},
            float(np.median([a["radius"] for a in t])),
            np.mean([a["embedding"] for a in t], axis=0),
        )

    def offer(i, k):
        frames, radius, avg = summary[i]
        other, other_radius, other_avg = summary[k]
        med = ratio(radius, other_radius)
        if frames & other or med < 0.60:
            return
        context = float(avg @ other_avg)
        a, b = min(
            ((a, b) for a in tracks[i] for b in tracks[k]),
            key=lambda q: abs(q[0]["frame"] - q[1]["frame"]),
        )
        gap = abs(a["frame"] - b["frame"])
        if not 1 <= gap <= 5 or ratio(a["radius"], b["radius"]) < RADIUS_RATIO_MIN:
            return
        pair = metric(a, b)
        sim = float(affinity(pair, context))
        if sim < 0.47:
            return
        cosine, r_rat, size, color, dist = pair
        info = {
            "frames": [sorted(frames), sorted(other)],
            "gap": gap,
            "endpoints": [a["frame"], b["frame"]],
            "radius_ratio": r_rat,
            "median_radius_ratio": med,
            "dist": dist,
            "color": color,
            "sim": sim,
            "cosine": cosine,
            "area_ratio": size,
            "context": context,
        }
        heapq.heappush(queue, (-sim, i, k, info))

    for i in range(len(tracks)):
        add(i)
        for k in range(i):
            offer(k, i)
    while queue:
        _, i, k, info = heapq.heappop(queue)
        if i not in live or k not in live:
            continue
        live.difference_update((i, k))
        m = len(tracks)
        tracks.append(sorted(tracks[i] + tracks[k], key=lambda a: a["frame"]))
        history.append(info)
        add(m)
        for h in sorted(live):
            offer(h, m)
        live.add(m)
    tracks[:] = [tracks[i] for i in sorted(live)]


def rank(t):
    # Heights saturate: a tall background region has no unlimited advantage.
    values = []
    for a in t:
        height = np.clip((a["height"] - PLANAR_TAU_M) / 0.065, 0.0, 1.0)
        large = np.clip((a["area"] / a["mask"].size - 0.15) / 0.15, 0.0, 1.0)
        values.append(
            a["score"]
            + 0.30 * a["contrast"]
            + 0.14 * height
            + 0.05 * a["fill"]
            + 0.05 * a["centrality"]
            - 0.23 * a["border"]
            - 0.16 * min(1.0, 5 * a["edge_fraction"])
            - 0.18 * large
        )
    e = np.stack([a["embedding"] for a in t])
    agreement = float((e @ e.T)[np.triu_indices(len(t), k=1)].mean())
    stability = np.exp(-np.std(np.log([a["radius"] for a in t])))
    # A stable visible area helps distinguish a consistent outline from a
    # changing fragment. The dispersion of log area ignores absolute scale.
    shape = np.exp(-np.std(np.log([a["area"] for a in t])))
    return float(
        np.mean(values) + 0.07 * len(t) + 0.16 * agreement + 0.07 * stability + 0.14 * shape
    )


def associate(groups, replacements=None, merges=None):
    tracks = link(groups)
    stitch(tracks, merges if merges is not None else [])
    return select_tracks(tracks, replacements)


def select_tracks(tracks, replacements):
    tracks = [
        t for t in tracks if len(t) >= 3 and np.median([a["height"] for a in t]) >= PLANAR_TAU_M
    ]

    chosen = []
    for t in sorted(tracks, key=rank, reverse=True):
        overlaps = []
        for index, u in enumerate(chosen):
            shared = [(a, b) for a in t for b in u if a["frame"] == b["frame"]]
            if sum(overlap(a, b) > 0.65 for a, b in shared) >= 0.5 * min(len(t), len(u)):
                overlaps.append((index, u, shared))
        if not overlaps:
            if len(chosen) < TRACK_LIMIT:
                chosen.append(t)
            continue
        if len(overlaps) != 1:
            continue
        index, u, shared = overlaps[0]
        area_t = float(np.mean([a["area"] for a in t]))
        area_u = float(np.mean([b["area"] for b in u]))
        covered = sum((a["mask"] & b["mask"]).sum() / b["area"] > 0.75 for a, b in shared)
        score = float(np.mean([a["score"] for a in t]))
        if (
            area_t > 1.5 * area_u
            and covered >= 0.5 * min(len(t), len(u))
            and len(t) >= len(u) - 1
            and score >= 0.88
        ):
            chosen[index] = t
            if replacements is not None:
                replacements.append(
                    {
                        "index": index,
                        "mean_area_before": area_u,
                        "mean_area_after": area_t,
                        "covered_frames": int(covered),
                        "lengths": [len(u), len(t)],
                        "mean_score": score,
                    }
                )
    return chosen


def crop(im, mask):
    y, x = np.where(mask)
    roi = np.where(mask[..., None], im, 127)[y.min() : y.max() + 1, x.min() : x.max() + 1]
    h, w = roi.shape[:2]
    sz = int(max(h, w) / 0.85)
    tile = np.full((sz, sz, 3), 127, np.uint8)
    a, b = (sz - h) // 2, (sz - w) // 2
    tile[a : a + h, b : b + w] = roi
    return Image.fromarray(tile)


def run(s):
    import torch

    meta = prepare(s)
    load()
    torch.manual_seed(0)
    np.random.seed(0)
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    with torch.inference_mode():
        pred = NET.inference(
            image=[r["path"] for r in meta["files"][:11]],
            process_res=448,
            process_res_method="upper_bound_resize",
            export_dir=None,
        )
    torch.cuda.synchronize()
    depth, E, K, rgb = (
        pred.depth,
        pred.extrinsics[:, :3, :4],
        pred.intrinsics,
        pred.processed_images,
    )
    assert depth.shape == (11, 336, 448) and rgb.shape == (11, 336, 448, 3)
    assert (
        np.isfinite(depth).all()
        and depth.min() > 0
        and np.isfinite(K).all()
        and np.isfinite(E).all()
    )
    assert np.allclose(np.linalg.det(E[:, :3, :3]), 1.0, atol=0.012)
    y, x = np.mgrid[48:461:64, 64:589:80]
    a = (
        cv2.imread(meta["files"][-1]["path"], -1).astype("float32")[y, x]
        * meta["depth_scale_mm"]
        / 1000
    )
    b = cv2.resize(depth[0], (640, 480))[y, x]
    keep = (a > 0.1) & (a < 4) & np.isfinite(b) & (b > 0)
    if keep.sum() < 15:
        raise ValueError("scale_reference_invalid")
    a, b = a[keep], b[keep]
    scale = float(np.median(a / b))
    dp = Path("scenes") / (s + ".npz")
    np.savez_compressed(dp, depth=depth, E=E, K=K, rgb=rgb, scale_a=a, scale_b=b)
    finish_scene(s, dp, depth, E, K, rgb, scale, len(a), time.monotonic() - start)


def extract_groups(rgb, depth, E, K, scale, plane):
    import gc

    import torch

    def proposals(image, idx):
        # Only the generator sees the optional contrast adjustment.
        records = GEN.generate(image)
        rows = [feature(r, rgb[idx], depth[idx], E[idx], K[idx], scale, plane) for r in records]
        return [r for r in rows if r is not None]

    groups, enhanced = [], []
    with torch.inference_mode():
        for idx in INDICES:
            im = np.ascontiguousarray(rgb[idx])
            group = proposals(im, idx)
            if needs_light(im, group):
                enhanced.append(idx)
                group = merge_light(group, proposals(normalize_light(im), idx))
            groups.append(group)

        torch.cuda.synchronize()
        started = time.monotonic()
        torch.cuda.empty_cache()
        model = load_encoder()
        try:
            tokens = dense_tokens(model, rgb)
        finally:
            del model
            gc.collect()
            torch.cuda.empty_cache()
        for g, features in zip(groups, tokens):
            pool(g, features)
    return groups, enhanced, time.monotonic() - started


def finish_scene(s, dp, depth, E, K, rgb, scale, samples, da3_s):
    import torch

    mid = time.monotonic()
    plane = table_plane(depth, E, K, scale)
    groups, enhanced, encoder_s = extract_groups(rgb, depth, E, K, scale, plane)
    det = time.monotonic()

    replacements = []
    merges = []
    tracks = associate(groups, replacements, merges)
    names = []
    for k, t in enumerate(tracks):
        n = f"s{s}_t{k:02d}"
        dest = Path("inputs") / n
        dest.mkdir(exist_ok=True)
        idx = [INDICES[r["frame"]] for r in t]
        masks = np.stack([r["mask"] for r in t])
        tiles = [crop(rgb[i], mask) for i, mask in zip(idx, masks)]
        scores = []
        for r, i in zip(t, idx):
            sharp = np.var(
                cv2.Laplacian(cv2.cvtColor(rgb[i], cv2.COLOR_RGB2GRAY), cv2.CV_64F)[r["mask"]]
            )
            scores.append(
                float(
                    r["score"]
                    - 0.4 * r["border"]
                    + 0.15 * np.log(r["area"])
                    + 0.024 * np.log1p(sharp)
                )
            )
        best = int(np.argmax(scores))
        tiles[best].save(dest / "crop.png")
        Image.fromarray(np.hstack([np.asarray(tile.resize((138, 138))) for tile in tiles])).save(
            dest / "views.jpg", quality=94
        )
        np.savez_compressed(dest / "masks.npz", mask=masks, indices=idx)
        save(
            dest / "l0.json",
            {
                "name": n,
                "scene": s,
                "indices": idx,
                "quality": scores,
                "crop_idx": idx[best],
                "crop_sha": sha(dest / "crop.png"),
                "mask_sha": sha(dest / "masks.npz"),
                "views": [
                    {
                        k: v
                        for k, v in r.items()
                        if k
                        not in (
                            "mask",
                            "hist",
                            "embedding",
                            "fill",
                            "centrality",
                            "edge_fraction",
                            "contrast",
                        )
                    }
                    for r in t
                ],
            },
        )
        names.append(n)
    save(
        dp.with_suffix(".json"),
        {
            "scene": s,
            "names": names,
            "scale": scale,
            "samples": samples,
            "da3_sha": sha(dp),
            "da3_s": da3_s,
            "sam_s": det - mid,
            "association_s": time.monotonic() - det,
            "peak_mib": torch.cuda.max_memory_allocated() / 2**20,
            "proposals": [len(g) for g in groups],
            "params": PARAMS,
            "clahe_indices": enhanced,
            "dino_s": encoder_s,
            "dino_dtype": DINO_DTYPE,
            "planar_mode": PLANAR_MODE,
            "planar_tau_m": PLANAR_TAU_M,
            "table_plane": [*map(float, plane[0]), plane[1]],
            "radius_ratio_min": RADIUS_RATIO_MIN,
            "track_limit": TRACK_LIMIT,
            "stitched_merges": len(merges),
            "stitch_records": merges,
            "whole_over_subpart_replacements": len(replacements),
            "replacement_records": replacements,
        },
    )
    print("shared", s, names, flush=True)
