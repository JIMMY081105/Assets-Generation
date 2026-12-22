"""Generate reproducible timing, throughput, resource and first-failure tables."""
from pathlib import Path as P
import json,csv,collections
import numpy as np
from real2sim.frozen_gates.score import get, interval, STAGES, SKIP
def table(path,rows,keys=None):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys or list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def stats(series):
    x=np.asarray(series)
    if len(x)==0:return dict(mean_s=None,p50_s=None,p95_s=None,total_work_s=0)
    return dict(mean_s=float(x.mean()),p50_s=float(np.median(x)),p95_s=float(np.percentile(x,95)),total_work_s=float(x.sum()))
def human(v):return f'{v:.2f}' if isinstance(v,(int,float)) else '—'
def main():
    rows=get('scored.json')
    batch=get('batch.json')
    m=get('dev_set_manifest.json')
    assert len(rows)==m['count'] and abs(batch['end']-batch['start']-batch['wall_s'])<1e-5
    wall=batch['wall_s']
    results=[]
    counts=[]
    for row in rows:
        a=dict(id=row['id'],scene=row['scene'],track=row['name'],outcome=row['first_failure'] or 'PASS',processing_s=row['processing_s'],queue_s=row['queue_s'],elapsed_s=row['finished']-batch['start'])
        assert abs(a['elapsed_s']-a['processing_s']-a['queue_s'])<.02
        for l in STAGES:
            a[l]=row[l]
            for key in ('processing_s','queue_s','start','end'):a[l+'_'+key]=row['timing'].get(l,{}).get(key)
        for k,v in row['blind_track_time'].items():a['candidate_'+k]=v
        results.append(a)
    table('pipeline_timing.csv',results)
    for l in STAGES:
        times=[r['timing'][l] for r in rows if l in r['timing']]
        c=collections.Counter(r[l] for r in rows)
        assert len(times)==len(rows)-c[SKIP]
        counts.append(dict(stage=l,entered=len(times),passed=c['PASS'],failed=c['FAIL'],infra=c['INFRA_ERROR'],skipped=c[SKIP],**stats([i['processing_s'] for i in times]),mean_queue_s=float(np.mean([i['queue_s'] for i in times])) if times else None))
    table('stage_timing.csv',counts)
    breakdown=collections.Counter((x['first_failure'],x[x['first_failure']],x['reason']) for x in rows if x['first_failure'])
    table('failure_breakdown.csv',[dict(rank=i,stage=k[0],status=k[1],reason=k[2],count=num,fraction_of_locked=num/len(rows)) for i,(k,num) in enumerate(breakdown.most_common(),1)],['rank','stage','status','reason','count','fraction_of_locked'])
    tasks=[]
    tracks=0
    for s in m['scenes']:
        group=get('logs/closed_'+s+'.json')['names']
        tracks+=len(group)
        for n in [s]+group:
            o=get('scenes/'+s+'_status.json' if s==n else 'objects/'+n+'/status.json')
            for kind,op in o['ops'].items():
                if kind=='l0' and s!=n:continue
                assert op['status'] in ('PASS','FAIL','INFRA_ERROR')
                tasks.append(dict(scene=s,track=n,task=kind.removeprefix('primary_'),stability_primary=kind.startswith('primary_'),status=op['status'],reason=op['reason'],**interval([op]),retries=op['retries'],pid=op.get('pid'),peak_gpu_mib=op.get('peak_gpu_mib')))
    table('all_tasks.csv',tasks)
    names=dict(l0='场景检测与跟踪',sg='TripoSG 重建',pose='多视角位姿',collision='网格与凸分解',vlm='Qwen 属性估计',export='惯量、导出与审计',mj='MuJoCo',kit='PhysX')
    lines=['## 实际性能','']
    ok=sum(not r['first_failure'] for r in rows)
    lines += [f"从 {batch['utc']} 到 {batch['finish_utc']}，实测墙钟 **{wall:.1f} 秒**，折合本批合格产出 **{3600*ok/wall:.2f} 件/小时**。{len(m['scenes'])} 个场景共处理 {tracks} 条匿名候选，合格数只计锁定目标。计时从开放首个任务到全部场景候选结束，含预热、排队、共享 GPU 竞争和小批验证。前期数据传输、离线评分、打包与下载不计入。",'',
       '|计分阶段|进入|平均处理 s|P50 s|P95 s|平均排队 s|','|---|---:|---:|---:|---:|---:|']
    for c in counts:lines.append('|'+c['stage']+'|'+str(c['entered'])+'|'+'|'.join(human(c[k]) for k in ('mean_s','p50_s','p95_s','mean_queue_s'))+'|')
    lines+=['','[逐件时间](pipeline_timing.csv) 统计到目标首次失败或通过为止。每个目标承担所属场景的整段 L0 时间，双引擎并行时按实际运行区间的并集计时。排队含批次起点至 L0、试批等待和各层之间等候。低 IoU 或容器错判之后的匿名候选开销归入整批墙钟，另列在 candidate 字段。','',
        '### 实际执行的任务','','|任务|次数|累计工作 s|平均 s|P50 s|P95 s|首次调用 s|','|---|---:|---:|---:|---:|---:|---:|']
    by={}
    for name,label in names.items():
        ops=sorted([i for i in tasks if i['task']==name],key=lambda i:i['start'])
        r=stats([i['processing_s'] for i in ops])
        by[name]=r['total_work_s']
        lines.append('|'+label+'|'+str(len(ops))+'|'+'|'.join(human(r[k]) for k in ('total_work_s','mean_s','p50_s','p95_s'))+'|'+human(ops[0]['processing_s'] if ops else None)+'|')
    gpu=sorted([i for i in tasks if i['task'] in ('l0','vlm','sg')],key=lambda i:i['start'])
    assert all(a['end']<=b['start'] for a,b in zip(gpu,gpu[1:]))
    util=sum(by[t] for t in ('l0','sg','vlm'))/wall
    hot=max(by,key=by.get)
    lines+=['',f"同一 GPU 队列的任务占整批墙钟 {util:.1%}，包括模型初始化、权重校验和文件读取，期间没有两个推理任务同时运行。累计工作时间最长的是 **{names[hot]}**，共 {by[hot]:.1f} 秒。各任务允许并行，累计工作时间不能相加作为整批用时。没有做串行对照。",'']
    sg=[get(p) for p in P('inputs').glob('*/triposg.json')]
    scenes=[get(P('scenes')/(s+'.json')) for s in m['scenes'] if (P('scenes')/(s+'.json')).exists()]
    if sg:
        vals=[x['seconds'] for x in sg]
        lines+=[f"成功写出 TripoSG 网格的 {len(vals)} 条候选，模型就绪后平均生成和写网格 {np.mean(vals):.2f} 秒。首次调用一列含冷启动。"]
    if scenes:lines+=[f"DA3 每场景平均 {np.mean([x['da3_s'] for x in scenes]):.2f} 秒，SAM 和候选特征平均 {np.mean([x['sam_s'] for x in scenes]):.2f} 秒。"]
    infra=[t for t in tasks if t['retries'] or t['status']=='INFRA_ERROR']
    lines+=['','### 资源与异常','']
    res=list(csv.DictReader(open('resource_usage.csv')))
    def values(k):return [float(i[k]) for i in res if float(i[k])>=0]
    lines+=[f"资源表共有 {len(res)} 次采样。整卡显存最高 {max(values('gpu_used_mib')):.0f} MiB，整卡利用率均值 {np.mean(values('gpu_util_pct')):.1f}%，峰值 {max(values('gpu_util_pct')):.0f}%。容器 CPU 峰值 {max(values('cpu_cores')):.2f} 核，RSS 加共享内存最高 {max(values('ram_rss_shmem_gib')):.2f} GiB，含文件缓存的计费峰值 {max(values('ram_charged_gib')):.2f} GiB。整卡和容器读数包含其他任务，约一秒采样一次，短时峰值可能未捕获。",'',
         f"基础设施重试 {sum(t['retries'] for t in tasks)} 次，最终仍属基础设施错误的原始任务 {sum(t['status']=='INFRA_ERROR' for t in tasks)} 个。判定结果与所有未匹配候选可在 [任务时间表](all_tasks.csv) 和 [逐事件记录](logs/events.jsonl) 复查。"]
    for t in infra:lines.append(f"- {t['track']} {t['task']} 结束状态 {t['status']}，重试 {t['retries']} 次。")
    P('performance.md').write_text('\n'.join(lines)+'\n')
    print('PASS',ok,'wall_s',wall,'tasks',len(tasks),'busiest',hot,by,'infra',infra)
if __name__=='__main__':main()
