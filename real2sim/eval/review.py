"""Read-only, post-generation audit of selected views, every assignment and timing."""
from pathlib import Path as P
import json,hashlib,csv,sys
import numpy as np
from html.parser import HTMLParser
from collections import Counter
from real2sim.frozen_gates.score import get, sha, put, STAGES
from real2sim.eval.perf import table
def rows(path):return list(csv.DictReader(open(path,encoding='utf-8-sig')))
def diagnostics():
    import real2sim.eval.mask_review as mask_review
    mask_review.main()
    details=[]
    for r in get('scored.json'):
        t=np.load(f"scoring_only/{r['id']:02d}.npz")['mask']
        n=r['name']
        cand=np.zeros_like(t)
        indices=[]
        best=None
        if n:
            z=np.load(f'inputs/{n}/masks.npz')
            indices=list(map(int,z['indices']))
            cand[z['indices']//2]=z['mask']
            best=get(f'inputs/{n}/l0.json')['crop_idx']
        num=(t&cand).sum((1,2))
        union=(t|cand).sum((1,2))
        vals=num/np.maximum(1,union)
        assert abs(r['iou']-np.mean(vals))<1e-8
        details.append(dict(id=r['id'],name=n,scene=r['scene'],matched_views=len(indices),
             views_ge_050=int(sum(vals>=.5)),chosen_frame=best,chosen_iou=vals[best//2] if best is not None else None,
             mean_iou=vals.mean(),best_iou=vals.max(),avg_coverage=float(np.mean(num/np.maximum(1,t.sum((1,2))))),
             avg_precision=float(np.mean(num/np.maximum(1,cand.sum((1,2))))),
             **{f'iou_{2*k}':x for k,x in enumerate(vals)},L0=r['L0'],first_failure=r['first_failure']))
    table('scores/per_view.csv',details)
    failed=[r for r in details if r['L0']=='FAIL']
    passed=[r for r in details if r['L0']=='PASS']
    never=sum(r['views_ge_050']==0 for r in failed)
    low=sum(r['chosen_iou']<.5 for r in passed)
    poor=sum(r['chosen_iou']<.5 and r['best_iou']>=.5 for r in passed)
    with open('performance.md','a') as f:
        f.write(f"""
### 掩码与选帧复盘

L0 算法失败 {len(failed)} 件，其中 {never} 件的分配轨迹没有一帧达到 0.50 IoU（含无匹配）。其余 {len(failed)-never} 件至少有一帧达到 0.50，但六帧平均值不够。L0 通过的 {len(passed)} 件里，算法选中的单帧有 {low} 件低于 0.50，其中 {poor} 件在同轨迹另有达到 0.50 的帧。这些数字只用于定位问题，没有参与选图、重建或再次验收。详见 [六帧交互对比](scores/masks.html) 和 [逐帧 IoU](scores/per_view.csv)。
""")
class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('href','src') and v and not v.startswith(('#','data:','https://')):
                self.links.append(v.split('#')[0])
def verify():
    report=get('independent_audit.json')
    assert report['audit_ok'] and report['verified']==20 and not report['errors']
    html=Links()
    html.feed(P('evidence.html').read_text())
    assert html.links and all(P(s).is_file() for s in html.links),[s for s in html.links if not P(s).is_file()]
    data=rows('results.csv')
    assert len(data)==20 and len(rows('pipeline_timing.csv'))==20 and len(rows('stage_timing.csv'))==4
    assert {int(r['id']) for r in data}==set(range(1,21))
    accepted=[r for r in data if all(r[s]=='PASS' for s in STAGES)]
    assert report['accepted']==len(accepted)
    assert len(accepted)+sum(int(r['count']) for r in rows('failure_breakdown.csv'))==20
    tracks=sorted(P('objects').glob('*/status.json'))
    ops=[]
    for p in tracks:
        st=get(p)
        n=st['name']
        a=st['ops']
        import real2sim.eval.audit as d_audit
        alt=d_audit.stability_evidence(p.parent,full=False)
        assert alt==report['stability_fallbacks'].get(n)
        if alt:
            assert len([x for x in a if x.startswith("primary_")])==3
            assert len([x for x in P("logs/events.jsonl").read_text().splitlines()
                        if json.loads(x).get("name")==n and json.loads(x).get("op")=="stability_fallback"])==1
        for k in ['sg','pose','collision','vlm','export','mj','kit']:
            if k not in a:continue
            prev={'sg':'l0','pose':'sg','collision':'pose','vlm':'collision','export':'vlm','mj':'export','kit':'export'}[k]
            assert a[prev]['status']=='PASS' and a[prev]['end']<=a[k]['attempts'][0]['start']
            ops.append((n,k,a[k]['status']))
        if (p.parent/'vlm.json').is_file():assert len(get(p.parent/'vlm.json')['attempts'])==1
        assert len(list(p.parent.glob('coacd_*.log')))<=1
    print('audit links, stages, one-shot evidence',len(html.links),len(tracks),len(ops))
    for s in (5,10,15,20):assert P(f'logs/progress_{s:02d}.md').is_file()
    print('accepted',[(r['id'],r['name']) for r in accepted])
    put('metadata/report_checks.json',{'passed':True,'targets':20,'blind_tracks':len(tracks),'nonshared_operations':len(ops),'checked_links':len(html.links),'accepted':[dict(id=r['id'],track=r['name']) for r in accepted]})
if __name__=='__main__':
    if sys.argv[1]=='diagnose':diagnostics()
    elif sys.argv[1]=='verify':verify()
    else:raise ValueError('diagnose or verify')
