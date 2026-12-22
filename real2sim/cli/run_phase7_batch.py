"""Sequential, resumable Phase 7 execution with immutable rounds and atomic publication."""
import argparse
import gc
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone

ROOT = Path(os.environ.get('P7_ROOT', './workspace/phase7')).resolve()
PACKAGE = Path(__file__).resolve().parents[1]
REPOSITORY = PACKAGE.parent
WORK = ROOT/'work/phase7_10obj'
PUBLISH = ROOT/'runs/phase7_10obj'
OLD = Path(os.environ.get('R2S_BASELINE_DIR', './checkpoints/legacy_base')).resolve()
MAIN = Path(os.environ.get('R2S_MAIN_PYTHON', sys.executable)).resolve()
HUN = Path(os.environ.get('R2S_PBR_PYTHON', ROOT/'envs/hunyuan3d21/bin/python')).resolve()
KIT = [os.environ.get('R2S_ISAAC_PYTHON', './envs/isaacsim/python')]
SOURCES = {k: Path(os.environ.get('R2S_PHASE6_DIR', './runs/phase6a')).resolve() / k for k in ('ycbv', 'tyol', 'hb')}
OBJECTS = [('ycbv_id15_s050_t03','ycbv','s050_t03'), ('ycbv_id03_s049_t01','ycbv','s049_t01'),
 ('ycbv_id14_s048_t00','ycbv','s048_t00'), ('ycbv_id08_s058_t01','ycbv','s058_t01'),
 ('ycbv_id01_s048_t02','ycbv','s048_t02'), ('ycbv_id02_s050_t01','ycbv','s050_t01'),
 ('ycbv_id05_s050_t00','ycbv','s050_t00'), ('ycbv_id11_s052_t02','ycbv','s052_t02'),
 ('tyol_id07_s007_t00','tyol','s007_t00'), ('hb_id04_s003_t03','hb','s003_t03')]
from real2sim.stages.l1_reconstruct_pbr import configure, gpu_guard
from real2sim.frozen_gates.verify_frozen_core import verify
from real2sim.rsi.rsi_loop import RSIEngine, RSIMemoryStore


def now(): return datetime.now(timezone.utc).isoformat()
def read(path): return json.loads(Path(path).read_text())
def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def write(path, data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.part')
    with tmp.open('w') as f:
        json.dump(data,f,indent=2,allow_nan=False,default=lambda x:x.tolist() if hasattr(x,'tolist') else str(x))
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)


def memory():
    base=Path('/sys/fs/cgroup/memory')
    stats=dict(line.split() for line in (base/'memory.stat').read_text().splitlines())
    oom=dict(line.split() for line in (base/'memory.oom_control').read_text().splitlines())
    return {'rss':int(stats['rss']), 'usage':int((base/'memory.usage_in_bytes').read_text()),
            'limit':int((base/'memory.limit_in_bytes').read_text()), 'oom_kill':int(oom.get('oom_kill',0)),
            'failcnt':int((base/'memory.failcnt').read_text())}


class FatalResourceError(SystemExit): pass


def gpu_idle():
    for i in range(20):
        try: return gpu_guard()
        except RuntimeError:
            if i==19: raise FatalResourceError('GPU guard cannot establish exclusive idle A100')
            time.sleep(1)


def step(root, label, command, cwd=None, gpu=False, timeout=1200, extra=None):
    logs=root/'logs'; logs.mkdir(exist_ok=True)
    before=memory()
    if before['rss']>38*2**30: raise FatalResourceError('Insufficient cgroup RAM headroom')
    gpu_before=gpu_idle() if gpu else None
    libraries=[str(root), str(REPOSITORY), str(ROOT/'runtime/python')]
    if label in ('visual_gate','props_vlm'): libraries.append(str(OLD/'work/vlm_lib'))
    env={**os.environ,'PYTHONPATH':os.pathsep.join(libraries), 'P7_ROOT':str(ROOT),
         'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1','PXR_WORK_THREAD_LIMIT':'2',
         'VLM_MODEL':'./checkpoints/Qwen3.5-2B','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
         **(extra or {})}
    started=time.monotonic()
    state={'label':label,'started_utc':now(),'command':list(map(str,command)), 'memory_before':before,
           'gpu_before_idle_guard':gpu_before}
    print(now(),root.name,label,'START',flush=True)
    with (logs/(label+'.log')).open('w') as log:
        proc=subprocess.Popen(list(map(str,command)),cwd=cwd or root,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        state['pid']=proc.pid
        state['proc_start_ticks']=Path(f'/proc/{proc.pid}/stat').read_text().split(') ')[1].split()[19]
        write(logs/(label+'.state.json'),state)
        try: code=proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            import signal
            os.killpg(proc.pid,signal.SIGTERM)
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired: os.killpg(proc.pid,signal.SIGKILL); proc.wait()
            code=124
    gc.collect()
    state.update(exit_code=code,elapsed_s=time.monotonic()-started,finished_utc=now(),memory_after=memory())
    write(logs/(label+'.state.json'),state)
    text=(logs/(label+'.log')).read_text(errors='replace')
    fatal=any(t in text.lower() for t in ('cuda out of memory','cuda error:', 'torch.outofmemoryerror','std::bad_alloc'))
    if fatal or state['memory_after']['oom_kill']>before['oom_kill'] or code in (-9,137):
        write(ROOT/'logs/p7_fatal_resource.json',state)
        raise FatalResourceError('OOM/CUDA/resource termination; batch halted: '+label)
    if gpu:
        state['gpu_after_idle_guard']=gpu_idle()
        write(logs/(label+'.state.json'),state)
    print(now(),root.name,label,'EXIT',code,round(state['elapsed_s'],1),flush=True)
    return code


def telemetry(source,trk):
    import cv2
    import numpy as np
    from real2sim.frozen_gates.b_orientation import camera_up
    from real2sim.rsi.vlm_visual_gate import border_touch_ratio
    meta=read(source/'inputs'/trk/'l0.json')
    with np.load(source/'inputs'/trk/'masks.npz',allow_pickle=False) as q:
        masks=q['mask'].astype(bool); indices=q['indices'].astype(int)
    if indices.tolist()!=meta['indices'] or len(indices)!=len(meta['quality']): raise ValueError('L0 indexing mismatch')
    with np.load(source/'scenes'/(meta['scene']+'.npz'),allow_pickle=False) as z:
        E=z['E'].astype(float); K=z['K']; depth=z['depth']; rgb=z['rgb']
        scale=float(np.median(z['scale_a']/z['scale_b']))
    up,plane=camera_up(depth[0],K[0],scale)
    if plane['plane_inliers']==0: raise ValueError('No measured table plane for genuine opening visibility')
    table_up=np.linalg.inv(E[0,:3,:3])@up; table_up/=np.linalg.norm(table_up)
    views=[]
    for j,idx in enumerate(indices):
        direction=np.linalg.inv(E[idx,:3,:3])@np.array([0.,0.,1.]); direction/=np.linalg.norm(direction)
        lap=cv2.Laplacian(cv2.cvtColor(rgb[idx],cv2.COLOR_RGB2GRAY),cv2.CV_64F)
        if not masks[j].any(): raise ValueError('Empty tracked mask')
        views.append(dict(view_index=int(idx),quality=float(meta['quality'][j]),
            foreground_pixels=int(masks[j].sum()),border_touch_ratio=border_touch_ratio(masks[j]),
            sharpness=float(lap[masks[j]].var()),opening_visibility=float(abs(direction@table_up))))
    return dict(primary_view_index=int(meta['crop_idx']),indices=indices.tolist(),quality=meta['quality'],views=views,
                plane=plane,table_up_world=table_up.tolist(),opening_visibility_method='abs(camera optical axis in world dot measured table up)',
                masks_path=str(source/'inputs'/trk/'masks.npz'))


def rgba_crop(source,trk,index,dest,clean=False,padding=.1):
    import numpy as np
    from PIL import Image
    os.environ.setdefault('UPSTREAM',str(ROOT/'repos'))
    from real2sim.stages import l0_detect as detect
    meta=read(source/'inputs'/trk/'l0.json')
    with np.load(source/'inputs'/trk/'masks.npz',allow_pickle=False) as q:
        indices=q['indices']; matches=np.flatnonzero(indices==index)
        if len(matches)!=1: raise ValueError('Selected frame absent from mask indices')
        mask=q['mask'][matches[0]].astype(bool)
    with np.load(source/'scenes'/(meta['scene']+'.npz'),allow_pickle=False) as z: rgb=z['rgb'][index]
    image=detect.crop(rgb,mask).convert('RGBA')
    y,x=np.where(mask); h,w=y.max()-y.min()+1,x.max()-x.min()+1
    alpha=np.zeros((image.height,image.width),np.uint8)
    a,b=(image.height-h)//2,(image.width-w)//2
    alpha[a:a+h,b:b+w]=mask[y.min():y.max()+1,x.min():x.max()+1]*255
    array=np.asarray(image).copy(); array[...,:3][alpha==0]=255; array[...,3]=alpha
    if clean:
        fg=array[a:a+h,b:b+w]; size=int(np.ceil(max(h,w)*(1+2*padding)))
        array=np.full((size,size,4),255,np.uint8); array[...,3]=0
        a,b=(size-h)//2,(size-w)//2; array[a:a+h,b:b+w]=fg
    image=Image.fromarray(array,'RGBA'); image.save(dest)
    if int((array[...,3]>0).sum())!=int(mask.sum()): raise ValueError('Alpha foreground changed')
    return {'view_index':int(index),'foreground_pixels':int(mask.sum()),'rgba':True,'clean_background_matte':clean,'sha256':sha(dest)}


def prepare_round(source,trk,root):
    root.mkdir(parents=True,exist_ok=True)
    for sub in ('inputs','objects','scenes','raw','logs'): (root/sub).mkdir(exist_ok=True)
    shutil.copytree(PACKAGE, root/'real2sim', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'validation'))
    verify(target=root/'real2sim/frozen_gates')
    inp=root/'inputs'/trk; inp.mkdir(exist_ok=True)
    for name in ('crop.png','l0.json','masks.npz'): shutil.copy2(source/'inputs'/trk/name,inp/name)
    sc=read(inp/'l0.json')['scene']
    shutil.copy2(source/'scenes'/(sc+'.npz'),root/'scenes'/(sc+'.npz'))
    (root/'raw'/sc).mkdir(exist_ok=True)
    for name in ('depth.png','frames.json'): shutil.copy2(source/'raw'/sc/name,root/'raw'/sc/name)
    return inp


def canonical_mesh(root,trk):
    import numpy as np
    from real2sim.stages.pbr_export import load_mesh
    inp=root/'inputs'/trk; T=np.array(read(inp/'pbr_transform.json')['T_fit'])
    with np.load(inp/'track.npz',allow_pickle=False) as z:
        basis=z['basis']; scale=float(np.median(z['scale_a']/z['scale_b']))
    mesh=load_mesh(inp/'mesh_pbr.glb')
    before=np.asarray(mesh.vertices).copy()
    transform=np.eye(4); transform[:3,:3]=scale*basis@T[:3,:3]; transform[:3,3]=scale*basis@T[:3,3]
    mesh.apply_transform(transform)
    expected=((before@T[:3,:3].T+T[:3,3])@basis.T)*scale
    error=float(np.max(np.abs(mesh.vertices-expected)))
    if error>1e-8: raise ValueError('Canonical visual transform mismatch')
    path=root/'canonical_pbr.glb'; mesh.export(path)
    write(root/'visual_frame.json',dict(axis='Z-up',units='metres',T_fit=T,scale=scale,basis=basis,transform=transform,max_residual_m=error))
    return path


def reconstruct(context,strategy,root):
    source=Path(context['source']); trk=context['track']
    inp=prepare_round(source,trk,root)
    params=strategy.params
    if params.get('conditioning_views'): raise ValueError('Single-image engine cannot claim multi-view conditioning')
    crop=root/'reconstruction_crop.png'
    crop_info=rgba_crop(source,trk,params['view_index'],crop,params.get('clean_background_matte',False),params.get('crop_padding_fraction',.1))
    write(root/'crop_evidence.json',crop_info)
    meta=read(inp/'l0.json'); meta['crop_idx']=params['view_index']; write(inp/'l0.json',meta)
    out=root/'reconstruction'
    if (out/'reconstruct_meta.json').exists():
        meta=read(out/'reconstruct_meta.json')
        if meta['input_sha256']!=sha(crop) or meta['seed']!=params['seed']:
            raise ValueError('Existing reconstruction belongs to another request')
        code=0
    else:
        code=step(root,'reconstruct',[HUN,'-B','-m','real2sim.stages.l1_reconstruct_pbr','--image',crop,'--out_dir',out,'--seed',params['seed']],gpu=True,timeout=1800)
    artifacts={'round_dir':str(root),'crop':str(crop),'track':trk,'reconstruction_exit':code,'pose_exit':None}
    if code: return artifacts
    from real2sim.stages.pbr_export import validate_input_pair
    validate_input_pair(out)
    for name in ('mesh_geom.glb','mesh_pbr.glb','reconstruct_meta.json'): shutil.copy2(out/name,inp/name)
    shutil.copytree(out/'textures',inp/'textures',dirs_exist_ok=True)
    code=step(root,'pose',[MAIN,'-B','-c',f'from real2sim.stages import l1_geometry_p7 as geom;geom.pose({trk!r})'],timeout=1800)
    artifacts['pose_exit']=code
    if not code: artifacts['canonical_mesh']=str(canonical_mesh(root,trk))
    return artifacts


def visual_gate(artifacts,context,root):
    trk=context['track']
    if not artifacts.get('canonical_mesh'):
        return {'pass':False,'defect_tags':['geometry_incomplete'],'metrics':{},'mode':'not_executed',
                'error':'Reconstruction or pose failed; no VLM judgment is available'}
    index=read(root/'crop_evidence.json')['view_index']
    code=step(root,'visual_gate',[MAIN,'-B','-m','real2sim.rsi.vlm_visual_gate',artifacts['canonical_mesh'],
        '--crop',artifacts['crop'],'--out-dir',root,'--masks',root/'inputs'/trk/'masks.npz','--view-index',index],gpu=True,timeout=900)
    if code or not (root/'visual_gate.json').exists():
        return {'pass':False,'defect_tags':['vlm_unverified'],'metrics':{},'mode':'not_executed','error':'visual gate process failed'}
    return read(root/'visual_gate.json')


def downstream(artifacts,context,root):
    trk=context['track']; obj=root/'objects'/trk
    state={'mode':'live_frozen','mujoco_pass':False,'physx_pass':False,'drop_pass_count':0,'stages':{}}
    if artifacts.get('pose_exit')!=0:
        state['geometry_error']='Reconstruction or pose unavailable'; return state
    commands=[('collision',[MAIN,'-B','-c',f'from real2sim.frozen_gates import collision;collision.run({trk!r})'],False),
              ('props_vlm',[MAIN,'-B','-c',f'from real2sim.stages import l2_physics_p7 as props_p7;props_p7.vlm({trk!r})'],True),
              ('export',[MAIN,'-B','-c',f'from real2sim.stages import l2_physics_p7 as props_p7;props_p7.export({trk!r})'],False)]
    for label,cmd,gpu in commands:
        code=step(root,label,cmd,gpu=gpu,timeout=900)
        state['stages'][label]=code
        if code:
            state['reason']=(root/'logs'/(label+'.log')).read_text(errors='replace')[-2000:]
            if label=='collision': state['geometry_error']=read(obj/'geometry_error.json') if (obj/'geometry_error.json').exists() else state['reason']
            return state
    geometry=read(obj/'geometry.json'); state['geometry']=geometry
    state['open_vessel']=geometry['is_container']
    for label,cmd,cwd,gpu in (
        ('mujoco',[MAIN,'-B','-c',f'from real2sim.frozen_gates import load_gate;load_gate("sim", {str(root)!r}).run({trk!r})'],obj,False),
        ('physx',[*KIT,'-B','-c',f'from real2sim.frozen_gates import load_gate;kit=load_gate("kit", {str(root)!r})\ntry: kit.run({trk!r})\nfinally: kit.shutdown()'],root,True)):
        code=step(root,label,cmd,cwd=cwd,gpu=gpu,timeout=600)
        state['stages'][label]=code
        path=obj/('tests.json' if label=='mujoco' else 'physx.json')
        if path.exists(): state[label]=read(path)
        state[label+'_pass']=code==0 and state.get(label,{}).get('pass') is True
    state['drop_pass_count']=min((sum(d.get('pass') is True for d in state.get(e,{}).get('drops',[])) for e in ('mujoco','physx')),default=0)
    state['reason']=' | '.join(state.get(e,{}).get('reason','') for e in ('mujoco','physx'))
    state['geometry_error']=None
    verify(target=root/'real2sim/frozen_gates')
    write(root/'downstream_result.json',state)
    return state


def publish(context,trace):
    trk=context['track']; work=Path(context['out_dir']); asset=context['asset_id']
    staging=ROOT/'publish_staging'/asset; staging.mkdir(parents=True,exist_ok=False)
    selection=trace.get('final_selection')
    selected=work/('round'+str(selection['round'] if selection else len(trace.get('rounds',[])) or 1))
    obj=selected/'objects'/trk; inp=selected/'inputs'/trk
    mapping={name:obj/name for name in ('visual_pbr.glb','visual.ply',trk+'.usd',trk+'.xml','geometry.json','physics.json','tests.json','physx.json','audit.json','geometry_error.json','aperture_failure.json','vlm.json','pbr_alignment.json')}
    mapping.update({name:selected/name for name in ('visual_gate.json','vlm_gate_sheet.png','visual_frame.json','reconstruction_crop.png','crop_evidence.json')})
    mapping.update({'crop.png':inp/'crop.png','reconstruct_meta.json':inp/'reconstruct_meta.json',
                    'pbr_transform.json':inp/'pbr_transform.json','pose.json':inp/'pose.json',
                    'rsi_trace.json':work/'rsi_trace.json','l0_telemetry.json':work/'l0_telemetry.json'})
    missing=[]
    for name,path in mapping.items():
        if path.exists(): shutil.copy2(path,staging/name)
        else: missing.append(name)
    for name in ('textures','hulls'):
        if (obj/name).is_dir(): shutil.copytree(obj/name,staging/name)
        else: missing.append(name)
    for record in trace.get('rounds',[]):
        rd=work/('round'+str(record['round'])); dst=staging/'rounds'/rd.name; dst.mkdir(parents=True)
        for name in ('visual_gate.json','vlm_gate_sheet.png','round.json','crop_evidence.json','downstream_result.json'):
            if (rd/name).exists(): shutil.copy2(rd/name,dst/name)
        for name in ('tests.json','physx.json','geometry.json','geometry_error.json','physics.json'):
            if (rd/'objects'/trk/name).exists(): shutil.copy2(rd/'objects'/trk/name,dst/name)
        if (rd/'reconstruction/reconstruct_meta.json').exists(): shutil.copy2(rd/'reconstruction/reconstruct_meta.json',dst/'reconstruct_meta.json')
        for path in (rd/'logs').glob('*.state.json'): shutil.copy2(path,dst/path.name)
        for path in (rd/'logs').glob('*.log'):
            (dst/(path.stem+'_tail.txt')).write_text(path.read_text(errors='replace')[-12000:])
    metrics=selection['metrics'] if selection else {}
    result={'asset_id':asset,'track':trk,'finished_utc':now(),'rsi_status':trace['status'],
            'rounds_executed':len(trace.get('rounds',[])),'selected_round':selection['round'] if selection else None,
            'pass':metrics.get('dual_engine_pass',False) and metrics.get('visual_gate_pass',False),
            'end_to_end_executed':any('mujoco' in r.get('physics',{}).get('stages',{}) and 'physx' in r.get('physics',{}).get('stages',{}) for r in trace.get('rounds',[])),
            'metrics':metrics,'missing_artifacts':missing,'memory_committed':trace.get('memory_committed',False)}
    write(staging/'execution_status.json',result)
    manifest={str(p.relative_to(staging)):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in staging.rglob('*') if p.is_file()}
    write(staging/'manifest.json',manifest)
    result['bundle_bytes']=sum(v['bytes'] for v in manifest.values())
    PUBLISH.mkdir(parents=True,exist_ok=True)
    os.rename(staging,PUBLISH/asset)
    return result


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--smoke',action='store_true'); parser.add_argument('--prepare-smoke',action='store_true')
    args=parser.parse_args()
    os.environ['P7_ROOT'] = str(ROOT)
    configure()
    (ROOT/'rsi').mkdir(parents=True, exist_ok=True)
    memory_path = ROOT/'rsi/experience_memory.json'
    if not memory_path.exists():
        shutil.copy2(PACKAGE/'rsi/experience_memory.json', memory_path)
    WORK.mkdir(parents=True,exist_ok=True)
    baseline=verify(); gpu_idle()
    if args.prepare_smoke:
        root=ROOT/'smoke_test/check1'; root.mkdir(parents=True,exist_ok=True)
        info=rgba_crop(SOURCES['ycbv'],'s050_t03',10,root/'crop.png')
        write(root/'crop_evidence.json',info); print(json.dumps(info)); return
    if args.smoke:
        from real2sim.rsi.rsi_loop import StrategyPlan
        context=dict(source=str(SOURCES['ycbv']),track='s050_t03')
        root=ROOT/'smoke_test/check1/pipeline'
        artifacts=reconstruct(context,StrategyPlan('primary','reconstruct',{'view_index':10,'seed':0}),root)
        result=visual_gate(artifacts,context,root)
        write(ROOT/'smoke_test/check1/result.json',{'artifacts':artifacts,'visual_gate':result})
        if artifacts.get('pose_exit')!=0 or result.get('parsed') is None: raise SystemExit(1)
        return
    import fcntl
    lock=(ROOT/'tmp/p7_batch.lock').open('a'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    PUBLISH.mkdir(parents=True,exist_ok=True)
    state={'started_utc':now(),'status':'running','objects':[], 'frozen_before':baseline,'memory_before':memory()}
    state['source_sha256']={str(p.relative_to(REPOSITORY)):sha(p) for p in
        sorted(PACKAGE.rglob('*')) if p.is_file() and p.suffix in ('.py', '.json') and 'validation' not in p.parts}
    state['initial_memory_sha256']=sha(ROOT/'rsi/experience_memory.json')
    write(PUBLISH/'progress.json',state)
    engine=RSIEngine(RSIMemoryStore(ROOT/'rsi/experience_memory.json'))
    try:
        for asset,dataset,trk in OBJECTS:
            published=PUBLISH/asset/'execution_status.json'
            if published.exists(): state['objects'].append(read(published)); continue
            work=WORK/asset
            if (work/'rsi_trace.json').exists(): raise RuntimeError('Existing unpublished episode requires explicit recovery inspection: '+asset)
            context=dict(asset_id=asset,track=trk,source=str(SOURCES[dataset]),out_dir=str(work),verification_mode='live_frozen')
            work.mkdir(exist_ok=True)
            try:
                context['l0_telemetry']=telemetry(SOURCES[dataset],trk)
                write(work/'l0_telemetry.json',context['l0_telemetry'])
                trace=engine.run_object_loop(context,reconstruct,visual_gate,downstream,max_rounds=2)
            except Exception as exc:
                trace={'status':'failed','rounds':[],'final_selection':None,'memory_committed':False,'error':str(exc),'traceback':traceback.format_exc()}
                write(work/'rsi_trace.json',trace)
            result=publish(context,trace); state['objects'].append(result)
            state.update(updated_utc=now(),processed=len(state['objects']))
            write(PUBLISH/'progress.json',state)
            print('OBJECT_COMMITTED',json.dumps(result),flush=True); gc.collect(); gpu_idle()
        state['status']='complete'
    except BaseException as exc:
        state.update(status='halted',error=str(exc),error_type=type(exc).__name__)
        raise
    finally:
        state.update(finished_utc=now(),frozen_after=verify(),memory_after=memory())
        state['end_to_end_count']=sum(o.get('end_to_end_executed',False) for o in state['objects'])
        state['passed_count']=sum(o.get('pass',False) for o in state['objects'])
        state['gpu_final']=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv'],text=True)
        write(PUBLISH/'progress.json',state)


if __name__=='__main__': main()
