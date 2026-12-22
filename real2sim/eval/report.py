"""Generate the final baseline report after the offline one-to-one score is frozen.
Never imported by the workers. Run from the experiment root with python -B -m real2sim.eval.report.
"""
import csv
import io
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from real2sim.eval.audit import STAGES, read, audit
from real2sim.eval.html_report import evidence

ZH_STAGE = {"L0":"检测与跟踪", "L1":"重建与碰撞", "L2":"物性与导出", "L3":"双引擎交互"}
ZH_REASON = {
    "detection_missed":"没有匹配到轨迹",
    "track_iou_below_0.50":"六帧平均掩码交并比低于 0.50",
    "container_missed":"漏识别开口容器",
    "container_false_positive":"把普通物体误判为开口容器",
    "coacd_timeout":"凸分解超过 180 秒",
    "coacd_invalid_output":"凸分解输出无效",
    "coacd_invalid_hulls":"凸包无效",
    "geometry_fragmented":"最大连通片不足总面数的 85%",
    "geometry_not_closed_positive_volume":"未得到闭合且体积合格的网格",
    "geometry_insufficient_color":"可观测颜色的顶点太少",
    "geometry_out_of_scale":"尺寸超出 5 至 600 毫米的范围",
    "geometry_invalid_ply":"保存网格后颜色或体积无效",
    "cavity_blocked":"开口或内部通道容不下三次投放",
    "cavity_no_floor":"未找到有效内底",
    "vlm_invalid_json":"模型回答不能解析为 JSON",
    "vlm_friction_range":"摩擦系数超出约束",
    "vlm_mass_range":"质量范围无效",
    "vlm_numeric_fields":"物性数值缺失或类型不对",
    "physics_effective_density":"有效密度超出范围",
    "asset_audit_failed":"资产独立加载或字段检查失败",
    "asset_export_failed":"资产导出失败",
    "pose_invalid_transform":"姿态变换无效",
    "pose_nonpositive_depth":"估计姿态的深度非正",
    "pose_too_few_points":"拟合姿态的点数不足",
    "scale_reference_invalid":"深度标尺有效样本不足",
    "displacement":"位移超过 10 毫米",
    "tilt":"倾角超过 5 度",
    "speed":"末速达到或超过 20 毫米每秒",
    "object_table_penetration":"物体穿桌超过 1 毫米",
    "penetration":"物体穿桌超过 1 毫米",
    "no_table_support_in_tail":"末段没有桌面支撑",
    "no_support":"未检测到桌面支撑",
    "no_fall":"没有观察到初始下落",
    "missed_rim":"方块未完整通过开口",
    "escaped_in_tail":"末段未持续留在容器内",
    "no_tail_retention":"末段未持续留在容器内",
    "no_contact":"末段没有方块与容器的接触冲量",
    "no_hull_force_in_tail":"末段没有方块与容器的接触力",
    "through_bottom":"方块穿过容器底部",
    "hull_penetration":"方块穿入碰撞体超过 1 毫米",
    "cube_table":"方块触桌",
    "table_touch":"方块触桌",
    "tipped":"容器倾倒",
}


def human(code):
    for engine, label in [("mujoco","MuJoCo"),("physx","PhysX")]:
        for kind, test in [("rest","静置"),("drop","落杯")]:
            prefix = f"{engine}_{kind}_"
            if code.startswith(prefix):
                return label+" "+test+"时"+ZH_REASON.get(code[len(prefix):],code[len(prefix):])
    return ZH_REASON.get(code,code)


def recommend(rows):
    counts = Counter(x["first_failure"] for x in rows if x["first_failure"] and
                     x[x["first_failure"]]=="FAIL")
    if not counts:
        return "没有足够的算法失败记录来确定修复优先级。"
    if counts.get("L0")==counts.get("L1")==counts.get("L3")==max(counts.values()) and counts["L0"]>0:
        return (f"L0、L1、L3 各淘汰 {counts['L0']} 件，并列。建议下一轮先做自动漏检恢复与跨帧掩码纠错。"
                "先利用其他视角补候选、核对同一物体的跨帧一致性，再选重建图。跟踪错误会影响后面的输入。"
                "是否能提高最终通过率仍须另测。本轮未实施自动修复。")
    stage, number = counts.most_common(1)[0]
    top = Counter(x["reason"] for x in rows if x["first_failure"]==stage
                  and x[stage]=="FAIL").most_common(1)[0][0]
    if stage=="L0":
        proposal = "自动补跟踪和掩码纠错，先检验能否找回漏掉的帧并减少跨物体错配"
    elif top.startswith(("container","cavity")):
        proposal = "容器开口和内腔的自动辨识与通道检查，优先利用多视角证据确认开口朝向"
    elif top.startswith("coacd"):
        proposal = "碰撞网格自动简化，重点检查复杂度和分解耗时"
    elif stage=="L1":
        proposal = "重建网格质量诊断与自动修复，优先处理破面和断裂"
    elif stage=="L2":
        proposal = "物性预测的一致性检查和异常定位，先核对质量、体积和量纲"
    else:
        proposal = "自动选择稳固支撑面，结合重心投影和实际接触点检查初始摆放"
    return f"建议下一轮先做{proposal}。{stage} 有 {number} 件首次未过，是本批算法失败最多的一层。本轮没有实施修复。"


def safe_write(path, text):
    dst = Path(path)
    tmp = dst.with_suffix(dst.suffix+".part")
    tmp.write_text(text, encoding="utf8", newline="")
    tmp.replace(dst)


def get_record(d,fn):
    if d and (d/fn).is_file():
        return read(d/fn)
    return {}


def row_data(r):
    # Rejected tracks are evidence for detection quality only, never attributed
    # as geometry or mass of the locked object.
    n = r["name"]
    d = Path("objects")/n if n and r["L0"]=="PASS" else None
    g = get_record(d,"geometry.json") or get_record(d,"geometry_pre.json")
    p = get_record(d,"physics.json") if r["L1"]=="PASS" else {}
    x = get_record(d,"audit.json") if r["L1"]=="PASS" else {}
    cav = g.get("cavity") or {}
    accepted = all(r[s]=="PASS" for s in STAGES)
    output = {k:r[k] for k in ["id","scene","name","iou","expected_container",*STAGES,
                               "first_failure","reason","processing_s","queue_s"]}
    adj = g.get("support_adjustment",{})
    output.update(accepted=accepted, predicted_container=g.get("is_container"),
                  support_adjust_status=adj.get("status","not_reached"),
                  support_adjust_deg=adj.get("support_adjust_deg"),
                  dimensions_m=g.get("dimensions_m"), volume_m3=g.get("volume_m3"),
                  coacd_hulls=g.get("hull_count"), coacd_s=g.get("coacd_s"),
                  opening_radius_m=cav.get("radius_m"),rim_z_m=cav.get("rim_z_m"),
                  floor_z_m=cav.get("floor_z_m"), material=p.get("material"),
                  mass_kg=p.get("mass_kg"),relative_mass_vs_L2_median=None,
                  effective_density_kg_m3=p.get("effective_density_kg_m3"),
                  mass_range_kg=p.get("mass_range_kg"),mu_static=p.get("mu_static"),
                  mu_dynamic=p.get("mu_dynamic"),restitution=p.get("restitution"),
                  center_of_mass_m=p.get("com_m"),inertia_kg_m2=p.get("inertia_tensor_kg_m2"),
                  principal_kg_m2=p.get("principal_kg_m2"),principal_axes_wxyz=p.get("axes_wxyz"),
                  audit_pass=x.get("pass"))
    for engine,fn in [("mujoco","tests.json"),("physx","physx.json")]:
        test = get_record(d,fn) if r["L2"]=="PASS" else {}
        rest = test.get("rest",{})
        output[engine+"_pass"] = test.get("pass")
        output[engine+"_rest"] = rest.get("pass")
        for field in ("max_displacement_m","max_tilt_deg","final_speed_m_s","min_z_m"):
            output[engine+"_"+field] = rest.get(field)
        if test.get("drop_success") is not None:
            drops = str(test["drop_success"])+"/3"
        elif r["expected_container"]:
            drops = "NOT_TESTED"
        else:
            drops = "N/A"
        output[engine+"_drops"] = drops
        output[engine+"_reason"] = test.get("reason","")
    for ext in ("usd","xml"):
        output[ext] = (d/(n+"."+ext)).as_posix() if r["L2"]=="PASS" else None
    output["track_status"] = (d/"status.json").as_posix() if d else None
    return output


def csv_text(rows):
    f = io.StringIO(newline="")
    w = csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader()
    for row in rows:
        w.writerow({k:json.dumps(v,ensure_ascii=False,allow_nan=False) if isinstance(v,(list,dict))
                    else v for k,v in row.items()})
    return f.getvalue()


def summary(rows,median,check):
    total = len(rows)
    success = sum(x["accepted"] for x in rows)
    failures = Counter((r["first_failure"],r["reason"]) for r in rows if r["first_failure"]
                       and r[r["first_failure"]]=="FAIL")
    infra = [r for r in rows if "INFRA_ERROR" in [r[s] for s in STAGES]]
    containers = [x for x in rows if x["expected_container"]]
    tested = [x for x in containers if x["mujoco_drops"]!="NOT_TESTED" and x["physx_drops"]!="NOT_TESTED"]
    lines = [
        "# 从公开视频到可交互物体",
        "",
        f"**全自动首次通过 {success}/{total}（{success/total:.1%}）。** 分母包含全部锁定目标，其中 {len(infra)} 件首次中止于基础设施异常。盲生成的候选轨迹数量不作为分母。",
        "",
        "[逐件证据](evidence.html) · [完整数据](results.csv) · [独立核对](independent_audit.json) · [锁定清单](dev_set_manifest.json) · [配置](run_config.json)",
        "",
        "## 在哪一步停下",
        "",
        "|阶段|进入|通过|首次失败|基础设施错误|上游未过|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for s in STAGES:
        c = Counter(r[s] for r in rows)
        lines.append(f"|{s} {ZH_STAGE[s]}|{total-c['SKIPPED_UPSTREAM_FAILURE']}|{c['PASS']}|{c['FAIL']}|{c['INFRA_ERROR']}|{c['SKIPPED_UPSTREAM_FAILURE']}|")
    lines.extend(["","### 最常见的首次失败","","每件只归到第一次失败。基础设施错误单列。",""])
    ranked = failures.most_common()
    if ranked:
        lines+=["下列原始原因码按引擎分开，保留第三名并列项。两个引擎都有失败时按固定顺序先取 MuJoCo，再取 PhysX，每个引擎取首个未通过的检查。",""]
        for (s,code),num in ranked:
            rank=1+sum(n>num for _,n in ranked)
            if rank<=3:
                lines.append(f"- 第 {rank} 名　{s} {human(code)}，共 {num} 件。")
        tilt=sum(n for (_,code),n in ranked if code.endswith('_rest_tilt'))
        shape=sum(n for (_,code),n in ranked if code in ('geometry_fragmented','geometry_not_closed_positive_volume'))
        low=sum(n for (_,code),n in ranked if code=='track_iou_below_0.50')
        lines.extend(["",f"按同类问题合并，六帧匹配不达标 {low} 件，静置倾角超限 {tilt} 件，网格碎裂或没有形成合格闭合体 {shape} 件。每件仍然只算一次。",""])
    if not failures:
        lines.append("未记录算法或验收失败。")
    if infra:
        lines.extend(["", "基础设施异常记录", ""])
        for r in infra:
            lines.append(f"- 目标 {r['id']:02d} 在 {r['first_failure']} 中断，原因为 `{r['reason']}`。")
    lines.extend(["",recommend(rows),"","## 容器与静置","",
        f"锁定了 {len(containers)} 件开口容器，其中 {len(tested)} 件在两个引擎都完成了三次投放，{sum(x['accepted'] for x in containers)} 件通过全部验收。未进入投放的容器仍计入总分母。",
        "",
        "每次重新建场，物体自由运动 2 秒。静置按全程最大位移 10 毫米、倾角 5 度、穿桌 1 毫米和末速小于 20 毫米每秒验收，并检查桌面支撑。方块边长 20 毫米、质量 8 克，底面从口沿上方 50 毫米释放，横向偏移为 0、−10、+10 毫米。末尾 0.5 秒内八个角点须持续在内，并有实际接触。两套引擎均须 3 次全过。", "",
        "## 逐件结果","",
        "括号中的 IoU 为六帧可见掩码平均交并比。缺帧记零。低于 0.50 的候选不能视为对应目标。静置列和投放列均按 MuJoCo、PhysX 排列。空白表示无可归属的结果。", "",
        "|目标|场景|候选轨迹（IoU）|首败或通过|尺寸 mm|估计质量 g|静置|投放|",
        "|---|---|---|---|---|---:|---|---|"])
    def yn(flag):
        return "过" if flag is True else "未过" if flag is False else "—"
    for r in rows:
        label = f"{r['id']:02d}" + (" · 容器" if r["expected_container"] else "")
        track = f"`{r['name']}`（{r['iou']:.3f}）" if r["name"] else "—"
        verdict = "通过" if r["accepted"] else r["first_failure"]+" "+human(r["reason"]).replace("|","/")
        dim = " × ".join(f"{x*1e3:.1f}" for x in (r["dimensions_m"] or []))
        mass = f"{r['mass_kg']*1e3:.3g}" if r["L2"]=="PASS" else ""
        rest = " / ".join(yn(r[e+"_rest"]) for e in ("mujoco","physx"))
        drops = " · ".join(r[e+"_drops"].replace("NOT_TESTED","未测") for e in ("mujoco","physx")) if r["expected_container"] else "—"
        lines.append(f"|[{label}](evidence.html#t{r['id']:02d})|{r['scene']}|{track}|{verdict}|{dim}|{mass}|{rest}|{drops}|")
    ref = f"相对质量统一除以 L2 通过样本的预测质量中位数 {median:.6g} 千克。" if median else "没有通过 L2 的样本，未计算相对质量。"
    provenance = check.get("provenance",{})
    if provenance:
        lines.extend(["","## 生成与计分","",
            f"实际处理了 {provenance['anonymous_tracks']} 条匿名候选轨迹。审核核对了 {provenance['files_hashed']} 个文件的摘要、{provenance['operations']} 个任务的执行记录和 {provenance['infrastructure_retries']} 次基础设施重试。匿名候选按场景封存后进行一次独立评分。"])
    lines.extend(["","## 读数边界","",
        "- 米制尺度来自每个场景首帧稀疏传感器深度与 DA3 深度的比值。姿态与尺寸均为估计值。分割评分只在本场景生成结束后作用于验收，未对真实形状或姿态精度打分。",
        "- 质量、材质与摩擦来自本地模型的一次估计。重心和惯量采用均匀密度假设。恢复系数 0.05 是固定默认值。"+ref,
        "- 计分按同场景一对一最大总 IoU 匹配。逐件表以评分结果为准。未通过身份或容器校验的盲生成候选可能有下游文件，不能算作对应目标的成功资产。",
        "- 通过意味着本组导出及交互验收通过，未验证真实重量、接触参数、机器人抓取或新场景泛化。", "",
        "## 独立审核","",
        f"独立复核覆盖 {check['verified']}/{total} 件。"+("分配、分层状态与可用证据一致。" if check["audit_ok"] else "**发现不一致，请查看 independent_audit.json。**"),
        "重新核对锁定掩码及归属。对进入相应阶段的结果核对单次凸分解、单次模型输出、四面体质量积分和导出摘要，依据原始位姿与接触记录复算双引擎判定。接触力与冲量直接来自引擎日志。", "",
        Path("performance.md").read_text(encoding="utf-8-sig").strip(),""])
    lines.extend(["", "### 通过资产的质量估计", ""])
    for mass,count in Counter(round(r["mass_kg"]*1000,5) for r in rows if r["accepted"]).most_common():
        ids="、".join(f"{r['id']:02d}" for r in rows if r["accepted"] and round(r["mass_kg"]*1000,5)==mass)
        lines.append(f"- 编号 {ids} 的模型估计质量为 {mass:g} 克。")
    lines.extend(["","相同质量值可能反映模型先验。本批只验证了有效密度范围、惯量一致性和规定的仿真行为。没有使用实物称重来验证这些数值。"])
    moved = [r for r in rows if r["support_adjust_status"]=="adjusted"]
    px = [r for r in rows if r["physx_pass"] is not None]
    px_ok = sum(r["physx_pass"] is True for r in px)
    rate = f"{px_ok/len(px):.1%}" if px else "无实测"
    lines.extend(["","## 刚体姿态调整与独立 PhysX 结果","",
        "MuJoCo 预沉降与 MuJoCo 静置使用相同引擎和碰撞几何。独立物理验证采用 PhysX，最终验收要求两引擎均通过。大角度可能反映重建姿态或几何误差，未验证与实物姿态一致。",
        f"PhysX 实测通过 {px_ok}/{len(px)}（{rate}），全队列 {px_ok}/{total}（{px_ok/total:.1%}）。",
        f"通过 L0 且实际调整的目标共 {len(moved)} 件。分组按实际施加的旋转角度计算。未到达调整环节的目标不计为零角度。","",
        "|角度|目标数|MuJoCo 通过|独立 PhysX 通过 / 实测|双引擎验收通过|",
        "|---|---:|---:|---:|---:|"])
    for name,group in [("0° < θ ≤ 15°",[r for r in moved if r["support_adjust_deg"]<=15]),
                       ("15° < θ ≤ 30°",[r for r in moved if r["support_adjust_deg"]>15]),
                       ("未施加旋转",[r for r in rows if r["support_adjust_deg"]==0.])]:
        mj = sum(r["mujoco_pass"] is True for r in group)
        ph = sum(r["physx_pass"] is True for r in group)
        tested_n = sum(r["physx_pass"] is not None for r in group)
        lines.append(f"|{name}|{len(group)}|{mj}|{ph}/{tested_n}|{sum(r['accepted'] for r in group)}|")
    lines.extend(["","|目标|调整状态|实际转角 °|PhysX 最大倾角 °|PhysX 最大位移 mm|双引擎验收|",
                  "|---|---|---:|---:|---:|---|"])
    def show(value,scale=1.):
        return "—" if value is None else f"{scale*value:.4f}"
    for r in rows:
        lines.append(f"|{r['id']:02d}|{r['support_adjust_status']}|{show(r['support_adjust_deg'])}|"
                     f"{show(r['physx_max_tilt_deg'])}|{show(r['physx_max_displacement_m'],1000.)}|"
                     f"{'通过' if r['accepted'] else '未通过'}|")
    lines.extend(["",f"额外核验的全部匿名几何记录共 {len(check.get('support_evidence',{}))} 份。原始网格、旋转和体积差见各自的 geometry.json 及独立审计。",""])
    return "\n".join(lines)


def main():
    scored = sorted(read("scored.json"),key=lambda x:x["id"])
    check = audit(scored)
    safe_write("independent_audit.json",json.dumps(check,ensure_ascii=False,indent=2,
               allow_nan=False,default=lambda x:x.tolist())+"\n")
    rows = [row_data(r) for r in scored]
    masses = [x["mass_kg"] for x in rows if x["L2"]=="PASS" and x["mass_kg"]]
    median = statistics.median(masses) if masses else None
    for r in rows:
        if r["L2"]=="PASS" and median and r["mass_kg"]:
            r["relative_mass_vs_L2_median"] = r["mass_kg"]/median
    safe_write("results.csv","\ufeff"+csv_text(rows))
    safe_write("SUMMARY.md",summary(rows,median,check))
    safe_write("evidence.html",evidence(rows,human,ZH_STAGE,check))
    print("verified",check["verified"],"accepted",check["accepted"],"audit_errors",check["errors"])
    return 0 if check["audit_ok"] else 1


if __name__=="__main__":
    sys.exit(main())
