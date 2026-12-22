"""L2 only. vlm() runs in one offline Qwen worker; export() runs on CPU.

One shared template uses only the image and pre-adjustment dimensions.
A fresh CPU-only process reopens the serialized USD and XML.
"""
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import numpy as np

MODEL = os.environ.get("VLM_MODEL", "./checkpoints/Qwen3.5-2B")
GENERATION = dict(seed=0, do_sample=False, max_new_tokens=320, enable_thinking=False)
DENSITY_RANGE_KG_M3 = (10., 10000.)
C = dict(gravity_m_s2=-9.81, dt_s=0.00025, initial_clearance_m=0.0002,
         hull_tolerance_m=2e-6)
PROMPT = """Inspect the single foreground object, approximately {dims} mm across its three axes.
Infer its physical construction from visible geometry, surface material, seams, closures, and packaging.
Sealed commercial retail packages (closed cans, bottles, cartons, boxes, tubes) should normally be treated as filled (filled_liquid or filled_granular_or_dry) unless an open empty interior is directly visible.
Open-top or visibly empty reusable vessels should be treated as hollow_empty or open_shell.
Load-bearing rigid solids, blocks, tools, and mechanical or electronic assemblies with dense internal parts should be treated as solid using their composite bulk density.
Estimate friction against dry smooth wood. Do not output total mass or volume.

Return one valid JSON object only (no markdown, no extra text) with exactly these 12 keys and numeric values without units:
{{"category": "<short English noun>", "material": "<short English material>", "internal_state": "<solid|hollow_empty|open_shell|filled_liquid|filled_granular_or_dry>", "wall_density_kg_m3": <number 10..10000>, "density_min_kg_m3": <number 10..10000>, "density_max_kg_m3": <number 10..10000>, "wall_thickness_mm": <number 0.3..15>, "fill_fraction": <number 0..1>, "content_density_kg_m3": <number>, "mu_static": <number>, "mu_dynamic": <number>, "rationale": "<one brief sentence <= 15 words>"}}

Strict physical rules:
- wall_density_kg_m3, density_min_kg_m3, and density_max_kg_m3 must all satisfy 10 <= min <= wall <= max <= 10000 (everyday tabletop objects are never precious metals above 10000). Typical structural densities: paperboard/wood 550-750, polymer/plastic 950-1200, ceramic/glass 2000-2500, aluminum 2700, steel/iron 7500-7900.
- wall_thickness_mm in [0.3, 15]: thin retail carton or metal wall 0.3-1.0, molded plastic vessel 1.0-3.0, thick ceramic/glass 2.5-6.0.
- For hollow_empty or open_shell: fill_fraction = 0 and content_density_kg_m3 = 0.
- For solid: fill_fraction in [0.5, 1.0] (near 0.85-1.0 unless visibly porous) and content_density_kg_m3 = wall_density_kg_m3; for multi-material tools or assemblies, blend metal and polymer into wall_density_kg_m3.
- For filled_liquid: fill_fraction in (0, 1] (typical sealed 0.85-0.95) and content_density_kg_m3 in [700, 1500] (aqueous/viscous liquids 950-1150).
- For filled_granular_or_dry: fill_fraction in (0, 1] and content_density_kg_m3 in [50, 1200] (light porous/baked/flaky dry goods 120-300 with fill 0.6-0.85; dense powders/granules/packed foods 600-950 with fill 0.8-0.95).
- Friction must satisfy 0 < mu_dynamic <= mu_static < 2."""
_TEMPLATE_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()
_RESIDENT = None


def folder(n):
    return Path("objects") / n


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def require(ok, text):
    if not ok:
        raise ValueError(text)


def dump(path, data):
    out = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False, default=lambda x: x.tolist())
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(out + "\n", encoding="utf-8")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def request(g):
    dims = [round(1000 * x, 2) for x in g["dimensions_pre_adjust_m"]]
    return PROMPT.format(dims=dims)


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("vlm_duplicate_keys")
    return dict(pairs)


def parse(text):
    # Parse a single answer without completing, clamping, or correcting it.
    require(type(text) is str, "vlm_invalid_json")
    s = text.split("</think>")[-1].strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[3:-3].removeprefix("json").strip()
    try:
        result = json.loads(s, object_pairs_hook=unique_fields)
    except (ValueError, TypeError) as exc:
        raise ValueError("vlm_invalid_json") from exc
    strings = ("category", "material", "internal_state", "rationale")
    numbers = ("wall_density_kg_m3", "wall_thickness_mm", "fill_fraction",
               "content_density_kg_m3", "density_min_kg_m3", "density_max_kg_m3",
               "mu_dynamic", "mu_static")
    require(isinstance(result, dict) and set(result) == set(strings + numbers), "vlm_fields")
    for k in strings:
        require(isinstance(result[k], str) and result[k].strip(), "vlm_" + k)
    require(result["internal_state"] in ("solid", "hollow_empty", "filled_liquid",
                                         "filled_granular_or_dry", "open_shell"), "vlm_internal_state")
    for k in numbers:
        v = result[k]
        require(type(v) in (int, float) and abs(v) <= 10000 and math.isfinite(v),
                "vlm_numeric_fields")
        result[k] = float(v)
    rho = result["wall_density_kg_m3"]
    require(10 <= result["density_min_kg_m3"] <= rho <= result["density_max_kg_m3"] <= 10000,
            "vlm_density_range")
    require(.3 <= result["wall_thickness_mm"] <= 15, "vlm_wall_thickness")
    state, f, fill = result["internal_state"], result["fill_fraction"], result["content_density_kg_m3"]
    if state in ("hollow_empty", "open_shell"):
        require(f == fill == 0, "vlm_empty_fill")
    else:
        require(0 < f <= 1, "vlm_fill_fraction")
        if state == "solid":
            require(fill == rho, "vlm_solid_density")
        elif state == "filled_liquid":
            require(700 <= fill <= 1500, "vlm_liquid_density")
        else:
            require(50 <= fill <= 1200, "vlm_dry_density")
    require(0 < result["mu_dynamic"] <= result["mu_static"] < 2, "vlm_friction_range")
    return result


def load_model():
    global _RESIDENT
    if _RESIDENT is None:
        import torch
        from transformers import AutoProcessor, AutoModelForImageTextToText
        t = time.monotonic()
        if not torch.cuda.is_available() or "A100" not in torch.cuda.get_device_name(0):
            raise OSError("vlm_device_unavailable")
        torch.manual_seed(GENERATION["seed"])
        proc = AutoProcessor.from_pretrained(MODEL, local_files_only=True)
        model = AutoModelForImageTextToText.from_pretrained(
            MODEL, local_files_only=True, dtype=torch.bfloat16,
            attn_implementation="sdpa").to("cuda:0").eval()
        print(type(model).__name__, torch.cuda.get_device_name(0), "loaded s",
              round(time.monotonic() - t, 2), flush=True)
        _RESIDENT = proc, model
    return _RESIDENT


def checked_response(n, record):
    d = folder(n)
    require(record["geometry_sha256"] == sha(d / "geometry.json")
            and record["input_sha256"] == sha(d / "vlm_input.png")
            and record["source_sha256"] == sha(Path("inputs") / n / "crop.png"),
            "vlm_source_mismatch")
    require(record["model_path"] == MODEL and record["model"] == Path(MODEL).name,
            "vlm_model_mismatch")
    require(len(record["attempts"]) == 1 and record["generation"] == GENERATION
            and record["generation"]["do_sample"] is False
            and record["generation"]["enable_thinking"] is False
            and type(record["generation"]["seed"]) is int
            and record["prompt_template_sha256"] == _TEMPLATE_SHA
            and record["attempts"][0]["prompt"] == request(read(d / "geometry.json")),
            "vlm_protocol_mismatch")
    pred = parse(record["attempts"][0]["raw"])
    if "result" in record:
        require(record["result"] == pred and all(
            type(record["result"][k]) in (int, float) for k in pred if isinstance(pred[k],float)),
            "vlm_record_mismatch")
    return pred


def vlm(n):
    d = folder(n)
    path = d / "vlm.json"
    # A process fault after writing the raw response must never trigger another prediction.
    if path.exists():
        rec = read(path)
        if "result" in rec:
            require(rec["result"] == checked_response(n, rec), "vlm_record_mismatch")
            return
    else:
        import torch
        import transformers
        from PIL import Image
        proc, model = load_model()
        torch.manual_seed(GENERATION["seed"])
        t = time.monotonic()
        p = Path("inputs") / n / "crop.png"
        im = Image.open(p).convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, (200, 200, 200, 255)), im).convert("RGB")
        scale = 384 / max(im.size)
        im = im.resize(tuple(max(32, round(a * scale)) for a in im.size), Image.Resampling.LANCZOS)
        im.save(d / "vlm_input.png")
        prompt = request(read(d / "geometry.json"))
        msg = [{"role": "user", "content": [{"type": "image", "image": im},
                                            {"type": "text", "text": prompt}]}]
        x = proc.apply_chat_template(msg, tokenize=True, add_generation_prompt=True, return_dict=True,
                                     return_tensors="pt", enable_thinking=GENERATION["enable_thinking"])
        require("pixel_values" in x and x["pixel_values"].numel() > 0, "vlm_image_missing")
        rec = dict(model=Path(MODEL).name, model_path=MODEL, model_class=type(model).__name__,
                   transformers=transformers.__version__, torch=torch.__version__,
                   gpu=torch.cuda.get_device_name(0), time_utc=datetime.now(timezone.utc).isoformat(),
                   source=p.as_posix(), source_sha256=sha(p), input="vlm_input.png",
                   input_sha256=sha(d / "vlm_input.png"), geometry_sha256=sha(d / "geometry.json"),
                   counterface="dry smooth wood", units=dict(density="kg/m^3", friction="dimensionless"),
                   generation=GENERATION, prompt_template_sha256=_TEMPLATE_SHA,
                   pixel_shape=list(x["pixel_values"].shape), image_grid_thw=x["image_grid_thw"].tolist())
        x = x.to("cuda:0")
        with torch.inference_mode():
            y = model.generate(**x, max_new_tokens=GENERATION["max_new_tokens"],
                               do_sample=GENERATION["do_sample"])
        raw = proc.batch_decode(y[:, x["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        rec.update(attempts=[dict(prompt=prompt, raw=raw)], elapsed_s=time.monotonic() - t)
        dump(path, rec)
    try:
        rec["result"] = checked_response(n, rec)
    except ValueError as exc:
        rec["attempts"][0]["validation_error"] = str(exc)
        dump(path, rec)
        raise
    dump(path, rec)


def mass_model(volume, area, is_container, pred):
    """Signed mesh volume and surface area in SI. Bounds vary wall density only."""
    require(type(is_container) is bool and np.isfinite([volume, area]).all()
            and min(volume, area) > 0, "invalid_mass_geometry")
    state = pred["internal_state"]
    rho = pred["wall_density_kg_m3"]
    thickness = pred["wall_thickness_mm"]
    fraction = pred["fill_fraction"]
    content = pred["content_density_kg_m3"]
    inner = filled = 0.
    if is_container:
        rule, wall = "A", volume
    elif state == "solid":
        rule, wall = "D", volume * fraction
    else:
        rule = "B" if state in ("open_shell", "hollow_empty") else "C"
        wall = min(volume, area * (thickness / 1000.))
        inner = max(0., volume - wall)
        if rule == "C":
            filled = fraction * inner
    structure_mass, content_mass = rho * wall, content * filled
    mass = structure_mass + content_mass
    bounds = [wall * pred[k] + content_mass for k in ("density_min_kg_m3", "density_max_kg_m3")]
    return dict(mass_rule=rule, is_container=is_container, surface_area_m2=area,
                wall_density_kg_m3=rho, wall_thickness_mm=thickness,
                fill_fraction=fraction, content_density_kg_m3=content,
                wall_volume_m3=wall, inner_volume_m3=inner, filled_volume_m3=filled,
                wall_mass_kg=structure_mass, content_mass_kg=content_mass,
                mass_kg=mass, mass_range_kg=bounds, effective_density_kg_m3=mass / volume,
                effective_density_range_kg_m3=[x / volume for x in bounds])


def integrate(n):
    import trimesh
    from scipy.spatial.transform import Rotation
    # GetTickCount64 can report zero for a fast integration on Windows.
    start = time.perf_counter()
    d = folder(n)
    r = read(d / "vlm.json")
    pred = checked_response(n, r)
    require(pred == r["result"], "vlm_record_mismatch")
    m = trimesh.load(d / "visual.ply", force="mesh", process=False)
    g = read(d / "geometry.json")
    require(m.is_volume and m.volume > 0 and np.isclose(
        m.volume, g["volume_m3"], rtol=1e-8, atol=1e-13), "invalid_volume")
    require(g["is_container"] is bool(g["cavity"]) and
            g["is_container"] is g["aperture_screen"]["detected"], "invalid_container_flag")
    terms = mass_model(float(m.volume), float(m.area), g["is_container"], pred)
    m.density = terms["effective_density_kg_m3"]
    mass = terms["mass_kg"]
    com = m.center_mass
    inertia = m.moment_inertia
    require(np.isfinite(com).all() and np.isfinite(inertia).all(), "inertia_nonfinite")
    w, R = np.linalg.eigh(inertia)
    if np.linalg.det(R) < 0:
        R[:, -1] *= -1
    q = Rotation.from_matrix(R).as_quat()[[3, 0, 1, 2]]
    if q[0] < 0:
        q = -q
    checks = dict(
        positive_mass=0 < mass <= 10 and abs(m.mass - mass) < 1e-8,
        effective_density=DENSITY_RANGE_KG_M3[0] <= m.density <= DENSITY_RANGE_KG_M3[1],
        com_in_bounds=np.all((com >= m.bounds[0]) & (com <= m.bounds[1])),
        positive_definite=min(w) > 0, triangle_inequality=w[2] <= w[0] + w[1] + 1.e-14,
        symmetric=np.max(abs(inertia - inertia.T)) < 1.e-13, right_handed=np.linalg.det(R) > .999999,
        principal_recomposition=np.max(abs(R @ np.diag(w) @ R.T - inertia)) < 1e-12,
        watertight=m.is_watertight)
    rec = dict(name=n, category=pred["category"], material=pred["material"],
               internal_state=pred["internal_state"], rationale=pred["rationale"],
               density_min_kg_m3=pred["density_min_kg_m3"], density_max_kg_m3=pred["density_max_kg_m3"],
               **terms,
               mu_static=pred["mu_static"], mu_dynamic=pred["mu_dynamic"], restitution=0.05,
               com_m=com, inertia_tensor_kg_m2=inertia, principal_kg_m2=w, axes_columns=R,
               axes_wxyz=q, volume_m3=m.volume,
               density_limits_kg_m3=DENSITY_RANGE_KG_M3, checks=checks, valid=all(checks.values()),
               vlm_s=r["elapsed_s"], integrate_s=time.perf_counter() - start,
               provenance=dict(material_density_friction="One offline image prediction. Friction against dry wood.",
                               restitution="Fixed default. No equivalent restitution fit in XML.",
                               inertia_com="Uniform effective density over reconstructed solid volume.",
                               density_bounds="Wall material only. Other parameters held fixed.",
                               mass="Signed mesh volume, surface area and one structural prediction."))
    dump(d / "physics.json", rec)
    for key, ok in checks.items():
        require(ok, "physics_" + key)


def near(a, b, label, tol=1e-8, rtol=2e-6):
    x, y = np.asarray(a), np.asarray(b)
    require(x.shape == y.shape and np.allclose(x, y, rtol=rtol, atol=tol), label)


def load_data(folder):
    import trimesh
    p, g = read(folder / "physics.json"), read(folder / "geometry.json")
    vis = trimesh.load(folder / "visual.ply", force="mesh", process=False)
    hulls = [trimesh.load(fn, force="mesh", process=False)
             for fn in sorted((folder / "hulls").glob("*.obj"))]
    require(len(hulls) == g["hull_count"] and 0 < len(hulls) <= 48, "Missing or extra hulls")
    require(vis.visual.kind == "vertex", "Visual mesh lacks vertex colors")
    colors = vis.visual.vertex_colors[:, :3].astype(float) / 255
    # PLY colors are assumed sRGB. Store linear displayColor in USD.
    colors = np.where(colors <= 0.04045, colors / 12.92, ((colors + 0.055) / 1.055) ** 2.4)
    for mesh in [vis] + hulls:
        require(len(mesh.vertices) >= 4 and len(mesh.faces) >= 4 and
                np.isfinite(mesh.vertices).all(), "Invalid mesh")
    require(p["mass_kg"] > 0 and p["mu_static"] >= p["mu_dynamic"] >= 0 and
            0 <= p["restitution"] <= 1, "Invalid physical property")
    moment = np.asarray(p["principal_kg_m2"])
    require(moment.shape == (3,) and min(moment) > 0 and
            2 * max(moment) <= sum(moment) * (1 + 1e-8), "Invalid inertia")
    near(np.linalg.norm(p["axes_wxyz"]), 1., "Not a unit quaternion")
    require(p["valid"] and all(p["checks"].values()), "Invalid physical checks")
    require(g["is_container"] is (g["cavity"] is not None), "Invalid container classification")
    if g["is_container"]:
        require(len(hulls) > 1 and g["cavity"], "Missing cavity or single hull")
        cavity = g["cavity"]
        require(cavity["radius_m"] > 0 and cavity["rim_z_m"] > cavity["floor_z_m"],
                "Invalid cavity")
    from real2sim.stages.pbr_export import load_mesh, check_uv
    vis = load_mesh(folder / "visual_pbr.glb")
    check_uv(vis)
    colors = np.ones((len(vis.vertices), 3), dtype=float)
    return p, g, vis, colors, hulls


def vector(a):
    return " ".join("%.16g" % x for x in np.asarray(a).ravel())


def face_text(f):
    return " ".join(map(str, np.asarray(f).ravel()))


def export_xml(path, p, g, vis, colors, hulls):
    sub = ET.SubElement
    doc = ET.Element("mujoco", model=path.stem)
    sub(doc, "compiler", angle="radian", inertiafromgeom="false")
    sub(doc, "option", gravity=vector([0, 0, C["gravity_m_s2"]]), timestep=str(C["dt_s"]),
        integrator="implicitfast", solver="Newton", iterations="80", cone="elliptic")
    custom = sub(doc, "custom")
    for prop in ("mu_static", "mu_dynamic", "restitution"):
        sub(custom, "numeric", name=prop, data=str(p[prop]))
    asset = sub(doc, "asset")
    world = sub(doc, "worldbody")
    sub(world, "geom", type="plane", name="table", size="1 1 0.03", rgba="0.6 0.6 0.6 1")
    z0 = C["initial_clearance_m"] - min(m.bounds[0, 2] for m in hulls)
    body = sub(world, "body", name="object", pos=vector([0, 0, z0]))
    sub(body, "freejoint", name="object_free")
    sub(body, "inertial", mass=str(p["mass_kg"]), pos=vector(p["com_m"]),
        quat=vector(p["axes_wxyz"]), diaginertia=vector(p["principal_kg_m2"]))
    for index, mesh in enumerate(hulls + [vis]):
        visual = index == len(hulls)
        name = "Visual" if visual else "Hull_%03d" % index
        sub(asset, "mesh", name=name, vertex=vector(mesh.vertices), face=face_text(mesh.faces))
        if visual:
            sub(body, "geom", type="mesh", mesh=name, name=name, contype="0", conaffinity="0",
                group="2", rgba=vector([*colors.mean(axis=0), 1]))
        else:
            sub(body, "geom", type="mesh", mesh=name, name=name, priority="1", group="3",
                rgba="0 0 0 0", solref="0.0008 1", solimp="0.98 0.999 0.001",
                friction=vector([p["mu_dynamic"], 0.001, 0.0001]))
    from real2sim.stages.pbr_export import add_xml_material
    add_xml_material(asset, body.find("./geom[@name='Visual']"),
                     asset.find("./mesh[@name='Visual']"), vis, path.parent / "textures")
    ET.indent(doc)
    ET.ElementTree(doc).write(path, encoding="utf-8")


def export_usd(path, p, g, vis, colors, hulls):
    from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.)
    root = UsdGeom.Xform.Define(stage, "/Object").GetPrim()
    stage.SetDefaultPrim(root)
    rb = UsdPhysics.RigidBodyAPI.Apply(root)
    rb.CreateRigidBodyEnabledAttr(True)
    rb.CreateKinematicEnabledAttr(False)
    mass = UsdPhysics.MassAPI.Apply(root)
    mass.CreateMassAttr(float(p["mass_kg"]))
    mass.CreateCenterOfMassAttr(Gf.Vec3f(*p["com_m"]))
    mass.CreateDiagonalInertiaAttr(Gf.Vec3f(*p["principal_kg_m2"]))
    q = p["axes_wxyz"]
    mass.CreatePrincipalAxesAttr(Gf.Quatf(q[0], Gf.Vec3f(*q[1:])))
    material = UsdShade.Material.Define(stage, "/Object/PhysicsMaterial")
    mat = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
    mat.CreateStaticFrictionAttr(float(p["mu_static"]))
    mat.CreateDynamicFrictionAttr(float(p["mu_dynamic"]))
    mat.CreateRestitutionAttr(float(p["restitution"]))
    for i, mesh in enumerate(hulls + [vis]):
        visual = i == len(hulls)
        name = "Visual" if visual else "Hull_%03d" % i
        geom = UsdGeom.Mesh.Define(stage, "/Object/" + name)
        prim = geom.GetPrim()
        geom.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        geom.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(mesh.vertices, dtype=np.float32)))
        geom.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(mesh.faces), 3, dtype=np.int32)))
        geom.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.ascontiguousarray(mesh.faces.flatten(), dtype=np.int32)))
        geom.CreateExtentAttr(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(mesh.bounds, dtype=np.float32)))
        if visual:
            pv = geom.CreateDisplayColorPrimvar(UsdGeom.Tokens.vertex)
            pv.Set(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(colors, dtype=np.float32)))
        else:
            geom.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
            geom.CreatePurposeAttr(UsdGeom.Tokens.guide)
            UsdPhysics.CollisionAPI.Apply(prim).CreateCollisionEnabledAttr(True)
            UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr("convexHull")
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(
                material, UsdShade.Tokens.weakerThanDescendants, "physics")
    from real2sim.stages.pbr_export import add_usd_material
    add_usd_material(stage, UsdGeom.Mesh(stage.GetPrimAtPath("/Object/Visual")), vis)
    require(stage.GetRootLayer().Save(), 'usd_save_failed')


def verify(folder):
    from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, UsdUtils
    p, g, vis, colors, hulls = load_data(folder)
    usd = folder / (folder.name + ".usd")
    xml = folder / (folder.name + ".xml")
    stage = Usd.Stage.Open(str(usd.resolve()))
    require(stage and not stage.GetCompositionErrors(), "USD composition failure")
    root = stage.GetDefaultPrim()
    require(root and str(root.GetPath()) == "/Object" and root.IsA(UsdGeom.Xform), "defaultPrim")
    near(UsdGeom.GetStageMetersPerUnit(stage), 1., "USD scale")
    near(UsdPhysics.GetStageKilogramsPerUnit(stage), 1., "USD mass units")
    require(UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z, "Z-up")
    layers, assets, missing = UsdUtils.ComputeAllDependencies(str(usd.resolve()))
    expected_assets = {(folder / "textures" / (n + ".png")).resolve() for n in ("base_color", "roughness", "metallic")}
    require(len(layers) == 1 and {Path(a).resolve() for a in assets} == expected_assets and not missing, "Unexpected USD dependencies")
    require(root.HasAPI(UsdPhysics.RigidBodyAPI) and root.HasAPI(UsdPhysics.MassAPI), "Rigid body / mass API")
    rb = UsdPhysics.RigidBodyAPI(root)
    require(rb.GetRigidBodyEnabledAttr().Get() and not rb.GetKinematicEnabledAttr().Get(), "Body not free")
    mass = UsdPhysics.MassAPI(root)
    near(mass.GetMassAttr().Get(), p["mass_kg"], "USD mass", tol=1e-10)
    near(mass.GetCenterOfMassAttr().Get(), p["com_m"], "USD center of mass")
    near(mass.GetDiagonalInertiaAttr().Get(), p["principal_kg_m2"], "USD inertia", tol=1e-12)
    q = mass.GetPrincipalAxesAttr().Get()
    near([q.GetReal(), *q.GetImaginary()], p["axes_wxyz"], "USD principal axes")
    mat_prim = stage.GetPrimAtPath("/Object/PhysicsMaterial")
    require(mat_prim and mat_prim.IsA(UsdShade.Material) and
            mat_prim.HasAPI(UsdPhysics.MaterialAPI), "Material API")
    mat = UsdPhysics.MaterialAPI(mat_prim)
    near(mat.GetStaticFrictionAttr().Get(), p["mu_static"], "USD static friction")
    near(mat.GetDynamicFrictionAttr().Get(), p["mu_dynamic"], "USD dynamic friction")
    near(mat.GetRestitutionAttr().Get(), p["restitution"], "USD restitution")
    require(sum(prim.HasAPI(UsdPhysics.CollisionAPI) for prim in stage.Traverse()) == len(hulls),
            "Collision count in USD")
    doc = ET.parse(xml).getroot()
    require([(node.tag, node.get("file")) for node in doc.iter() if "file" in node.attrib] == [("texture", "textures/base_color.png")], "Unexpected XML dependencies")
    def nums(node, key, dtype=float):
        return np.asarray(node.attrib[key].split(), dtype=dtype)
    require(doc.tag == "mujoco" and doc.attrib["model"] == folder.name and
            doc.find("compiler").get("inertiafromgeom") == "false", "XML root")
    require(len(doc.findall("./worldbody/body")) == 1 and len(doc.findall("./asset/mesh")) == len(hulls) + 1,
            "XML body or mesh count")
    body = doc.find("./worldbody/body[@name='object']")
    require(body.find("freejoint") is not None and len(body.findall("geom")) == len(hulls) + 1,
            "XML geom count or freejoint")
    near(nums(doc.find("option"), "gravity"), [0., 0., C["gravity_m_s2"]], "XML gravity")
    near(float(doc.find("option").get("timestep")), C["dt_s"], "XML time step")
    near(nums(body, "pos"), [0., 0., C["initial_clearance_m"] - min(m.bounds[0, 2] for m in hulls)],
         "XML initial pose")
    inertial = body.find("inertial")
    near(float(inertial.get("mass")), p["mass_kg"], "XML mass", tol=1e-10)
    near(nums(inertial, "pos"), p["com_m"], "XML COM")
    near(nums(inertial, "diaginertia"), p["principal_kg_m2"], "XML inertia", tol=1e-12)
    near(nums(inertial, "quat"), p["axes_wxyz"], "XML principal axes")
    for prop in ("mu_static", "mu_dynamic", "restitution"):
        near(float(doc.find("./custom/numeric[@name='%s']" % prop).attrib["data"]), p[prop],
             "XML reference " + prop)
    cache = UsdGeom.XformCache()
    errors = []
    for i, src in enumerate(hulls + [vis]):
        visual = i == len(hulls)
        name = "Visual" if visual else "Hull_%03d" % i
        prim = stage.GetPrimAtPath("/Object/" + name)
        require(prim and prim.IsA(UsdGeom.Mesh), "Mesh " + name)
        near(cache.GetLocalToWorldTransform(prim), np.eye(4), "Unexpected USD transform")
        geom = UsdGeom.Mesh(prim)
        pts = np.asarray(geom.GetPointsAttr().Get())
        near(pts, src.vertices, "USD points " + name, rtol=0, tol=1e-7)
        require(geom.GetSubdivisionSchemeAttr().Get() == UsdGeom.Tokens.none and
                np.array_equal(geom.GetFaceVertexCountsAttr().Get(), np.full(len(src.faces), 3)) and
                np.array_equal(geom.GetFaceVertexIndicesAttr().Get(), src.faces.ravel()),
                "USD topology " + name)
        geom_xml = body.find("./geom[@name='%s']" % name)
        mesh_xml = doc.find("./asset/mesh[@name='%s']" % name)
        require(geom_xml.get("mesh") == name and geom_xml.get("type") == "mesh", "XML mesh binding")
        verts = nums(mesh_xml, "vertex").reshape(-1, 3)
        near(verts, src.vertices, "XML points " + name, rtol=0, tol=1e-12)
        require(np.array_equal(nums(mesh_xml, "face", int), src.faces.ravel()), "XML topology " + name)
        if visual:
            require(not prim.HasAPI(UsdPhysics.CollisionAPI) and
                    not prim.HasAPI(UsdPhysics.MeshCollisionAPI) and
                    geom_xml.get("contype") == geom_xml.get("conaffinity") == "0", "Visual collision error")
            require(geom.GetDisplayColorPrimvar().GetInterpolation() == UsdGeom.Tokens.vertex,
                    "USD color interpolation")
            near(geom.GetDisplayColorPrimvar().Get(), colors, "USD colors")
            continue
        require(prim.HasAPI(UsdPhysics.CollisionAPI) and prim.HasAPI(UsdPhysics.MeshCollisionAPI) and
                UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get() and
                UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get() == "convexHull",
                "Hull API " + name)
        require(prim.HasAPI(UsdShade.MaterialBindingAPI) and
                prim.GetRelationship("material:binding:physics").GetTargets() == [mat_prim.GetPath()] and
                UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0].GetPrim() == mat_prim,
                "Physics material binding " + name)
        require(int(geom_xml.get("contype", "1")) and int(geom_xml.get("conaffinity", "1")),
                "XML collision disabled")
        near(nums(geom_xml, "friction")[0], p["mu_dynamic"], "XML sliding friction")
        error = np.linalg.norm(verts - pts, axis=1).max()
        require(error <= C["hull_tolerance_m"], "Hull mismatch %s: %.9g m" % (name, error))
        errors.append(float(error))
    from real2sim.stages.pbr_export import verify_materials
    pbr_checks = verify_materials(folder, stage, doc, vis)
    return {**pbr_checks, "pass": True, "usd_load": True, "xml_load": True, "xml_parser": "ElementTree", "rigid_api": True,
            "mass_api": True, "collision_api": True, "mesh_collision_api": True,
            "material_api": True, "bindings": True, "references": True,
            "geometry_match": True, "hull_count": len(hulls), "max_hull_error_m": max(errors),
            "hull_errors_m": errors, "pid": os.getpid(), "object": folder.name,
            "meters_per_unit": 1., "kilograms_per_unit": 1., "up_axis": "Z", "defaultPrim": "/Object",
            "sha256": {f.name: sha(f) for f in (usd, xml, folder / "geometry.json",
                                               folder / "physics.json", folder / "visual.ply",
                                               folder / "vlm.json")}}


def verify_child(name):
    # A new interpreter cannot accidentally audit a stage held in the exporter cache.
    proc = subprocess.run([sys.executable, "-B", "-m", "real2sim.stages.l2_physics_p7", "--verify", name],
                          cwd=Path.cwd(), text=True, capture_output=True,
                          env={**os.environ, "CUDA_VISIBLE_DEVICES": "",
                               "PYTHONPATH": os.pathsep.join(filter(None, [str(Path(__file__).resolve().parents[2]), os.environ.get("PYTHONPATH", "")]))})
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, flush=True)
    if proc.returncode < 0:
        raise OSError("audit_process_died")
    require(proc.returncode == 0 and proc.stdout.strip(), "asset_reload_failed")
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    require(result.get("pass") and result["pid"] != os.getpid(), "asset_audit_failed")
    return result


def export(n):
    d = folder(n)
    start = time.monotonic()
    audit = {"pass": False, "object": n, "export_pid": os.getpid()}
    step = "integrate"
    try:
        integrate(n)
        step = "asset_export"
        from real2sim.stages.pbr_export import prepare_visual
        prepare_visual(d)
        args = load_data(d)
        for suffix, writer in ((".xml", export_xml), (".usd", export_usd)):
            writer(d / (n + suffix), *args)
        step = "asset_audit"
        audit.update(verify_child(n))
    except Exception as exc:
        audit.update(failed_step=step, reason=str(exc), error_type=type(exc).__name__)
        if isinstance(exc, (OSError, ImportError)) or step == "integrate":
            raise
        raise ValueError(step + "_failed") from exc
    finally:
        audit["elapsed_s"] = time.monotonic() - start
        dump(d / "audit.json", audit)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--verify":
        raise SystemExit("usage: python -m real2sim.stages.l2_physics_p7 --verify TRACK")
    print(json.dumps(verify(folder(sys.argv[2]).resolve()), allow_nan=False))
