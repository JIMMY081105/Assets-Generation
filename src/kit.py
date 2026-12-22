"""L3 PhysX. One previously licensed CPU Kit app, fresh in-memory stages for each trial.
The source USD is referenced read-only. No renderer, online service or training.
"""
import atexit
import csv
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import time
import traceback

BASE = Path(__file__).resolve().parent.parent
ISA = Path(os.environ.get("R2S_ISAAC_PATH",
           "./envs/isaacsim"))
WORK = BASE / "work" / "physx_cpu" / str(os.getpid())
DT = 0.001
STEPS = 2000
TAIL = 500
CRITERIA = dict(dt_s=DT, steps=STEPS, last_s=TAIL * DT, free_bodies=True,
                initial_clearance_m=0.001, max_rest_displacement_m=0.01,
                max_rest_tilt_deg=5.0, final_speed_lt_m_s=0.02,
                max_table_penetration_m=0.001, max_floor_penetration_m=0.001,
                cube_edge_m=0.02, cube_mass_kg=0.008, offsets_m=[0., -.01, .01],
                cube_bottom_above_rim_m=0.05, max_drop_tilt_deg=45.,
                contact_offset_m=0.0005, rest_offset_m=0.0,
                speed_method="Last step difference of PhysX position divided by dt.",
                rule="Require observed fall, runtime body, convex count and mass agreement, "
                     "positive table impulse, no table penetration beyond tolerance. "
                     "All corners pass the aperture and remain inside for last 0.5 s. "
                     "Positive contact impulse between cube and hull, no table touch or floor escape.",
                overrides="In-memory scene, tabletop, initial pose, zero sleep threshold, "
                          "contact reports and discrete contact offsets only. Input mass, "
                          "inertia, geometry and materials are referenced from USD.")


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def dump(file, data):
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False,
                              default=lambda v: v.tolist()) + "\n", encoding="utf-8")
    tmp.replace(file)


def bootstrap():
    # No writes to the installed Kit directory. CARB_APP_PATH points to a private
    # runtime root with read-only dependencies reused and private cache/data/logs.
    kit = ISA / "kit"
    check((kit / "EULA_ACCEPTED").read_text().strip().lower() in ("y", "yes", "1"),
          "An existing licensed Kit installation is required")
    sys.dont_write_bytecode = True
    isolated = WORK / "kit"
    isolated.mkdir(parents=True, exist_ok=True)
    for entry in kit.iterdir():
        if entry.name in {"cache", "data", "logs", "__pycache__"}:
            continue
        dst = isolated / entry.name
        if not dst.exists():
            dst.symlink_to(entry, target_is_directory=entry.is_dir())
    for name in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "XDG_DATA_HOME",
                 "XDG_CONFIG_HOME", "XDG_STATE_HOME", "CUDA_CACHE_PATH"):
        location = WORK / name
        location.mkdir(exist_ok=True)
        os.environ[name] = str(location)
    os.environ["CARB_APP_PATH"] = str(isolated)
    os.environ["ISAAC_PATH"] = str(ISA)
    os.environ["EXP_PATH"] = str(ISA / "apps")
    os.environ["OMNI_KIT_DISABLE_TELEMETRY"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.path.insert(0, str(kit))
    os.chdir(WORK)
    import kit_app
    app = kit_app.KitApp()
    args = [str(isolated / "apps" / "omni.app.empty.kit"), "--allow-root", "--no-window",
            "--portable-root", str(WORK), "--ext-folder", str(ISA / "extscache"),
            "--ext-folder", str(ISA / "exts"), "--enable", "omni.kit.loop-isaac", "--enable", "omni.physx", "--/app/extensions/registryEnabled=false",
            "--/app/enableStdoutOutput=true", "--/app/window/enabled=false",
            "--/app/fastShutdown=false", "--/app/settings/persistent=false",
            "--/app/enableCrashReporter=false", "--/app/uploadDumpsOnStartup=false",
            "--/log/file=" + str(WORK / "kit.log"), "--/physics/updateToUsd=false",
            "--/physics/cudaDevice=0", "--/renderer/activeGpu=0"]
    app.startup(args)
    check(app.is_running(), "Empty Kit startup failed")
    app.update()
    print("Isaac:", (ISA / "VERSION").read_text().strip(), "PhysX:",
          app.extension_manager.get_enabled_extension_id("omni.physx"), flush=True)
    return app


def pose(physx, name):
    data = physx.get_rigidbody_transformation(name)
    check(data["ret_val"], "Cannot resolve runtime rigid body " + name)
    pos = data["position"]
    rot = data["rotation"]
    x, y, z, w = [float(rot[i]) for i in range(4)]
    R = np.array([[1-2*y*y-2*z*z, 2*x*y-2*z*w, 2*x*z+2*y*w],
                  [2*x*y+2*z*w, 1-2*x*x-2*z*z, 2*y*z-2*x*w],
                  [2*x*z-2*y*w, 2*y*z+2*x*w, 1-2*x*x-2*y*y]])
    return np.array([float(pos[i]) for i in range(3)]), R, [w, x, y, z]


def build_scene(path, cavity, offset):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    scene = UsdPhysics.Scene.Define(stage, "/Scene")
    scene.CreateGravityDirectionAttr(Gf.Vec3f(0, 0, -1))
    scene.CreateGravityMagnitudeAttr(9.81)
    cfg = PhysxSchema.PhysxSceneAPI.Apply(scene.GetPrim())
    cfg.CreateEnableGPUDynamicsAttr(False)
    cfg.CreateBroadphaseTypeAttr("MBP")
    cfg.CreateTimeStepsPerSecondAttr(int(1 / DT))
    root = stage.OverridePrim("/Object")
    check(root.GetReferences().AddReference(str(path)), "Failed to reference exported USD")
    check(root.HasAPI(UsdPhysics.RigidBodyAPI) and any(Path(layer.realPath) == path for layer in stage.GetUsedLayers()),
          "Rigid body missing or USD composition errors")
    hulls = [child for child in root.GetChildren() if child.HasAPI(UsdPhysics.CollisionAPI)]
    points = np.vstack([np.asarray(UsdGeom.Mesh(child).GetPointsAttr().Get()) for child in hulls])
    start = np.array([0., 0., CRITERIA["initial_clearance_m"] - float(points[:, 2].min())])
    UsdGeom.Xformable(root).AddTranslateOp().Set(Gf.Vec3d(*start.tolist()))
    table = UsdGeom.Cube.Define(stage, "/Table")
    table.CreateSizeAttr(1.)
    table.AddTranslateOp().Set(Gf.Vec3d(0., 0., -.05))
    table.AddScaleOp().Set(Gf.Vec3f(2., 2., .1))
    UsdPhysics.CollisionAPI.Apply(table.GetPrim())
    bodies = [root]
    colliders = hulls + [table.GetPrim()]
    if offset is not None:
        cube = UsdGeom.Cube.Define(stage, "/Cube")
        cube.CreateSizeAttr(CRITERIA["cube_edge_m"])
        x, y = cavity["center_xy_m"]
        z = float(start[2] + cavity["rim_z_m"] + CRITERIA["cube_bottom_above_rim_m"]
                  + CRITERIA["cube_edge_m"] / 2)
        cube.AddTranslateOp().Set(Gf.Vec3d(x + offset, y, z))
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        UsdPhysics.RigidBodyAPI.Apply(cube.GetPrim())
        UsdPhysics.MassAPI.Apply(cube.GetPrim()).CreateMassAttr(CRITERIA["cube_mass_kg"])
        bodies.append(cube.GetPrim())
        colliders.append(cube.GetPrim())
    for body in bodies:
        PhysxSchema.PhysxContactReportAPI.Apply(body).CreateThresholdAttr(0.)
        PhysxSchema.PhysxRigidBodyAPI.Apply(body).CreateSleepThresholdAttr(0.)
    for prim in colliders:
        api = PhysxSchema.PhysxCollisionAPI.Apply(prim)
        api.CreateContactOffsetAttr(CRITERIA["contact_offset_m"])
        api.CreateRestOffsetAttr(CRITERIA["rest_offset_m"])
    return stage, points, start, len(hulls)


def trial(path, log, p, cavity=None, offset=None):
    drop = offset is not None
    stage, vertices, start, count = build_scene(path, cavity, offset)
    sim = px.get_physx_simulation_interface()
    physx = px.get_physx_interface()
    stats = px.get_physxunittests_interface()
    physx.overwrite_gpu_setting(0)
    cache = UsdUtils.StageCache.Get()
    stage_id = cache.Insert(stage).ToLongInt()
    contact = [0., 0., 0]
    errors = []
    def events(headers, data):
        try:
            for hdr in headers:
                if hdr.stage_id != stage_id or hdr.type == ContactEventType.CONTACT_LOST:
                    continue
                pair = {str(PhysicsSchemaTools.intToSdfPath(cid)).split("/")[1]
                        for cid in (hdr.collider0, hdr.collider1)}
                if pair == {"Cube", "Table"}:
                    contact[2] = 1
                j = 0 if pair == {"Object", "Table"} else 1 if pair == {"Object", "Cube"} else -1
                if j >= 0:
                    for n in range(hdr.contact_data_offset, hdr.contact_data_offset + hdr.num_contact_data):
                        imp = data[n].impulse
                        contact[j] += sum(float(imp[k]) ** 2 for k in range(3)) ** 0.5
        except Exception as exc:
            errors.append(repr(exc))
    fields = ["x", "y", "z", "qw", "qx", "qy", "qz"]
    names = ["time_s", *fields, "displacement_m", "tilt_deg", "speed_m_s", "min_z_m", "table_impulse_Ns"]
    if drop:
        names += ["cube_" + c for c in fields]
        names += ["cube_table", "cube_min_world_z_m", "local_min_z_m", "local_max_z_m",
                  "radius_m", "cube_hull_impulse_Ns", "at_mouth", "inside"]
    rows = []
    sub = None
    last = start.copy()
    corners = np.asarray(list(itertools.product([-.01, .01], repeat=3)))
    try:
        check(sim.attach_stage(stage_id), "PhysX refused USD stage")
        sub = sim.subscribe_contact_report_events(events)
        with log.open("w", newline="", encoding="utf-8") as fp:
            out = csv.writer(fp)
            out.writerow(names)
            for i in range(STEPS):
                contact[:] = [0., 0., 0]
                sim.simulate(DT, i * DT)
                sim.fetch_results()
                check(not errors, "Contact callback: " + str(errors[:1]))
                if i == 0:
                    runtime = {k: int(v) for k, v in stats.get_physics_stats().items()
                               if k in ("numDynamicRigids", "numConvexShapes", "numBoxShapes",
                                        "numStaticRigids", "numTriMeshShapes")}
                    runtime["mass_kg"] = float(stats.get_mass_information("/Object")["mass"])
                    print(path.stem, offset, "runtime", runtime, flush=True)
                    check(runtime["numDynamicRigids"] == 1 + int(drop) and
                          runtime["numConvexShapes"] == count and
                          abs(runtime["mass_kg"] - p["mass_kg"]) < 1e-6,
                          "PhysX body, hull count or mass mismatch")
                pos, R, q = pose(physx, "/Object")
                bottom = float((vertices @ R[2]).min() + pos[2])
                row = [(i + 1) * DT, *pos, *q, np.linalg.norm(pos - start),
                       np.degrees(np.arccos(np.clip(R[2, 2], -1, 1))),
                       np.linalg.norm(pos - last) / DT, bottom, contact[0]]
                last = pos
                if drop:
                    center, cr, cq = pose(physx, "/Cube")
                    world = corners @ cr.T + center
                    local = (world - pos) @ R
                    radius = np.linalg.norm(local[:, :2] - cavity["center_xy_m"], axis=1).max()
                    lo, hi = local[:, 2].min(), local[:, 2].max()
                    rim = cavity["rim_z_m"]
                    inside = (radius <= cavity["radius_m"] and hi < rim and
                              lo >= cavity["floor_z_m"] - CRITERIA["max_floor_penetration_m"])
                    row += [*center, *cq, contact[2], min(world[:, 2]), lo, hi, radius, contact[1],
                            int(lo <= rim <= hi), int(inside)]
                rows.append(row)
                out.writerow(row)
    finally:
        sub = None
        sim.detach_stage()
        cache.Erase(stage)
    check(np.isfinite(rows).all(), "Non-finite state")
    a = dict(zip(names, np.array(rows).T))
    support = a["table_impulse_Ns"] > 1e-10
    result = dict(trace=log.name, runtime=runtime, samples=len(rows),
                  duration_s=STEPS * DT, displacement_m=a["displacement_m"][-1],
                  max_displacement_m=max(a["displacement_m"]), tilt_deg=a["tilt_deg"][-1],
                  max_tilt_deg=max(a["tilt_deg"]), final_speed_m_s=a["speed_m_s"][-1],
                  min_z_m=min(a["min_z_m"]), support_steps=int(support.sum()))
    gates = {"no_fall": min(a["z"]) < start[2] - 1e-5, "no_support": support.any(),
             "penetration": result["min_z_m"] >= -CRITERIA["max_table_penetration_m"]}
    if drop:
        tail = slice(-TAIL-1, None)
        mouth = a["at_mouth"].astype(bool)
        inside = a["inside"].astype(bool)
        entered = (a["local_min_z_m"][0] > cavity["rim_z_m"] and mouth.any()
                   and (a["radius_m"][mouth] <= cavity["radius_m"]).all() and inside.any())
        contact_steps = a["cube_hull_impulse_Ns"] > 1e-10
        result.update(offset_m=offset, full_entry=entered, last_half_inside=inside[tail].all(),
                      last_half_contact_steps=int(contact_steps[tail].sum()),
                      contact_steps=int(contact_steps.sum()), table_contact_steps=int(a["cube_table"].sum()),
                      min_cube_table_gap_m=min(a["cube_min_world_z_m"]),
                      lowest_local_cube_z_m=min(a["local_min_z_m"]))
        gates.update(missed_rim=entered, no_tail_retention=result["last_half_inside"],
                     no_contact=contact_steps[tail].any(),
                     table_touch=not result["table_contact_steps"] and result["min_cube_table_gap_m"] > 0,
                     through_bottom=result["lowest_local_cube_z_m"] >=
                     cavity["floor_z_m"] - CRITERIA["max_floor_penetration_m"],
                     tipped=result["max_tilt_deg"] < CRITERIA["max_drop_tilt_deg"])
    else:
        gates.update(displacement=result["max_displacement_m"] <= CRITERIA["max_rest_displacement_m"],
                     tilt=result["max_tilt_deg"] <= CRITERIA["max_rest_tilt_deg"],
                     speed=result["final_speed_m_s"] < CRITERIA["final_speed_lt_m_s"])
    result["gates"] = gates
    result["pass"] = all(gates.values())
    result["reason"] = ", ".join(k for k, ok in gates.items() if not ok)
    return result


_app = None


def shutdown():
    global _app
    if _app is not None:
        app, _app = _app, None
        app.shutdown()


def start():
    global _app, np, px, ContactEventType, Usd, UsdGeom, UsdPhysics, UsdUtils
    global Gf, PhysxSchema, PhysicsSchemaTools
    if _app is None:
        cwd = Path.cwd()
        try:
            _app = bootstrap()
            atexit.register(shutdown)
            import numpy as np
            import omni.physx as px
            from omni.physx.bindings._physx import ContactEventType
            from pxr import Usd, UsdGeom, UsdPhysics, UsdUtils, Gf, PhysxSchema, PhysicsSchemaTools
        except Exception:
            shutdown()
            raise
        finally:
            os.chdir(cwd)
    return _app.extension_manager.get_enabled_extension_id("omni.physx")


def run(name):
    version = start()
    folder = BASE / "objects" / name
    path = folder / (name + ".usd")
    state = {"object": name, "pass": False, "criteria": CRITERIA, "physx": version,
             "engine": "omni.physx, CPU forced", "rest": {}, "drops": [],
             "drop_success": None, "reason": ""}
    started = time.perf_counter()
    try:
        state["usd_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        p = json.loads((folder / "physics.json").read_text())
        check(json.loads((folder / "audit.json").read_text())["pass"] is True, "l2_audit_missing")
        g = json.loads((folder / "geometry.json").read_text())
        cavity = g["cavity"]
        check(g["is_container"] is bool(cavity), "inconsistent_container")
        state["rest"] = trial(path, folder / "physx_rest.csv", p)
        check(state["rest"]["runtime"]["numConvexShapes"] == g["hull_count"], "hull_count")
        if g["is_container"]:
            for i, dx in enumerate(CRITERIA["offsets_m"]):
                state["drops"].append(trial(path, folder / ("physx_drop_%d.csv" % i), p, cavity, dx))
            state["drop_success"] = sum(int(d["pass"]) for d in state["drops"])
        state["pass"] = state["rest"]["pass"] and state["drop_success"] in (None, 3)
        state["reason"] = " | ".join(d["reason"] for d in [state["rest"]] + state["drops"] if not d["pass"])
        check(hashlib.sha256(path.read_bytes()).hexdigest() == state["usd_sha256"], "USD hash changed")
    except Exception as exc:
        state["pass"] = False
        state["reason"] = repr(exc)
        traceback.print_exc()
    finally:
        state["elapsed_s"] = time.perf_counter() - started
        dump(folder / "physx.json", state)
    print("PhysX", name, "PASS" if state["pass"] else "FAIL",
          state["drop_success"], state["reason"], flush=True)
    if not state["pass"]:
        raise ValueError(reason(state))


def reason(state):
    for trial in [state["rest"]] + state["drops"]:
        if trial and not trial["pass"]:
            kind = "drop" if "offset_m" in trial else "rest"
            return "physx_" + kind + "_" + trial["reason"].split(",")[0]
    return "physx_runtime"
