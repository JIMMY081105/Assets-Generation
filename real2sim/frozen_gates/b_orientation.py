"""Geometry-only orientation and cavity evidence. All lengths in metres."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull, QhullError
import trimesh as tm


def camera_up(depth, K, scale):
    """Dominant near-horizontal DA3 plane, signed towards the camera."""
    y, x = np.mgrid[2:depth.shape[0]:6, 2:depth.shape[1]:6]
    xyz = np.stack((x, y, np.ones_like(x)), axis=-1) @ np.linalg.inv(K).T
    pts = (xyz * depth[y, x, None] * scale).reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(1) & (pts[:, 2] > .1) & (pts[:, 2] < 4)]
    best = 0
    # For perspective images, camera -Y is screen up and -Z points towards
    # the viewer. This fallback is a fixed convention, shared by every scene.
    up = np.array([0., -.8, -.6])
    if len(pts) >= 80:
        ia, ib, ic = np.random.default_rng(0).integers(0, len(pts), (3, 256))
        normals = np.cross(pts[ib] - pts[ia], pts[ic] - pts[ia])
        for n, p in zip(normals, pts[ia]):
            length = np.linalg.norm(n)
            if length < 1.e-8:
                continue
            n = n / length
            if n @ p > 0:
                n = -n
            if n[1] > .05 or n[2] > -.12 or abs(n[0]) > .6:
                continue
            mask = np.abs(pts @ n - p @ n) < .009
            count = int(mask.sum())
            if count > max(best, .1 * len(pts)):
                center = pts[mask].mean(0)
                v = np.linalg.svd(pts[mask] - center, full_matrices=False)[2][-1]
                up = v if v @ center < 0 else -v
                best = count
    return up, dict(plane_inliers=best, plane_samples=len(pts),
                    direction_camera0=up, method="DA3 RANSAC" if best else "camera convention")


def top_z(tri,xy):
    """Exact top surface at an XY sample via barycentric interpolation."""
    a,b,c=tri.transpose(1,0,2)
    dx,dy = (xy-a[:,:2]).T
    bx,by = (b[:,:2]-a[:,:2]).T
    cx,cy = (c[:,:2]-a[:,:2]).T
    det = bx*cy-by*cx
    denom = np.where(np.abs(det)>1e-16, det, 1.)
    u,v = (dx*cy-dy*cx)/denom,(dy*bx-dx*by)/denom
    ok = (np.abs(det)>1e-16)&(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)
    if not ok.any(): raise ValueError("Uncovered floor")
    return float((a[ok,2]+u[ok]*(b[ok,2]-a[ok,2])+v[ok]*(c[ok,2]-a[ok,2])).max())

def clearance(tri, center, z):
    """Closest surface (in XY) anywhere above z on a mesh or union of hulls.

    Project each triangle clipped to the upper half space. Test its projected
    edges and the new cut edges. If the centre is covered return zero.
    """
    if top_z(tri,center)>=z: return 0.
    t=tri[tri[:,:,2].max(axis=1)>=z]
    t=t-np.r_[center,z]
    a,b = t,np.roll(t,-1,axis=1)
    aok,bok=a[:,:,2]>=0,b[:,:,2]>=0
    # For each straddling edge use the intersection point.
    dd = b-a
    hit = a + dd * (-a[:,:,2]/np.where(aok^bok,dd[:,:,2],1))[:,:,None]
    hi,lo = np.where(aok[:,:,None],a,hit),np.where(bok[:,:,None],b,hit)
    good = aok|bok
    split = hit[aok^bok].reshape(-1,2,3)
    A = np.concatenate([hi[good],split[:,0]])[:,:2]
    B = np.concatenate([lo[good],split[:,1]])[:,:2]
    D=B-A
    lam = (-np.sum(A*D,axis=1)/np.maximum(np.sum(D*D,axis=1),1e-30)).clip(0,1)
    return float(np.linalg.norm(A+D*lam[:,None],axis=1).min())


def opening(v, triangles):
    """Score the upper end. A recessed floor must be enclosed in all azimuths.

    Fit a lip centre from high vertices and use only the visual mesh here.
    Mechanical clearance of all actual collision pieces is checked later.
    """
    h = v[:, 2].max()
    lip = v[v[:, 2] > .935 * h]
    report = dict(detected=False, lip_vertices=len(lip))
    if len(lip) < 24:
        return dict(report, reason="sparse_lip")
    seed_r = np.median(np.linalg.norm(lip[:, :2], axis=1))
    res = least_squares(lambda x: np.linalg.norm(lip[:, :2] - x[:2], axis=1) - x[2],
                        [0., 0., seed_r], loss="soft_l1", f_scale=.001, max_nfev=35)
    center = res.x[:2]
    az = np.arctan2(lip[:, 1] - center[1], lip[:, 0] - center[0])
    bins = np.floor((az + np.pi) * 24 / (2 * np.pi)).astype(int) % 24
    peaks = np.zeros(24)
    np.maximum.at(peaks, bins, lip[:, 2])
    report.update(center_xy_m=center, lip_sectors=int((peaks > 0).sum()))
    if min(peaks) <= 0:
        return dict(report, reason="discontinuous_lip")
    try:
        floor = top_z(triangles, center)
    except ValueError:
        return dict(report, reason="no_floor")
    rim = float(min(peaks))
    depth = rim - floor
    report.update(rim_z_m=rim, floor_visual_z_m=floor, depth_m=depth)
    if depth < max(.012, .20 * h):
        return dict(report, reason="no_deep_recess")
    radius = clearance(triangles, center, floor + .65 * depth)
    report["visual_probe_radius_m"] = radius
    if radius < .012:
        return dict(report, reason="narrow_recess")
    return dict(report, detected=True, reason="enclosed_recess")


def basis_from_mesh(mesh, scale, up):
    """Rank +/- axes of the inferred OBB. No trial simulation or class cue."""
    axes = tm.bounds.oriented_bounds(mesh)[0][:3, :3]
    candidates = []
    for z in np.vstack((axes, -axes)):
        # Horizontal axis most aligned with screen right.
        x = axes[np.argmax(np.abs(axes[:, 0]) - 2 * np.abs(axes @ z))]
        if x[0] < 0:
            x = -x
        basis = np.stack((x, np.cross(z, x), z))
        points = (np.asarray(mesh.vertices) @ basis.T) * scale
        points -= np.r_[(points.min(0)[:2] + points.max(0)[:2]) / 2, points[:, 2].min()]
        whd = np.ptp(points, axis=0)
        base = points[points[:, 2] < max(.001, .03 * whd[2]), :2]
        fraction = 0.
        if len(base) >= 3:
            try:
                fraction = float(ConvexHull(base).volume / np.prod(whd[:2]))
            except QhullError:
                pass
        probe = opening(points, points[mesh.faces])
        alignment = float(up @ z)
        score = 4. * int(probe["detected"]) + alignment + .8 * fraction
        candidates.append(dict(basis=basis, opening=probe, score=score,
                               support_area_fraction=fraction, up_alignment=alignment))
    winner = int(np.argmax([v["score"] for v in candidates]))
    basis = candidates[winner]["basis"]
    if not np.allclose(basis @ basis.T, np.eye(3), atol=1e-6) or np.linalg.det(basis) < .999:
        raise ValueError("pose_invalid_basis")
    return basis, dict(index=winner, candidates=candidates,
                       rule="4 * enclosed recess + DA3 plane alignment + 0.8 * support area fraction")
