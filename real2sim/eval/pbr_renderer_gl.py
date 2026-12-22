"""Local ModernGL PBR studio. No reference-code imports or filesystem writes.

trimesh converts glTF top-origin UVs to bottom-origin UVs during import.
We flip PIL rows ONCE at upload; UVs themselves are never flipped again.
Supports opaque base-color / metallic-roughness glTF materials, not transmission,
normal maps, texture-transform extensions or alpha blending.
"""
from __future__ import annotations
import ctypes
import math
import os
from dataclasses import dataclass
from pathlib import Path
import moderngl
import numpy as np
import trimesh
from PIL import Image


def look_at(eye, target):
    f = np.asarray(target)-eye; f /= np.linalg.norm(f)
    s = np.cross(f, [0., 0., 1.]); s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4); m[:3, :3] = [s, u, -f]; m[:3, 3] = -m[:3, :3] @ eye
    return m


def ortho(l, r, b, t, n, f):
    return np.array([[2/(r-l),0,0,-(r+l)/(r-l)], [0,2/(t-b),0,-(t+b)/(t-b)],
                     [0,0,-2/(f-n),-(f+n)/(f-n)], [0,0,0,1.]])


def glmat(m):
    return np.asarray(m.T, dtype='f4').tobytes()


@dataclass
class Camera:
    eye: np.ndarray
    target: np.ndarray
    radius: float
    azimuth: float
    elevation: float
    fov: float = 32.

    def projection(self, aspect=1., orthographic=False):
        if orthographic:
            h = self.radius * 1.14
            return ortho(-h*aspect,h*aspect,-h,h,self.radius*.01,self.radius*20)
        f = 1/math.tan(math.radians(self.fov)/2)
        n, z = self.radius*.01, self.radius*20
        return np.array([[f/aspect,0,0,0],[0,f,0,0],[0,0,(z+n)/(n-z),2*z*n/(n-z)],[0,0,-1,0]])

    def metadata(self):
        return dict(eye=self.eye.tolist(), target=self.target.tolist(), radius_m=self.radius,
                    azimuth_deg=self.azimuth, elevation_deg=self.elevation, fov_y_deg=self.fov)


def shared_camera(meshes, az0_deg=-90., elevation=18., aspect=1.):
    """Union bounding sphere: one identical eye/target/projection for BOTH phases.

    Geometry remains in its supplied Z-up coordinate system, with no silent rescale.
    """
    bounds = np.array([m.bounds for m in meshes if m is not None and len(m.vertices)])
    if not len(bounds):
        bounds = np.array([[[-.05,-.05,0],[.05,.05,.1]]])
    lo, hi = bounds[:,0].min(0), bounds[:,1].max(0)
    center = (lo+hi)/2; radius = max(float(np.linalg.norm(hi-lo)/2),1e-4)
    a,e = np.radians([az0_deg,elevation])
    direction = np.array([math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)])
    half_fov = min(math.radians(16),math.atan(math.tan(math.radians(16))*aspect))
    return Camera(center+direction*radius/(math.sin(half_fov)*.86),center,radius,az0_deg,elevation)


def front_azimuth(geometry):
    try:
        t = np.asarray(geometry['asset_to_first_camera_m'],dtype=float)
        direction = -t[:3,:3][2]
        if t.shape == (4,4) and np.isfinite(t).all() and np.linalg.norm(direction[:2]) > 1e-8:
            return math.degrees(math.atan2(direction[1],direction[0])), 'asset_to_first_camera_m optical axis'
    except (KeyError,ValueError,IndexError,TypeError):
        pass
    return -90., 'canonical front (-Y)'


@dataclass
class Part:
    mesh: trimesh.Trimesh
    albedo: Image.Image | None = None
    roughness: Image.Image | None = None
    metallic: Image.Image | None = None
    factor: tuple = (1.,1.,1.,1.)
    roughness_factor: float = .7
    metallic_factor: float = 0.
    flat: bool = False


def _image(path):
    with Image.open(path) as im:
        return im.copy()


def load_parts(path, texture_dir=None):
    """Preserve scene node transforms, material primitives and their UV seams."""
    path = Path(path)
    loaded = trimesh.load(path, process=False)
    if isinstance(loaded,trimesh.Scene):
        meshes = []
        for node in loaded.graph.nodes_geometry:
            transform, name = loaded.graph[node]
            mesh = loaded.geometry[name].copy(); mesh.apply_transform(transform); meshes.append(mesh)
    else:
        meshes = [loaded]
    td = Path(texture_dir) if texture_dir else path.parent/'textures'
    external = {name: _image(td/(name+'.png')) for name in ('base_color','roughness','metallic')
                if (td/(name+'.png')).is_file()}
    parts = []
    for mesh in meshes:
        if not isinstance(mesh,trimesh.Trimesh) or not len(mesh.faces):
            continue
        mat = getattr(mesh.visual,'material',None)
        uv = getattr(mesh.visual,'uv',None)
        p = Part(mesh)
        if uv is not None and len(uv) == len(mesh.vertices):
            p.albedo = external.get('base_color',getattr(mat,'baseColorTexture',getattr(mat,'image',None)))
            mr = getattr(mat,'metallicRoughnessTexture',None)
            p.roughness = external.get('roughness',mr.getchannel('G') if mr else None)
            p.metallic = external.get('metallic',mr.getchannel('B') if mr else None)
            factor = getattr(mat,'baseColorFactor',None)
            if factor is not None:
                p.factor = tuple(np.asarray(factor,dtype=float)/255.)
            rf, mf = getattr(mat,'roughnessFactor',None),getattr(mat,'metallicFactor',None)
            gltf_pbr=isinstance(mat,trimesh.visual.material.PBRMaterial)
            p.roughness_factor = 1. if p.roughness else ((1. if gltf_pbr else .7) if rf is None else float(rf))
            p.metallic_factor = 1. if p.metallic else ((1. if gltf_pbr else 0.) if mf is None else float(mf))
            # Embedded glTF packed maps multiply material factors; standalone maps are absolute.
            if 'roughness' not in external and rf is not None: p.roughness_factor = float(rf)
            if 'metallic' not in external and mf is not None: p.metallic_factor = float(mf)
        parts.append(p)
    if not parts: raise ValueError('Mesh has no renderable triangles')
    return parts


def merged_mesh(parts):
    return trimesh.util.concatenate([p.mesh for p in parts]) if parts else None


def hull_parts(paths):
    import colorsys
    parts=[]
    for i,path in enumerate(paths):
        m=trimesh.load(path,force='mesh',process=False)
        c=colorsys.hsv_to_rgb((i*.618+.04)%1,.65,.92)
        m.visual=trimesh.visual.ColorVisuals(m,vertex_colors=np.tile(np.r_[np.array(c)*255,255],(len(m.vertices),1)).astype('u1'))
        parts.append(Part(m,flat=True))
    return parts


VS = '''#version 330
in vec3 in_pos; in vec3 in_normal; in vec3 in_color; in vec2 in_uv;
uniform mat4 u_vp; uniform mat4 u_light_vp;
out vec3 pos; out vec3 normal; out vec3 color; out vec2 uv; out vec4 light_pos;
void main(){pos=in_pos;normal=in_normal;color=in_color;uv=in_uv;
light_pos=u_light_vp*vec4(pos,1);gl_Position=u_vp*vec4(pos,1);}
'''
FS = '''#version 330
in vec3 pos; in vec3 normal; in vec3 color; in vec2 uv; in vec4 light_pos;
uniform sampler2D u_albedo; uniform sampler2D u_roughness; uniform sampler2D u_metallic;
uniform sampler2D u_shadow;
uniform vec3 u_eye; uniform vec3 u_key; uniform vec3 u_fill; uniform vec3 u_rim;
uniform vec4 u_factor; uniform float u_rf; uniform float u_mf;
uniform int u_textured; uniform int u_unlit; uniform int u_floor; uniform float u_radius;
out vec4 frag;
const float PI=3.14159265359;
vec3 decode(vec3 c){return mix(c/12.92,pow((c+.055)/1.055,vec3(2.4)),step(vec3(.04045),c));}
vec3 encode(vec3 c){return mix(c*12.92,1.055*pow(max(c,vec3(0)),vec3(1./2.4))-.055,step(vec3(.0031308),c));}
vec3 aces(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
float shadow(vec3 N){vec3 p=light_pos.xyz/light_pos.w*.5+.5;
if(p.z>1.||p.z<0.||any(lessThan(p.xy,vec2(0)))||any(greaterThan(p.xy,vec2(1))))return 1.;
float bias=max(.0009*(1.-max(dot(N,u_key),0.)),.00018); float s=0.;
vec2 texel=1./vec2(textureSize(u_shadow,0));
for(int x=-2;x<=2;x++)for(int y=-2;y<=2;y++)s+=p.z-bias>texture(u_shadow,p.xy+vec2(x,y)*texel).r?0.:1.;
return s/25.;}
vec3 brdf(vec3 N,vec3 V,vec3 L,vec3 al,float r,float m,vec3 radiance){
vec3 H=normalize(V+L);float nv=max(dot(N,V),.001),nl=max(dot(N,L),0.),nh=max(dot(N,H),0.);
float a=r*r,a2=a*a,d=nh*nh*(a2-1.)+1.;float D=a2/(PI*d*d);
float k=(r+1.)*(r+1.)/8.;float G=nv/(nv*(1.-k)+k)*nl/(nl*(1.-k)+k);
vec3 F0=mix(vec3(.04),al,m);vec3 F=F0+(1.-F0)*pow(1.-max(dot(H,V),0.),5.);
return ((1.-F)*(1.-m)*al/PI+D*G*F/max(4.*nv*nl,.001))*radiance*nl;}
void main(){vec3 N=normalize(normal);if(!gl_FrontFacing)N=-N;vec3 V=normalize(u_eye-pos);
vec3 al=decode(color)*u_factor.rgb;if(u_textured==1)al*=decode(texture(u_albedo,uv).rgb);
if(u_unlit==1){frag=vec4(encode(al),1);return;}
float r=clamp(texture(u_roughness,uv).r*u_rf,.06,1.);float m=clamp(texture(u_metallic,uv).r*u_mf,0.,1.);
vec3 F0=mix(vec3(.04),al,m);float nv=max(dot(N,V),0.);
vec3 F=F0+(max(vec3(1.-r),F0)-F0)*pow(1.-nv,5.);
vec3 hemi=mix(vec3(.20,.22,.26),vec3(.55,.61,.72),N.z*.5+.5);
vec3 R=reflect(-V,N);vec3 env=mix(vec3(.28,.25,.22),vec3(.85,.94,1.1),R.z*.5+.5);
vec3 lit=(1.-F)*(1.-m)*al*hemi+env*F*(1.-.4*r);
lit+=brdf(N,V,u_key,al,r,m,vec3(3.4,3.25,3.05))*shadow(N);
lit+=brdf(N,V,u_fill,al,r,m,vec3(.85,1.05,1.4));
lit+=brdf(N,V,u_rim,al,r,m,vec3(1.7,1.15,.75));
vec3 outc=encode(aces(lit));
if(u_floor==1){float fade=smoothstep(u_radius*1.3,u_radius*3.,length(pos.xy));outc=mix(outc,vec3(.957,.969,.984),fade);}
frag=vec4(outc,1);}
'''
DEPTH_VS='''#version 330
in vec3 in_pos; uniform mat4 u_light_vp;
void main(){gl_Position=u_light_vp*vec4(in_pos,1);}
'''


class StudioRenderer:
    def __init__(self,size=424,samples=8,shadow_res=2048):
        # Driver initialization before WGL creation selects Optimus NVIDIA in this host.
        # No registry changes; never silently accept an Intel/software context.
        self._drivers=[]
        if os.name=='nt':
            for name in ('nvapi64.dll','nvcuda.dll'):
                self._drivers.append(ctypes.WinDLL(name))
            if self._drivers[-1].cuInit(0)!=0: raise RuntimeError('NVIDIA driver initialization failed')
        self.ctx=moderngl.create_standalone_context(require=330)
        self.gpu=self.ctx.info['GL_RENDERER']
        if 'RTX 4060' not in self.gpu:
            self.ctx.release(); raise RuntimeError('Required local RTX 4060; selected '+self.gpu)
        self.size=size; self.samples=min(samples,self.ctx.max_samples); self.shadow_res=shadow_res
        self.program=self.ctx.program(vertex_shader=VS,fragment_shader=FS)
        self.depth_program=self.ctx.program(vertex_shader=DEPTH_VS,fragment_shader='#version 330\nvoid main(){}')
        self.shadow=self.ctx.depth_texture((shadow_res,shadow_res)); self.shadow.compare_func=''
        self.shadow.filter=(moderngl.NEAREST,moderngl.NEAREST); self.shadow.repeat_x=self.shadow.repeat_y=False
        self.shadow_fbo=self.ctx.framebuffer(depth_attachment=self.shadow)
        self.targets={}; self.resources=[]
        self.ctx.enable(moderngl.DEPTH_TEST)

    def upload(self,parts):
        result=[]
        for p in parts:
            m=p.mesh; ix=np.asarray(m.faces).reshape(-1)
            normals=np.repeat(m.face_normals,3,axis=0) if p.flat else m.vertex_normals[ix]
            vc=np.ones((len(ix),3))
            if m.visual.kind in ('vertex','face'): vc=np.asarray(m.visual.vertex_colors)[ix,:3]/255.
            uv=getattr(m.visual,'uv',None); uv=np.zeros((len(ix),2)) if uv is None else np.asarray(uv)[ix]
            data=np.column_stack([m.vertices[ix],normals,vc,uv]).astype('f4')
            vbo=self.ctx.buffer(data.tobytes())
            vao=self.ctx.vertex_array(self.program,[(vbo,'3f 3f 3f 2f','in_pos','in_normal','in_color','in_uv')])
            depth=self.ctx.vertex_array(self.depth_program,[(vbo,'3f 32x','in_pos')])
            textures=[]
            for im,mode in ((p.albedo,'RGB'),(p.roughness,'L'),(p.metallic,'L')):
                im=(im or Image.new(mode,(1,1),'white')).convert(mode)
                tex=self.ctx.texture(im.size,len(mode),im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes(),alignment=1)
                tex.build_mipmaps(); tex.filter=(moderngl.LINEAR_MIPMAP_LINEAR,moderngl.LINEAR)
                tex.anisotropy=min(16.,self.ctx.max_anisotropy); textures.append(tex)
            resources=[vao,depth,vbo,*textures]; self.resources.extend(resources)
            result.append(dict(part=p,vao=vao,depth=depth,textures=textures,resources=resources))
        return result

    def release(self,items):
        for item in items:
            for r in item['resources']:
                r.release(); self.resources.remove(r)

    def render(self,items,camera,size=None,unlit=False,orthographic=False,floor=True):
        size=size or self.size
        if size not in self.targets:
            color=self.ctx.renderbuffer((size,size),4,samples=self.samples)
            depth=self.ctx.depth_renderbuffer((size,size),samples=self.samples)
            ms=self.ctx.framebuffer([color],depth)
            tex=self.ctx.texture((size,size),4); resolved=self.ctx.framebuffer([tex])
            self.targets[size]=(ms,resolved,color,depth,tex)
        ms,resolved,*_=self.targets[size]
        def direction(offset,elevation):
            a,e=np.radians([camera.azimuth+offset,elevation]);return np.array([np.cos(e)*np.cos(a),np.cos(e)*np.sin(a),np.sin(e)])
        key,fill,rim=direction(35,48),direction(-55,28),direction(155,40)
        r=camera.radius; t=camera.target
        lvp=ortho(-r*1.65,r*1.65,-r*1.65,r*1.65,r*.01,r*10)@look_at(t+key*r*4,t)
        self.shadow_fbo.use(); self.ctx.viewport=(0,0,self.shadow_res,self.shadow_res); self.shadow_fbo.clear(depth=1)
        self.depth_program['u_light_vp'].write(glmat(lvp))
        for item in items: item['depth'].render()
        floor_items=[]
        if floor:
            fm=trimesh.Trimesh(vertices=[[-r*6,-r*6,-r*.003],[r*6,-r*6,-r*.003],[r*6,r*6,-r*.003],[-r*6,r*6,-r*.003]],faces=[[0,1,2],[0,2,3]],process=False)
            fm.visual.vertex_colors=[230,234,241,255]; floor_items=self.upload([Part(fm,flat=True)])
        ms.use(); self.ctx.viewport=(0,0,size,size);ms.clear(.957,.969,.984,1,depth=1)
        p=self.program; self.shadow.use(3)
        for name,unit in [('u_albedo',0),('u_roughness',1),('u_metallic',2),('u_shadow',3)]:p[name].value=unit
        p['u_vp'].write(glmat(camera.projection(orthographic=orthographic)@look_at(camera.eye,camera.target)))
        p['u_light_vp'].write(glmat(lvp))
        for name,v in [('u_eye',camera.eye),('u_key',key),('u_fill',fill),('u_rim',rim)]:p[name].value=tuple(v)
        p['u_radius'].value=r; p['u_unlit'].value=int(unlit)
        for item in floor_items+items:
            part=item['part'];p['u_factor'].value=part.factor;p['u_rf'].value=part.roughness_factor;p['u_mf'].value=part.metallic_factor
            p['u_textured'].value=int(part.albedo is not None); p['u_floor'].value=int(any(item is f for f in floor_items))
            for unit,tex in enumerate(item['textures']):tex.use(unit)
            item['vao'].render()
        self.ctx.copy_framebuffer(resolved,ms)
        im=Image.frombytes('RGB',(size,size),resolved.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        self.release(floor_items)
        return im

    def close(self):
        for r in self.resources:r.release()
        self.resources.clear()
        for resources in self.targets.values():
            for r in resources:r.release()
        self.shadow_fbo.release();self.shadow.release();self.program.release();self.depth_program.release();self.ctx.release()

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
