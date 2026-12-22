"""Build the delivery on CephFS; immutable ZIP prefixes can transfer during inference."""
from pathlib import Path as P
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
import time,hashlib,json,sys,shutil,os
from datetime import datetime,timezone
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rd(p):return json.loads(P(p).read_text())
def save(p,x):
    t=p.with_suffix('.tmp')
    t.write_text(json.dumps(x,indent=2))
    t.replace(p)
def inputs():
    m=rd('dev_set_manifest.json')
    for p in ['source_manifest.json','dev_set_manifest.json','run_config.json','setup.sh','CONTRACT.md','start.sh']:
        yield P(p)
    for s in m['scenes']:
        yield from sorted(P('raw',s).glob('*'))
    yield from sorted(P('scoring_only').glob('*'))
def sealed(s):
    yield from sorted(P('scenes').glob(s+'*'))
    for n in rd('logs/closed_'+s+'.json')['names']:
        for dr in ['inputs','objects']:
            yield from (p for p in sorted(P(dr,n).rglob('*')) if p.suffix!='.log')
def final():
    yield from sorted(P('objects').rglob('*.log'))
    for folder in ['real2sim','configs','logs','scores','targets','metadata']:
        yield from sorted(P(folder).rglob('*'))
    for p in ['scored.json','independent_audit.json','results.csv','SUMMARY.md','REPRODUCE.md','evidence.html','performance.md','batch.json','resource_usage.csv','pipeline_timing.csv','failure_breakdown.csv','stage_timing.csv','all_tasks.csv']:
        yield P(p)
def add(z,paths,manifest):
    for p in paths:
        if p.is_dir() or '__pycache__' in p.parts or p.suffix in ('.tmp','.part','.pyc'):continue
        assert p.is_file() and not p.is_symlink(),p
        key=p.as_posix()
        assert key not in manifest,key
        mode=ZIP_STORED if p.suffix in ('.png','.jpg','.gz','.npz') else ZIP_DEFLATED
        manifest[key]=sha(p)
        z.write(p,key,compress_type=mode,compresslevel=5)
def main():
    import fcntl
    lock=open('work/pack.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    name='Real2Sim_ZeroTouch_Baseline_A100_'+P.cwd().name+'.zip'
    dst=P(name)
    path=P('work/transfer.json')
    if path.exists():
        info=rd(path)
        assert info['name']==name and not info.get('done')
        files=rd('work/prefix_manifest.json')
        with ZipFile(dst) as old:
            assert set(old.namelist())==set(files) and old.start_dir==info['size']
    else:
        files={}
        info=dict(name=name,scenes=[])
        with ZipFile(dst,'x') as z:
            add(z,inputs(),files)
            info['size']=z.start_dir
        save(P('work/prefix_manifest.json'),files)
        save(path,info)
    scenes=rd('dev_set_manifest.json')['scenes']
    while True:
        for s in scenes:
            if s in info['scenes'] or not P('logs/closed_'+s+'.json').exists():continue
            with ZipFile(dst,'a') as z:
                add(z,sealed(s),files)
                info['size']=z.start_dir
                info['scenes'].append(s)
            save(P('work/prefix_manifest.json'),files)
            save(path,info)
            print('sealed prefix',info,flush=True)
        if len(info['scenes'])==len(scenes) and P('work/report_verified').exists():break
        time.sleep(3)
    assert rd('independent_audit.json')['audit_ok']
    for k,h in files.items():assert sha(k)==h,k
    with ZipFile(dst,'a') as z:
        add(z,final(),files)
        listing=''.join(f'{v}  {k}\n' for k,v in sorted(files.items()))
        P('SHA256SUMS.txt').write_text(listing)
        z.writestr('SHA256SUMS.txt',listing,compress_type=ZIP_DEFLATED)
    with ZipFile(dst) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(files)+1
        for p,h in files.items():assert hashlib.sha256(z.read(p)).hexdigest()==h,p
    digest=sha(dst)
    P(name+'.sha256').write_text(digest+'  '+name+'\n')
    info.update(done=True,size=dst.stat().st_size,sha256=digest,files=len(files)+1,verified_utc=datetime.now(timezone.utc).isoformat())
    save(path,info)
    print('DONE',info)
if __name__=='__main__':main()
