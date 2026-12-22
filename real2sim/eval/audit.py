"""Read-only score and trace audit. Never imported by geometry or simulation.
Recompute target assignment, mass properties, and both engines' verdicts.
Contact and penetration channels are re-aggregated, not re-simulated.
"""
import ast
import json
import hashlib
import itertools
from pathlib import Path
import numpy as np
import trimesh
from scipy.optimize import linear_sum_assignment
from scipy.spatial.transform import Rotation

STAGES = ("L0", "L1", "L2", "L3")
SKIP = "SKIPPED_UPSTREAM_FAILURE"
DT, N, TAIL = .00025, 8001, 2001
DX = [0., -.01, .01]
CORNERS = np.asarray(list(itertools.product([-.01,.01], repeat=3)))
FIXED = dict(duration_s=2., dt_s=DT, gravity_m_s2=-9.81, initial_clearance_m=.0002,
             max_rest_displacement_m=.01, max_rest_tilt_deg=5., final_speed_lt_m_s=.02,
             max_table_penetration_m=.001, max_cube_penetration_m=.001,
             drop_tilt_limit_deg=45., cube_edge_m=.02, cube_mass_kg=.008, offsets_m=DX,
             cube_bottom_above_rim_m=.05, tail_s=.5, contact_force_threshold_N=1.e-8,
             hull_tolerance_m=2.e-6)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(value, label):
    if not value:
        raise ValueError(label)


def near(a, b, label, tol=1.e-10, rel=1.e-8):
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    require(x.shape == y.shape, f"{label} shape {x.shape} vs {y.shape}")
    mask = np.isfinite(x) & np.isfinite(y) & np.isclose(x, y, atol=tol, rtol=rel)
    if not np.all(mask):
        i = np.flatnonzero(~mask)[0]
        raise ValueError(f"{label} at index {i}: recorded {x.flat[i]}, recomputed {y.flat[i]}")


def compare(data, refs, label):
    for k, value in refs.items():
        if k not in data:
            raise ValueError(f"{label} missing field {k}")
        if isinstance(value, (bool, np.bool_, dict, str)) or value is None:
            require(data[k] == value, f"{label}.{k} inconsistent")
        else:
            near(data[k], value, f"{label}.{k}", 5e-6 if k.endswith("tilt_deg") else 1e-10)


def rot(q):
    q = np.asarray(q)
    near(np.linalg.norm(q, axis=-1), np.ones(q.shape[:-1]), "quaternion norm")
    return Rotation.from_quat(q[..., [1, 2, 3, 0]]).as_matrix()


def integrals(t, mass):
    # Each oriented triangle and the origin form a signed tetrahedron.
    w = np.linalg.det(t) / 6.
    v = w.sum()
    require(v > 0 and mass > 0, "volume or mass is nonpositive")
    s = t.sum(axis=1)
    c = (w @ s) / (4*v)
    m2 = (s.T @ (w[:, None]*s) + np.einsum("n,nki,nkj->ij", w,t,t))/(20*v)
    covariance = m2 - np.outer(c,c)
    I = mass*(np.eye(3)*np.trace(covariance)-covariance)
    w = np.linalg.eigvalsh(I)
    require(w[0] > 0 and w[2] <= w[0]+w[1]+1e-14, "invalid principal inertias")
    return v,c,I,w


def raw_vlm(d):
    rec = read(d/"vlm.json")
    require(len(rec["attempts"]) == 1, "single raw prediction")
    text = rec["attempts"][0]["raw"].rsplit("</think>", 1)[-1].strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()

    def decode(pairs):
        require(len(pairs) == len(set(key for key, _ in pairs)), "duplicate JSON key")
        return dict(pairs)

    raw = json.loads(text, object_pairs_hook=decode)
    numeric = {"density_min_kg_m3", "density_max_kg_m3", "wall_density_kg_m3",
               "wall_thickness_mm", "fill_fraction", "content_density_kg_m3", "mu_static", "mu_dynamic"}
    semantic = {"material", "category", "internal_state", "rationale"}
    require(type(raw) is dict and raw.keys() == numeric | semantic, "VLM schema")
    for k in semantic:
        require(type(raw[k]) is str and raw[k].strip(), "VLM missing " + k)
    for k in numeric:
        require(type(raw[k]) in (int, float) and abs(raw[k]) <= 10000 and np.isfinite(raw[k]),
                "VLM number " + k)
    require(raw["internal_state"] in {"solid","hollow_empty","filled_liquid",
                                     "filled_granular_or_dry","open_shell"}, "VLM state")
    rho, state = raw["wall_density_kg_m3"], raw["internal_state"]
    f, bulk = raw["fill_fraction"], raw["content_density_kg_m3"]
    require(10 <= raw["density_min_kg_m3"] <= rho <= raw["density_max_kg_m3"] <= 10000
            and .3 <= raw["wall_thickness_mm"] <= 15
            and 0 < raw["mu_dynamic"] <= raw["mu_static"] < 2, "VLM numerical range")
    if state in {"open_shell", "hollow_empty"}:
        require(f == 0 and bulk == 0, "nonempty shell")
    else:
        low, high = {"solid": (rho, rho), "filled_liquid": (700, 1500),
                     "filled_granular_or_dry": (50, 1200)}[state]
        require(0 < f <= 1 and low <= bulk <= high, "VLM content constraint")
    require(raw == rec["result"] and all(type(rec["result"][k]) in (float, int) for k in numeric),
            "VLM parsed result differs from raw output")
    return rec, raw


def serialized_physics(d, mass, com, principal, axes, pred):
    from pxr import Usd, UsdPhysics
    import xml.etree.ElementTree as ET
    usd = Usd.Stage.Open(str((d/(d.name + ".usd")).resolve()))
    api = UsdPhysics.MassAPI(usd.GetPrimAtPath("/Object"))
    mat = UsdPhysics.MaterialAPI(usd.GetPrimAtPath("/Object/PhysicsMaterial"))
    near(api.GetMassAttr().Get(), mass, "USD mass", 1e-10, 2e-6)
    near(api.GetCenterOfMassAttr().Get(), com, "USD COM", 1e-8, 2e-6)
    near(api.GetDiagonalInertiaAttr().Get(), principal, "USD inertia", 1e-12, 2e-6)
    q = api.GetPrincipalAxesAttr().Get()
    near([q.GetReal(), *q.GetImaginary()], axes, "USD axes", 1e-8, 2e-6)
    near([mat.GetStaticFrictionAttr().Get(), mat.GetDynamicFrictionAttr().Get(),
          mat.GetRestitutionAttr().Get()], [pred["mu_static"], pred["mu_dynamic"], .05],
         "USD coefficients", 1e-8, 2e-6)
    doc = ET.parse(d/(d.name + ".xml"))
    inertial = doc.find("./worldbody/body[@name='object']/inertial")
    near(float(inertial.attrib["mass"]), mass, "XML mass", 1e-12)
    for key, expected in (("pos", com), ("diaginertia", principal), ("quat", axes)):
        near(inertial.attrib[key].split(), expected, "XML " + key, 1e-13)
    for k, v in (("mu_static", pred["mu_static"]), ("mu_dynamic", pred["mu_dynamic"]),
                 ("restitution", .05)):
        near(float(doc.find("./custom/numeric[@name='%s']" % k).attrib["data"]), v, "XML " + k)
    for hull in doc.findall("./worldbody/body[@name='object']/geom[@friction]"):
        near(float(hull.attrib["friction"].split()[0]), pred["mu_dynamic"], "XML sliding")


def mass_audit(d, vis, p, g):
    r, raw = raw_vlm(d)
    require(r["geometry_sha256"] == sha(d/"geometry.json"), "VLM geometry hash")
    require(r["input_sha256"] == sha(d/"vlm_input.png"), "VLM input hash")
    require(r["source_sha256"] == sha(Path("inputs")/d.name/"crop.png"), "crop hash")
    cfg = read("run_config.json")["l2"]
    require(cfg["method"] == "shell_fill_v1" and cfg["greedy_calls"] == 1
            and cfg["max_new_tokens"] == 320 and cfg["dimensions"] == "dimensions_pre_adjust_m",
            "L2 protocol")
    require(r["model_class"] == "Qwen3_5ForConditionalGeneration" and
            r["counterface"] == "dry smooth wood", "VLM class or friction substrate")
    require(r["model"] == cfg["model"] == Path(cfg["model_path"]).name
            and r["model_path"] == cfg["model_path"] and r["units"] == {
                "density": "kg/m^3", "friction": "dimensionless"}, "VLM identity and units")
    require(r["source"] == (Path("inputs")/d.name/"crop.png").as_posix()
            and r["input"] == "vlm_input.png", "VLM input names")
    require(r["generation"] == dict(seed=0, do_sample=False, enable_thinking=False,
                                    max_new_tokens=cfg["max_new_tokens"]), "VLM settings")
    require(r["model"] and "A100" in r["gpu"] and np.prod(r["pixel_shape"]) > 0 and
            np.prod(r["image_grid_thw"]) > 0, "missing VLM image/device metadata")
    require(len(r["attempts"]) == 1, "more than one VLM response")
    require(r["generation"]["do_sample"] is False and type(r["generation"]["seed"]) is int
            and r["generation"]["enable_thinking"] is False, "VLM sampling")
    tree = ast.parse(Path("real2sim/stages/l2_physics_p6.py").read_text(encoding="utf-8-sig"))
    template = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign)
                    and any(getattr(t,"id","")=="PROMPT" for t in node.targets))
    require(hashlib.sha256(template.encode()).hexdigest() == r["prompt_template_sha256"]
            == cfg["prompt_template_sha256"], "template SHA")
    dims = [round(1000*x,2) for x in g["dimensions_pre_adjust_m"]]
    require(template.format(dims=dims) == r["attempts"][0]["prompt"],
            "changed prompt")
    triangles = np.asarray(vis.triangles, dtype=np.float64)
    signed_volume = np.linalg.det(triangles).sum() / 6.
    # Derive area and volume independently of the runtime mesh mass properties.
    a,b,c = triangles.transpose(1,0,2)
    area = 0.5 * np.linalg.norm(np.cross(b-a, c-a), axis=1).sum()
    require(vis.is_watertight and vis.is_volume and signed_volume > 0 and area > 0,
            "mass input mesh")
    require(g["is_container"] is bool(g["cavity"]) and
            g["is_container"] is g["aperture_screen"]["detected"], "mass aperture flag")
    state = raw["internal_state"]
    fraction = raw["fill_fraction"]
    wall = signed_volume
    inner = occupied = 0.
    if g["is_container"]:
        rule = "A"
    elif state in {"filled_liquid", "filled_granular_or_dry", "open_shell", "hollow_empty"}:
        wall = min(signed_volume, area * raw["wall_thickness_mm"] * .001)
        inner = signed_volume - wall
        rule = "B" if state in {"open_shell", "hollow_empty"} else "C"
        occupied = inner * fraction
    else:
        rule, wall = "D", signed_volume * fraction
    body_mass = wall * raw["wall_density_kg_m3"]
    filling_mass = occupied * raw["content_density_kg_m3"]
    mass = body_mass + filling_mass
    rho = mass / signed_volume
    limits = np.array([raw["density_min_kg_m3"], raw["density_max_kg_m3"]])*wall + filling_mass
    require(0 < mass <= 10 and limits[0] <= mass <= limits[1], "mass outside physical limits")
    require(p["is_container"] is g["is_container"] and p["mass_rule"] == rule, "mass rule")
    for key in ("wall_thickness_mm", "wall_density_kg_m3", "fill_fraction", "content_density_kg_m3"):
        require(type(p[key]) in (int, float) and p[key] == raw[key], "changed " + key)
    for key,value in dict(surface_area_m2=area, wall_volume_m3=wall, inner_volume_m3=inner,
                          filled_volume_m3=occupied, wall_mass_kg=body_mass,
                          content_mass_kg=filling_mass, mass_kg=mass, volume_m3=signed_volume,
                          mass_range_kg=limits, effective_density_range_kg_m3=limits/signed_volume).items():
        require(np.asarray(p[key]).dtype.kind in 'iuf', "invalid type " + key)
        near(p[key], value, "physics." + key, 1e-14, 1e-8)
    v,c,I,w = integrals(triangles,mass)
    compare(p,dict(name=d.name, category=raw["category"], material=raw["material"],
                   internal_state=raw["internal_state"], rationale=raw["rationale"], mass_kg=mass,
                   density_min_kg_m3=raw["density_min_kg_m3"], density_max_kg_m3=raw["density_max_kg_m3"],
                   density_limits_kg_m3=[10,10000],
                   mu_static=raw["mu_static"], mu_dynamic=raw["mu_dynamic"], restitution=.05,
                   vlm_s=r["elapsed_s"], volume_m3=v, effective_density_kg_m3=rho,
                   com_m=c, valid=True), "physics")
    near(p["principal_kg_m2"],w,"principal inertia",tol=1e-13)
    near(p["inertia_tensor_kg_m2"],I,"inertia tensor",tol=1e-13)
    axes = rot(p["axes_wxyz"])
    near(p["axes_columns"],axes,"axes")
    near(axes @ np.diag(w)@axes.T,I,"principal direction recomposition",tol=1e-13)
    require(np.all(c>=vis.bounds[0]) and np.all(c<=vis.bounds[1]), "COM outside mesh bounds")
    require(p["integrate_s"]>0 and p["vlm_s"]>0 and np.linalg.det(axes)>.999999, "axis or timing")
    for key in ("positive_mass","com_in_bounds","positive_definite","triangle_inequality",
                "symmetric","right_handed","principal_recomposition","watertight"):
        require(p["checks"][key] is True,"physics check "+key)
    near(g["volume_m3"],v,"signed volume",tol=1e-13)
    require(10 <= rho <= 10000 and p["checks"]["effective_density"], "effective density")
    require(type(p["effective_density_kg_m3"]) in (int,float) and
            p["valid"] is True and all(v is True for v in p["checks"].values()), "physics validity")
    near(mass/v,rho,"signed density")
    serialized_physics(d,mass,c,w,p["axes_wxyz"],raw)
    return mass


def trajectory(d, summary, vertices, index, cav):
    drop = index is not None
    filename = f"drop_{index}.csv" if drop else "rest.csv"
    path = d/filename
    with path.open(encoding="utf-8-sig") as f:
        names = f.readline().strip().split(",")
        series = np.loadtxt(f,delimiter=",")
    require(len(set(names))==len(names) and series.shape==(N,len(names)) and np.isfinite(series).all(),
            f"{filename} invalid samples")
    a = dict(zip(names,series.T))
    t = np.arange(N)*DT
    near(a["time_s"],t,"clock",tol=1e-10,rel=0)
    def pose(prefix):
        xyz = np.column_stack([a[prefix+k+"_m"] for k in "xyz"])
        q = np.column_stack([a[prefix+"q"+k] for k in "wxyz"])
        near(q[0],[1.,0,0,0],prefix+"reset orientation")
        return xyz,rot(q)
    xyz, R = pose("")
    near(xyz[0],[0,0,.0002-vertices[:,2].min()],"reset position")
    disp = np.linalg.norm(xyz-xyz[0],axis=1)
    tilt = np.rad2deg(np.arctan2(np.linalg.norm(R[:,:2,2],axis=1),R[:,2,2]))
    speed = np.r_[0.,np.linalg.norm(np.diff(xyz,axis=0),axis=1)/DT]
    lowest = np.concatenate([
        np.einsum("ij,kj->ik",group,vertices).min(axis=1)
        for group in np.array_split(R[:,2,:],32)
    ])+xyz[:,2]
    near(a["object_min_z_m"],lowest,"bottom Z")
    near(a["tilt_deg"],tilt,"tilt",5.e-6)
    near(a["speed_m_s"],speed,"speed from poses",1.e-7)
    near(a["displacement_m"],disp,"displacement")
    require((a["table_force_N"]>=0).all(),"negative table force")
    support = a["table_force_N"]>1e-8
    penetration = max(0.,-lowest.min())
    refs = dict(trace=filename, samples=N, duration_s=2., displacement_m=disp[-1],
                max_displacement_m=disp.max(), tilt_deg=tilt[-1],max_tilt_deg=tilt.max(),
                final_speed_m_s=a["speed_m_s"][-1], min_z_m=lowest.min(),
                penetration_m=penetration, support_steps=int(support.sum()))
    gates = {"object_table_penetration":penetration<=.001,
             "no_table_support_in_tail":support[-TAIL:].any()}
    if not drop:
        refs["table_contact_steps"] = int(support.sum())
        gates.update(displacement=disp.max()<=.01,tilt=tilt.max()<=5.,speed=speed[-1]<.02)
    else:
        cube, Q = pose("cube_")
        center, rim, floor, radius = (cav[k] for k in ("center_xy_m","rim_z_m","floor_z_m","radius_m"))
        near(cube[0]-xyz[0],[center[0]+DX[index],center[1],rim+.06],"cube release")
        world = (Q@CORNERS.T).transpose(0,2,1)+cube[:,None,:]
        local = (world-xyz[:,None,:])@R
        lo = local[:,:,2].min(axis=1)
        hi = local[:,:,2].max(axis=1)
        gap = world[:,:,2].min(axis=1)
        dist = np.linalg.norm(local[:,:,:2]-center,axis=-1).max(axis=1)
        through = (lo<=rim)&(hi>=rim)
        contained = (hi<rim)&(lo>=floor-.001)&(dist<=radius)
        for k,new in [("cube_min_z_world_m",gap),("cube_min_z_local_m",lo),
                      ("cube_max_z_local_m",hi),("cube_max_radius_local_m",dist),
                      ("fully_inside",contained),("at_mouth",through)]:
            near(a[k],new,k)
        entered = bool(lo[0]>rim and through.any() and np.all(dist[through]<=radius) and contained.any())
        touch = a["cube_hull_force_N"]>1e-8
        ntable = int(a["cube_table_contact"].sum())
        pen = a["cube_hull_penetration_m"]
        require(np.isin(a["cube_table_contact"],[0,1]).all() and
                np.min(a["cube_hull_force_N"])>=0 and pen.min()>=0,"invalid contact data")
        refs.update(offset_m=DX[index], full_entry=entered, last_half_inside=contained[-TAIL:].all(),
                    tail_samples=TAIL, tail_inside_samples=int(contained[-TAIL:].sum()),
                    contact_steps=int(touch.sum()), last_half_contact_steps=int(touch[-TAIL:].sum()),
                    table_contact_steps=ntable, min_cube_table_gap_m=gap.min(),
                    lowest_local_cube_z_m=lo.min(),max_cube_hull_penetration_m=pen.max(),
                    first_inside_s=t[contained][0] if contained.any() else None,aperture=cav)
        gates.update(missed_rim=entered,escaped_in_tail=contained[-TAIL:].all(),
                     no_hull_force_in_tail=touch[-TAIL:].any(),cube_table=(ntable==0 and gap.min()>0),
                     through_bottom=lo.min()>=floor-.001,hull_penetration=pen.max()<=.001,
                     tipped=tilt.max()<45.)
    refs["pass"] = all(gates.values())
    refs["reason"] = ", ".join(key for key, passed in gates.items() if not passed)
    compare(summary,refs,filename)
    return refs["pass"]


def physx_trajectory(d, summary, vertices, index, cav, mass, count):
    drop = index is not None
    filename = f"physx_drop_{index}.csv" if drop else "physx_rest.csv"
    with (d/filename).open(encoding="utf-8-sig") as f:
        names = f.readline().strip().split(",")
        series = np.loadtxt(f,delimiter=",")
    require(len(set(names))==len(names) and series.shape==(2000,len(names)) and np.isfinite(series).all(),
            f"{filename} invalid samples")
    a = dict(zip(names,series.T))
    near(a["time_s"],np.arange(1,2001)*.001,"PhysX clock")
    runtime = summary["runtime"]
    near(runtime["mass_kg"],mass,"PhysX runtime mass",1e-6)
    require(runtime["numDynamicRigids"] == 1+int(drop) and runtime["numConvexShapes"]==count,
            "PhysX runtime body or collider count")

    def pose(prefix):
        xyz = np.column_stack([a[prefix+k] for k in "xyz"])
        q = np.column_stack([a[prefix+"q"+k] for k in "xyzw"])
        w = (q*q).sum(axis=1)
        near(w,np.ones(len(q)),prefix+"quaternion squared norm",5e-6)
        # PhysX exports float32 quaternions. Recover the original unnormalized
        # polynomial rotation formula after scipy normalizes its input.
        R = Rotation.from_quat(q).as_matrix()
        R = np.eye(3) + (R-np.eye(3))*w[:,None,None]
        return xyz,R
    xyz, R = pose("")
    vertices = vertices.astype("f4").astype(float)
    start = np.array([0.,0.,.001-vertices[:,2].min()])
    disp = np.linalg.norm(xyz-start,axis=1)
    tilt = np.rad2deg(np.arccos(np.clip(R[:,2,2],-1.,1.)))
    speed = np.linalg.norm(np.diff(xyz,axis=0,prepend=start[None]),axis=1)/.001
    lowest = np.concatenate([
        np.einsum("ij,kj->ik",group,vertices).min(axis=1)
        for group in np.array_split(R[:,2,:],16)
    ])+xyz[:,2]
    near(a["min_z_m"],lowest,"PhysX bottom Z",2e-8)
    near(a["tilt_deg"],tilt,"PhysX tilt",5e-6)
    near(a["speed_m_s"],speed,"PhysX speed")
    near(a["displacement_m"],disp,"PhysX displacement")
    require((a["table_impulse_Ns"]>=0).all(),"negative PhysX impulse")
    support = a["table_impulse_Ns"]>1e-10
    refs = dict(trace=filename,samples=2000,duration_s=2.,displacement_m=disp[-1],
                max_displacement_m=disp.max(),tilt_deg=tilt[-1],max_tilt_deg=tilt.max(),
                final_speed_m_s=speed[-1],min_z_m=lowest.min(),support_steps=int(support.sum()))
    gates = dict(no_fall=xyz[:,2].min()<start[2]-1e-5, no_support=support.any(),
                 penetration=lowest.min()>=-.001)
    if not drop:
        gates.update(displacement=disp.max()<=.01,tilt=tilt.max()<=5.,speed=speed[-1]<.02)
    else:
        cube,Q = pose("cube_")
        center,rim,floor,radius = (cav[k] for k in ("center_xy_m","rim_z_m","floor_z_m","radius_m"))
        near(cube[0]-xyz[0],[center[0]+DX[index],center[1],rim+.06],"PhysX release",5e-5)
        world = (Q@CORNERS.T).transpose(0,2,1)+cube[:,None,:]
        local = (world-xyz[:,None,:])@R
        lo = local[:,:,2].min(axis=1)
        hi = local[:,:,2].max(axis=1)
        gap = world[:,:,2].min(axis=1)
        dist = np.linalg.norm(local[:,:,:2]-center,axis=-1).max(axis=1)
        through = (lo<=rim)&(hi>=rim)
        contained = (hi<rim)&(lo>=floor-.001)&(dist<=radius)
        for k,new in [("cube_min_world_z_m",gap),("local_min_z_m",lo),
                      ("local_max_z_m",hi),("radius_m",dist),
                      ("inside",contained),("at_mouth",through)]:
            near(a[k],new,k)
        entered = bool(lo[0]>rim and through.any() and np.all(dist[through]<=radius) and contained.any())
        touch = a["cube_hull_impulse_Ns"]>1e-10
        ntable = int(a["cube_table"].sum())
        require(np.isin(a["cube_table"],[0,1]).all() and
                np.min(a["cube_hull_impulse_Ns"])>=0,"invalid PhysX contact data")
        refs.update(offset_m=DX[index],full_entry=entered,last_half_inside=contained[-501:].all(),
                    contact_steps=int(touch.sum()),last_half_contact_steps=int(touch[-501:].sum()),
                    table_contact_steps=ntable,min_cube_table_gap_m=gap.min(),
                    lowest_local_cube_z_m=lo.min())
        gates.update(missed_rim=entered,no_tail_retention=contained[-501:].all(),
                     no_contact=touch[-501:].any(),table_touch=(ntable==0 and gap.min()>0),
                     through_bottom=lo.min()>=floor-.001,tipped=tilt.max()<45.)
    refs["pass"] = all(gates.values())
    refs["reason"] = ", ".join(key for key, passed in gates.items() if not passed)
    compare(summary,refs,filename)
    return refs["pass"]


def check_engine(d,g,v,p,is_px):
    filename,ext = ("physx.json","usd") if is_px else ("tests.json","xml")
    test = read(d/filename)
    require(test["object"]==d.name,filename+" identity")
    require(test[ext+"_sha256"]==sha(d/(d.name+"."+ext)), filename+" source digest")
    if is_px:
        criteria = dict(dt_s=.001,steps=2000,last_s=.5,free_bodies=True,
                        initial_clearance_m=.001,max_rest_displacement_m=.01,max_rest_tilt_deg=5.,
                        final_speed_lt_m_s=.02,max_table_penetration_m=.001,max_floor_penetration_m=.001,
                        cube_edge_m=.02,cube_mass_kg=.008,offsets_m=DX,cube_bottom_above_rim_m=.05,
                        max_drop_tilt_deg=45.,contact_offset_m=.0005,rest_offset_m=0.)
        fn = physx_trajectory
        extra = [p["mass_kg"],g["hull_count"]]
    else:
        criteria, fn, extra = FIXED, trajectory, []
    compare(test["criteria"],criteria,"frozen criteria")
    # A runtime error may interrupt the first step or a later drop. It cannot count as a success.
    if not test["rest"] or len(test["drops"]) != (3 if g["is_container"] else 0):
        require(not test["pass"] and test["reason"], "incomplete trajectory without failure")
        return dict(complete=False,reason=test["reason"],usable=False)
    if not is_px:
        compare(test["compiled"],dict(hull_count=g["hull_count"],mass_kg=p["mass_kg"],
                com_m=p["com_m"],principal_kg_m2=p["principal_kg_m2"],mu_dynamic=p["mu_dynamic"]),
                "compiled MuJoCo")
        require(test["compiled"]["pass"] and test["compiled"]["max_hull_error_m"]<=2e-6,
                "compiled hull points")
    rest = fn(d,test["rest"],v,None,None,*extra)
    trials = [fn(d,s,v,i,g["cavity"],*extra) for i,s in enumerate(test["drops"])]
    expected = sum(trials) if trials else None
    usable = bool(rest and all(trials))
    require(test["drop_success"]==expected and test["pass"] is usable and bool(test["reason"])!=usable,
            filename+" verdict")
    return dict(complete=True,rest=rest,drop_success=expected,usable=usable,
                samples=(2000 if is_px else N)*(len(trials)+1))


def assignments():
    """All GT access lives in this offline audit, after generation and scoring."""
    target_file = Path("scoring_only/targets.json")
    targets = read(target_file)
    require(sha(target_file)==read("dev_set_manifest.json")["targets_sha256"], "target digest not locked")
    require(sorted(t["id"] for t in targets)==list(range(1,21)), "locked population")
    pairs = {}
    for scene in sorted(set(t["scene"] for t in targets)):
        selected = [t for t in targets if t["scene"]==scene]
        ref = []
        for t in selected:
            key = t["id"]
            path = Path(f"scoring_only/{key:02d}.npz")
            require(sha(path)==t["mask_sha256"],"target mask SHA")
            with np.load(path,allow_pickle=False) as z:
                mask = z["mask"].astype(bool)
            require(mask.shape==(6,336,448),"target shape")
            ref.append(mask)
            pairs[key] = dict(scene=scene,expected_container=t["expected_container"],name="",iou=0.)
        matrix = []
        names = []
        roster = read(f"logs/closed_{scene}.json")["names"]
        if read(f"scenes/{scene}_status.json")["L0"]["status"]=="PASS":
            require(roster==sorted(p.parent.name for p in Path("inputs").glob(f"s{scene}_t*/masks.npz")),
                    "sealed prediction set differs from files")
        else:
            require(not roster,"incomplete scene supplied predictions")
        for n in roster:
            path = Path("inputs")/n/"masks.npz"
            with np.load(path,allow_pickle=False) as z:
                idx, pred = z["indices"].astype(int), z["mask"].astype(bool)
            require(len(idx)==len(pred)>=3 and np.all(np.diff(idx)>0) and
                    np.isin(idx,np.arange(0,11,2)).all() and pred.shape[1:]==(336,448) and
                    np.all(pred.sum(axis=(1,2))>=400),"invalid predicted track")
            stack = np.zeros_like(ref[0])
            stack[idx//2] = pred
            row = []
            for truth in ref:
                num = (stack & truth).sum(axis=(1,2))
                den = (stack | truth).sum(axis=(1,2))
                row.append((num/np.maximum(den,1)).mean())
            matrix.append(row)
            names.append(path.parent.name)
        if matrix:
            val = np.array(matrix).T
            ti,pi = linear_sum_assignment(val,maximize=True)
            for i,j in zip(ti,pi):
                pairs[selected[i]["id"]].update(name=names[j],iou=float(val[i,j]))
    return pairs
def support_record(g):
    adj = g["support_adjustment"]
    rec = adj["presettle"]
    R, off2 = np.array(adj["R_adj"], float), np.array(adj["offset2_m"], float)
    require(R.shape==(3,3) and off2.shape==(3,) and np.isfinite(off2).all(),"support shape")
    near(R @ R.T, np.eye(3), "R_adj orthonormal", 1e-10, 0.)
    near(np.linalg.det(R), 1., "R_adj proper", 1e-10, 0.)
    cap = 10. if g["is_container"] else 30.
    deg = adj["support_adjust_deg"]
    require(0. <= deg <= cap,"R_adj cap")
    d = np.asarray(rec["settled_down_body"])
    near(np.linalg.norm(d),1.,"settled down unit",1e-9,0.)
    theta = float(np.degrees(np.arccos(np.clip(-d[2],-1.,1.))))
    near([adj["theta_deg"],rec["theta_deg"]],[theta,theta],"presettle tilt",1e-7)
    near([rec[k] for k in ("density","kappa_stage1","duration_stage1_s","kappa_stage2",
                            "duration_stage2_s","duration_s","dt_s","still_window_s")],
         [1000.,2.,1.,10.,1.,2.,.00025,.25],"settle constants",0.,0.)
    near(rec["dof_damping_start"],[rec["damping_lin"]]*3+[rec["damping_rot"]]*3,"start damping",1.e-15,1.e-8)
    near(rec["damping_lin"],2*rec["mass_kg"],"linear damping")
    near(rec["dof_damping_end"],np.array(rec["dof_damping_start"])*5.,"second damping",1.e-15,1.e-10)
    near(rec["friction"],[.5,.001,.0001],"settle friction")
    speed, drift = rec["final_lin_speed_m_s"],rec["last_window_rotation_deg"]
    require(np.isfinite([speed,drift]).all() and min(speed,drift)>=0,"settle diagnostics")
    if speed>=1.e-3 or drift>=.05:
        status = "not_converged"
    elif rec["theta_deg"] < .1:
        status = "already_stable"
    elif rec["theta_deg"] > cap:
        status = "cap_exceeded"
    else:
        status = "adjusted"
    require(rec["status"]==status,"settle decision")
    if status=="adjusted":
        if g["is_container"]:
            if not adj["candidate_opening"] or not adj["candidate_cavity_clear"]:
                status = "container_check_failed"
        elif adj["candidate_opening"]:
            status = "container_flag_changed"
    require(status==adj["status"],"support decision")
    if status=="adjusted":
        near(R @ d,[0.,0.,-1.],"settled down alignment")
        near(deg,theta,"settled angle",1.e-7)
        near(np.degrees(Rotation.from_matrix(R).magnitude()),deg,"minimal rotation",1.e-7)
    else:
        near(R,np.eye(3),"fallback rotation",0.,0.)
        near(off2,np.zeros(3),"fallback offset",0.,0.)
        require(deg==0.,"fallback angle")
    return R,off2


def rigid_evidence(d,g,vis,files,hulls,R,off2):
    adj = g["support_adjustment"]
    moved = adj["status"]=="adjusted"
    pre = read(d/"geometry_pre.json")
    near(g["dimensions_pre_adjust_m"], pre["dimensions_m"], "pre-adjust dims",0.,0.)
    near(pre["dimensions_pre_adjust_m"], pre["dimensions_m"], "frozen pre-adjust dims",0.,0.)
    require(pre["is_container"] is g["is_container"] is g["aperture_screen"]["detected"],
            "container flag changed")
    require(set(adj["source_sha256"])=={f.name for f in [d/"visual.ply",*files]},"support sources")
    require(vis.volume>0 and abs(g["volume_m3"]-vis.volume)/vis.volume<1.e-8,"visual volume")
    near(np.linalg.det(np.asarray(vis.triangles)).sum()/6.,g["volume_m3"],"signed volume",0.,1e-8)
    diffs = []
    for i,(dst,f) in enumerate(zip([vis,*hulls],[d/"visual.ply",*files])):
        src = d/"support_source"/f.name if moved else f
        require(sha(src)==adj["source_sha256"][f.name],"rigid source "+f.name)
        initial = trimesh.load(src,force="mesh",process=False) if moved else dst
        require(initial.is_volume and dst.is_volume and np.array_equal(initial.faces,dst.faces),
                "support topology "+f.name)
        near(dst.vertices,np.asarray(initial.vertices)@R.T-off2,"rigid vertices "+f.name,1.e-12,0.)
        if not i:
            x,y=np.asarray(initial.vertices),np.asarray(dst.vertices)
            u,sv,vt=np.linalg.svd((x-x.mean(0)).T @ (y-y.mean(0)))
            fit=vt.T @ np.diag([1.,1.,np.linalg.det(vt.T @ u.T)]) @ u.T
            require(sv[-1]>0,"Kabsch degenerate")
            near(fit,R,"independent Kabsch rotation",1.e-9,0.)
            near(y.mean(0)-fit @ x.mean(0),-off2,"independent Kabsch translation",1.e-10,0.)
            require(np.array_equal(initial.visual.vertex_colors,vis.visual.vertex_colors),"support colors")
            near(initial.extents,pre["dimensions_m"],"original visual dimensions")
            near(initial.volume,pre["volume_m3"],"input volume",0.,1.e-8)
            near(adj["presettle"]["mass_kg"],1000.*initial.volume,"settle mass",0.,1.e-8)
            if moved:
                u = np.asarray(initial.vertices)@R.T
                near(off2,np.r_[.5*(u.min(0)+u.max(0))[:2],u[:,2].min()],"support center")
        else:
            require(initial.is_convex and dst.is_convex,"support hull convexity")
        diff = abs(initial.volume-dst.volume)/initial.volume
        require(diff < 1.e-8,"rigid volume "+f.name)
        diffs.append(float(diff))
    near([adj["volume_rel_diff"],adj["max_hull_volume_rel_diff"]],
         [diffs[0],max(diffs[1:])],"recorded volume drift",1.e-12,0.)
    near(sum(float(h.volume) for h in hulls),g["sum_hull_volume_m3"],"hull sum",0.,1e-8)


def view_evidence(inp,failed=False):
    record = read(inp/("triposg_failure.json" if failed else "triposg.json"))
    l0 = read(inp/"l0.json")
    require(l0["crop_sha"]==sha(inp/"crop.png") and l0["mask_sha"]==sha(inp/"masks.npz"),"view inputs")
    require(record["seed"]==0 and record["params"]==dict(num_inference_steps=50,guidance_scale=7.,
            dense_octree_depth=6,hierarchical_octree_depth=8,num_tokens=2048,use_flash_decoder=False),
            "view frozen parameters")
    primary = l0["crop_idx"]
    indices = l0["indices"]
    require(len(indices)==len(set(indices))==len(l0["quality"]) and primary in indices,"view set")
    require(record["primary_view_idx"]==primary,"primary view")
    order = [primary]+[idx for idx,q in sorted(zip(indices,l0["quality"]),key=lambda it:-it[1]) if idx!=primary]
    cap = read(inp/"stability_request.json") if (inp/"stability_request.json").is_file() else None
    if cap:
        order = [cap["view_idx"]]
        require(order[0]!=primary and record["stability_view"]==order[0],"stability input")
    else:
        require("stability_view" not in record,"unexpected stability input")
    attempts = record["attempts"]
    require(0<len(attempts)<=len(order) and [v["view_idx"] for v in attempts]==order[:len(attempts)],
            "view order")
    if not cap:require(attempts[0]["crop_sha"]==l0["crop_sha"],"primary crop")
    ranked=[]
    done=False
    for i,row in enumerate(attempts):
        require(not done and row["is_primary"] is (not cap and i==0),"early stop overrun")
        if row["valid"]:
            require(row["error"] is None and row["faces"]>200 and 0<row["lg_frac"]<=1,"view record")
            ok = bool(row["lg_frac"]>=.85 and row["lg_wt"] and row["lg_vol"])
            ranked.append(((ok,row["genus"]<=10,-row["genus"],row["lg_frac"],i==0),i))
            done = ok and row["genus"]<=(1 if i else 10)
        else:
            require(bool(row["error"]),"missing view error")
    require(done or len(attempts)==len(order),"early stop before exhaustion")
    trigger = bool(cap) or len(attempts)>1
    require(record["fallback_triggered"] is trigger and record["primary_healthy"] is (not trigger),
            "fallback flag")
    idx = record["selected_view_idx"]
    if failed:
        require(not ranked and idx is None,"empty mesh inconsistent")
    else:
        require(bool(ranked) and idx in indices,"selected view")
        winner = attempts[max(ranked)[1]]
        require(winner["view_idx"]==idx and winner["faces"]==record["faces"],"view preference")
        file = inp/("triposg_crop.png" if trigger else "crop.png")
        require(sha(file)==record["crop_sha"]==winner["crop_sha"],"selected crop hash")
        require(record["output_sha"]==sha(inp/"triposg.glb"),"TripoSG output hash")
    return dict(triggered=trigger,changed=idx is not None and idx!=primary,
                primary_view_idx=primary,selected_view_idx=idx,attempts=len(attempts),
                exhausted=len(attempts)==len(indices),failed=failed,
                primary_genus=attempts[0]["genus"],selected_genus=None if failed else winner["genus"],
                errors=sum(not v["valid"] for v in attempts))


def verify_cut(a, rec, scale, raw, scene, masks):
    """Reproject the recorded removed centres, independently of the generator."""
    from scipy.ndimage import binary_erosion, minimum_filter
    from PIL import Image
    shape = tuple(rec["grid_shape"])
    count = int(np.prod(shape))
    def unpack(key):
        bits = a[key]
        require(bits.dtype==np.uint8 and bits.shape==((count+7)//8,), "carve bitmap")
        return np.unpackbits(bits,count=count).reshape(shape).astype(bool)
    solid, cut = unpack("carve_occupied"), unpack("carve_cut")
    trial = rec["trials"][-1]
    require(solid.sum()==rec["occupied_voxels"] and cut.sum()==trial["removed"]
            and not (cut & ~solid).any(), "carve selection")
    axis, sign = trial["axis"], trial["sign"]
    s = np.moveaxis(solid,axis,2)[:,:,::sign]
    c = np.moveaxis(cut,axis,2)[:,:,::sign]
    # Every removed voxel has four occupied layers below and to either side.
    safe = minimum_filter(s,size=(9,9,5),mode="constant",cval=0,origin=(0,0,2))
    require(not (c & ~safe).any(), "carve wall guard")
    require(not (c & np.logical_or.accumulate((s & ~c)[:,:,::-1],axis=2)[:,:,::-1]).any(),
            "carve occluded column")
    B = np.asarray(rec["grid_basis"])
    near(B@B.T,np.eye(3),"grid basis")
    near(np.linalg.det(B),1.,"grid determinant")
    require(a["basis"][2] @ B[axis]*sign>=.95,"carve side changed")
    with np.load(scene,allow_pickle=False) as src, np.load(masks,allow_pickle=False) as q:
        idx = q["indices"].astype(int)
        M, D = q["mask"].astype(bool), src["depth"][idx]
        E, K = src["E"].astype(float)[:,:3,:4], src["K"][idx].astype(float)
        near(np.median(src["scale_a"].astype(float)/src["scale_b"].astype(float)),scale,"carve scale")
    require(np.array_equal(a["indices"],idx) and np.array_equal(a["mask"],M)
            and np.array_equal(a["depth"],np.where(M,D,0)), "carve input views")
    near(a["E0"],E[0],"reference E")
    near(a["E"],E[idx],"carve E")
    near(a["K"],K,"carve K")
    from scipy.ndimage import binary_dilation, binary_opening
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from skimage.measure import marching_cubes

    # Bind the evidence to the actual source (including rejected components)
    # and to the serialized result, independently of the generator.
    def digest(m):
        return hashlib.sha256(np.asarray(m.vertices,"<f4").tobytes()+
                              np.asarray(m.faces,"<i4").tobytes()).hexdigest()
    src = trimesh.Trimesh(a["carve_source_v"],a["carve_source_f"],process=False)
    require(digest(src)==rec["before_sha256"] and len(src.faces)==rec["faces_before"],"carve source")
    if rec["component_isolated"]:
        i,j = src.face_adjacency.T
        graph = coo_matrix((np.ones(len(i)),(i,j)),shape=(len(src.faces),)*2)
        nc,labels = connected_components(graph,directed=False)
        keep = labels==np.argmax(np.bincount(labels))
        src = src.submesh([keep],append=True,repair=False)
        require(digest(src)==rec["component"]["sha256"] and nc==rec["component"]["count"]
                and keep.mean()>=.85 and keep.sum()==rec["component"]["faces"],"isolated shell")
    require(src.is_watertight and src.is_volume,"closed source")
    near(src.volume*scale**3,rec["volume_before_m3"],"source volume")
    x = (src.vertices@B.T)*scale
    span = np.ptp(x,axis=0)
    require(tuple(np.ceil(span/.0015-1.e-9).astype(int))==shape,"source grid shape")
    origin = x.min(0)+(span-(np.array(shape)-1)*.0015)/2+.0015*np.array([1.3e-6,2.7e-6,0.])
    near(origin,rec["grid_origin_m"],"source grid origin")
    # Independent parity raster, using column intersections sorted by
    # projected triangle bounds. Validate both the source and packed shell.
    def raster(vertices,faces):
        height = np.zeros((*shape[:2],shape[2]+1),np.uint8)
        v = (vertices-origin)/.0015
        for offset in range(0,len(faces),2048):
            tri = v[faces[offset:offset+2048]]
            lo = np.maximum(np.ceil(tri[:,:,:2].min(1)).astype(int),0)
            hi = np.minimum(np.floor(tri[:,:,:2].max(1)).astype(int),np.array(shape[:2])-1)
            width = np.maximum(hi-lo+1,0)
            count = np.prod(width,axis=1)
            stop = np.cumsum(count)
            for begin in range(0,int(stop[-1]),65536):
                rank = np.arange(begin,min(begin+65536,stop[-1]))
                ids = np.searchsorted(stop,rank,side="right")
                delta = rank-stop[ids]+count[ids]
                i,j = (lo[ids]+np.column_stack(divmod(delta,width[ids,1]))).T
                a,b,c = tri[ids].transpose(1,0,2)
                edge1,edge2 = b-a,c-a
                normal = np.cross(edge1,edge2)
                d = normal[:,2]
                denom = np.where(abs(d)>1.e-12,d,1.)
                u = ((i-a[:,0])*edge2[:,1]-(j-a[:,1])*edge2[:,0])/denom
                w = ((j-a[:,1])*edge1[:,0]-(i-a[:,0])*edge1[:,1])/denom
                inside = (abs(d)>1.e-12)&(u>=0)&(w>=0)&(u+w<=1)
                k = np.ceil((a[:,2]+u*edge1[:,2]+w*edge2[:,2])[inside]).astype(int).clip(0,shape[2])
                np.bitwise_xor.at(height,(i[inside],j[inside],k),1)
        return np.bitwise_xor.accumulate(height,axis=2)[:,:,:-1].astype(bool)

    require(np.array_equal(raster(x,src.faces),solid),"source occupancy")
    packed = a["v"].astype(float)@B.T*scale
    after = raster(packed,a["f"])
    remainder = solid & ~cut
    require(not (remainder & ~after).any() and trial["retained_centres"]==int(remainder.sum())
            and trial["added_centres"]==int((after & ~remainder).sum()),"unproven voxel removal")
    from scipy.ndimage import gaussian_filter,median_filter
    field = gaussian_filter(np.pad(remainder,3).astype("f4"),1.,mode="constant")
    vertices,faces,_,_ = marching_cubes(field,.475)
    dense = trimesh.Trimesh(vertices.astype(float)-3.,faces,process=False)
    reduced = trimesh.Trimesh((packed-origin)/.0015,a["f"],process=False)
    drift = reduced.volume/remainder.sum()-1.
    require(trial["target_faces"] in (1200,1800,2800,4200) and 0<=trial["corrections"]<=6
            and len(faces)==trial["dense_faces"] and dense.euler_number==reduced.euler_number
            and reduced.nondegenerate_faces().all() and abs(drift)<.05
            and np.max(abs(reduced.bounds-dense.bounds))<1.,"packed geometry budget")
    near(trial["grid_volume_drift"],drift,"packed grid volume")

    # Reconstruct per-view priors from frontmost shell projections. The
    # recorded confidence, bias and support summaries are never used as inputs.
    shell = np.flatnonzero(solid & ~binary_erosion(solid))
    def points(ids):
        return (np.stack(np.unravel_index(ids,shape),axis=1)*.0015+origin)@B
    ref = points(shell)
    center = (origin+.00075*(np.array(shape)-1))@B
    directions, streams, estimates = [],[],[]
    for j,i in enumerate(idx):
        R = E[i,:,:3]@np.linalg.inv(E[0,:,:3])
        t = (E[i,:,3]-R@E[0,:,3])*scale
        ray = np.linalg.solve(R,-t)-center
        directions.append(ray/max(1.e-12,np.linalg.norm(ray)))
        active = binary_erosion(M[j],iterations=3)
        inner = binary_erosion(active,iterations=3)
        h,w = active.shape
        def project(x, R=R, t=t, k=K[j], active=active, inner=inner):
            cam = x@R.T+t
            z = cam[:,2]
            uv = (cam@k.T)[:,:2]/np.maximum(z[:,None],1.e-10)
            u,v = np.rint(uv).astype(int).T
            inside = (z>0)&(u>=0)&(v>=0)&(u<w)&(v<h)
            u,v = u.clip(0,w-1),v.clip(0,h-1)
            return z,uv,v*w+u,np.where(inside & active[v,u],np.where(inner[v,u],1.,.65),0.)

        def observe(projected, depth, raw_view):
            z,uv,pix,edge = projected
            if raw_view:
                H,W = depth.shape
                u,v = np.rint((uv+.5)*[W/w,H/h]-.5).astype(int).T
                obs = depth[v.clip(0,H-1),u.clip(0,W-1)]
                ok = (u>=0)&(v>=0)&(u<W)&(v<H)&(obs>.1)&(obs<4.)
            else:
                obs = depth.ravel()[pix]
                ok = np.isfinite(obs)&(obs>0)
            return np.where(ok,obs-z,0.),ok & (edge>0)

        proj = project(ref)
        z,_,pix,edge = proj
        front = np.full(h*w,np.inf)
        np.minimum.at(front,pix[edge>0],z[edge>0])
        sources = []
        for is_raw in ([False,True] if i==0 and "raw_depth_sha256" in rec else [False]):
            depth = D[j].astype(float)*scale
            if is_raw:
                with Image.open(raw/"depth.png") as im:
                    depth = np.array(im,dtype=float)*rec["raw_unit_m"]
            diff,ok = observe(proj,depth,is_raw)
            hit = (z==front[pix]) & ok
            anchors = diff[hit & (abs(diff)<=.018)]
            bias = mad = quality = 0.
            if len(anchors)>=24:
                bias = np.median(anchors).clip(-.012,.012)
                mad = np.median(np.abs(anchors-bias))
                quality = min(1.,len(anchors)/(.30*hit.sum()))/(1+(mad/.010)**2+(bias/.018)**2)
            estimates.append(dict(index=int(i),sensor=is_raw,front_pixels=int(hit.sum()),
                                  anchors=len(anchors),bias_m=bias,mad_m=mad,weight=quality))
            smooth = median_filter(np.where(np.isfinite(depth),depth,0.),5,mode="nearest")
            sources.append((depth,is_raw,bias,quality,smooth))
        streams.append((project,sources))
    require(len(estimates)==len(rec["view_calibration"]),"TSDF views")
    for actual,expected in zip(rec["view_calibration"],estimates):
        compare(actual,expected,"TSDF calibration")
    pairs = [(i,j) for i,j in itertools.combinations(range(len(idx)),2)
             if directions[i]@directions[j] < np.cos(np.deg2rad(3.))]
    free,wall = np.zeros_like(solid),np.zeros_like(solid)
    counts = np.zeros(len(idx),int)
    hist = np.zeros(len(idx)+1,int)
    variance_veto = veto = overrides = nr = nf = 0
    sum_w = sum_tsdf = 0.
    for start in range(0,count,65536):
        ids = np.flatnonzero(solid.ravel()[start:start+65536])+start
        if not len(ids):
            continue
        xyz = points(ids)
        vote = np.zeros((len(idx),len(ids)),bool)
        surface = np.zeros_like(vote)
        behind = np.zeros_like(vote)
        blocked = np.zeros(len(ids),bool)
        weights,tsdf,positive,squared = np.zeros((4,len(ids)))
        depths = np.full(vote.shape,np.inf)
        contributions = []
        for j,(project,sources) in enumerate(streams):
            proj = project(xyz)
            if cut.flat[ids].any():
                require((proj[0][cut.flat[ids]]>0).all(),"invalid cut projection")
            readings = [(*observe(proj,d,raw_view),raw_view,bias,q) for d,raw_view,bias,q,_ in sources]
            combined = sum(ok*q for _,ok,_,_,q in readings)
            peak = np.maximum.reduce([ok*q for _,ok,_,_,q in readings])
            for (delta,ok,is_raw,bias,q),source in zip(readings,sources):
                wgt = proj[-1]*ok*q*(peak/np.maximum(1.e-12,combined))
                local,valid = observe(proj,source[4],is_raw)
                sdist = np.where(valid,local,delta)-bias
                measured = ok & (delta>.008)
                clear = measured & (sdist>.008) & valid & (abs(delta-local)<=.024)
                behind[j] |= ok & (q>=.35) & (sdist<=.005)
                surface[j] |= ok & (q>=.35) & (abs(sdist)<=.005)
                val = sdist.clip(-.024,.024)
                contributions.append((wgt,val,clear))
                if is_raw:
                    nr += ok.sum()
                    nf += measured.sum()
                    blocked |= ok & ~measured
                else:
                    counts[j] += measured.sum()
                    vote[j] = clear & (q>=.35)
                    depths[j] = np.where(ok & (q>=.35),val,np.inf)
        med = np.sort(depths,axis=0)
        mid = np.maximum(0,(np.isfinite(depths).sum(0)-1)//2)
        location = np.take_along_axis(med,mid[None,:],axis=0)[0]
        location[~np.isfinite(location)] = 0.
        for wgt,depth,clear in contributions:
            confidence = wgt/(1.+((depth-location)/.012)**2)
            weights += confidence
            tsdf += confidence*depth
            squared += confidence*depth*depth
            positive += confidence*clear
        stereo = np.zeros(len(ids),bool)
        for i,j in pairs:
            stereo |= vote[i]&vote[j]
        tsdf /= np.maximum(1.e-12,weights)
        good = stereo & (weights>=1.4) & (positive>=.60*weights) & (tsdf>.008)
        contrary = behind.sum(0)>=2
        high_variance = (squared/np.maximum(1.e-12,weights)-tsdf**2)>.010**2
        variance_veto += (good & ~contrary & high_variance).sum()
        free.flat[ids] = good & ~contrary & ~high_variance
        wall.flat[ids] = surface.sum(0)>=2
        hist += np.bincount(vote.sum(0),minlength=len(hist))
        sum_w += weights.sum()
        sum_tsdf += tsdf.sum()
        veto += (good & contrary).sum()
        overrides += (free.flat[ids] & blocked).sum()
    compare(rec,dict(raw_valid_voxels=nr,raw_free_voxels=nf,da3_free_voxels=counts,
                     free_voxels=free.sum(),supported_voxels=wall.sum(),support_histogram=hist,
                     surface_veto_voxels=veto,variance_veto_voxels=variance_veto,raw_disagreement_free_voxels=overrides,
                     mean_weight=sum_w/solid.sum(),mean_tsdf_m=sum_tsdf/solid.sum()),"TSDF totals")
    require(not (cut & ~free).any(),"cut without measured free space")
    exposed = np.moveaxis(free,axis,2)[:,:,::sign]
    measured = np.moveaxis(wall,axis,2)[:,:,::sign]
    def prefix(x):
        return x & ~np.maximum.accumulate((s & ~x)[:,:,::-1],axis=2)[:,:,::-1]
    from scipy.ndimage import distance_transform_edt
    expected = prefix(binary_opening(prefix(s & safe & exposed),structure=np.ones((5,5,1),bool)))
    core = distance_transform_edt(expected.any(2))*.0015>=.015
    if core.any():
        h = expected.argmax(2)
        flat = distance_transform_edt(expected.any(2))*.0015>=.023
        level = max(int(np.ceil(np.quantile(h[core],.90))),int(h[flat].max(initial=0)))
        footprint = expected.any(2)
        yy,xx = np.nonzero(footprint)
        disk = np.hypot(yy-yy.mean(),xx-xx.mean())*.0015 <= .023+2.5*.0015
        if disk.any():
            rows,cols = yy[disk],xx[disk]
            lo = h[rows,cols]
            cap = int(np.median(lo+expected[rows,cols].sum(1)))-18
            level = max(level,min(int(lo.max()),cap))
        expected[:,:,:level] = False
        from scipy.ndimage import binary_fill_holes, grey_dilation
        mask = expected.any(2)
        retained = binary_fill_holes(mask) & ~mask
        if retained.any():
            lo = expected.argmax(2)
            lo[retained] = s.shape[2]
            lo[lo<=level+4] = 0
            limit = grey_dilation(lo,size=(3,3))
            expected &= np.arange(s.shape[2])>=limit[...,None]
    require(np.array_equal(expected,c),"carve column mismatch")
    footprint = c.any(2)
    rim = binary_dilation(footprint,iterations=4)&~footprint
    top = s & (np.cumsum(s[:,:,::-1],axis=2)[:,:,::-1]<=4)
    support = (rim & (top & measured & ~exposed).any(2)).sum()/max(1,rim.sum())
    perimeter = np.argwhere(rim & (top & measured & ~exposed).any(2))
    dy,dx = (perimeter-np.argwhere(footprint).mean(0)).T
    bins = np.floor((np.arctan2(dy,dx)+np.pi)*12/np.pi).astype(int)%24
    require(support>=.25 and np.unique(bins).size==24,"unsupported rim")
    near(trial["rim_support"],support,"rim support")


def depth_carve_evidence(inp, pose):
    from real2sim.frozen_gates.b_orientation import opening, clearance
    selected = pose["selected"]
    r = pose["depth_carve"]
    params = dict(pitch_m=.0015, delta_m=.008, erosion_px=3, protection_layers=4,
                  max_extent_voxels=450, min_da3_views=2, min_fraction=.05, max_fraction=.75,
                  tau_m=.024, anchor_m=.018, bias_cap_m=.012, min_anchors=24, noise_m=.010,
                  anchor_fraction=.30, min_confidence=.35, min_weight=1.4, free_share=.60,
                  veto_m=.005, min_rim_support=.25, min_component=.85, min_parallax_deg=3.,
                  face_limits=[1200,1800,2800,4200], level=.475, sigma_voxels=1.,
                  median_px=5, robust_m=.012, max_std_m=.010, plane_radius_m=.023,
                  opening_width=5, floor_core_m=.015, floor_quantile=.90, rim_sectors=24)
    require(r["params"]==params, "carve parameters")
    closed = selected["watertight"] and selected["is_volume"]
    genus = (2-selected["euler_number"])//2 if closed else None
    require(r["closed_before"] is closed and r["genus_before"]==genus and
            r["faces_before"]==selected["faces"], "carve input topology")
    require(np.isfinite(r["extent_voxels"]) and r["extent_voxels"]>0, "grid extent")
    reason = None
    isolated = False
    if not selected["watertight"]:
        part = r["component"]
        require(part["count"]==selected["components"] and
                part["faces"]+part["discarded_faces"]==selected["faces"] and
                part["faces"]/selected["faces"]==part["largest_frac"]==selected["largest_frac"]
                and len(part["sha256"])==64, "dominant component")
        isolated = part["largest_frac"]>=.85 and part["watertight"] and part["is_volume"]
    require(r["component_isolated"] is isolated and ("component_opening" in r)==isolated,
            "component trigger")
    if not (closed or isolated):
        reason = "not_closed"
    elif "enclosed_recess" in (r["opening_before"],r.get("component_opening")):
        reason = "already_open"
    elif r["extent_voxels"]>450:
        reason = "extent_limit"
    attempted = reason is None
    require(r["attempted"] is attempted and type(r["applied"]) is bool,"carve trigger")
    track = inp/"track.npz"
    key = inp.name.split("_")[0][1:]
    raw,scene = Path("raw")/key,Path("scenes")/(key+".npz")
    require(sha(track)==pose["track_sha256"] and sha(scene)==pose["scene_sha256"]
            and sha(inp/"masks.npz")==pose["masks_sha256"],"carve sources")
    sensor = attempted and 0 in pose["indices"] and (raw/"depth.png").is_file()
    require(("raw_depth_sha256" in r) is sensor, "sensor availability")
    if sensor:
        require(sha(raw/"depth.png")==r["raw_depth_sha256"] and
                sha(raw/"frames.json")==r["frames_sha256"],"carve raw source")
        near(r["raw_unit_m"],read(raw/"frames.json")["depth_scale_mm"]*.001,"depth units",1e-15)
    require(r["raw_depth_used"] is bool(sensor and r.get("raw_valid_voxels",0)>0),"raw depth usage")
    trials = r["trials"]
    if not attempted:
        require(r["reason"]==reason and not trials, "carve skip")
    elif r["reason"]=="carve_error":
        require(bool(r["error"]) and not r["applied"],"carve diagnostic error")
    else:
        n = r["occupied_voxels"]
        shape = r["grid_shape"]
        require(len(shape)==3 and min(shape)>0 and max(shape)<=450 and
                0<=r["free_voxels"]<=n<=np.prod(shape) and
                0<=r["raw_free_voxels"]<=r["raw_valid_voxels"]<=n and
                (sensor or r["raw_valid_voxels"]==0) and
                len(r["da3_free_voxels"])==len(pose["indices"]) and
                all(0<=x<=n for x in r["da3_free_voxels"]), "carve counts")
        require(len(r["support_histogram"])==len(pose["indices"])+1 and
                sum(r["support_histogram"])==n and min(r["support_histogram"])>=0 and
                r["free_voxels"]<=sum(r["support_histogram"][2:]) and
                0<=r["supported_voxels"]<=n-r["free_voxels"] and
                0<=r["surface_veto_voxels"]+r["variance_veto_voxels"]<=n-r["free_voxels"] and
                0<=r["raw_disagreement_free_voxels"]<=min(r["free_voxels"],r["raw_valid_voxels"]) and
                abs(r["mean_tsdf_m"])<=.0240000001 and 0<=r["mean_weight"]<=len(pose["indices"])+1.e-10,
                "TSDF summary")
        require([(c["index"],c["sensor"]) for c in r["view_calibration"]]==
                [(i,b) for i in pose["indices"] for b in ([False,True] if sensor and i==0 else [False])],
                "TSDF order")
        for c in r["view_calibration"]:
            require(0<=c["anchors"]<=c["front_pixels"] and abs(c["bias_m"])<=.012 and
                    0<=c["weight"]<=1 and 0<=c["mad_m"]<=.030, "TSDF prior")
        if not r["free_voxels"]:
            require(not trials and r["reason"]=="no_free_space","carve empty")
        else:
            require(0<len(trials)<=6 and (r["applied"] or
                    (len(trials)==6 and r["reason"]=="no_accepted_recess")), "carve trials")
        for i,t in enumerate(trials):
            require((t["axis"],t["sign"])==(i//2,1-2*(i%2)) and 0<=t["rim_support"]<=1
                    and 0<=t["removed"]<=r["free_voxels"],"carve trial")
            eligible = .05<=t["removed"]/n<=.75
            require((t["reason"]!="cut_fraction")==eligible, "cut fraction")
            if eligible:
                good = t["closed"] and t["positive_volume"] and t["largest_frac"]==1. and \
                       t["genus"] in (0,1) and .05<=t["volume_fraction"]<=.75
                expected = ("candidate_geometry" if not good else
                            "no_new_opening" if t["opening"]!="enclosed_recess" else
                            "visual_clearance" if t.get("radius_m",0.)<=.023 or t["rim_support"]<.25 else
                            "enclosed_recess")
                require(t["reason"]==expected and
                        (expected=="enclosed_recess")==bool(r["applied"] and i==len(trials)-1),
                        "carve gate verdict")
    with np.load(track,allow_pickle=False) as a:
        v, f = a["v"], a["f"]
        h = hashlib.sha256(v.astype("<f4").tobytes()+f.astype("<i4").tobytes()).hexdigest()
        require(h==r["after_sha256"] and len(f)==pose["packed_triangles"]==r["faces_after"],
                "carve final mesh")
        o = pose["orientation"]
        probe = o["candidates"][o["index"]]["opening"]
        if not r["applied"]:
            require(r["before_sha256"]==h and r["faces_after"]==r["faces_before"] and
                    r["genus_after"]==genus and r["carved_vol_frac"]==0. and
                    r["opening_before"]==probe["reason"] and
                    not any(k.startswith("carve_") for k in a.files),"carve fallback")
        else:
            require(attempted and trials and r["reason"]==trials[-1]["reason"]=="enclosed_recess"
                    and probe["detected"] and r["before_sha256"]!=h, "carve adoption")
            t = trials[-1]
            mesh = trimesh.Trimesh(v.astype(float),f,process=False)
            require(mesh.is_volume and mesh.is_watertight and mesh.body_count==1 and
                    (2-mesh.euler_number)//2==r["genus_after"]==t["genus"] and
                    t["faces"]==len(f), "carve output topology")
            frac = 1.-mesh.volume*pose["scale"]**3/r["volume_before_m3"]
            near([r["carved_vol_frac"],t["volume_fraction"]],[frac,frac],"carve ratio")
            points = v.astype(float) @ a["basis"].T * pose["scale"]
            points -= np.r_[.5*(points.min(0)+points.max(0))[:2],points[:,2].min()]
            screen = opening(points,points[f])
            require(screen["detected"] and screen["reason"]=="enclosed_recess" and
                    screen["floor_visual_z_m"]>=.005 and screen["depth_m"]>.023,
                    "carve opening")
            near(clearance(points[f],screen["center_xy_m"],screen["rim_z_m"]-.020),
                 t["radius_m"],"carve visual radius")
            verify_cut(a,r,pose["scale"],raw,scene,inp/"masks.npz")
    return {k:r[k] for k in ("attempted","applied","reason","carved_vol_frac",
                              "raw_depth_used","faces_after","genus_after")}


def voxel_evidence(inp):
    pose = read(inp/"pose.json")
    v = pose["voxel_remesh"]
    sg = read(inp/"triposg.json")
    selected = next(a for a in sg["attempts"] if a["view_idx"]==sg["selected_view_idx"])
    require(v["faces_before"]==selected["faces"] and v["genus_before"]==selected["genus"],
            "voxel original topology")
    require(v["pitch_m"]==.0015 and v["closing_iterations"]==2,"voxel parameters")
    trigger = sg["fallback_triggered"] and v["genus_before"]>5
    if trigger:
        if "scale" in pose:
            near(v["pitch_da3"]*pose["scale"],.0015,"metric pitch",1e-12,0.)
        trigger = v["extent_voxels"]<=450
    require(v["attempted"] is trigger,"voxel trigger")
    keep = bool(trigger and v.get("closed") and v.get("positive_volume") and
                v["largest_frac"]>=.85 and v["genus_after"]<v["genus_before"])
    require(v["applied"] is keep,"voxel adoption")
    require(pose["raw_faces"]==v["faces_after" if keep else "faces_before"],"voxel input faces")
    if keep:
        require(pose["raw_is_volume"] and pose["raw_watertight"] and
                pose["raw_euler_number"]==2-2*v["genus_after"],"voxel output topology")
    if "orientation" in pose or (inp/"track.npz").is_file():
        v["depth_carve"] = depth_carve_evidence(inp,pose)
    return v


def stability_evidence(d,full=True):
    n = d.name
    st = read(d/"status.json")
    ops = st["ops"]
    inp = Path("inputs")/n
    req = inp/"stability_request.json"
    arc = d/"cap_exceeded_primary"
    alt = st.get("stability_fallback")
    oldkeys = {k for k in ops if k.startswith("primary_")}
    g = read(d/"geometry.json") if (d/"geometry.json").exists() else {}
    if alt is None:
        require(not arc.exists() and not req.exists() and not oldkeys and
                "stability_fallback" not in g,"untracked second reconstruction")
        if ops.get("collision",{}).get("status")=="PASS" and g["support_adjustment"]["status"]=="cap_exceeded":
            require({r["view_idx"] for r in read(inp/"triposg.json")["attempts"]}==
                    set(read(inp/"l0.json")["indices"]),"unused view after cap")
        return None
    require(alt==read(req) and alt["sequence"]==1 and alt["trigger"]=="cap_exceeded","stability request")
    require(not g or g["stability_fallback"]==alt,"stability geometry provenance")
    require(sha(arc/"manifest.json")==alt["primary_sha256"],"primary manifest")
    inventory = {p.relative_to(arc).as_posix():sha(p) for p in arc.rglob("*")
                 if p.is_file() and p!=arc/"manifest.json"}
    require(inventory==read(arc/"manifest.json"),"primary evidence hashes")
    old,old_inp = arc/d,arc/inp
    first = read(old/"status.json")
    require(not (old/"cap_exceeded_primary").exists() and "stability_fallback" not in first
            and not (old_inp/"stability_request.json").exists(),"nested reconstruction")
    require(oldkeys=={"primary_sg","primary_pose","primary_collision"} and
            set(first["ops"])=={"l0","sg","pose","collision"},"primary ops")
    require(len(list(old.glob("coacd_*.log")))==1 and len(list(d.glob("coacd_*.log")))<=1,"CoACD runs")
    prior = first["ops"]["l0"]["end"]
    for op in ("sg","pose","collision"):
        task = ops["primary_"+op]
        saved = first["ops"][op]
        require(task["status"]==saved["status"]=="PASS" and task["end"]==saved["end"] and
                task["attempts"][0]["start"]>=prior and task["files"]==
                {(arc/k).as_posix():v for k,v in saved["files"].items()},"primary chain")
        prior = task["end"]
    require(ops["sg"]["attempts"][0]["start"]>=prior,"stability ordering")
    pre = read(old/"geometry.json")
    require(pre["support_adjustment"]["status"]=="cap_exceeded" and
            pre["support_adjustment"]["theta_deg"]==alt["previous_theta_deg"],"stability cap")
    support_record(pre)
    for f in ("l0.json","views.jpg","masks.npz","crop.png"):
        require(sha(old_inp/f)==sha(inp/f),"stability immutable inputs")
    meta = read(inp/"l0.json")
    original = read(old_inp/"triposg.json")
    used = [a["view_idx"] for a in original["attempts"]]
    left = [v for v,q in sorted(zip(meta["indices"],meta["quality"]),key=lambda x:-x[1]) if v not in used]
    require(used==alt["previous_views"] and alt["previous_selected"]==original["selected_view_idx"]
            and left and left[0]==alt["view_idx"],"next unused view")
    if full:
        geometry(old,pre,old_inp)
        voxel_evidence(old_inp)
    failed = ops["sg"]["status"]!="PASS"
    second = view_evidence(inp,failed)
    require(second["attempts"]==1 and (failed or second["selected_view_idx"]==left[0]),"single alternate")
    return dict(alt,primary_attempts=len(used),second_verdict=st["L1"]["status"])


def geometry(d,g,inp=None):
    R,off2 = support_record(g)
    if inp is None:inp = Path("inputs") / d.name
    view_evidence(inp)
    pose = read(inp/"pose.json")
    require(g["name"]==d.name and sha(inp/"track.npz")==g["input_sha256"]==pose["track_sha256"],
            "track source")
    require(sha(inp/"masks.npz")==pose["masks_sha256"] and
            sha(inp/"triposg.glb")==pose["input_sha"], "pose sources")
    with np.load(inp/"track.npz",allow_pickle=False) as a:
        transform = np.asarray(g["asset_to_first_camera_m"])
        scale = np.median(a["scale_a"].astype(float)/a["scale_b"].astype(float))
        near(transform[:3,:3],(R @ a["basis"]).T,"camera rotation")
        near(np.linalg.det(transform[:3,:3]),1.,"right-handed",1e-6)
        near(scale,g["scale_m_per_DA3_unit"],"scale")
        cloud = a["v"].astype(float) @ a["basis"].T * scale
        origin = np.r_[.5*(cloud.max(axis=0)+cloud.min(axis=0))[:2],cloud[:,2].min()]
        near(transform[:3,3],a["basis"].T@(origin+g["surface"]["shift_m"]+R.T@off2),"camera position")
    vis = trimesh.load(d/"visual.ply",force="mesh",process=False)
    require(vis.is_volume and vis.visual.kind=="vertex" and vis.volume>0,"surface")
    near(g["dimensions_m"],vis.extents,"size")
    near(vis.bounds[0,2],0.,"base plane",1e-8)
    calls = g["coacd_attempts"]
    require(len(calls)==1,"CoACD attempt count")
    call = calls[0]
    with (d/call["log"]).open(encoding="utf8",errors="replace") as fp:
        head = json.loads(fp.readline())
    require(call["params"]==head["params"] and call["timeout_s"]==head["timeout_s"]==180 and
            call["params"]["max_convex_hull"]==48 and call["params"]["threshold"]==.03 and
            call["params"]["seed"]==0 and 0<call["runtime_s"]<=call["wall_s"] and
            1<=call["threads"]<=4,"CoACD frozen parameters")
    files = sorted((d/"hulls").glob("*.obj"))
    require(0<len(files)==g["hull_count"]==call["hulls"]<=48,"hull count")
    hulls = [trimesh.load(f,force="mesh",process=False) for f in files]
    rigid_evidence(d,g,vis,files,hulls,R,off2)
    require(all(h.is_convex and h.is_volume for h in hulls),"hull quality")
    v = np.concatenate([h.vertices for h in hulls])
    near(g["collision_bounds_m"],[v.min(0),v.max(0)],"collision bounds")
    require(g["is_container"] is bool(g["cavity"]), "container classification")
    if g["is_container"]:
        cav = g["cavity"]
        require(cav["clear_for_three_vertical_drops"] and cav["radius_m"]>.023 and
                0<cav["floor_z_m"]<cav["rim_z_m"]-.02 and len(hulls)>1,"clearance")
        near(cav["radius_m"],min(cav["collision_clear_radius_m"],cav["visual_clear_radius_m"]),
             "usable radius")
    return vis,v


def verify_row(r,pair):
    compare(r,dict(scene=pair["scene"],expected_container=pair["expected_container"]),"target")
    near(r["iou"],pair["iou"],"independent mean IoU",1e-6)
    require(pair["name"]==r["name"],"assigned track")
    require(read(f"targets/{r['id']:02d}/status.json")==r,"target status")
    failed = ""
    for stage in STAGES:
        if failed:
            require(r[stage]==SKIP,"stage result after first failure")
        elif r[stage]!="PASS":
            require(r[stage] in ("FAIL","INFRA_ERROR"),"nonfinal status")
            failed = stage
    require(r["first_failure"]==failed and bool(r["reason"])==bool(failed),"first-failure field")
    require(np.isfinite([r["queue_s"],r["processing_s"]]).all() and
            min(r["queue_s"],r["processing_s"])>=0, "time fields")
    out = dict(**pair,first_failure=failed,accepted=not failed)
    scene_result = read(f"scenes/{r['scene']}_status.json")["L0"]
    if scene_result["status"]!="PASS":
        require(scene_result["status"]==r["L0"] and scene_result["reason"]==r["reason"],
                "failed scene verdict")
        return out
    require((pair["iou"]>=.5)==(r["L0"]=="PASS"),"L0 threshold")
    if r["L0"] != "PASS":
        require(r["reason"]==("track_iou_below_0.50" if pair["name"] else "detection_missed"),
                "detection verdict")
        return out
    d = Path("objects")/r["name"]
    status = read(d/"status.json")
    require(status["L0"]["status"]=="PASS","generation status")
    if status["L1"]["status"]!="PASS":
        require(r["L1"]==status["L1"]["status"] and status["L1"]["reason"]==r["reason"],"L1 status")
        return out
    g = read(d/"geometry.json")
    vis,v = geometry(d,g)
    out["support_adjust_deg"] = g["support_adjustment"]["support_adjust_deg"]
    out["support_adjust_status"] = g["support_adjustment"]["status"]
    out["coacd_hulls"] = g["hull_count"]
    out["predicted_container"] = g["is_container"]
    if g["is_container"] != r["expected_container"]:
        expected = "container_missed" if r["expected_container"] else "container_false_positive"
        require(r["L1"]=="FAIL" and r["reason"]==expected,"container error not scored")
        return out
    require(r["L1"]=="PASS" and status["L2"]["status"]==r["L2"],"L1 or L2 status")
    if r["L2"]!="PASS":
        require(r["reason"]==status["L2"]["reason"],"L2 reason")
        return out
    p = read(d/"physics.json")
    out["mass_kg"] = mass_audit(d,vis,p,g)
    audit = read(d/"audit.json")
    require(audit["pid"]!=audit["export_pid"] and audit["hull_count"]==g["hull_count"],"reload process")
    for key in ("pass","usd_load","xml_load","rigid_api","mass_api","collision_api",
                "mesh_collision_api","material_api","bindings","references","geometry_match"):
        require(audit[key] is True,"reload "+key)
    require(audit["max_hull_error_m"]<=2e-6, "reload hull vertices")
    for fn in [d.name+".usd",d.name+".xml","geometry.json","physics.json","visual.ply","vlm.json"]:
        require(audit["sha256"][fn]==sha(d/fn),"reload digest "+fn)
    require(status["L3"]["status"]==r["L3"] and status["L3"]["reason"]==r["reason"], "L3 status")
    if r["L3"]=="INFRA_ERROR":
        return out
    for key,op,is_px in [("mujoco","mj",False),("physx","kit",True)]:
        run = status["ops"][op]
        if run["status"]=="INFRA_ERROR" or run["reason"]==op+"_timeout":
            out[key] = dict(complete=False,reason=run["reason"],usable=False)
        else:
            out[key] = check_engine(d,g,v,p,is_px)
            require((run["status"]=="PASS")==out[key]["usable"],key+" worker verdict")
    passed = out["mujoco"]["usable"] and out["physx"]["usable"]
    require(passed==out["accepted"],"joint dynamics verdict")
    return out


def provenance():
    cfg = read("run_config.json")
    run = read("batch.json")
    manifest = read("dev_set_manifest.json")
    require(run["config_sha"]==sha("run_config.json"), "batch config SHA")
    require(manifest["source_sha256"]==sha("source_manifest.json"),"input manifest SHA")
    near(run["wall_s"],run["end"]-run["start"],"measured wall time")
    require(run["wall_s"]>0 and cfg["seed"]==0,"wall time or seed")
    checked = {}
    def digest(path,expected):
        if path not in checked:
            checked[path] = sha(path)
        require(checked[path]==expected,"evidence digest "+path)
    for name,h in cfg["sha256"].items():
        digest(name,h)
    retries = operations = tracks = 0
    infra = []
    def operations_audit(status):
        nonlocal retries,operations
        for key,op in status["ops"].items():
            if key=="l0" and not status["name"].isdigit():
                continue
            operations += 1
            attempts = op["attempts"]
            require(1<=len(attempts)<=cfg["infra_retries_max"]+1 and
                    op["retries"]==len(attempts)-1,"retry count")
            retries += len(attempts)-1
            require(attempts[-1]["status"]==op["status"] and
                    op["status"] in ("PASS","FAIL","INFRA_ERROR") and
                    all(t["status"]=="INFRA_ERROR" for t in attempts[:-1]),"retry or status")
            for t in attempts:
                require(t["start"]<=t["end"] and Path(t["log"]).is_file(),"operation log/time")
                if t["status"]=="INFRA_ERROR":
                    infra.append(dict(name=status["name"],op=key,reason=t["reason"],log=t["log"]))
            if op["status"]=="PASS":
                require(op["files"],"missing dependency digests")
                for path,h in op["files"].items():
                    digest(path,h)
    for scene in manifest["scenes"]:
        item = read(f"scenes/{scene}_status.json")
        operations_audit(item)
        if item["L0"]["status"]!="PASS":
            continue
        for name in read(f"scenes/{scene}.json")["names"]:
            status = read(Path("objects")/name/"status.json")
            tracks += 1
            operations_audit(status)
            blocked = False
            for stage in STAGES:
                outcome = status[stage]["status"]
                require(outcome in ((SKIP,) if blocked else ("PASS","FAIL","INFRA_ERROR")),
                        "unfinished or out-of-order stage "+name+" "+stage)
                blocked = outcome!="PASS"
    return dict(files_hashed=len(checked),anonymous_tracks=tracks,operations=operations,
                infrastructure_retries=retries,infra_errors=infra)


def audit(rows):
    data = {"targets":{}, "errors":[], "source":"scored.json", "source_sha256":sha("scored.json")}
    try:
        data["provenance"] = provenance()
    except Exception as exc:
        data["errors"].append(f"provenance: {type(exc).__name__} {exc}")
    try:
        require(sorted(r["id"] for r in rows)==list(range(1,21)), "score denominator")
        pairs = assignments()
        for r in rows:
            try:
                data["targets"][str(r["id"])] = verify_row(r,pairs[r["id"]])
            except Exception as exc:
                data["errors"].append(f"target {r['id']}: {type(exc).__name__} {exc}")
    except Exception as exc:
        data["errors"].append(f"cohort: {type(exc).__name__} {exc}")
    evidence = {}
    for path in sorted(Path("inputs").glob("*/triposg*.json")):
        if path.name not in ("triposg.json","triposg_failure.json"):
            continue
        try:
            require(path.parent.name not in evidence,"duplicate SG outcome")
            evidence[path.parent.name] = view_evidence(path.parent,path.name=="triposg_failure.json")
        except Exception as exc:
            data["errors"].append(f"views {path}: {type(exc).__name__} {exc}")
    data["multiview"] = dict(tracks=len(evidence), details=evidence,
        **{k:sum(int(v[k]) for v in evidence.values()) for k in
           ("triggered","changed","attempts","exhausted","failed","errors")})
    data["stability_fallbacks"] = {}
    data["voxel_evidence"] = {}
    for p in sorted(Path("objects").glob("*/status.json")):
        try:
            d=p.parent
            alt=stability_evidence(d)
            if alt is not None:
                data["stability_fallbacks"][d.name]=alt
                data["multiview"]["attempts"]+=alt["primary_attempts"]
            inp=Path("inputs")/d.name
            if (inp/"pose.json").is_file():
                data["voxel_evidence"][d.name]=voxel_evidence(inp)
        except Exception as exc:
            data["errors"].append(f"reconstruction {p}: {type(exc).__name__} {exc}")
    data["depth_carve"] = {name:v["depth_carve"] for name,v in data["voxel_evidence"].items()
                           if "depth_carve" in v}
    data["support_evidence"] = {}
    for path in sorted(Path("objects").glob("*/geometry.json")):
        try:
            d, g = path.parent, read(path)
            R, off2 = support_record(g)
            vis = trimesh.load(d/"visual.ply",force="mesh",process=False)
            files = sorted((d/"hulls").glob("*.obj"))
            hulls = [trimesh.load(f,force="mesh",process=False) for f in files]
            rigid_evidence(d,g,vis,files,hulls,R,off2)
            adj = g["support_adjustment"]
            data["support_evidence"][d.name] = {k:adj[k] for k in
                ("status","theta_deg","support_adjust_deg","volume_rel_diff","max_hull_volume_rel_diff")}
        except Exception as exc:
            data["errors"].append(f"support {path}: {type(exc).__name__} {exc}")
    data["verified"] = len(data["targets"])
    data["accepted"] = sum(i["accepted"] for i in data["targets"].values())
    data["audit_ok"] = data["verified"] == 20 and not data["errors"]
    return data
