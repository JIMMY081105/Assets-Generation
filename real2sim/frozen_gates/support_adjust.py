"""Rigid C2b-B pre-settle on blind CoACD hulls. Constants and solver from
support_adjust_gravity_proto.py (SHA-256 a224195789a56a66a38790ad1ee378e923e7a82b1c6aaf2ff8b4403300e1d857).
Both aperture guards are applied to the reloaded candidate in adjust().
"""
import numpy as np
import mujoco as mj
import trimesh

DENSITY = 1000.0
KAPPA_STAGE1 = 2.0
KAPPA_STAGE2 = 10.0
DURATION_STAGE1 = 1.0
DURATION_STAGE2 = 1.0
FRICTION = (0.5, 0.001, 0.0001)
SOLREF = "0.0008 1"
SOLIMP = "0.98 0.999 0.001"
DT = 0.00025
DURATION = 2.0
GAP = 0.0002
SPEED_TOL = 1e-3
STILL_WINDOW = 0.25
STILL_DEG = 0.05
NOOP_DEG = 0.1
MAX_DEG = 30.0
CONTAINER_MAX_DEG = 10.0
DOWN = np.array([0.0, 0.0, -1.0])


def rotation_to(a, b):
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.clip(a @ b, -1, 1))
    s = np.linalg.norm(v)
    if s < 1e-12:
        if c > 0:
            return np.eye(3)
        ax = np.cross(a, [1.0, 0, 0])
        if np.linalg.norm(ax) < 1e-6:
            ax = np.cross(a, [0, 1.0, 0])
        ax /= np.linalg.norm(ax)
        return 2 * np.outer(ax, ax) - np.eye(3)
    k = v / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    ang = np.arctan2(s, c)
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K


def _fmt(a):
    return " ".join("%.10g" % x for x in np.asarray(a).ravel())


def build_xml(parts, mesh):
    m = mesh.copy()
    m.density = DENSITY
    mass, com, I = float(m.mass), np.asarray(m.center_mass), np.asarray(m.moment_inertia)
    zmin = min(float(np.asarray(p.vertices)[:, 2].min()) for p in parts)
    assets = "".join(f'<mesh name="P{i:03d}" vertex="{_fmt(p.vertices)}" face="{_fmt(np.asarray(p.faces, int))}"/>'
                     for i, p in enumerate(parts))
    geoms = "".join(f'<geom type="mesh" mesh="P{i:03d}" solref="{SOLREF}" solimp="{SOLIMP}" friction="{_fmt(FRICTION)}"/>'
                    for i in range(len(parts)))
    c_lin = KAPPA_STAGE1 * mass
    c_rot = KAPPA_STAGE1 * float(np.linalg.eigvalsh(I).max())
    full = f"{I[0,0]:.10g} {I[1,1]:.10g} {I[2,2]:.10g} {I[0,1]:.10g} {I[0,2]:.10g} {I[1,2]:.10g}"
    xml = f"""<mujoco model="presettle"><compiler angle="radian" inertiafromgeom="false"/>
<option gravity="0 0 -9.81" timestep="{DT}" integrator="implicitfast" solver="Newton" iterations="80" cone="elliptic"/>
<asset>{assets}</asset><worldbody><geom type="plane" name="table" size="1 1 0.03"/>
<body name="object" pos="0 0 {GAP - zmin:.10g}">
<joint name="tx" type="slide" axis="1 0 0" damping="{c_lin:.10g}"/><joint name="ty" type="slide" axis="0 1 0" damping="{c_lin:.10g}"/>
<joint name="tz" type="slide" axis="0 0 1" damping="{c_lin:.10g}"/><joint name="rot" type="ball" damping="{c_rot:.10g}"/>
<inertial mass="{mass:.10g}" pos="{_fmt(com)}" fullinertia="{full}"/>{geoms}</body></worldbody></mujoco>"""
    return xml, dict(mass_kg=mass, com_m=com.tolist(), damping_lin=c_lin, damping_rot=c_rot)


def presettle(parts, mesh, is_container=False):
    xml, info = build_xml(parts, mesh)
    model = mj.MjModel.from_xml_string(xml)
    data = mj.MjData(model)
    bid = model.body("object").id
    n = round(DURATION / DT)
    w = round(STILL_WINDOW / DT)
    split = round(DURATION_STAGE1 / DT)
    assert n == split + round(DURATION_STAGE2 / DT) and len(model.dof_damping)==6
    first = model.dof_damping.copy()
    hist = []
    for i in range(n + 1):
        if i:
            if i == split + 1:
                model.dof_damping[:] = first * (KAPPA_STAGE2 / KAPPA_STAGE1)
            mj.mj_step(model, data)
        if i >= n - w:
            mj.mj_forward(model, data)
            hist.append(data.xmat[bid].reshape(3, 3).copy())
    Rf = hist[-1]
    lin_speed = float(np.linalg.norm(data.qvel[:3]))
    dR = max(float(np.degrees(np.arccos(np.clip((np.trace(Rf.T @ R) - 1) / 2, -1, 1)))) for R in hist)
    d = Rf.T @ DOWN
    theta = float(np.degrees(np.arccos(np.clip(d @ DOWN, -1, 1))))
    rec = dict(info, dt_s=DT, duration_s=DURATION, still_window_s=STILL_WINDOW,
               final_lin_speed_m_s=lin_speed, last_window_rotation_deg=dR, theta_deg=theta,
               settled_down_body=d.tolist(), kappa_stage1=KAPPA_STAGE1, duration_stage1_s=DURATION_STAGE1,
               kappa_stage2=KAPPA_STAGE2, duration_stage2_s=DURATION_STAGE2,
               dof_damping_start=first.tolist(), dof_damping_end=model.dof_damping.tolist(),
               friction=list(FRICTION), density=DENSITY)
    if not (lin_speed < SPEED_TOL and dR < STILL_DEG):
        rec.update(status="not_converged", support_adjust_deg=0.0)
        return np.eye(3), rec
    if theta < NOOP_DEG:
        rec.update(status="already_stable", support_adjust_deg=0.0)
        return np.eye(3), rec
    cap = CONTAINER_MAX_DEG if is_container else MAX_DEG
    if theta > cap:
        rec.update(status="cap_exceeded", support_adjust_deg=0.0)
        return np.eye(3), rec
    R = rotation_to(d, DOWN)
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-10) and np.linalg.det(R) > 0.999999
    rec.update(status="adjusted", support_adjust_deg=theta)
    return R, rec


def write_visual(path, mesh):
    # Preserve the rigid transform through disk reload. The standard PLY exporter
    # rounds vertices to float32, which can exceed the volume error budget.
    n, f = len(mesh.vertices), len(mesh.faces)
    header = ("ply\nformat binary_little_endian 1.0\n"
              f"element vertex {n}\nproperty double x\nproperty double y\nproperty double z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\n"
              f"element face {f}\nproperty list uchar int vertex_indices\nend_header\n")
    verts = np.empty(n, dtype=[("xyz","<f8",3),("rgba","u1",4)])
    verts["xyz"], verts["rgba"] = mesh.vertices, mesh.visual.vertex_colors
    faces = np.empty(f, dtype=[("n","u1"),("ijk","<i4",3)])
    faces["n"], faces["ijk"] = 3, mesh.faces
    with path.open("xb") as fp:
        fp.write(header.encode("ascii"))
        fp.write(verts.tobytes())
        fp.write(faces.tobytes())


def checked_pair(src, dst, R, off2, visual):
    delta = abs(float(dst.volume) - float(src.volume)) / float(src.volume)
    if not (dst.is_volume and delta < 1e-8 and np.array_equal(src.faces, dst.faces)
            and np.allclose(dst.vertices, np.asarray(src.vertices) @ R.T - off2,
                            rtol=0, atol=1e-13)):
        raise ValueError("nonrigid_support_transform")
    if visual:
        if dst.visual.kind != "vertex" or not np.array_equal(
                src.visual.vertex_colors, dst.visual.vertex_colors):
            raise ValueError("support_colors_changed")
    elif not dst.is_convex:
        raise ValueError("support_nonconvex_hull")
    return delta


def adjust(out, mesh, parts, g, basis, off, opening, cavity):
    import hashlib
    import tempfile
    from pathlib import Path

    flag = g["is_container"]
    R, info = presettle(parts, mesh, is_container=flag)
    files = [out / "visual.ply", *sorted((out/"hulls").glob("*.obj"))]
    old = [mesh, *parts]
    if len(files) != len(old):
        raise ValueError("support_hull_count")
    adj = dict(presettle=info, theta_deg=info["theta_deg"], status=info["status"],
               support_adjust_deg=0., R_adj=np.eye(3), offset2_m=np.zeros(3),
               volume_rel_diff=0., max_hull_volume_rel_diff=0.,
               source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    g["support_adjustment"] = adj
    unchanged = mesh, parts, g["aperture_screen"]
    if info["status"] != "adjusted":
        return unchanged
    if not (np.allclose(R @ R.T, np.eye(3), atol=1e-10, rtol=0)
            and np.linalg.det(R) > .999999
            and info["theta_deg"] <= (CONTAINER_MAX_DEG if flag else MAX_DEG)):
        raise ValueError("unsupported_rotation")
    v = np.asarray(mesh.vertices) @ R.T
    off2 = np.r_[.5*(v[:,:2].min(0) + v[:,:2].max(0)), v[:,2].min()]
    # Do not commit until the actual serialized meshes pass every check.
    with tempfile.TemporaryDirectory(dir=out, prefix="rigid_") as temp:
        new, changes = [], []
        for i, (src, path) in enumerate(zip(old, files)):
            moved = src.copy()
            moved.vertices = np.asarray(src.vertices) @ R.T - off2
            checked_pair(src, moved, R, off2, not i)
            tmp = Path(temp)/path.name
            if not i:
                write_visual(tmp, moved)
            else:
                moved.export(tmp, digits=17, include_normals=False, include_color=False)
            loaded = trimesh.load(tmp, force="mesh", process=False)
            changes.append(checked_pair(src, loaded, R, off2, not i))
            new.append(loaded)
        vis, hulls = new[0], new[1:]
        probe = opening(vis.vertices, vis.triangles)
        adj["candidate_opening"] = bool(probe["detected"])
        if flag:
            clear = False
            if probe["detected"]:
                try:
                    clear = bool(cavity(vis,hulls,probe)["clear_for_three_vertical_drops"])
                except ValueError as exc:
                    adj["candidate_cavity_error"] = str(exc)
            adj["candidate_cavity_clear"] = clear
            if not clear:
                adj["status"] = "container_check_failed"
                return unchanged
        elif probe["detected"]:
            adj["status"] = "container_flag_changed"
            return unchanged
        source = out/"support_source"
        source.mkdir()
        for path in files:
            path.rename(source/path.name)
            (Path(temp)/path.name).rename(path)
    adj.update(R_adj=R, offset2_m=off2, support_adjust_deg=info["theta_deg"],
               volume_rel_diff=changes[0], max_hull_volume_rel_diff=max(changes[1:]))
    pose = np.eye(4)
    pose[:3,:3] = (R @ basis).T
    pose[:3,3] = basis.T @ (off + R.T @ off2)
    g.update(asset_to_first_camera_m=pose, dimensions_m=vis.extents, volume_m3=vis.volume,
             aperture_screen=probe, pose_method=g["pose_method"]+" Rigid gravity pre-settle after CoACD.")
    return vis, hulls, probe
