"""Offline, one-way scoring of sealed predictions. No imports by inference."""
from pathlib import Path as P
import json,sys,hashlib,time,datetime
import numpy as np
from scipy.optimize import linear_sum_assignment
from collections import Counter
STAGES=['L0','L1','L2','L3']
SKIP='SKIPPED_UPSTREAM_FAILURE'
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def get(p):return json.loads(P(p).read_text())
def put(p,x):
    p=P(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix('.part')
    t.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False))
    t.replace(p)
def interval(ops):
    spans=sorted((a['start'],a['end']) for task in ops for a in task['attempts'])
    first=spans[0][0]
    last=first
    active=0
    for a,b in spans:
        active+=max(0,b-max(a,last))
        last=max(last,b)
    ready=min(task['ready'] for task in ops)
    return dict(ready=ready,start=first,end=last,processing_s=active,queue_s=max(0,last-ready-active))
def score(s,targets):
    closed=get('logs/closed_'+s+'.json')
    names=closed['names']
    scene=get('scenes/'+s+'_status.json')
    stack=[]
    for name in names:
        with np.load(f'inputs/{name}/masks.npz') as f:
            a=np.zeros((6,336,448),bool)
            a[f['indices']//2]=f['mask']
            stack.append(a)
    matrix=np.zeros((len(targets),len(names)))
    for i,t in enumerate(targets):
        path=f"scoring_only/{t['id']:02d}.npz"
        assert sha(path)==t['mask_sha256']
        truth=np.load(path)['mask']
        for j,pred in enumerate(stack):
            intersection=np.count_nonzero(pred&truth,axis=(1,2))
            union=np.count_nonzero(pred|truth,axis=(1,2))
            matrix[i,j]=np.mean(intersection/np.maximum(union,1))
    assignment=dict(zip(*linear_sum_assignment(-matrix)))
    rows=[]
    for i,t in enumerate(targets):
        n=names[assignment[i]] if i in assignment else ''
        iou=float(matrix[i,assignment[i]]) if n else 0.
        obj=get('objects/'+n+'/status.json') if n else scene
        r=dict(id=t['id'],scene=s,expected_container=t['expected_container'],name=n,iou=iou,first_failure='',reason='')
        r['timing']={}
        for k,level in enumerate(STAGES):
            if r['first_failure']:
                r[level]=SKIP
                continue
            state=obj[level]['status']
            reason=obj[level].get('reason','')
            assert state in ('PASS','FAIL','INFRA_ERROR')
            if k==0 and state=='PASS' and iou<.50:
                state,reason='FAIL',('track_iou_below_0.50' if n else 'detection_missed')
            if k==1 and state=='PASS':
                predicted=get('objects/'+n+'/geometry.json')['is_container']
                if predicted!=t['expected_container']:
                    state,reason='FAIL',('container_missed' if t['expected_container'] else 'container_false_positive')
            r[level]=state
            if state!='PASS':r.update(first_failure=level,reason=reason)
            ops=[obj['ops'][key] for key in [['l0'],['primary_sg','primary_pose','primary_collision','sg','pose','collision'],['vlm','export'],['mj','kit']][k] if key in obj['ops']]
            r['timing'][level]=interval(ops)
        r.update({key:sum(item[key] for item in r['timing'].values()) for key in ('processing_s','queue_s')})
        r['finished']=max(x['end'] for x in r['timing'].values())
        r['blind_track_time']=interval(list(obj['ops'].values()))
        rows.append(r)
    put('scores/'+s+'.json',dict(sealed_epoch=closed['epoch'],names=names,iou_matrix=matrix.tolist(),targets=rows))
    return rows
def main(watch=False):
    m=get('dev_set_manifest.json')
    assert sha('scoring_only/targets.json')==m['targets_sha256']
    targets=get('scoring_only/targets.json')
    scored={}
    while True:
        for s in m['scenes']:
            if s not in scored and P('logs/closed_'+s+'.json').exists():
                scored[s]=score(s,[x for x in targets if x['scene']==s])
        rows=sum([scored[s] for s in sorted(scored,key=lambda s:get('logs/closed_'+s+'.json')['epoch'])],[])
        for r in rows:
            dst=P('targets')/f"{r['id']:02d}"
            if not (dst/'status.json').exists():
                put(dst/'status.json',r)
                (dst/'score.log').write_text(f"scene {r['scene']} track {r['name'] or 'NONE'} IoU {r['iou']:.5f} first failure {r['first_failure'] or 'NONE'} {r['reason']}\n")
        for mark in range(5,len(rows)+1,5):
            path=P(f'logs/progress_{mark:02d}.md')
            if not path.exists():
                stat=Counter(row['first_failure'] or 'PASS' for row in rows[:mark])
                utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
                msg=f"已核对 {mark}/20 件，首次全通过 {stat['PASS']} 件。各层首个未通过数为 "+'、'.join(f"{k} {stat[k]} 件" for k in STAGES)+'。'
                path.write_text(f'# {utc}\n\n'+msg+'\n\n'+'\n'.join(f"- {r['id']:02d}  {r['first_failure'] or 'PASS'}  {r['reason']}" for r in rows[:mark])+'\n')
                print(utc,msg,flush=True)
        if len(rows)==m['count']:
            put('scored.json',sorted(rows,key=lambda r:r['id']))
            return
        if not watch:return
        time.sleep(3)
if __name__=='__main__':main('--watch' in sys.argv)
