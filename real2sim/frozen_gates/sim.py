"""L3 MuJoCo. Load the already audited XML and add a cube only in memory.
A new MjModel/MjData pair is created for every trial.
"""
import hashlib
import csv
import itertools
import json
import os
from pathlib import Path
import time
import traceback
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np
import trimesh

BASE = Path(__file__).resolve().parent.parent
# These gates and experiment conditions are written to disk before simulation.
CRITERIA = dict(
    duration_s=2.0, dt_s=0.00025, gravity_m_s2=-9.81, initial_clearance_m=0.0002,
    max_rest_displacement_m=0.01, max_rest_tilt_deg=5.0, final_speed_lt_m_s=0.02,
    max_table_penetration_m=0.001, max_cube_penetration_m=0.001,
    drop_tilt_limit_deg=45.0, cube_edge_m=0.02, cube_mass_kg=0.008,
    offsets_m=[0.0, -0.01, 0.01], cube_bottom_above_rim_m=0.05, tail_s=0.5,
    hull_tolerance_m=2e-6, contact_force_threshold_N=1e-8,
    rest_rule="Every time step must meet displacement, tilt and penetration limits. "
              "Require table support during final half second and final speed below limit.",
    drop_rule="In the moving container frame all eight corners cross within the aperture, "
              "remain within the aperture below the rim for the last 0.5 s, never go "
              "through the floor (1 mm tolerance), and never meet the table. Require "
              "actual force-bearing contact with a hull in the last 0.5 s. "
              "No tipping or table tunneling. Stable requires 3/3.",
    friction="MuJoCo object priority 1, sliding coefficient = dynamic estimate. "
             "Static friction and restitution are USD parameters. No quantitative "
             "mapping of MuJoCo constraint damping to coefficient of restitution.",
    usd="Static USD load, composition, fields, references and geometry checks. "
        "This script simulates dynamics only in MuJoCo.")
C = CRITERIA
CORNERS = np.asarray(list(itertools.product([-1., 1.], repeat=3))) * (C["cube_edge_m"] / 2)


def require(ok, text):
    if not ok:
        raise ValueError(text)


def dump(path, data):
    def fallback(x):
        if isinstance(x, np.generic):
            return x.item()
        if isinstance(x, np.ndarray):
            return x.tolist()
        raise TypeError(type(x).__name__)
    out = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False, default=fallback)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(out + "\n", encoding="utf-8")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def near(a, b, label, tol=1e-8, rtol=2e-6):
    x, y = np.asarray(a), np.asarray(b)
    require(x.shape == y.shape and np.allclose(x, y, rtol=rtol, atol=tol), label)


def vector(a):
    return " ".join("%.16g" % x for x in np.asarray(a).ravel())


def add_cube(xml_path, cavity, offset):
    root = ET.parse(xml_path).getroot()
    world = root.find("worldbody")
    start = np.fromstring(world.find("body").get("pos"), sep=" ")
    start[:2] += np.asarray(cavity["center_xy_m"]) + [offset, 0.]
    start[2] += cavity["rim_z_m"] + C["cube_bottom_above_rim_m"] + C["cube_edge_m"] / 2
    body = ET.SubElement(world, "body", name="cube", pos=vector(start))
    ET.SubElement(body, "freejoint", name="cube_free")
    half = C["cube_edge_m"] / 2
    # Inertia is explicit because inertiafromgeom=false.
    mass = C["cube_mass_kg"]
    ET.SubElement(body, "inertial", mass=str(mass), pos="0 0 0",
                  diaginertia=vector([mass * (2 * half) ** 2 / 6] * 3))
    ET.SubElement(body, "geom", type="box", name="cube", size=vector([half] * 3),
                  rgba="0.2 0.3 0.8 1")
    return mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))


def contacts(m, d, table, cube, hull_ids):
    table_object = cube_object = 0.0
    table_cube = False
    penetration = 0.
    force = np.empty(6)
    for i in range(d.ncon):
        contact = d.contact[i]
        a, b = int(contact.geom1), int(contact.geom2)
        if cube in (a, b) and table in (a, b):
            table_cube = True
        if a not in hull_ids and b not in hull_ids:
            continue
        if cube in (a, b):
            penetration = max(penetration, -contact.dist)
        if contact.efc_address < 0:
            continue
        mj.mj_contactForce(m, d, i, force)
        if table in (a, b):
            table_object += max(force[0], 0.)
        if cube in (a, b):
            cube_object += max(force[0], 0.)
    return table_object, cube_object, table_cube, penetration


def rotation(q):
    a = np.empty(9)
    mj.mju_quat2Mat(a, np.array(q, dtype=np.float64))
    return a.reshape(3, 3)


def check_model(xml, p, hulls):
    """Verify MuJoCo's compiled object, not only the XML source."""
    from scipy.spatial import cKDTree
    m = mj.MjModel.from_xml_path(str(xml))
    require(m.nv == 6 and m.ngeom == len(hulls) + 2 and m.nmesh == len(hulls) + 1
            and m.jnt_type[0] == mj.mjtJoint.mjJNT_FREE, "xml_geom_count_or_freejoint")
    bid = m.body("object").id
    near(m.body_mass[bid], p["mass_kg"], "xml_mass")
    near(m.body_ipos[bid], p["com_m"], "xml_com")
    near(m.body_inertia[bid], p["principal_kg_m2"], "xml_inertia", tol=1e-12)
    near(rotation(m.body_iquat[bid]), rotation(p["axes_wxyz"]), "xml_principal_axes")
    gid = m.geom("Visual").id
    require(m.geom_contype[gid] == m.geom_conaffinity[gid] == 0, "visual_collider")
    errors = []
    for i, src in enumerate(hulls):
        gid = m.geom("Hull_%03d" % i).id
        require(m.geom_bodyid[gid] == bid and m.geom_type[gid] == mj.mjtGeom.mjGEOM_MESH
                and m.geom_contype[gid] and m.geom_conaffinity[gid], "xml_collider")
        near(m.geom_friction[gid, 0], p["mu_dynamic"], "xml_sliding_friction")
        mid = m.geom_dataid[gid]
        adr, n = m.mesh_vertadr[mid], m.mesh_vertnum[mid]
        # MuJoCo recenters meshes. Undo the import transform before comparison.
        local = m.mesh_vert[adr:adr + n].astype(float) @ rotation(m.geom_quat[gid]).T + m.geom_pos[gid]
        pts = src.vertices
        error = max(cKDTree(local).query(pts)[0].max(), cKDTree(pts).query(local)[0].max())
        require(error <= C["hull_tolerance_m"], "xml_hull_mismatch")
        errors.append(float(error))
    return m, {"pass": True, "hull_count": len(hulls), "max_hull_error_m": max(errors),
               "mass_kg": m.body_mass[bid], "com_m": m.body_ipos[bid].copy(),
               "principal_kg_m2": m.body_inertia[bid].copy(), "mu_dynamic": m.geom_friction[gid, 0]}


def trajectory(path, xml, vertices, count, cavity=None, offset=None, model=None):
    dropping = offset is not None
    m = add_cube(xml, cavity, offset) if dropping else model
    require(m.nv == (12 if dropping else 6) and m.jnt_type[0] == mj.mjtJoint.mjJNT_FREE,
            "Object must be free")
    near(m.opt.gravity, [0., 0., C["gravity_m_s2"]], "Gravity")
    near(m.opt.timestep, C["dt_s"], "Time step")
    d = mj.MjData(m)
    mj.mj_resetData(m, d)
    bid = m.body("object").id
    table = m.geom("table").id
    hull_ids = {m.geom("Hull_%03d" % i).id for i in range(count)}
    cube = m.geom("cube").id if dropping else -1
    cube_id = m.body("cube").id if dropping else -1
    origin = d.qpos[:3].copy()
    nsteps = round(C["duration_s"] / C["dt_s"])
    start_tail = nsteps - round(C["tail_s"] / C["dt_s"])
    poses = ("x_m", "y_m", "z_m", "qw", "qx", "qy", "qz")
    columns = ["time_s", *poses, "displacement_m", "tilt_deg", "speed_m_s", "object_min_z_m",
               "table_force_N"]
    if dropping:
        columns += ["cube_" + k for k in poses]
        columns += ["cube_table_contact", "cube_min_z_world_m", "cube_min_z_local_m",
                    "cube_max_z_local_m", "cube_max_radius_local_m", "cube_hull_force_N",
                    "cube_hull_penetration_m", "fully_inside", "at_mouth"]
    rows = []
    with path.open("w", newline="", encoding="utf-8") as fp:
        out = csv.writer(fp)
        out.writerow(columns)
        for i in range(nsteps + 1):
            if i:
                mj.mj_step(m, d)
            # Refresh transforms and contact forces at post-integration qpos.
            mj.mj_forward(m, d)
            require(abs(d.time - i * C["dt_s"]) < 1e-8, "Unexpected time reset")
            pos, R = d.xpos[bid], d.xmat[bid].reshape(3, 3)
            tilt = np.degrees(np.arccos(np.clip(R[2, 2], -1, 1)))
            bottom = (vertices @ R[2]).min() + pos[2]
            table_force, cube_force, touching_table, pen = contacts(m, d, table, cube, hull_ids)
            row = [d.time, *pos, *d.xquat[bid], np.linalg.norm(pos - origin), tilt,
                   np.linalg.norm(d.qvel[:3]), bottom, table_force]
            if dropping:
                corners = CORNERS @ d.xmat[cube_id].reshape(3, 3).T + d.xpos[cube_id]
                local = (corners - pos) @ R
                rr = np.linalg.norm(local[:, :2] - cavity["center_xy_m"], axis=1).max()
                lo, hi = local[:, 2].min(), local[:, 2].max()
                rim = cavity["rim_z_m"]
                inside = (rr <= cavity["radius_m"] and hi < rim and
                          lo >= cavity["floor_z_m"] - C["max_cube_penetration_m"])
                row += [*d.xpos[cube_id], *d.xquat[cube_id], int(touching_table),
                        corners[:, 2].min(), lo, hi, rr, cube_force, pen, int(inside),
                        int(lo <= rim <= hi)]
            out.writerow(row)
            rows.append(row)
    require(np.isfinite(rows).all() and not any(w.number for w in d.warning),
            "Non-finite state or MuJoCo warning")
    a = dict(zip(columns, np.array(rows).T))
    tail = slice(start_tail, None)
    floor_contact = a["table_force_N"] > C["contact_force_threshold_N"]
    summary = dict(duration_s=a["time_s"][-1], trace=path.name, samples=len(rows),
                   displacement_m=a["displacement_m"][-1], max_displacement_m=max(a["displacement_m"]),
                   tilt_deg=a["tilt_deg"][-1], max_tilt_deg=max(a["tilt_deg"]),
                   final_speed_m_s=a["speed_m_s"][-1], min_z_m=min(a["object_min_z_m"]),
                   penetration_m=max(0., -min(a["object_min_z_m"])),
                   support_steps=int(floor_contact.sum()))
    gates = {"object_table_penetration": summary["penetration_m"] <= C["max_table_penetration_m"],
             "no_table_support_in_tail": floor_contact[tail].any()}
    if not dropping:
        summary["table_contact_steps"] = int(floor_contact.sum())
        gates.update(displacement=summary["max_displacement_m"] <= C["max_rest_displacement_m"],
                     tilt=summary["max_tilt_deg"] <= C["max_rest_tilt_deg"],
                     speed=summary["final_speed_m_s"] < C["final_speed_lt_m_s"])
    else:
        contact = a["cube_hull_force_N"] > C["contact_force_threshold_N"]
        mouth = a["at_mouth"].astype(bool)
        inside = a["fully_inside"].astype(bool)
        entered = (a["cube_min_z_local_m"][0] > cavity["rim_z_m"] and mouth.any()
                   and (a["cube_max_radius_local_m"][mouth] <= cavity["radius_m"]).all()
                   and inside.any())
        summary.update(offset_m=offset, full_entry=entered, last_half_inside=inside[tail].all(),
                       tail_samples=len(inside[tail]), tail_inside_samples=int(inside[tail].sum()),
                       contact_steps=int(contact.sum()), last_half_contact_steps=int(contact[tail].sum()),
                       table_contact_steps=int(a["cube_table_contact"].sum()),
                       min_cube_table_gap_m=min(a["cube_min_z_world_m"]),
                       lowest_local_cube_z_m=min(a["cube_min_z_local_m"]),
                       max_cube_hull_penetration_m=max(a["cube_hull_penetration_m"]),
                       first_inside_s=a["time_s"][inside][0] if inside.any() else None,
                       aperture=cavity)
        gates.update(missed_rim=entered, escaped_in_tail=summary["last_half_inside"],
                     no_hull_force_in_tail=contact[tail].any(),
                     cube_table=not summary["table_contact_steps"] and summary["min_cube_table_gap_m"] > 0,
                     through_bottom=summary["lowest_local_cube_z_m"] >=
                     cavity["floor_z_m"] - C["max_cube_penetration_m"],
                     hull_penetration=summary["max_cube_hull_penetration_m"] <= C["max_cube_penetration_m"],
                     tipped=summary["max_tilt_deg"] < C["drop_tilt_limit_deg"])
    summary["gates"] = gates
    summary["pass"] = all(gates.values())
    summary["reason"] = ", ".join(k for k, ok in gates.items() if not ok)
    return summary



def run(name):
    start = time.perf_counter()
    folder = BASE / "objects" / name
    xml = folder / (name + ".xml")
    state = {"object": name, "pass": False, "criteria": C, "engine": "MuJoCo",
             "version": mj.__version__, "pid": os.getpid(), "rest": {}, "drops": [],
             "drop_success": None, "reason": ""}
    try:
        require(read(folder / "audit.json")["pass"] is True, "l2_audit_missing")
        state["xml_sha256"] = hashlib.sha256(xml.read_bytes()).hexdigest()
        g = read(folder / "geometry.json")
        require(g["is_container"] is bool(g["cavity"]), "inconsistent_container")
        files = sorted((folder / "hulls").glob("*.obj"))
        require(0 < len(files) == g["hull_count"] <= 48, "hull_count")
        hulls = [trimesh.load(f, force="mesh", process=False) for f in files]
        vertices = np.concatenate([mesh.vertices for mesh in hulls])
        model, state["compiled"] = check_model(xml, read(folder / "physics.json"), hulls)
        state["rest"] = trajectory(folder / "rest.csv", xml, vertices, len(files), model=model)
        if g["is_container"]:
            for j, dx in enumerate(C["offsets_m"]):
                trial = trajectory(folder / ("drop_%d.csv" % j), xml, vertices,
                                   len(files), g["cavity"], dx)
                state["drops"].append(trial)
            state["drop_success"] = sum(int(d["pass"]) for d in state["drops"])
        require(hashlib.sha256(xml.read_bytes()).hexdigest() == state["xml_sha256"], "xml_changed")
        state["pass"] = state["rest"]["pass"] and state["drop_success"] in (None, 3)
        state["reason"] = " | ".join(d["reason"] for d in [state["rest"]] + state["drops"] if not d["pass"])
    except Exception as exc:
        state["pass"] = False
        state["reason"] = repr(exc)
        traceback.print_exc()
    finally:
        state["elapsed_s"] = time.perf_counter() - start
        dump(folder / "tests.json", state)
    print("MuJoCo", name, "PASS" if state["pass"] else "FAIL",
          state["drop_success"], state["reason"], flush=True)
    if not state["pass"]:
        raise ValueError(reason(state))


def reason(state):
    for trial in [state["rest"]] + state["drops"]:
        if trial and not trial["pass"]:
            kind = "drop" if "offset_m" in trial else "rest"
            return "mujoco_" + kind + "_" + trial["reason"].split(",")[0]
    return "mujoco_runtime"
