"""Build honest, same-camera Phase 6A / Phase 7 publication plates and a <25 MB ZIP.

All writes are confined to this script's comparison directory. Unknown checks stay
null (not PASS); empty drop lists mean not tested. Physics is reported, not rerun.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import time
import zipfile
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps
from real2sim.eval.pbr_renderer_gl import StudioRenderer, load_parts, merged_mesh, hull_parts, shared_camera, front_azimuth

ROOT=Path(os.environ.get("R2S_COMPARISON_ROOT", "./outputs/comparison")).resolve()
ROSTER=[
 ('ycbv_id15_s050_t03','Power Drill',895.),
 ('ycbv_id03_s049_t01','Domino Sugar Box',514.),
 ('ycbv_id14_s048_t00','Red Mug [Container]',118.),
 ('ycbv_id08_s058_t01','Jell-O Gelatin Box',97.),
 ('ycbv_id01_s048_t02','Master Chef Coffee Can',414.),
 ('ycbv_id02_s050_t01','Cheez-It Cracker Box',411.),
 ('ycbv_id05_s050_t00','Mustard Bottle',603.),
 ('ycbv_id11_s052_t02','Blue Pitcher Base',178.),
 ('tyol_id07_s007_t00','Dark-Light Cup [Container]',None),
 ('hb_id04_s003_t03','Cow Toy',None)]
INK='#16263f'; MUTED='#52627b'; BG='#f4f7fb'; BLUE='#2463cb'; GREEN='#007e78'
FONT_CACHE={}


def writable(path):
    p=Path(path).resolve()
    if not p.is_relative_to(ROOT) or p==ROOT or p.is_relative_to(ROOT/'p6a_baseline'):
        raise ValueError('Output must be inside comparison, outside p6a_baseline')
    return p


def sanitize(value):
    """Publication sanitizer: redact sensitive keys, absolute paths, URLs and tokens.

    Only projected metrics are emitted in summary; memory additionally passes this
    recursive scrubber. Never serialize source directories or raw exception strings.
    """
    if isinstance(value,dict):
        return {sanitize(str(k)): ('[REDACTED]' if re.search(r'secret|password|token|api.?key|credential|authorization',str(k),re.I)
                else sanitize(v)) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [sanitize(v) for v in value]
    if isinstance(value,str):
        # Whole-string redaction avoids leaking path tails containing spaces.
        if re.search(r'[A-Za-z]:[\\/]|\\\\|(?:^|\s)/[A-Za-z0-9_.-]+/',value):return '[PRIVATE_PATH]'
        value=re.sub(r'(?:[A-Za-z]:[\\/]|\\\\|(?<![\w.])/(?:home|root|cephfs|mnt|tmp|Users|data|srv|opt)/)[^\s\"<>]*','[PRIVATE_PATH]',value)
        value=re.sub(r'https?://\S+','[URL]',value)
        value=re.sub(r'\b(?:' + '|'.join(('sk'+'-', 'ghp'+'_', 'github_pat'+'_', 'hf'+'_')) + r')[A-Za-z0-9_-]{8,}','[SECRET]',value)
        value=re.sub(r'\bBearer\s+\S+','[SECRET]',value,flags=re.I)
        return value
    if isinstance(value,float) and not math.isfinite(value):return None
    return value


def read_json(path,issues):
    if not path.is_file():return {}
    try:
        value=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(value,dict):raise ValueError('Expected object')
        return value
    except (OSError,ValueError) as exc:
        issues.append(path.name+': '+type(exc).__name__);return {}


def locate(root,asset):
    candidates=[root/asset/'final',root/'objects'/asset,root/asset]
    # Prefer a PBR result over stale geometry; retain documented layout priority.
    for name in ('visual_pbr.glb','visual.ply'):
        for p in candidates:
            if (p/name).is_file():return p
    return next((p for p in candidates if p.is_dir()),candidates[0])


def boolean(v):return v if type(v) is bool else None
def conjunction(values):
    return False if False in values else (True if all(v is True for v in values) else None)
def number(v):
    return float(v) if type(v) in (int,float) and math.isfinite(v) else None


def engine(doc):
    drops=doc.get('drops')
    drops=drops if isinstance(drops,list) else []
    results=[boolean(d.get('pass')) if isinstance(d,dict) else None for d in drops]
    rest=doc.get('rest') or {}
    overall=boolean(doc.get('pass')); rest_pass=boolean(rest.get('pass'))
    drop_pass=conjunction(results) if results else None
    # A contradictory aggregate PASS cannot override an observed component failure.
    effective=conjunction([overall,rest_pass]+([drop_pass] if results else []))
    return dict(reported_pass=overall,pass_=effective,rest_pass=rest_pass,
                rest_metrics={k:number(rest.get(k)) for k in ('max_displacement_m','max_tilt_deg','final_speed_m_s','penetration_m')},
                drops=dict(tested=len(results),passed=sum(x is True for x in results),failed=sum(x is False for x in results),
                           unknown=sum(x is None for x in results),all_pass=drop_pass,results=results))


def rsi_metrics(trace,gate):
    rounds=trace.get('rounds',[]); rounds=rounds if isinstance(rounds,list) else []
    rules=trace.get('retrieved_rules',[])
    ids=[r.get('rule_id') for r in rules if isinstance(r,dict) and r.get('rule_id')]
    n=number(trace.get('rounds_run')); n=int(n) if n is not None else (len(rounds) if trace else None)
    first=rounds[0] if rounds else {}; second=rounds[1] if len(rounds)>1 else {}
    defects=(first.get('visual_gate') or {}).get('defect_tags')
    if defects is None: defects=trace.get('defect_tags_r1')
    if defects is None and trace.get('reflections'):defects=trace['reflections'][0].get('defect_tags')
    metrics=gate.get('metrics') or {}
    final=trace.get('final_selection') or {}
    second_metrics=second.get('metrics') or {}
    mode=trace.get('verification_mode',gate.get('mode'))
    verified=(boolean(second_metrics.get('dual_engine_pass')) if mode!='mock' else None)
    return dict(rounds_run=n,retries=max(n-1,0) if n is not None else None,rule_ids=ids,
                round1_defect_tags=defects,round2_status=second.get('status'),
                round2_dual_engine_reported=boolean(second_metrics.get('dual_engine_pass')),
                round2_dual_engine_verified=verified,round2_visual_pass=boolean(second_metrics.get('visual_gate_pass')),
                selected_round=final.get('round'),memory_writeback=boolean(trace.get('memory_committed')),
                status=trace.get('status'),verification_mode=mode,visual_gate_pass=boolean(gate.get('pass')),
                visual_gate_scores={k:number(metrics.get(k)) for k in ('geometry_score','texture_score','texture_sharpness_laplacian')},
                visual_defect_tags=gate.get('defect_tags'))


def load_asset(directory,gt,p7=False):
    issues=[]; docs={name:read_json(directory/(name+'.json'),issues) for name in
                    ('geometry','physics','tests','physx','audit','rsi_trace','visual_gate')}
    # RSI trace commonly lives one level above final/; never borrow another object's data.
    if p7 and directory.name=='final':
        for name in ('rsi_trace','visual_gate'):
            if not docs[name]:docs[name]=read_json(directory.parent/(name+'.json'),issues)
    parts=[];source=None
    for name in (('visual_pbr.glb','visual.ply') if p7 else ('visual.ply',)):
        if (directory/name).is_file():
            try:parts=load_parts(directory/name);source=name;break
            except Exception as exc:issues.append(name+': '+type(exc).__name__)
    mesh=merged_mesh(parts)
    watertight_raw=bool(mesh.is_watertight) if mesh is not None else None
    watertight=watertight_raw
    if mesh is not None and not watertight_raw:
        # UV seams duplicate indices in glTF; weld positions on a geometry-only copy.
        # Rendering data, UV seams, normals, and source files remain untouched.
        topology=mesh.copy();topology.merge_vertices(merge_tex=True,merge_norm=True)
        watertight=bool(topology.is_watertight)
    paths=sorted((directory/'hulls').glob('*.obj'));hulls=[]
    try:hulls=hull_parts(paths)
    except Exception as exc:issues.append('hulls: '+type(exc).__name__)
    phys=docs['physics'];mass=number(phys.get('mass_kg')); mass=mass*1000 if mass is not None else None
    volume=number(phys.get('volume_m3'));vol_source='physics.json'
    if volume is None and mesh is not None:
        volume=abs(float(mesh.volume));vol_source='mesh signed-volume magnitude (not solid-volume proof)'
    xyz=(mesh.extents*1000).tolist() if mesh is not None else None
    lwh=[max(xyz[:2]),min(xyz[:2]),xyz[2]] if xyz else None
    textures=[]
    for i,p in enumerate(parts):
        textures.append(dict(primitive=i,has_uv=getattr(p.mesh.visual,'uv',None) is not None,
             base_color_resolution=list(p.albedo.size) if p.albedo else None,
             roughness_resolution=list(p.roughness.size) if p.roughness else None,
             metallic_resolution=list(p.metallic.size) if p.metallic else None,
             roughness_factor=p.roughness_factor,metallic_factor=p.metallic_factor))
    mj,px=engine(docs['tests']),engine(docs['physx'])
    required=['visual_pbr.glb' if p7 else 'visual.ply','geometry.json','physics.json','tests.json','physx.json','audit.json']
    missing=[f for f in required if not (directory/f).is_file()]
    if not paths:missing.append('hulls/*.obj')
    if p7:
        for k in ('rsi_trace','visual_gate'):
            if not docs[k]:missing.append(k+'.json')
        if not textures or not all(t['has_uv'] and t['base_color_resolution'] for t in textures):missing.append('UV base-color texture')
    metrics=dict(available=mesh is not None,complete=not missing and not issues,missing=missing,issues=issues,
         mesh_source=source,dimensions_xyz_mm=xyz,dimensions_lwh_mm=lwh,volume_cc=volume*1e6 if volume is not None else None,
         volume_source=vol_source if volume is not None else None,mass_g=mass,mass_ape_pct=abs(mass-gt)/gt*100 if mass is not None and gt else None,
         hull_count=len(hulls) if paths else None,watertight=watertight,watertight_raw_indices=watertight_raw,
         watertight_method='position-welded topology (trimesh merge_vertices default precision)',
         uv_texture_present=bool(textures and all(t['has_uv'] and t['base_color_resolution'] for t in textures)),
         textures=textures,mujoco=mj,physx=px,dual_engine_pass=conjunction([mj['pass_'],px['pass_']]),
         l3_rest_pass=conjunction([mj['rest_pass'],px['rest_pass']]),
         dual_drop_pass=conjunction([mj['drops']['all_pass'],px['drops']['all_pass']]),
         audit_pass=boolean(docs['audit'].get('pass')),rsi=rsi_metrics(docs['rsi_trace'],docs['visual_gate']))
    return dict(directory=directory,parts=parts,mesh=mesh,hulls=hulls,docs=docs,metrics=metrics)


def font(size,bold=False):
    key=(size,bold)
    if key not in FONT_CACHE:
        for name in (('segoeuib.ttf','arialbd.ttf') if bold else ('segoeui.ttf','arial.ttf')):
            try:FONT_CACHE[key]=ImageFont.truetype(name,size);break
            except OSError:pass
        else:FONT_CACHE[key]=ImageFont.load_default(size=size)
    return FONT_CACHE[key]


def label(draw,xy,text,size=20,color=INK,bold=False,width=None):
    text=str(text);f=font(size,bold)
    if width:
        while draw.textlength(text,font=f)>width and len(text)>3:text=text[:-4]+'...'
    draw.text(xy,text,font=f,fill=color)


def placeholder(text,size=424):
    im=Image.new('RGB',(size,size),BG);d=ImageDraw.Draw(im)
    d.rounded_rectangle((12,12,size-13,size-13),radius=18,outline='#d1dbe9',width=2)
    label(d,(30,size//2-25),text,22,MUTED,width=size-60)
    return im


def fit(im,size=424):
    out=Image.new('RGB',(size,size),BG);im=ImageOps.contain(im.convert('RGB'),(size-12,size-12),Image.Resampling.LANCZOS)
    out.paste(im,((size-im.width)//2,(size-im.height)//2));return out


def crop(asset):
    for name in ('crop.png','vlm_input.png'):
        p=asset['directory']/name
        if p.is_file():
            try:
                with Image.open(p) as im:return fit(im)
            except OSError:pass
    return placeholder('Reference unavailable')


def maps(asset):
    p=next((p for p in asset['parts'] if p.albedo is not None),None)
    if p is None:return placeholder('UV maps unavailable')
    out=Image.new('RGB',(424,424),BG);out.paste(fit(p.albedo,296),(64,0));d=ImageDraw.Draw(out)
    label(d,(12,296),'ALBEDO  '+str(p.albedo.width)+' x '+str(p.albedo.height),17,bold=True)
    for x,name,im,value in [(12,'ROUGHNESS',p.roughness,p.roughness_factor),(222,'METALLIC',p.metallic,p.metallic_factor)]:
        label(d,(x,326),name,14,bold=True)
        if im:out.paste(ImageOps.fit(im.convert('RGB'),(190,64)),(x,348))
        else:label(d,(x,365),'factor '+str(round(value,2)),17)
    return out


def state(v):return 'PASS' if v is True else ('FAIL' if v is False else 'N/T')
def fmt(v,digits=1):return 'N/A' if v is None else f'{v:.{digits}f}'
def drops(v):return f"{v['passed']}/{v['tested']}" if v['tested'] else 'N/T'


def telemetry(m,p7=False):
    dim=' x '.join(fmt(x) for x in m['dimensions_lwh_mm']) if m['dimensions_lwh_mm'] else 'N/A'
    a=f"L x W x H {dim} mm   |   Vol {fmt(m['volume_cc'])} cc   |   Mass {fmt(m['mass_g'])} g   |   APE {fmt(m['mass_ape_pct'])}%   |   Hulls {m['hull_count'] if m['hull_count'] is not None else 'N/A'}"
    b=f"MuJoCo rest {state(m['mujoco']['rest_pass'])} / drops {drops(m['mujoco']['drops'])}    |    PhysX rest {state(m['physx']['rest_pass'])} / drops {drops(m['physx']['drops'])}    |    Dual {state(m['dual_engine_pass'])}"
    if p7:
        rs=m['rsi'];a+='   |   UV '+(' / '.join('x'.join(map(str,t['base_color_resolution'])) for t in m['textures'] if t['base_color_resolution']) or 'N/A')
        b+=f"    |    RSI {rs['rounds_run'] if rs['rounds_run'] is not None else 'N/A'} round(s) / "+(', '.join(rs['rule_ids']) or 'no rule recorded')
    return a,b


def render_views(renderer,asset,front,back):
    if asset['parts']:
        gpu=renderer.upload(asset['parts'])
        try:views=[renderer.render(gpu,front),renderer.render(gpu,back)]
        finally:renderer.release(gpu)
    else:views=[placeholder('Mesh unavailable')]*2
    if asset['hulls']:
        gpu=renderer.upload(asset['hulls'])
        try:views.append(renderer.render(gpu,front))
        finally:renderer.release(gpu)
    else:views.append(placeholder('Hulls unavailable'))
    return views


def make_plate(entry,assets,views):
    asset_id,name,_=entry; a,b=(x['metrics'] for x in assets);rsi=b['rsi']
    evidence=rsi['rounds_run']==2;h=1394 if evidence else 1280
    im=Image.new('RGB',(1800,h),'white');d=ImageDraw.Draw(im)
    d.rectangle((0,0,1800,9),fill=BLUE)
    label(d,(28,24),name,32,bold=True);label(d,(28,68),asset_id,20,MUTED)
    d.rounded_rectangle((1590,26,1772,65),radius=12,fill=BLUE);label(d,(1615,30),asset_id.split('_')[0].upper(),22,'white',True)
    badges=[f"L3  {state(a['l3_rest_pass'])} -> {state(b['l3_rest_pass'])}",
            f"DROP  {state(a['dual_drop_pass'])} -> {state(b['dual_drop_pass'])}",
            'RSI  '+(str(rsi['rounds_run'])+' rounds' if rsi['rounds_run'] is not None else 'unavailable'),
            'APPEARANCE  vertex -> '+('PBR UV' if b['uv_texture_present'] else 'unavailable')]
    for i,text in enumerate(badges):
        x=28+i*442;d.rounded_rectangle((x,105,x+426,147),radius=9,fill=BG);label(d,(x+12,114),text,18,width=402)
    xs=[28,468,908,1348]
    for row,(asset,vs) in enumerate(zip(assets,views)):
        y=164+row*550
        color=BLUE if row==0 else GREEN
        heading='Phase 6A - TripoSG | Vertex Color Only' if row==0 else 'Phase 7 - PBR UV Engine + RSI Closed Loop'
        if row and not b['complete']:heading+='   [PARTIAL / UNVERIFIED]'
        if row and rsi['verification_mode']=='mock':heading+='   [SYNTHETIC TEST]'
        label(d,(28,y),heading,24,color,True)
        titles=['Reference RGB Crop' if row==0 else 'UV PBR Maps','Front-Hero | Same Camera','Back 3/4 | Front + 145 deg','CoACD Convex Hulls']
        cells=[crop(asset) if row==0 else maps(asset),*vs]
        for x,title,cell in zip(xs,titles,cells):
            label(d,(x,y+36),title,18,MUTED,True);im.paste(cell,(x,y+64))
        lines=telemetry(asset['metrics'],bool(row))
        for i,line in enumerate(lines):label(d,(28,y+494+i*25),line,17,width=1744)
    label(d,(28,1252),'Identical pair camera / scale; N/T = missing or not tested. Reported physics only; no simulation performed here.',15,MUTED)
    if evidence:
        d.rounded_rectangle((28,1288,1772,1378),radius=12,fill='#eaf4f3')
        label(d,(44,1295),'RSI ROUND 1 -> ROUND 2 EVIDENCE',19,GREEN,True)
        label(d,(44,1323),'R1 defects: '+(', '.join(rsi['round1_defect_tags'] or []) or 'not recorded')+'   |   Rule: '+(', '.join(rsi['rule_ids']) or 'not recorded'),17,width=1700)
        outcome='verified dual '+state(rsi['round2_dual_engine_verified'])+' / visual '+state(rsi['round2_visual_pass'])
        if rsi['verification_mode']=='mock':outcome='SYNTHETIC MOCK - not a verified real outcome'
        label(d,(44,1349),'R2: '+outcome+f"   |   selected round {rsi['selected_round']}   |   memory write-back {rsi['memory_writeback']}",17,width=1700)
    return im


def overview(rows):
    im=Image.new('RGB',(2000,135+len(rows)*246),'white');d=ImageDraw.Draw(im)
    label(d,(30,18),f'PHASE 7 | {len(rows)}-OBJECT A/B COMPARISON',32,bold=True)
    label(d,(30,60),'Same view, shared scale. Missing results remain unverified; synthetic results are explicitly labeled.',19,MUTED)
    for x,t in [(30,'RGB CROP'),(290,'PHASE 6A / VERTEX'),(550,'PHASE 7 / PBR + RSI'),(820,'KEY METRICS / RSI STATUS')]:label(d,(x,99),t,19,bold=True)
    for i,(entry,a,b,va,vb) in enumerate(rows):
        y=135+i*246
        if i%2==0:d.rectangle((0,y,2000,y+245),fill=BG)
        for x,image in [(30,crop(a)),(290,va[0]),(550,vb[0])]:im.paste(image.resize((228,228),Image.Resampling.LANCZOS),(x,y+8))
        am,bm=a['metrics'],b['metrics'];rs=bm['rsi']
        label(d,(820,y+12),f'{i+1:02d}  {entry[1]}  |  {entry[0]}',23,bold=True,width=1150)
        lines=[f"Mass {fmt(am['mass_g'])} -> {fmt(bm['mass_g'])} g   |   APE {fmt(am['mass_ape_pct'])} -> {fmt(bm['mass_ape_pct'])}%",
               f"L3 {state(am['l3_rest_pass'])} -> {state(bm['l3_rest_pass'])}   |   Dual {state(am['dual_engine_pass'])} -> {state(bm['dual_engine_pass'])}   |   Drops {state(am['dual_drop_pass'])} -> {state(bm['dual_drop_pass'])}",
               f"P7 UV {'YES' if bm['uv_texture_present'] else 'N/A'}   |   Hulls {am['hull_count']} -> {bm['hull_count']}   |   RSI rounds {rs['rounds_run']}",
               'Rule: '+(', '.join(rs['rule_ids']) or 'none recorded'),
               ('SYNTHETIC TEST / NOT REAL P7' if rs['verification_mode']=='mock' else ('COMPLETE INPUTS' if bm['complete'] else 'PARTIAL / P7 INPUTS MISSING'))]
        for j,line in enumerate(lines):label(d,(820,y+54+j*34),line,20,MUTED if j<4 else GREEN,width=1150)
    return im


def aggregate(objects):
    result={}
    for phase in ('p6a','p7'):
        ms=[o[phase] for o in objects];stats={}
        for key in ('l3_rest_pass','dual_engine_pass','dual_drop_pass','audit_pass','watertight'):
            values=[m[key] for m in ms];known=[v for v in values if v is not None]
            stats[key]=dict(passed=sum(v is True for v in values),tested=len(known),total=len(values),
                            unknown=len(values)-len(known),pass_rate_observed=sum(v is True for v in known)/len(known) if known else None,
                            pass_rate_all=sum(v is True for v in values)/len(values) if values else None)
        stats['rsi_retries']=sum(m['rsi']['retries'] or 0 for m in ms)
        stats['rsi_memory_writebacks']=sum(m['rsi']['memory_writeback'] is True for m in ms)
        result[phase]=stats
    paired=[o for o in objects if o['p6a']['mass_ape_pct'] is not None and o['p7']['mass_ape_pct'] is not None]
    result['paired_mass_mape']=dict(n=len(paired),asset_ids=[o['asset_id'] for o in paired],
        p6a_pct=float(np.mean([o['p6a']['mass_ape_pct'] for o in paired])) if paired else None,
        p7_pct=float(np.mean([o['p7']['mass_ape_pct'] for o in paired])) if paired else None)
    return result


def write_json(path,value):
    path.write_text(json.dumps(sanitize(value),ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def package(out,zip_path,names,images,summary,limit=25_000_000):
    """Testable exclusive size ceiling; production always uses 25,000,000 bytes."""
    for quality in (92,88):
        for name,image in images.items():image.save(out/name,'JPEG',quality=90 if name.startswith('overview') and quality==92 else quality,subsampling=0)
        summary['packaging']=dict(jpeg_plate_quality=quality,jpeg_overview_quality=90 if quality==92 else quality,zip_limit_bytes_exclusive=limit)
        write_json(out/'phase7_10obj_summary.json',summary)
        with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name in names:z.write(out/name,arcname=name)
        with zipfile.ZipFile(zip_path) as z:
            if z.testzip() is not None or set(z.namelist())!=set(names):raise RuntimeError('ZIP integrity/membership verification failed')
        if zip_path.stat().st_size<limit:return zip_path.stat().st_size
    zip_path.unlink()
    raise RuntimeError('ZIP exceeds strict 25 MB ceiling even at quality 88; oversized ZIP removed')


def build(args,renderer=None):
    start=time.perf_counter();out=writable(args.out_dir);zip_path=writable(args.zip_out)
    if zip_path.suffix.lower()!='.zip':raise ValueError('--zip-out must end in .zip')
    selected=set(args.assets or [r[0] for r in ROSTER])
    if selected-set(r[0] for r in ROSTER):raise ValueError('Unknown asset ID')
    if args.assets and not args.allow_partial:raise ValueError('--assets requires --allow-partial')
    entries=[r for r in ROSTER if r[0] in selected]
    pairs=[]
    for entry in entries:
        a=load_asset(Path(args.p6a_dir)/entry[0],entry[2]);b=load_asset(locate(Path(args.p7_dir),entry[0]),entry[2],True)
        if not args.allow_partial and not (a['metrics']['complete'] and b['metrics']['complete']):
            raise ValueError('Incomplete input for '+entry[0]+'; use --allow-partial for clearly marked previews')
        if not args.allow_partial and b['metrics']['rsi']['verification_mode']=='mock':
            raise ValueError('Synthetic mock input requires --allow-partial: '+entry[0])
        pairs.append((entry,a,b))
    out.mkdir(parents=True,exist_ok=True);zip_path.parent.mkdir(parents=True,exist_ok=True)
    owned=renderer is None;renderer=renderer or StudioRenderer()
    images={};objects=[];rows=[]
    try:
        for entry,a,b in pairs:
            az,source=front_azimuth(a['docs']['geometry'] or b['docs']['geometry'])
            meshes=[a['mesh'],b['mesh']]
            front=shared_camera(meshes,az);back=shared_camera(meshes,az+145)
            va=render_views(renderer,a,front,back);vb=render_views(renderer,b,front,back)
            name='compare_p6a_vs_p7_'+entry[0]+'.jpg';images[name]=make_plate(entry,(a,b),(va,vb))
            objects.append(dict(asset_id=entry[0],object_name=entry[1],dataset=entry[0].split('_')[0],gt_mass_g=entry[2],
                                p6a=a['metrics'],p7=b['metrics'],camera=dict(source=source,front=front.metadata(),back=back.metadata(),shared_for_both_phases=True)))
            rows.append((entry,a,b,va,vb))
        images['overview_10obj_p6a_vs_p7.jpg']=overview(rows)
        summary=dict(schema_version=1,generated_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            status='COMPLETE' if len(objects)==10 and all(o['p6a']['complete'] and o['p7']['complete'] for o in objects) else 'PARTIAL',
            renderer=dict(gpu=renderer.gpu,msaa_samples=renderer.samples,shadow_resolution=renderer.shadow_res,
                          uv_convention='trimesh bottom-origin UV; PIL flipped once at upload',lighting='GGX + Schlick / hemisphere approximation / ACES / sRGB'),
            notes=['Missing evidence is null, never inferred PASS.','Physics values are supplied results; this renderer does not run physics.',
                   'Base-color textures decoded from sRGB; scalar maps sampled linearly.','Approximate ambient environment, not measured HDR IBL.'],
            roster_order=[r[0] for r in ROSTER],objects=objects,aggregate=aggregate(objects))
        summary['synthetic_asset_ids']=[o['asset_id'] for o in objects if o['p7']['rsi']['verification_mode']=='mock']
        if summary['synthetic_asset_ids']:summary['status']='SYNTHETIC_TEST'
        names=[*images,'phase7_10obj_summary.json']
        if args.rsi_memory:
            issues=[];memory=read_json(Path(args.rsi_memory),issues)
            if not memory or issues:raise ValueError('Experience memory missing or invalid')
            write_json(out/'experience_memory.json',memory);names.append('experience_memory.json')
        size=package(out,zip_path,names,images,summary)
        return dict(status=summary['status'],objects=len(objects),zip_bytes=size,elapsed_s=time.perf_counter()-start,gpu=renderer.gpu)
    finally:
        if owned:renderer.close()


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--p6a-dir',type=Path,required=True);p.add_argument('--p7-dir',type=Path,required=True)
    p.add_argument('--rsi-memory',type=Path);p.add_argument('--out-dir',type=Path,required=True);p.add_argument('--zip-out',type=Path,required=True)
    p.add_argument('--allow-partial',action='store_true');p.add_argument('--assets',nargs='+',help='Partial-test subset; roster order is preserved')
    return p


def main():
    args=parser().parse_args()
    try:result=build(args)
    except Exception as exc:raise SystemExit(type(exc).__name__+': '+str(sanitize(str(exc))))
    print(json.dumps(result))


if __name__=='__main__':main()
