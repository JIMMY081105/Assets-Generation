"""Offline evidence browser. No external files except relative links in this delivery."""
import html
import json
from pathlib import Path

import numpy as np
import trimesh

STYLE = """
:root{--ink:#142b39;--muted:#526b78;--paper:#f2f4f4;--line:#d7e0e3;--green:#04614b;--red:#9d3524;--blue:#15588f}
*{box-sizing:border-box}body{font:15px/1.6 system-ui,"Microsoft Yahei",sans-serif;margin:0;background:var(--paper);color:var(--ink);font-variant-numeric:tabular-nums}
main,header>div{margin:auto;max-width:1140px;padding:24px 30px}header{background:#102c3b;color:#f4fbfa}header p{margin:0;color:#cedde0}
nav,.status,.meta,.links,.row{display:flex;flex-wrap:wrap;align-items:center;gap:9px}nav{margin:1em 0}
header a{color:#9be6d6}a{color:var(--blue);text-underline-offset:.2em;text-decoration-thickness:1px}a:hover{color:#07877a}
h1,h2,h3,p,figure{margin:0}h1{font-size:clamp(28px,4vw,38px);letter-spacing:-.04em}
.eyebrow{font:600 12px/2 ui-monospace,monospace;letter-spacing:.13em;color:#84d6c5}
.top{display:flex;justify-content:space-between;align-items:center;gap:24px;flex-wrap:wrap;margin-bottom:8px}
.big{font-size:42px;line-height:1.1;font-weight:730;color:#9ce6d6}.muted,figcaption,.meta,small{font-size:13px;color:var(--muted)}
button{font:inherit;border:1px solid #b7c7ce;border-radius:4px;background:white;padding:5px 13px;cursor:pointer;color:var(--ink)}
button:hover,button[aria-pressed=true]{background:#16465f;color:#fff;border-color:#16465f}
article{background:white;box-shadow:0 1px 2px #16344512;border:1px solid var(--line);border-top:3px solid #bac9d0;border-radius:5px;margin:20px 0;padding:20px 24px;scroll-margin-top:15px}
article.ok{border-top-color:var(--green)}article:target{outline:3px solid #69b0d3}
h2{font-size:20px}h3{font-size:14px}article .row{justify-content:space-between}.status span{font-size:13px;background:#f0f3f4;color:#647881;border-radius:4px;padding:3px 8px}
.status .PASS,.passed{color:var(--green);background:#e2f5ee}.status .FAIL,.status .INFRA_ERROR,.failed{color:var(--red);background:#fff0e8}
.passed,.failed{font-weight:620;padding:2px 9px;border-radius:3px}.meta{margin:8px 0}figure{min-width:0}
.images{display:grid;grid-template-columns:170px minmax(0,1fr) 127px;gap:13px;margin:17px 0}
img{display:block;width:100%;height:127px;object-fit:contain;object-position:left;background:#eee}
figcaption{margin-top:3px}.links{margin-top:12px;gap:5px 15px;font-size:14px}.charts{display:grid;grid-template-columns:30% minmax(0,1fr);gap:16px;align-items:center}
svg{max-width:100%;height:150px;display:block;margin:auto}.charts>figure{border:1px solid var(--line);border-radius:4px;padding:9px}
td,th{padding:3px 10px 3px 0;text-align:right;font-size:13px}td:first-child,th:first-child{text-align:left}th{color:var(--muted);font-weight:500}
.bad{color:var(--red)}.good{color:var(--green)}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;margin-top:12px}tr{border-bottom:1px solid var(--line)}
code{font-size:13px;overflow-wrap:anywhere}details{margin-top:12px}summary{cursor:pointer;color:var(--blue);font-size:14px}
@media(max-width:740px){main,header>div{padding:15px}article{padding:14px}.charts{grid-template-columns:1fr}.images{grid-template-columns:1.34fr 1fr}.views{grid-row:2;grid-column:1/-1}.views img{height:auto}.status{gap:3px}.row{gap:6px}.meta{gap:4px 9px}.big{font-size:30px}}
@media print{nav,button{display:none}article{break-inside:avoid}body{font-size:12px}header{background:white;color:var(--ink)}}
"""
SCRIPT = """
const buttons=[...document.querySelectorAll('button')], items=[...document.querySelectorAll('article')];
function choose(f) {
  buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.key===f)));
  items.forEach(it=>it.hidden=!(f==='all'||it.dataset.tags.split(' ').includes(f)));
  document.querySelector('#counter').textContent='显示 '+items.filter(x=>!x.hidden).length+' 件';
}
buttons.forEach(b=>b.addEventListener('click',()=>choose(b.dataset.key)));
choose('all');
"""


def esc(x):
    return html.escape(str(x),quote=True)


def link(path,title):
    p = Path(path)
    return f'<a href="{esc(p.as_posix())}">{esc(title)}</a>' if p.is_file() else ""


def image(path,title,cls=""):
    if not path.is_file():
        return f'<figure class="{cls}"><figcaption>{esc(title)} · 无</figcaption></figure>'
    src = esc(path.as_posix())
    return (f'<figure class="{cls}"><a href="{src}"><img loading="lazy" src="{src}" alt="{esc(title)}"></a>'
            f'<figcaption>{esc(title)}</figcaption></figure>')


def section(d):
    mesh = trimesh.load(d/"visual.ply",force="mesh",process=False)
    g = json.loads((d/"geometry.json").read_text())
    y = (g.get("cavity") or {}).get("center_xy_m",[0,0])[1]
    hulls = [trimesh.load(f,force="mesh",process=False) for f in sorted((d/"hulls").glob("*.obj"))]
    center = mesh.bounds.mean(axis=0)[[0,2]]
    factor = min(230/mesh.extents[0],125/mesh.extents[2])
    def path(m,color,stroke):
        lines = trimesh.intersections.mesh_plane(m,[0,1,0],[0,y,0])
        if not len(lines):
            return ""
        pts = (lines[:,:,[0,2]]-center)*np.array([factor,-factor])+[130,72]
        coords = "".join(f"M{x:.2f} {z:.2f}L{u:.2f} {w:.2f}" for ((x,z),(u,w)) in pts)
        return f'<path d="{coords}" stroke="{color}" stroke-width="{stroke}" fill="none"/>'
    body = path(trimesh.util.concatenate(hulls),"#bc642f",.95)+path(mesh,"#195683",1.7)
    return ('<figure><svg viewBox="0 0 260 150" role="img" aria-label="外观和凸包剖面">'+body+
            '</svg><figcaption>纵剖面 · <b style="color:#195683">外观</b> / <b style="color:#ac5121">碰撞凸包</b></figcaption></figure>')


def curve(d):
    series = []
    for fn,color,title in [("rest.csv","#195683","MuJoCo"),("physx_rest.csv","#b65b24","PhysX")]:
        f = d/fn
        if not f.is_file():
            continue
        a = np.genfromtxt(f,delimiter=",",names=True,usecols=("time_s","tilt_deg"))
        if a.size<2 or not np.isfinite(a["tilt_deg"]).all():
            continue
        series.append((a,color,title))
    if not series:
        return ""
    ceiling = max(6., np.ceil(max(float(a["tilt_deg"].max()) for a,_,_ in series)))
    def pos(v):
        return 122 - 105*v/ceiling
    s = '<figure><svg viewBox="0 0 560 150" role="img" aria-label="静置倾角随时间变化">'
    s += '<g fill="#526b78" font-size="12">'
    for val in [ceiling,0]:
        h = pos(val)
        s += f'<path d="M44 {h}H541" stroke="#d8e1e3"/><text x="39" y="{h+4}" text-anchor="end">{val:g}°</text>'
    for second in range(3):
        x = 44+second*248.5
        s += f'<text x="{x}" y="141" text-anchor="middle">{second} s</text>'
    s += f'</g><path d="M44 {pos(5)}H541" stroke="#ab3c2d" stroke-dasharray="4 3" fill="none"/>'
    legend = []
    for a,color,title in series:
        # Keep each bin's maximum so short transient peaks remain visible.
        sep = np.array_split(np.arange(len(a)),min(800,len(a)))
        idx = [k[a["tilt_deg"][k].argmax()] for k in sep]
        pts = " ".join(f'{44+248.5*t:.2f},{pos(val):.2f}' for t,val in zip(a["time_s"][idx],a["tilt_deg"][idx]))
        s += f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>'
        legend.append(f'<b style="color:{color}">{title}</b>')
    return s+'</svg><figcaption>静置倾角 · '+" / ".join(legend)+' · 虚线为 5° 上限，按时间段取峰值</figcaption></figure>'


def card(r,human,stages):
    key = f"{r['id']:02d}"
    n = r["name"]
    i,d = Path("inputs")/n,Path("objects")/n
    container = "开口容器" if r["expected_container"] else "普通物体"
    tag = ("ok" if r["accepted"] else r["first_failure"])+(" container" if r["expected_container"] else "")
    s = f'<article id="t{key}" data-tags="{esc(tag)}" class="{esc(tag)}"><div class="row"><h2>目标 {key} · {container}</h2>'
    if r["accepted"]:
        s += '<span class="passed">首次通过</span>'
    else:
        s += f'<span class="failed">{esc(r["first_failure"])} · {esc(human(r["reason"]))}</span>'
    s += f'</div><div class="meta"><span>场景 {esc(r["scene"])}</span><code>{esc(n or "未匹配")}</code>'
    s += f'<span>六帧平均 IoU {r["iou"]:.3f}</span><span>处理 {r["processing_s"]:.1f} 秒</span><span>排队 {r["queue_s"]:.1f} 秒</span></div>'
    labels = {"PASS":"通过","FAIL":"失败","SKIPPED_UPSTREAM_FAILURE":"跳过","INFRA_ERROR":"基础设施异常"}
    s += '<div class="status">'+"".join(f'<span class="{esc(r[k])}">{k} {v} · {esc(labels.get(r[k],r[k]))}</span>' for k,v in stages.items())+'</div>'
    s += '<div class="images">'+image(Path("raw")/r["scene"]/"00.png","原始首帧")
    if n:
        s += image(i/"views.jpg","自动跟踪的多帧裁剪","views")+image(i/"crop.png","算法选中视角")
    s += '</div>'
    if r["L0"]!="PASS":
        s += '<p class="muted">没有合格匹配。若显示候选，图片仅用于排查错配，不代表目标本身。</p>'
    else:
        facts = []
        if r["dimensions_m"]:
            facts.append(" × ".join(f"{a*1000:.1f}" for a in r["dimensions_m"])+" mm")
        if r["coacd_hulls"]:
            facts.append(f'{r["coacd_hulls"]} 个凸包')
        if r["mass_kg"] and r["L2"]=="PASS":
            facts += [f'估计 {r["mass_kg"]*1000:.2f} g',f'有效密度 {r["effective_density_kg_m3"]:.1f} kg/m³',
                      f'滑动摩擦系数 {r["mu_dynamic"]:.3g}']
        if facts:
            s += '<div class="meta">'+" · ".join(facts)+'</div>'
        panels = []
        if (d/"geometry.json").is_file() and r["coacd_hulls"]:
            panels.append(section(d))
        if r["L2"]=="PASS":
            panels.append(curve(d))
        if panels:
            s += '<div class="charts">'+"".join(panels)+'</div>'
        if r["L2"]=="PASS":
            s += '<div class="scroll"><table><tr><th>引擎</th><th>静置</th><th>最大位移 mm</th><th>最大倾角 °</th><th>末速 mm/s</th><th>投放</th></tr>'
            for e,title in [("mujoco","MuJoCo"),("physx","PhysX")]:
                def num(k,mul=1):
                    v = r[e+"_"+k]
                    return "—" if v is None else f"{v*mul:.3g}"
                flag = {True:"通过",False:"失败",None:"未测"}[r[e+"_rest"]]
                drops = r[e+"_drops"].replace("NOT_TESTED","未测").replace("N/A","—")
                s += f'<tr><td>{title}</td><td>{flag}</td><td>{num("max_displacement_m",1000)}</td><td>{num("max_tilt_deg")}</td><td>{num("final_speed_m_s",1000)}</td><td>{drops}</td></tr>'
            s += '</table></div>'
    files = [(Path("targets")/key/"status.json","逐层结论"),
             (Path("targets")/key/"score.log","评分日志"),
             (Path("scores")/(r["scene"]+".json"),"匹配矩阵"),
             (Path("scoring_only")/(key+".npz"),"评分掩码")]
    if n:
        files += [(i/"l0.json","自动选帧"),(i/"masks.npz","预测掩码"),(d/"status.json","轨迹状态")]
    if r["L0"]=="PASS":
        files += [(i/"triposg.glb","生成网格"),(i/"pose.json","姿态"),(d/"geometry.json","几何"),
                  (d/"geometry_error.json","几何异常"),(d/"coacd_01.log","凸分解"),(d/"vlm.json","模型原答"),
                  (d/"physics.json","物性"),(d/"audit.json","加载审核"),(d/"tests.json","MuJoCo"),(d/"physx.json","PhysX")]
    if r["accepted"]:
        files += [(d/(n+".usd"),"USD 资产"),(d/(n+".xml"),"XML 资产")]
    s += '<div class="links">'+"".join(link(p,t) for p,t in files)+'</div>'
    if n:
        extra = sorted({*d.glob("*.log"), *d.glob("*.csv"), *(d/"logs").glob("*.log"), *Path("logs").glob(n+"*.log")})
        if extra:
            s += '<details><summary>查看轨迹日志和逐步采样</summary><div class="links">'+"".join(link(p,p.name) for p in extra)+'</div></details>'
    return s+'</article>'


def evidence(rows,human,stages,check):
    passed = sum(r["accepted"] for r in rows)
    s = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Real2Sim 首次通过证据</title><style>'+STYLE+'</style></head><body>'
    s += '<header><div><div class="top"><div><div class="eyebrow">REAL2SIM / YCB-VIDEO / A100</div><h1>全自动首次通过证据</h1></div>'
    s += f'<div class="big">{passed} / {len(rows)}<div class="eyebrow">首次通过 · {passed/len(rows):.1%}</div></div></div>'
    s += '<p>从盲检测到双引擎交互，每个目标保留第一次结果。点击图片可查看原图。</p><nav>'
    s += "".join(link(p,t) for p,t in [("SUMMARY.md","中文总结"),("scores/masks.html","逐帧掩码对比"),("results.csv","逐件记录"),("pipeline_timing.csv","流水线计时"),
                  ("failure_breakdown.csv","失败统计"),("resource_usage.csv","资源采样"),("independent_audit.json","独立审核"),("run_config.json","实验配置")])
    s += '</nav></div></header><main><h3>按首次结果筛选</h3><nav>'
    tags = [("all","全部",len(rows)),("ok","通过",passed)]
    tags.extend((stage,stage+" 首败",sum(r["first_failure"]==stage for r in rows)) for stage in stages)
    tags += [("container","容器",sum(r["expected_container"] for r in rows))]
    s += "".join(f'<button data-key="{k}" aria-pressed="false">{label} {count}</button>' for k,label,count in tags)
    s += '<small id="counter" aria-live="polite"></small></nav>'
    s += '<p class="muted">六帧平均掩码交并比须达到 0.50，缺帧按零计算。上游失败后下游记跳过。只为全部通过的目标提供资产链接。</p>'
    if not check["audit_ok"]:
        s += '<p class="bad">独立审核发现不一致，详见审核记录。</p>'
    s += "".join(card(r,human,stages) for r in rows)
    return s+'</main><script>'+SCRIPT+'</script></body></html>'
