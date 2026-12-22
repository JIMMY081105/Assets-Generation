"""A single writer owns queue, atomic states, logs index and resource telemetry."""
import os,sys,json,hashlib,time,csv,traceback,shutil,threading,subprocess as sp,select,signal,atexit
from pathlib import Path as P
import concurrent.futures as cf
from collections import deque
import numpy as np
from PIL import Image
from datetime import datetime,timezone
KIT=json.loads(os.environ["R2S_ISAAC_COMMAND_JSON"]) if "R2S_ISAAC_COMMAND_JSON" in os.environ else [os.environ.get("R2S_ISAAC_PYTHON", "./envs/isaacsim/bin/python")]
OPS=['l0','sg','pose','collision','vlm','export','mj','kit']
LEVEL=dict(zip(OPS,[0,1,1,1,2,2,3,3]))
LANE=dict(zip(OPS,['gpu','gpu','pose','collision','gpu','export','mj','kit']))
LIMITS={'gpu':1,'pose':2,'collision':3,'export':2,'mj':2,'kit':1}
STATES=['L0','L1','L2','L3']
SKIP='SKIPPED_UPSTREAM_FAILURE'
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def get(p):return json.loads(P(p).read_text())
def put(p,x):
    p=P(p)
    q=p.with_suffix('.writing')
    q.write_text(json.dumps(x,allow_nan=False,indent=2,ensure_ascii=False))
    q.replace(p)
def now():return datetime.now(timezone.utc).isoformat()
def files(n,op):
    d=P('objects')/n
    a=P('inputs')/n
    if op=='l0':
        p=P('scenes')/(n+'.json')
        seq=get(p)
        path=p.with_suffix('.npz')
        assert sha(path)==seq['da3_sha']
        out=[p,path]
        for name in seq['names']:
            b=P('inputs')/name
            j=get(b/'l0.json')
            assert sha(b/'masks.npz')==j['mask_sha'] and sha(b/'crop.png')==j['crop_sha']
            with np.load(b/'masks.npz') as m:
                assert m['mask'].shape==(len(m['indices']),336,448) and len(m['indices'])>=3
            for ext in ('crop.png','views.jpg'):
                with Image.open(b/ext) as im:im.verify()
            out.extend([b/k for k in ('crop.png','views.jpg','masks.npz','l0.json')])
        return out
    if op=='sg':return [a/'triposg.glb',a/'triposg.json']
    if op=='pose':
        assert get(a/'pose.json')['track_sha256']==sha(a/'track.npz')
        return [a/'track.npz',a/'pose.json']
    if op=='collision':
        g=get(d/'geometry.json')
        hulls=sorted((d/'hulls').glob('*.obj'))
        assert 1<=len(hulls)==g['hull_count']<=48 and len(g['coacd_attempts'])==1
        return [d/'geometry.json',d/'visual.ply',*hulls]
    if op=='vlm':
        v=get(d/'vlm.json')
        assert len(v['attempts'])==1 and 'result' in v
        return [d/'vlm.json',d/'vlm_input.png']
    if op=='export':
        assert get(d/'audit.json')['pass']
        return [d/f'{n}.usd',d/f'{n}.xml',d/'audit.json',d/'physics.json']
    out=d/('tests.json' if op=='mj' else 'physx.json')
    assert get(out)['pass']
    h='' if op=='mj' else 'physx_'
    return [out,d/f'{h}rest.csv']+([d/f'{h}drop_{i}.csv' for i in range(3)] if get(d/'geometry.json')['is_container'] else [])
def validate(n,op):
    paths=files(n,op)
    for p in paths:
        if p.stat().st_size<3:raise OSError('incomplete '+str(p))
    return {str(p):sha(p) for p in paths}
def checkhash(items):
    for path,dig in items.items():
        if sha(path)!=dig:raise OSError('changed '+path)
workers=[]
class Worker:
    def __init__(self,key):
        env=os.environ.copy()
        cmd=[sys.executable]
        if key in ('l0','sg','pose'):
            cmd=[env['UPY']]
            env['PYTHONPATH']=env['UPATH']
        if key=='vlm':env['PYTHONPATH']=env['VLM_DEPS']
        if key=='collision':env['ZT_COACD_THREADS']='4'
        if key=='kit':cmd=KIT
        if key in ('mj','kit'):env['OMP_NUM_THREADS']='1'
        if key not in ('kit','sg','vlm','l0'):env['CUDA_VISIBLE_DEVICES']=''
        env['PYTHONPATH']=os.pathsep.join(filter(None, [str(P(__file__).resolve().parents[2]), env.get('PYTHONPATH','')]))
        r,w=os.pipe()
        self.r=os.fdopen(r)
        with open('logs/process.log','a') as log:
            self.p=sp.Popen(cmd+['-B','-u','-m','real2sim.cli.worker',str(w)],env=env,pass_fds=(w,),stdin=sp.PIPE,stdout=log,stderr=log,text=True,start_new_session=True)
        os.close(w)
        workers.append(self)
    def ask(self,req):
        self.p.stdin.write(json.dumps(req)+'\n')
        self.p.stdin.flush()
        if not select.select([self.r],[],[],600)[0]:
            os.killpg(self.p.pid,signal.SIGKILL)
            self.p.wait()
            return dict(status='FAIL',reason=req['op']+'_timeout')
        line=self.r.readline()
        if not line:raise OSError('worker_exit_'+str(self.p.poll()))
        return json.loads(line)
    def close(self):
        try:self.p.stdin.close()
        except OSError:pass
def finish():
    for w in workers:w.close()
    for w in workers:
        try:w.p.wait(timeout=20)
        except sp.TimeoutExpired:print('pending worker shutdown',w.p.pid)
thread=threading.local()
def perform(n,op,log,dependencies):
    key='l0' if op=='sg' else op
    try:
        checkhash(dependencies)
        if not hasattr(thread,'pool'):thread.pool={}
        w=thread.pool.get(key)
        if w is None or w.p.poll() is not None:
            w=Worker(key)
            thread.pool[key]=w
        result=w.ask(dict(name=n,op=op,log=log))
        if op=="collision":
            request=P("inputs")/n/"stability_request.json"
            path=P("objects")/n/"geometry.json"
            if request.exists() and path.exists():
                put(path,dict(get(path),stability_fallback=get(request)))
        if result['status']=='PASS':result['files']=validate(n,op)
        return result
    except Exception as exc:
        with open(log,'a') as f:traceback.print_exc(file=f)
        return dict(status='INFRA_ERROR',reason='dependency_or_process_'+repr(exc)[:130])
class Monitor:
    def __init__(self):
        self.path=P('resource_usage.csv')
        self.prev=None
        self.row={}
        self.last=0
    def sample(self,running):
        t=time.time()
        if t-self.last<1:return self.row
        self.last=t
        stats={k:int(v) for k,v in (line.split() for line in P('/sys/fs/cgroup/memory/memory.stat').read_text().splitlines())}
        cpu=int(P('/sys/fs/cgroup/cpuacct/cpuacct.usage').read_text())/1e9
        cores=0 if not self.prev else (cpu-self.prev[1])/(t-self.prev[0])
        self.prev=(t,cpu)
        try:
            used,free,util=map(int,sp.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True,timeout=4).strip().split(','))
        except Exception:used,free,util=-1,-1,-1
        row=dict(utc=now(),epoch=t,gpu_used_mib=used,gpu_free_mib=free,gpu_util_pct=util,cpu_cores=round(cores,3),
            ram_rss_shmem_gib=round((stats['total_rss']+stats['total_shmem'])/2**30,3),
            ram_charged_gib=round(int(P('/sys/fs/cgroup/memory/memory.usage_in_bytes').read_text())/2**30,3),
            free_disk_gib=round(shutil.disk_usage('.').free/2**30,2),running=' '.join(f'{a}/{b}' for a,b in running))
        header=not self.path.exists()
        with self.path.open('a',newline='') as f:
            w=csv.DictWriter(f,fieldnames=row)
            if header:w.writeheader()
            w.writerow(row)
        self.row=row
        return row
def status_path(n):return P('scenes')/(n+'_status.json') if n.isdigit() else P('objects')/n/'status.json'
def atomic(n):
    item=data[n]
    put(status_path(n),item)
def init(n):
    p=status_path(n)
    p.parent.mkdir(exist_ok=True)
    if p.exists():data[n]=get(p)
    else:
        data[n]=dict(name=n,ops={},**{l:dict(status='PENDING') for l in STATES[:1 if n.isdigit() else 4]})
        atomic(n)
    return data[n]
def settle(n):
    obj=data[n]
    failed=False
    for lev in STATES[:1 if n.isdigit() else 4]:
        stage=obj[lev]
        if failed:stage.update(status=SKIP)
        if stage['status'] in ('INFRA_ERROR','FAIL'):failed=True
    atomic(n)
def event(**kw):
    rec=dict(utc=now(),**kw)
    with open('logs/events.jsonl','a') as f:f.write(json.dumps(rec)+'\n')
    print(json.dumps(rec),flush=True)
def enqueue(n,op,ready):
    if (n,op) in scheduled:return
    obj=data[n]
    prev=obj['ops'].get(op)
    if prev and prev['status'] in ('PASS','FAIL','INFRA_ERROR'):return
    scheduled.add((n,op))
    if not prev:obj['ops'][op]=dict(status='PENDING',ready=ready,attempts=[])
    if prev and prev['status']=='RUNNING':
        att=prev['attempts'][-1]
        # Only an explicitly interrupted infrastructure task can be recovered.
        att.update(status='INFRA_ERROR',reason='interrupted_dispatcher',end=time.time())
        prev.update(status='PENDING')
    atomic(n)
    wait[LANE[op]].append((n,op))
def launch(t,n,op):
    obj=data[n]
    task=obj['ops'][op]
    dep={}
    if op=='l0':
        for f in get('raw/'+n+'/frames.json')['files']:dep[f['path']]=f['sha256']
    else:
        for kind in ('l0','sg','pose','collision','vlm','export'):
            if kind==op:break
            dep.update(obj['ops'][kind]['files'])
    lev=STATES[LEVEL[op]]
    obj[lev].update(status='RUNNING')
    task['status']='RUNNING'
    a=len(task['attempts'])
    log=str((P('logs') if n.isdigit() else P('objects')/n)/f'{n}_{op}_{a}.log')
    task['attempts'].append(dict(start=t,status='RUNNING',log=log))
    atomic(n)
    event(name=n,op=op,state='RUNNING',attempt=a)
    jobs[pools[LANE[op]].submit(perform,n,op,log,dep)]=(n,op)
def stability_fallback(n):
    obj=data[n]
    d=P("objects")/n
    inp=P("inputs")/n
    g=get(d/"geometry.json")
    if "stability_fallback" in obj or g["support_adjustment"]["status"]!="cap_exceeded":
        return False
    meta=get(inp/"l0.json")
    sg=get(inp/"triposg.json")
    used=[v["view_idx"] for v in sg["attempts"]]
    left=[v for v,q in sorted(zip(meta["indices"],meta["quality"]),key=lambda pair:-pair[1]) if v not in used]
    if not left:return False
    # One fresh view after a successful, over-cap settle. Snapshot before changing paths.
    arc=d/"cap_exceeded_primary"
    arc.mkdir()
    old=arc/d
    old.mkdir(parents=True)
    saved=arc/inp
    saved.mkdir(parents=True)
    atomic(n)
    for p in list(d.iterdir()):
        if p!=arc:
            if p.name=="status.json":shutil.copyfile(p,old/p.name)
            else:p.rename(old/p.name)
    for p in list(inp.iterdir()):
        if p.name in ("l0.json","masks.npz","views.jpg","crop.png"):
            shutil.copyfile(p,saved/p.name)
        else:
            p.rename(saved/p.name)
    digests={str(p.relative_to(arc)):sha(p) for p in sorted(arc.rglob("*")) if p.is_file()}
    put(arc/"manifest.json",digests)
    request=dict(trigger="cap_exceeded",sequence=1,view_idx=left[0],previous_views=used,
                 previous_selected=sg["selected_view_idx"],primary_sha256=sha(arc/"manifest.json"),
                 previous_theta_deg=g["support_adjustment"]["theta_deg"])
    put(inp/"stability_request.json",request)
    obj["stability_fallback"]=request
    for op in ("sg","pose","collision"):
        item=obj["ops"].pop(op)
        for att in item["attempts"]:
            att["log"]=str(arc/att["log"])
        item["files"]={str(arc/p):h for p,h in item["files"].items()}
        checkhash(item["files"])
        obj["ops"]["primary_"+op]=item
        scheduled.discard((n,op))
    obj["L1"]=dict(status="RUNNING")
    atomic(n)
    event(name=n,op="stability_fallback",state="REQUESTED",**request)
    enqueue(n,"sg",obj["ops"]["primary_collision"]["end"])
    return True

def complete(n,op,r):
    t=time.time()
    obj=data[n]
    task=obj['ops'][op]
    a=task['attempts'][-1]
    a.update(end=t,**{k:v for k,v in r.items() if k!='files'})
    task.update(r,end=t,retries=len(task['attempts'])-1)
    event(name=n,op=op,state=r['status'],seconds=round(t-a['start'],3),reason=r['reason'])
    if r.get('error_type') in ('MemoryError','OutOfMemoryError') or any(x in r.get('reason','').lower() for x in ('out of memory','out_of_memory','outofmemoryerror')):
        atomic(n)
        P('work/HALT').write_text('OOM in '+n+' '+op)
        raise RuntimeError('OOM halt')
    if op=='collision' and r['status']=='PASS' and stability_fallback(n):
        return
    if r['status']=='INFRA_ERROR' and task['retries']<1:
        task.update(status='PENDING')
        wait[LANE[op]].append((n,op))
        atomic(n)
        return
    lev=STATES[LEVEL[op]]
    if lev=='L3':
        if any(obj['ops'][key]['status'] in ('RUNNING','PENDING') for key in ['mj','kit']):
            atomic(n)
            return
        r=next((obj['ops'][key] for key in ('mj','kit') if obj['ops'][key]['status']!='PASS'),r)
    if r['status']!='PASS' or op in ['l0','collision','export','mj','kit']:
        obj[lev].update(status=r['status'],reason=r['reason'])
    settle(n)
    if not n.isdigit():advance(n)
def advance(n):
    obj=data[n]
    if obj['L3']['status'] not in ('PENDING','RUNNING'):return
    for i,op in enumerate(OPS[1:6],1):
        task=obj['ops'].get(op,{})
        if task.get('status')!='PASS':
            prev='primary_collision' if op=='sg' and 'stability_fallback' in obj else OPS[i-1]
            enqueue(n,op,obj['ops'][prev]['end'])
            return
    for op in ('mj','kit'):enqueue(n,op,obj['ops']['export']['end'])
def spawn_tracks(s):
    names=get(f'scenes/{s}.json')['names']
    for n in names:
        obj=init(n)
        obj['L0']=data[s]['L0'].copy()
        o=data[s]['ops']['l0'].copy()
        o['files']={p:h for p,h in o['files'].items() if p.startswith('scenes/') or p.startswith('inputs/'+n+'/')}
        obj['ops']['l0']=o
        atomic(n)
    return names
def done(n):return data[n]['L3']['status'] not in ('PENDING','RUNNING')
def main():
    cfg=get('run_config.json')
    checkhash(cfg['sha256'])
    scenes=get('dev_set_manifest.json')['scenes']
    mark=P('batch.json')
    if mark.exists():
        record=get(mark)
        assert record['config_sha']==sha('run_config.json')
        if 'end' in record:return
    else:
        record=dict(start=time.time(),utc=now(),config_sha=sha('run_config.json'))
        put(mark,record)
    for s in scenes:init(s)
    allow=1
    active=set()
    monitor=Monitor()
    closed=set()
    while True:
        if P('work/HALT').exists():raise RuntimeError('supervisor halt')
        for j in list(jobs):
            if j.done():
                n,op=jobs.pop(j)
                try:r=j.result()
                except Exception as exc:r=dict(status='INFRA_ERROR',reason=repr(exc))
                complete(n,op,r)
        for k,s in enumerate(scenes[:allow]):
            if s in closed:continue
            stat=data[s]['L0']['status']
            if stat in ('PENDING','RUNNING'):
                enqueue(s,'l0',record['start'])
                continue
            if s not in active:
                active.add(s)
                groups[s]=spawn_tracks(s) if stat=='PASS' else []
                for n in groups[s][:2 if k==0 else None]:advance(n)
            names=groups[s]
            if k==0 and all(done(n) for n in names[:2]) and allow==1:
                put('logs/pilot.json',dict(names=names[:2],sample=monitor.row,decision='stay serial on shared GPU; allow CPU pipeline overlap'))
                for n in names[2:]:advance(n)
                allow=2
            # Enqueue a new scene after at least one reconstruction has started.
            if k>0 and k==allow-1 and (not names or data[names[0]]['ops']['sg']['status']!='PENDING'):
                allow+=1
            if all(done(n) for n in names):
                closed.add(s)
                put('logs/closed_'+s+'.json',dict(scene=s,names=names,epoch=time.time()))
                event(scene=s,state='SEALED',tracks=len(names))
        if len(closed)==len(scenes):break
        res=monitor.sample(jobs.values())
        for lane,queue in wait.items():
            busy=sum(LANE[op]==lane for n,op in jobs.values())
            limit=LIMITS[lane]
            if res['ram_rss_shmem_gib']>34 or res['cpu_cores']>24:limit=1
            if res['ram_rss_shmem_gib']>=40 or res['free_disk_gib']<5 or res['cpu_cores']>28:continue
            if lane=='gpu' and res['gpu_free_mib']<14336:continue
            while queue and busy<limit:
                # Choose a waiting VLM first to avoid starving validation.
                v=next((x for x in queue if x[1]=='vlm'),None)
                if v:queue.remove(v)
                else:v=queue.popleft()
                launch(time.time(),*v)
                busy+=1
        time.sleep(.075)
    assert not jobs and not any(wait.values())
    record.update(end=time.time(),finish_utc=now())
    record['wall_s']=record['end']-record['start']
    put(mark,record)
    event(state='DONE',wall_s=record['wall_s'])
if __name__=='__main__':
    import fcntl
    lock=open('work/dispatch.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    data,groups,jobs={},{},{}
    scheduled=set()
    wait={k:deque() for k in LIMITS}
    pools={k:cf.ThreadPoolExecutor(v) for k,v in LIMITS.items()}
    try:main()
    finally:
        for pool in pools.values():pool.shutdown()
        finish()
