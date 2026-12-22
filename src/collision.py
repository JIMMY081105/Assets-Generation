"""One fixed cleanup, one capped CoACD call and a mechanical aperture test."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import trimesh as tm
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.ndimage import minimum_filter

from b_orientation import clearance, opening, top_z


TIMEOUT_S = 180
PARAMS = dict(threshold=.03, max_convex_hull=48, preprocess_mode="off",
              resolution=1800, mcts_nodes=12, mcts_iterations=60, mcts_max_depth=3,
              merge=True, decimate=True, max_ch_vertex=128, seed=0)


def write_json(p, data):
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False,
                              default=lambda x: x.tolist()), encoding="utf-8")
    tmp.replace(p)


def info(mesh):
    return dict(vertices=len(mesh.vertices), faces=len(mesh.faces),
                watertight=mesh.is_watertight, winding_consistent=mesh.is_winding_consistent,
                euler_number=mesh.euler_number, dimensions_m=mesh.extents,
                volume_m3=float(mesh.volume) if mesh.is_volume else None)

def components(mesh):
    # Group faces by shared edges, never join floaters at isolated vertices.
    i, j = mesh.face_adjacency.T
    graph = coo_matrix((np.ones(len(i)), (i,j)), shape=(len(mesh.faces),)*2)
    _, group = connected_components(graph, directed=False)
    sizes = np.bincount(group)
    return (group == np.argmax(sizes)), sizes


def protected_surface(mesh):
    if not mesh.is_watertight:
        return False
    if not mesh.is_volume:
        mesh.fix_normals(multibody=False)
    return (mesh.is_volume and np.isfinite(mesh.volume) and mesh.volume > 1e-7
            and components(mesh)[0].mean() >= .85)


def geometry(raw, out):
    if not np.isfinite(raw.vertices).all() or len(raw.faces) < 4:
        raise ValueError("geometry_invalid_mesh")
    before = raw.copy()
    raw_ok = protected_surface(before)
    merged = raw.copy()
    merged.merge_vertices()
    merged_ok = protected_surface(merged)
    m = merged.copy()
    keep = m.unique_faces() & m.nondegenerate_faces(height=1e-9)
    m.update_faces(keep)
    m.remove_unreferenced_vertices()
    rec = dict(raw=info(raw), merged=info(merged), raw_protected=bool(raw_ok),
               merged_protected=bool(merged_ok), cleanup_candidate=info(m) if len(m.faces) else None,
               cleanup_rejected_faces=int((~keep).sum()), cleanup_fallback=None)
    if (raw_ok or merged_ok) and (len(m.faces) < 4 or not m.is_watertight or not m.is_volume
                                 or not np.isfinite(m.volume) or m.volume <= 1e-7
                                 or components(m)[0].mean() < .85):
        m = before if raw_ok else merged
        rec["cleanup_fallback"] = "raw" if raw_ok else "merged"
    if len(m.faces) < 4:
        write_json(out / "surface_diagnostics.json", rec)
        raise ValueError("geometry_degenerate")
    largest, sizes = components(m)
    rec.update(cleaned=info(m), disconnected_count=len(sizes), largest_frac=float(largest.mean()),
               largest_component_faces=int(max(sizes)),
               removed_bad_faces=0 if rec["cleanup_fallback"] else int((~keep).sum()))
    if largest.mean() < .85:
        write_json(out / "surface_diagnostics.json", rec)
        raise ValueError("geometry_fragmented")
    m.update_faces(largest)
    m.remove_unreferenced_vertices()
    prep = dict(method="dominant shell, triangle/quad boundary fill, winding correction",
                removed_component_faces=int((~largest).sum()))
    if not m.is_watertight:
        prep["small_boundary_patch"] = bool(tm.repair.fill_holes(m))
    m.fix_normals(multibody=False)
    delta = np.r_[np.mean(m.bounds[:,:2],axis=0),m.bounds[0,2]]
    m.apply_translation(-delta)
    rec.update(repair=prep, final=info(m), shift_m=delta)
    write_json(out / "surface_diagnostics.json", rec)
    if not m.is_volume or not np.isfinite(m.volume) or m.volume < 1e-7:
        raise ValueError("geometry_not_closed_positive_volume")
    if not np.isfinite(m.extents).all() or m.extents.min() < .005 or m.extents.max() > .6:
        raise ValueError("geometry_out_of_scale")
    return m, rec, delta


def paint(m, a, scale, offset, basis):
    # Mesh is in reference camera coordinates, not DA3 world coordinates.
    # E0 maps DA3 world -> first camera. E_i maps world -> camera i.
    E0 = a["E0"].astype(float)
    points = (((np.asarray(m.vertices)+offset)@basis)/scale-E0[:3,3])@np.linalg.inv(E0[:3,:3]).T
    normals = m.vertex_normals@basis@E0[:3,:3]
    sums = np.zeros((len(points),3))
    weights = np.zeros(len(points))
    stats = []
    for img,mask,depth,K,E in zip(a["rgb"],a["mask"],a["depth"],a["K"],a["E"]):
        pc = points@E[:3,:3].T+E[:3,3]
        p = pc@K.T
        uv = np.rint(p[:,:2]/p[:,2:3]).astype(int)
        H,W = mask.shape
        x,y = uv.T
        good = (pc[:,2]>0)&(x>=0)&(x<W)&(y>=0)&(y<H)
        x,y = x.clip(0,W-1), y.clip(0,H-1)
        zbuf = np.full((H,W),np.inf)
        np.minimum.at(zbuf,(y[good],x[good]),pc[good,2])
        zmin = minimum_filter(zbuf,3)[y,x]
        facing = -np.sum(pc*(normals@E[:3,:3].T),axis=1)/np.linalg.norm(pc,axis=1)
        projected = good & mask[y,x]
        visible = projected & (facing>.08) & ((pc[:,2]-zmin)*scale<.006)
        residual = np.abs(pc[:,2]-depth[y,x])*scale
        weight = np.where(visible, facing**2/(1+(residual/.025)**2),0.)
        sums += weight[:,None]*img[y,x].astype(float)
        weights += weight
        stats.append(dict(mask_fraction=projected.mean(),visible_fraction=visible.mean(),
                          visible_depth_MAE_m=residual[visible].mean() if visible.any() else None))
    seen = weights>0
    if seen.sum() < 30: raise ValueError("geometry_insufficient_color")
    color = np.zeros_like(sums)
    color[seen]=sums[seen]/weights[seen,None]
    # Use locally weighted neighbours for hidden areas, without interpreting
    # those colours as measurements. Include surface normal in the search.
    feat = np.column_stack([m.vertices,m.vertex_normals*.01])
    dist,idx = cKDTree(feat[seen]).query(feat[~seen],k=10)
    weights = 1/(dist+.0003)**2
    color[~seen]=np.sum(color[seen][idx]*weights[:,:,None],axis=1)/weights.sum(axis=1)[:,None]
    m.visual.vertex_colors = np.clip(np.rint(color),0,255).astype(np.uint8)
    return dict(method="mask + vertex z-buffer + facing/depth weighted RGB; hidden vertices filled by 10 neighbours in position/normal space",
                observed_vertices=int(seen.sum()), fraction_observed=seen.mean(),
                interpolated_vertices=int((~seen).sum()), per_view=stats)
def worker(out, temp, params):
    import coacd
    coacd.set_log_level("info")
    vis = tm.load(out/"visual.ply",process=False,force="mesh")
    mesh = coacd.Mesh(np.asarray(vis.vertices,dtype="f8"),np.asarray(vis.faces,dtype="i4"))
    start = time.monotonic()
    parts = coacd.run_coacd(mesh, **params)
    elapsed = time.monotonic()-start
    if not 1<=len(parts)<=params["max_convex_hull"]:
        raise RuntimeError(f"Invalid hull count {len(parts)}")
    for j,(v,f) in enumerate(parts):
        # Canonical convex hull of the returned CoACD vertices, with consistent normals.
        m = tm.Trimesh(v,f,process=False).convex_hull
        if not m.is_volume: raise ValueError(f"Degenerate CoACD piece {j}")
        m.export(temp/f"hull_{j:03d}.obj",digits=11, include_normals=False,include_color=False)
    write_json(temp/"timing.json",dict(runtime_s=elapsed,hulls=len(parts)))


def decompose(out):
    dest = out / "hulls"
    dest.mkdir(exist_ok=True)
    log = out / "coacd_01.log"
    rec = dict(params=PARAMS, timeout_s=TIMEOUT_S, log=log.name)
    threads = max(1, min(4, int(os.environ.get("ZT_COACD_THREADS", "4"))))
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_THREAD_LIMIT=str(threads),
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    begin = time.monotonic()
    with log.open("w", encoding="utf-8") as stream:
        print(json.dumps(rec), file=stream, flush=True)
        try:
            proc = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                                   "--worker", str(out)], stdout=stream, stderr=subprocess.STDOUT,
                                  timeout=TIMEOUT_S, env=env)
        except subprocess.TimeoutExpired as exc:
            print("TIMEOUT", file=stream)
            raise ValueError("coacd_timeout") from exc
        if proc.returncode < 0:
            raise OSError("CoACD process signal " + str(-proc.returncode))
        if proc.returncode == 74:
            raise OSError("CoACD dependency or file failure")
        if proc.returncode:
            raise ValueError("coacd_invalid_output")
    rec.update(json.loads((dest / "timing.json").read_text(encoding="utf8")))
    rec.update(wall_s=time.monotonic()-begin, threads=threads)
    return rec


def cavity(m, parts, probe):
    h = m.extents[2]
    center, rim_z = probe["center_xy_m"], probe["rim_z_m"]
    tri = np.concatenate([p.triangles for p in parts],axis=0)
    floor = top_z(tri,center)
    floor_visual = top_z(m.triangles,center)
    z = max(floor,floor_visual)+.003
    rc=rv=0.
    while z < rim_z-.020:
        rc = clearance(tri,center,z)
        rv = clearance(m.triangles,center,z)
        if min(rc,rv) > .023: break
        z += .001
    # Width estimate from opposed visual surfaces at half height. The first
    # two radial crossings exclude the handle outside the body wall.
    arcs = np.linspace(0,2*np.pi,96,endpoint=False)
    edges = tm.intersections.mesh_plane(m,[0,0,1],[0,0,h/2])[:,:,:2]-center
    widths=[]
    for a in arcs:
        local = edges @ np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
        u,w = local[:,0],local[:,1]
        good = (u[:,1]>0)!=(w[:,1]>0)
        u,w = u[good],w[good]
        r = np.sort((u[:,0]*w[:,1]-w[:,0]*u[:,1])/(w[:,1]-u[:,1]))
        r=r[r>0]
        if len(r)>=2: widths.append(r[1]-r[0])

    return dict(center_xy_m=center, radius_m=min(rc,rv),rim_z_m=rim_z,
                floor_z_m=floor, floor_visual_z_m=floor_visual,
                clear_above_z_m=z, visual_clear_radius_m=rv, collision_clear_radius_m=rc,
                clear_for_three_vertical_drops=bool(min(rc,rv)>.023 and z<rim_z-.020 and len(parts)>1 and floor>0),
                wall_midheight_m_p10_p50_p90=np.quantile(widths,[.1,.5,.9]) if widths else None,
                wall_rays=len(widths),
                method="Rim centre by robust fit. Minimum lip peak over 24 sectors. Centre floor from vertical triangle intersections. Exact projected edge clearance above stated z for all triangles. Midheight wall width by radial section.")


def construct(name):
    begin = time.monotonic()
    track=Path("inputs")/name/"track.npz"
    out=Path("objects")/name
    out.mkdir(parents=True,exist_ok=True)
    with np.load(track,allow_pickle=False) as a:
        ratio = a["scale_a"].astype(float)/a["scale_b"].astype(float)
        if not (np.isfinite(ratio).all() and ratio.min()>0): raise ValueError("geometry_invalid_scale")
        scale = np.median(ratio)
        basis = a["basis"].astype(float)
        if not np.allclose(basis@basis.T,np.eye(3),atol=1e-6) or np.linalg.det(basis)<.999:
            raise ValueError("geometry_invalid_basis")
        v = (a["v"].astype(float)@basis.T)*scale
        off = np.r_[np.mean([v[:,:2].min(0),v[:,:2].max(0)],axis=0),v[:,2].min()]
        raw=tm.Trimesh(v-off,a["f"],process=False)
        m,diag,delta = geometry(raw,out)
        off += delta
        color=paint(m,a,scale,off,basis)
        pose=np.eye(4)
        pose[:3,:3],pose[:3,3]=basis.T,basis.T@off
        record=dict(name=name, input_sha256=hashlib.sha256(track.read_bytes()).hexdigest(),
            scale_m_per_DA3_unit=scale, scale_samples=len(ratio),
            scale_ratio_p10_p50_p90=np.quantile(ratio,[.1,.5,.9]), axis="Z-up, lower bound z=0",
            scale_method="median sparse sensor depth (m) / DA3 depth (reference frame); spread is diagnostic, not object size accuracy",
            pose_method="DA3 layout and automatic OBB ranking by opening, support area and plane alignment. Column vectors. Transform asset coordinates to reference camera in metres.",
            asset_to_first_camera_m=pose, surface=diag, color=color)
    m.export(out/"visual.ply")
    m = tm.load(out/"visual.ply",process=False,force="mesh")
    if not m.is_volume or m.visual.kind!="vertex": raise ValueError("geometry_invalid_ply")
    probe = opening(m.vertices, m.triangles)
    record.update(is_container=bool(probe["detected"]), aperture_screen=probe,
                  dimensions_m=m.extents,volume_m3=m.volume,cavity=None,
                  coacd_attempts=[],geometry_s=time.monotonic()-begin)
    record["dimensions_pre_adjust_m"] = m.extents
    write_json(out/"geometry_pre.json",record)
    attempt = decompose(out)
    record["coacd_attempts"].append(attempt)
    parts = [tm.load(p, process=False, force="mesh") for p in sorted((out / "hulls").glob("*.obj"))]
    if len(parts) != attempt["hulls"] or not all(p.is_volume and p.is_convex for p in parts):
        raise ValueError("coacd_invalid_hulls")
    from support_adjust import adjust
    m, parts, probe = adjust(out, m, parts, record, basis, off, opening, cavity)
    record.update(coacd_s=attempt["runtime_s"], hull_count=len(parts),
                  sum_hull_volume_m3=sum(float(p.volume) for p in parts),
                  collision_bounds_m=tm.util.concatenate(parts).bounds)
    if record["is_container"]:
        try:
            record["cavity"] = attempt["cavity"] = cavity(m, parts, probe)
        except ValueError as exc:
            write_json(out / "aperture_failure.json", dict(details=str(exc), evidence=record))
            raise ValueError("cavity_no_floor") from exc
    record.update(total_s=time.monotonic()-begin)
    write_json(out / "geometry.json", record)
    if record["is_container"] and not record["cavity"]["clear_for_three_vertical_drops"]:
        raise ValueError("cavity_blocked")
    print(name, m.extents, "m", m.volume, "m^3", len(parts), "hulls",
          "aperture", record["cavity"], "elapsed", record["total_s"], flush=True)


def run(n):
    try:
        construct(n)
    except Exception as exc:
        out = Path("objects") / n
        if out.exists():
            write_json(out / "geometry_error.json", dict(error=str(exc), type=type(exc).__name__))
        raise


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--worker":
        raise SystemExit("This entry is only for the CoACD child")
    folder = Path(sys.argv[2])
    try:
        worker(folder, folder / "hulls", PARAMS)
    except (ImportError, OSError) as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit(74) from exc
