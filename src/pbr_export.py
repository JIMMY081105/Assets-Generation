"""PBR visual alignment and serializers; no changes to collision or physics gates."""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

MAPS = ("base_color", "roughness", "metallic")


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_mesh(path):
    mesh = trimesh.load(path, force="mesh", process=False)
    if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces):
        raise ValueError("empty PBR mesh")
    if not np.isfinite(mesh.vertices).all():
        raise ValueError("nonfinite PBR mesh")
    return mesh


def check_uv(mesh):
    uv = np.asarray(getattr(mesh.visual, "uv", None))
    if uv.shape != (len(mesh.vertices), 2) or not np.isfinite(uv).all():
        raise ValueError("missing or invalid per-vertex UV")
    return uv


def check_textures(directory):
    result = {}
    for name in MAPS:
        path = Path(directory) / (name + ".png")
        with Image.open(path) as im:
            im.load()
            if im.format != "PNG" or min(im.size) < 1024:
                raise ValueError("PBR map must be PNG and >=1024: " + name)
            arr = np.asarray(im)
            if name == "base_color" and float(arr[..., :3].std()) <= 5:
                raise ValueError("base color texture has insufficient variation")
            if name != "base_color" and im.mode != "L":
                raise ValueError("scalar PBR map must be grayscale: " + name)
            result[name] = dict(size=list(im.size), sha256=digest(path), std=float(arr.std()))
    return result


def validate_input_pair(directory):
    d = Path(directory)
    geom, pbr = load_mesh(d / "mesh_geom.glb"), load_mesh(d / "mesh_pbr.glb")
    check_uv(pbr)
    meta = json.loads((d / "reconstruct_meta.json").read_text())
    for name in ("mesh_geom.glb", "mesh_pbr.glb"):
        if meta.get("output_sha256", {}).get(name) != digest(d / name):
            raise ValueError("PBR input binding mismatch: " + name)
    error = float(np.max(np.abs(geom.bounds - pbr.bounds)))
    if error > 1e-5:
        raise ValueError("PBR and geometry coordinate frames disagree")
    return dict(mesh_geom_sha256=digest(d / "mesh_geom.glb"),
                mesh_pbr_sha256=digest(d / "mesh_pbr.glb"), bounds_error=error,
                textures=check_textures(d / "textures"))


def material(directory):
    d = Path(directory)
    albedo = Image.open(d / "base_color.png").convert("RGB")
    rough = np.asarray(Image.open(d / "roughness.png").convert("L"))
    metal = np.asarray(Image.open(d / "metallic.png").convert("L"))
    if rough.shape != metal.shape or rough.shape != (albedo.height, albedo.width):
        raise ValueError("texture dimensions disagree")
    orm = np.stack((np.full_like(rough, 255), rough, metal), axis=-1)
    return trimesh.visual.material.PBRMaterial(baseColorTexture=albedo,
        metallicRoughnessTexture=Image.fromarray(orm), metallicFactor=1., roughnessFactor=1.)


def project_uv(source, target):
    """Split corners to preserve UV seams, using exact nearest-triangle queries."""
    source_uv = check_uv(source)
    vertices = np.asarray(target.vertices)[target.faces].reshape(-1, 3)
    mapped = np.empty((len(vertices), 2), float)
    max_distance = 0.
    for begin in range(0, len(vertices), 4096):
        points = vertices[begin:begin + 4096]
        nearest, distance, tri = trimesh.proximity.closest_point(source, points)
        weights = trimesh.triangles.points_to_barycentric(source.triangles[tri], nearest)
        weights = np.clip(weights, 0., 1.)
        weights /= weights.sum(axis=1, keepdims=True)
        mapped[begin:begin + len(points)] = np.einsum("ij,ijk->ik", weights, source_uv[source.faces[tri]])
        max_distance = max(max_distance, float(distance.max()))
    result = trimesh.Trimesh(vertices, np.arange(len(vertices)).reshape(-1, 3), process=False)
    result.visual = trimesh.visual.TextureVisuals(uv=mapped, material=source.visual.material)
    return result, max_distance


def prepare_visual(folder):
    out = Path(folder).resolve()
    inp = out.parent.parent / "inputs" / out.name
    pair = validate_input_pair(inp)
    fit = json.loads((inp / "pbr_transform.json").read_text())
    if fit["source"] != pair:
        raise ValueError("fit input binding changed")
    g = json.loads((out / "geometry.json").read_text())
    pose = json.loads((inp / "pose.json").read_text())
    source = load_mesh(inp / "mesh_pbr.glb")
    scale = float(g["scale_m_per_DA3_unit"])
    metric = np.diag([scale, scale, scale, 1.])
    T = np.linalg.inv(np.asarray(g["asset_to_first_camera_m"])) @ metric @ np.asarray(fit["T_fit"])
    # Independently reconstruct collision off + delta and support adjustment.
    with np.load(inp / "track.npz", allow_pickle=False) as track:
        basis = track["basis"].astype(float)
        v = track["v"].astype(float) @ basis.T * scale
    off = np.r_[.5 * (v[:, :2].min(0) + v[:, :2].max(0)), v[:, 2].min()]
    off += np.asarray(g["surface"]["shift_m"])
    adj = g["support_adjustment"]
    R, off2 = np.asarray(adj["R_adj"]), np.asarray(adj["offset2_m"])
    C = np.eye(4)
    C[:3, :3], C[:3, 3] = R @ basis * scale, -R @ off - off2
    if not np.allclose(T, C @ np.asarray(fit["T_fit"]), atol=1e-10, rtol=0):
        raise ValueError("collision/support transform composition mismatch")
    source.apply_transform(T)
    reference = load_mesh(out / "visual.ply")
    carved = bool(pose.get("depth_carve", {}).get("applied"))
    transferred = carved or bool(pose.get("voxel_remesh", {}).get("applied"))
    distance = None
    if transferred:
        source, distance = project_uv(source, reference)
    error = float(np.max(np.abs(source.bounds - reference.bounds)))
    if error > .003:
        raise ValueError(f"PBR/reference bounds disagree by {error:.6g} m")
    textures = out / "textures"
    textures.mkdir(exist_ok=True)
    for name in MAPS:
        shutil.copyfile(inp / "textures" / (name + ".png"), textures / (name + ".png"))
    source.visual = trimesh.visual.TextureVisuals(uv=check_uv(source), material=material(textures))
    source.export(out / "visual_pbr.glb")
    loaded = load_mesh(out / "visual_pbr.glb")
    check_uv(loaded)
    if np.max(np.abs(loaded.bounds - reference.bounds)) > .003:
        raise ValueError("serialized PBR bounds mismatch")
    record = dict(T_final=T.tolist(), bounds_error_m=error, depth_carved=carved,
                  uv_transferred=transferred, max_projection_distance_m=distance,
                  input=pair, visual_pbr_sha256=digest(out / "visual_pbr.glb"))
    (out / "pbr_alignment.json").write_text(json.dumps(record, indent=2))
    return loaded


def add_xml_material(asset, visual_geom, visual_mesh, vis, texture_dir):
    import xml.etree.ElementTree as ET
    d = Path(texture_dir)
    rough = float(np.asarray(Image.open(d / "roughness.png"), float).mean() / 255.)
    metal = float(np.asarray(Image.open(d / "metallic.png"), float).mean() / 255.)
    # MuJoCo's Phong controls are an explicit approximation to the PBR maps.
    ET.SubElement(asset, "texture", name="pbr_albedo", type="2d", file="textures/base_color.png")
    ET.SubElement(asset, "material", name="pbr_mat", texture="pbr_albedo",
                  specular=str(1. - rough), shininess=str(1. - rough), reflectance=str(metal))
    visual_geom.attrib.pop("rgba", None)
    visual_geom.set("material", "pbr_mat")
    # MuJoCo uploads PNG rows in top-to-bottom order; GLB/USD use bottom-left UVs.
    uv = check_uv(vis).copy()
    uv[:, 1] = 1. - uv[:, 1]
    visual_mesh.set("texcoord", " ".join("%.16g" % x for x in uv.ravel()))


def add_usd_material(stage, geom, vis):
    from pxr import Sdf, UsdGeom, UsdShade, Vt
    uv = np.ascontiguousarray(check_uv(vis), dtype=np.float32)
    UsdGeom.PrimvarsAPI(geom).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
        UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray.FromNumpy(uv))
    geom.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(vis.vertex_normals, dtype=np.float32)))
    geom.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
    mat = UsdShade.Material.Define(stage, "/Object/VisualMaterial")
    shader = UsdShade.Shader.Define(stage, "/Object/VisualMaterial/PreviewSurface")
    shader.CreateIdAttr("UsdPreviewSurface")
    mat.CreateSurfaceOutput().ConnectToSource(shader.CreateOutput("surface", Sdf.ValueTypeNames.Token))
    reader = UsdShade.Shader.Define(stage, "/Object/VisualMaterial/StReader")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
    st = reader.CreateOutput("result", Sdf.ValueTypeNames.Float2)
    for name, node, dest, space, channel, dtype in (
        ("base_color", "BaseColorTex", "diffuseColor", "sRGB", "rgb", Sdf.ValueTypeNames.Color3f),
        ("roughness", "RoughnessTex", "roughness", "raw", "r", Sdf.ValueTypeNames.Float),
        ("metallic", "MetallicTex", "metallic", "raw", "r", Sdf.ValueTypeNames.Float)):
        tex = UsdShade.Shader.Define(stage, "/Object/VisualMaterial/" + node)
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath("./textures/" + name + ".png"))
        tex.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set(space)
        for axis in ("wrapS", "wrapT"):
            tex.CreateInput(axis, Sdf.ValueTypeNames.Token).Set("repeat")
        tex.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(st)
        shader.CreateInput(dest, dtype).ConnectToSource(tex.CreateOutput(channel, dtype))
    UsdShade.MaterialBindingAPI.Apply(geom.GetPrim()).Bind(mat)


def verify_materials(folder, stage, doc, vis):
    from pxr import UsdGeom, UsdShade
    import mujoco as mj
    folder = Path(folder)
    check_textures(folder / "textures")
    geom = UsdGeom.Mesh(stage.GetPrimAtPath("/Object/Visual"))
    uv = UsdGeom.PrimvarsAPI(geom).GetPrimvar("st")
    if uv.GetInterpolation() != "vertex" or not np.allclose(uv.Get(), check_uv(vis), atol=1e-7):
        raise ValueError("USD UV mismatch")
    mat = UsdShade.Material(stage.GetPrimAtPath("/Object/VisualMaterial"))
    if UsdShade.MaterialBindingAPI(geom.GetPrim()).ComputeBoundMaterial()[0].GetPrim() != mat.GetPrim():
        raise ValueError("USD visual material not bound")
    for node, kind in (("PreviewSurface", "UsdPreviewSurface"), ("StReader", "UsdPrimvarReader_float2"),
                       ("BaseColorTex", "UsdUVTexture"), ("RoughnessTex", "UsdUVTexture"), ("MetallicTex", "UsdUVTexture")):
        shader = UsdShade.Shader(stage.GetPrimAtPath("/Object/VisualMaterial/" + node))
        if shader.GetIdAttr().Get() != kind:
            raise ValueError("USD shader mismatch: " + node)
    preview = UsdShade.Shader(stage.GetPrimAtPath("/Object/VisualMaterial/PreviewSurface"))
    surface = mat.GetSurfaceOutput().GetConnectedSource()
    if not surface or surface[0].GetPrim() != preview.GetPrim() or surface[1] != "surface":
        raise ValueError("USD material surface connection mismatch")
    for name, node, dest, space, channel in (("base_color", "BaseColorTex", "diffuseColor", "sRGB", "rgb"),
            ("roughness", "RoughnessTex", "roughness", "raw", "r"), ("metallic", "MetallicTex", "metallic", "raw", "r")):
        tex_shader = UsdShade.Shader(stage.GetPrimAtPath("/Object/VisualMaterial/" + node))
        asset_path = tex_shader.GetInput("file").Get()
        if not asset_path or Path(asset_path.resolvedPath).resolve() != (folder / "textures" / (name + ".png")).resolve():
            raise ValueError("USD texture path mismatch")
        if tex_shader.GetInput("sourceColorSpace").Get() != space or any(
                tex_shader.GetInput(axis).Get() != "repeat" for axis in ("wrapS", "wrapT")):
            raise ValueError("USD texture color space/wrapping mismatch")
        link = preview.GetInput(dest).GetConnectedSource()
        reader_link = tex_shader.GetInput("st").GetConnectedSource()
        if not link or link[0].GetPrim() != tex_shader.GetPrim() or link[1] != channel:
            raise ValueError("USD texture channel connection mismatch")
        if not reader_link or str(reader_link[0].GetPrim().GetPath()) != "/Object/VisualMaterial/StReader":
            raise ValueError("USD texture UV reader mismatch")
    normals = np.asarray(geom.GetNormalsAttr().Get())
    if normals.shape != (len(vis.vertices), 3) or not np.isfinite(normals).all():
        raise ValueError("USD normals invalid")
    if np.max(np.abs(vis.bounds - load_mesh(folder / "visual.ply").bounds)) > .003:
        raise ValueError("PBR/reference serialized bounds mismatch")
    tex = doc.find("./asset/texture[@name='pbr_albedo']")
    material_node = doc.find("./asset/material[@name='pbr_mat']")
    if tex is None or tex.get("file") != "textures/base_color.png" or material_node is None or material_node.get("texture") != "pbr_albedo":
        raise ValueError("XML texture/material mismatch")
    node = doc.find("./asset/mesh[@name='Visual']")
    actual_uv = np.fromstring(node.get("texcoord", ""), sep=" ").reshape(-1, 2)
    expected_uv = check_uv(vis).copy()
    expected_uv[:, 1] = 1. - expected_uv[:, 1]
    if actual_uv.shape != expected_uv.shape or not np.allclose(actual_uv, expected_uv, atol=1e-12):
        raise ValueError("XML UV mismatch")
    model = mj.MjModel.from_xml_path(str((folder / (folder.name + ".xml")).resolve()))
    if model.ntex != 1 or model.nmat != 1:
        raise ValueError("MuJoCo missing texture/material")
    return dict(pbr=True, mujoco_version=mj.__version__, native_xml_load=True)
