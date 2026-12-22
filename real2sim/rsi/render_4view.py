"""Headless orthographic rasterizer: vectorized bounded triangle batches and z-buffer."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import trimesh

from real2sim.rsi.rsi_common import input_path, output_path

BACKGROUND = (243, 244, 246)
VIEWS = [(0, 0, "Front 0"), (90, 0, "Right 90"), (180, 0, "Back 180"), (45, 30, "Isometric 45 / 30")]


@dataclass
class RenderData:
    vertices: np.ndarray
    faces: np.ndarray
    colors: np.ndarray
    uv: np.ndarray
    materials: np.ndarray
    textures: list
    mesh: object
    uv_present: bool


def texture_image(material, external=None):
    image = getattr(material, "baseColorTexture", None)
    if image is None and external is not None and Path(external).exists():
        image = Image.open(input_path(external))
    if image is None:
        image = getattr(material, "image", None)
    return np.asarray(image.convert("RGB"), dtype=np.float32) if image is not None else None


def load_render_data(path, base_color=None):
    path = input_path(path)
    scene = trimesh.load(path, force="scene", process=False)
    vertices, faces, colors, uvs, materials, textures, meshes = [], [], [], [], [], [], []
    offset = 0
    uv_present = False
    external = base_color if base_color is not None else path.parent / "base_color.png"
    for node in scene.graph.nodes_geometry:
        transform, key = scene.graph[node]
        mesh = scene.geometry[key].copy()
        if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces):
            continue
        mesh.apply_transform(transform)
        count = len(mesh.vertices)
        vertices.append(np.asarray(mesh.vertices, np.float32))
        faces.append(np.asarray(mesh.faces, np.int32) + offset)
        offset += count
        uv = getattr(mesh.visual, "uv", None)
        uv_present |= uv is not None
        material = getattr(mesh.visual, "material", None)
        material_list = getattr(material, "materials", None) or [material]
        material_offset = len(textures)
        textures.extend(texture_image(m, external) if uv is not None else None for m in material_list)
        indices = getattr(mesh.visual, "face_materials", None)
        materials.append(np.zeros(len(mesh.faces), np.int32) + material_offset if indices is None else np.asarray(indices, np.int32) + material_offset)
        uvs.append(np.zeros((count, 2), np.float32) if uv is None else np.asarray(uv, np.float32))
        if mesh.visual.kind == "vertex":
            colors.append(np.asarray(mesh.visual.vertex_colors[:, :3], np.float32))
        else:
            factor = getattr(material, "baseColorFactor", None)
            rgb = np.asarray(factor[:3], np.float32) if factor is not None else np.array([255, 255, 255], np.float32)
            if rgb.max() <= 1:
                rgb *= 255
            colors.append(np.tile(rgb, (count, 1)))
        meshes.append(mesh)
    if not faces:
        raise ValueError("Mesh has no triangles")
    return RenderData(np.concatenate(vertices), np.concatenate(faces), np.concatenate(colors),
                      np.concatenate(uvs), np.concatenate(materials), textures, trimesh.util.concatenate(meshes), uv_present)


def bilinear_sample(texture, uv):
    """UV origin is lower-left; image rows start at the top. Edge coordinates stay exact."""
    h, w = texture.shape[:2]
    uv = np.asarray(uv, np.float32)
    wrapped = np.where((uv >= 0) & (uv <= 1), uv, uv % 1)
    x = wrapped[:, 0] * (w - 1)
    y = (1 - wrapped[:, 1]) * (h - 1)
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    a, b = (x - x0)[:, None], (y - y0)[:, None]
    return ((1-a)*(1-b)*texture[y0, x0] + a*(1-b)*texture[y0, x1]
            + (1-a)*b*texture[y1, x0] + a*b*texture[y1, x1])


def render_view(data, azimuth, elevation, size=512, sample_budget=220000):
    angles = np.radians([azimuth, elevation])
    a, e = angles
    right = np.array([np.cos(a), np.sin(a), 0], np.float32)
    toward = np.array([np.sin(a)*np.cos(e), -np.cos(a)*np.cos(e), np.sin(e)], np.float32)
    up = np.cross(toward, right)
    centered = data.vertices - (data.vertices.min(0) + data.vertices.max(0)) / 2
    radius = np.linalg.norm(centered, axis=1).max()
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError("Degenerate mesh extent")
    projection = centered @ np.stack([right, up, toward], axis=1)
    projection[:, :2] *= size * .43 / radius
    projection[:, 0] += size / 2
    projection[:, 1] = size / 2 - projection[:, 1]
    triangles = projection[data.faces]
    lo = np.maximum(np.ceil(triangles[:, :, :2].min(1) - .5), 0).astype(np.int32)
    hi = np.minimum(np.floor(triangles[:, :, :2].max(1) - .5), size - 1).astype(np.int32)
    widths = np.maximum(hi[:, 0] - lo[:, 0] + 1, 0)
    heights = np.maximum(hi[:, 1] - lo[:, 1] + 1, 0)
    areas = widths.astype(np.int64) * heights
    normals = np.cross(centered[data.faces[:, 1]] - centered[data.faces[:, 0]], centered[data.faces[:, 2]] - centered[data.faces[:, 0]])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-20)
    light = .3 * right + .6 * up + .8 * toward
    light /= np.linalg.norm(light)
    shade = .50 + .50 * np.maximum(normals @ light, 0)
    canvas = np.empty((size * size, 3), np.uint8)
    canvas[:] = BACKGROUND
    depth = np.full(size * size, -np.inf, np.float32)
    cumulative = np.cumsum(areas)
    start = 0
    while start < len(areas):
        previous = cumulative[start-1] if start else 0
        end = max(start+1, int(np.searchsorted(cumulative, previous + sample_budget, side="right")))
        end = min(end, len(areas))
        counts = areas[start:end]
        total = int(counts.sum())
        if not total:
            start = end
            continue
        ids = np.repeat(np.arange(start, end), counts)
        local = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
        x = lo[ids, 0] + local % widths[ids]
        y = lo[ids, 1] + local // widths[ids]
        tri = triangles[ids]
        x0, y0 = tri[:, 0, 0], tri[:, 0, 1]
        x1, y1 = tri[:, 1, 0], tri[:, 1, 1]
        x2, y2 = tri[:, 2, 0], tri[:, 2, 1]
        denominator = (y1-y2)*(x0-x2) + (x2-x1)*(y0-y2)
        valid = np.abs(denominator) > 1e-10
        safe = np.where(valid, denominator, 1)
        w0 = ((y1-y2)*(x+.5-x2) + (x2-x1)*(y+.5-y2)) / safe
        w1 = ((y2-y0)*(x+.5-x2) + (x0-x2)*(y+.5-y2)) / safe
        w2 = 1 - w0 - w1
        z = w0*tri[:, 0, 2] + w1*tri[:, 1, 2] + w2*tri[:, 2, 2]
        pixels = y*size + x
        valid &= (w0 >= -1e-7) & (w1 >= -1e-7) & (w2 >= -1e-7) & (z > depth[pixels])
        sel = np.flatnonzero(valid)
        if len(sel):
            np.maximum.at(depth, pixels[sel], z[sel].astype(np.float32))
            sel = sel[z[sel].astype(np.float32) == depth[pixels[sel]]]
            # One deterministic winner per pixel, including coplanar triangles.
            _, first = np.unique(pixels[sel], return_index=True)
            sel = sel[first]
            face_ids = ids[sel]
            weights = np.stack([w0[sel], w1[sel], w2[sel]], axis=1).astype(np.float32)
            vertex_ids = data.faces[face_ids]
            rgb = np.sum(data.colors[vertex_ids] * weights[:, :, None], axis=1)
            uv = np.sum(data.uv[vertex_ids] * weights[:, :, None], axis=1)
            for mat in np.unique(data.materials[face_ids]):
                tex = data.textures[mat]
                if tex is not None:
                    selected = data.materials[face_ids] == mat
                    rgb[selected] *= bilinear_sample(tex, uv[selected]) / 255
            rgb *= shade[face_ids, None]
            canvas[pixels[sel]] = np.clip(rgb, 0, 255).astype(np.uint8)
        start = end
    return Image.fromarray(canvas.reshape(size, size, 3))


def render_sheet(mesh_path, out_dir, crop=None, base_color=None, data=None):
    start = time.perf_counter()
    data = data if data is not None else load_render_data(mesh_path, base_color)
    sheet = Image.new("RGB", (1024, 1024), BACKGROUND)
    for index, (azimuth, elevation, title) in enumerate(VIEWS):
        view = render_view(data, azimuth, elevation)
        ImageDraw.Draw(view).text((16, 16), title, fill=(45, 49, 57))
        sheet.paste(view, ((index % 2)*512, (index // 2)*512))
    sheet_path = output_path(Path(out_dir) / "render_4view.png")
    sheet.save(sheet_path, compress_level=1)
    composite_path = None
    if crop is not None:
        reference = Image.open(input_path(crop)).convert("RGBA")
        ref = Image.new("RGBA", reference.size, BACKGROUND + (255,))
        ref.alpha_composite(reference)
        ref = ImageOps.contain(ref.convert("RGB"), (960, 960), Image.Resampling.LANCZOS)
        composite = Image.new("RGB", (2048, 1024), BACKGROUND)
        composite.paste(ref, ((1024-ref.width)//2, (1024-ref.height)//2))
        composite.paste(sheet, (1024, 0))
        ImageDraw.Draw(composite).text((16, 16), "Reference RGB", fill=(45, 49, 57))
        composite_path = output_path(Path(out_dir) / "vlm_gate_sheet.png")
        composite.save(composite_path, compress_level=1)
    return {"sheet_path": sheet_path, "composite_path": composite_path, "faces": len(data.faces), "elapsed_s": time.perf_counter()-start}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--crop", type=Path)
    parser.add_argument("--base-color", type=Path)
    args = parser.parse_args()
    result = render_sheet(args.mesh, args.out_dir, args.crop, args.base_color)
    print({k: v for k, v in result.items() if k in ("faces", "elapsed_s")})


if __name__ == "__main__":
    main()
