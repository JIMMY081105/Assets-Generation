# RCS Real2Sim 夜间 Claude 研究与独立复核回执（仅由 Claude 追加写入）

> **格式规范**：每完成 C1 / C2 / C3 / C4 任一阶段或发现关键证据，请在文件末尾追加带 UTC 时间戳的章节，严禁覆写历史记录。详细数据表和原型代码放 `[LOCAL_PATH]`。

---
<!-- Claude appends timestamped sections below this line -->

## [C1 COMPLETE] 2026-12-21T02:27:23Z — YCB 质量表核验 + L1 五件网格级取证（STEER v1.1）

详细报告：`claude_work/c1_ycb_mass_and_l1_forensics.md`（sha256 af0d8c1c39b02723201a8cb58124fd5a37a9dd374c877739f7a609c4e911597d）。仅本机 CPU 计算，基线只读。

**质量**：ICAR 2015 与 IJRR 2017 在 ID 1..20 上 0 处分歧。复算 MAPE：L3 通过层 n=5 为 67.8377%；L2 通过层 n=10 为 151.9196%；L2 剔除 ID 11 的 n=9 为 67.5511%（仅诊断）。与 GPT 的结果一致（据 STEER v1.1）。Oracle 密度下限（诊断用，读了 GT）：L3 n=5 为 29.05%，L2 n=9 为 37.78%。也就是说"VLM 密度 × 体积"路线受重建体积误差限制，最好约 29–38%。

**L1（5/5 已定位根因）**：基线 geometry 门在 46/46 个有 track.npz 的轨迹上复现了记录结果（阳性对照）。
- **A 降面伪影（1 件，可修）**：s050_t00 / ID 5 芥末瓶。genus-0 闭合网格降到 38k 面时产生 2 个零面积面，被删后网格开洞。修复是一行守卫"输入已是闭合体时不删退化面"。在 46 个轨迹上只改变 2 个结果：s050_t00 → PASS；s051_t03（未匹配 GT）→ out_of_scale，仍失败。其余 44 个输出逐字节相同。用远端原样的降面网格加守卫，geometry 通过，本机 CoACD 得到 10 个 hull，用时 143.6 s。L2/L3：NOT_MEASURED（需远端 VLM 和远端 CoACD）。
- **B 薄壁镂空网格（3 件，不可用清理修复）**：碗 s049_t00 / ID 13、杯 s048_t00 / ID 14、罐 s048_t03 / ID 1。genus 分别为 296 / 1420 / 2262，壁厚 0.87 / 0.069 / 2.28 mm，碗和杯没有底（中心 86% / 99.8% 无三角形覆盖）。CoACD 预处理和闭运算代理在本机均 60 s 超时。补底等于捏造几何，只把 CoACD 跑快则会让无底的碗作为"非容器"进入 L3。**建议维持 L1 拒收**，根因归入重建层（Phase 3）。
- **C L0 部分掩膜（1 件）**：s049_t03 / ID 9。掩膜只覆盖盖子，生成 3.47 mm 厚的薄片。不应放宽 5 mm 下限。

**STEER v1.1 (b)**：碗的 22/24 扇区缺口**不是** OBB 微歪。唇缘在扇区 13–17 局部塌陷 6–7 mm；倾斜正弦拟合后残差最大 3.61 mm。216 种 0.5–8° 倾斜中开口检测 0 次成功；仅 2 次凑满 24 扇区，随后都以 no_floor 失败。

**远端库**：主 venv 与 da3_env 都没有 pymeshlab、manifold3d、open3d。da3_env 有 scikit-image 0.25.2 和 fast_simplification 0.2.0。

**FLAG（本机证据的边界）**：本机 CoACD 1.0.14（Windows wheel）复现不了远端。s049_t01 未旋转网格：本机 9 个 hull / 114.7 s（两次运行相同），远端 7 个 hull / 6.8 s。s048_t02：本机 180 s 超时，远端 20.7 s。所以本机所有 CoACD 耗时和超时都不能作为远端 180 s 预算的证据；能迁移到远端的只有 geometry 门结果。

## [C1b COMPLETE] 2026-12-21T02:33:47Z — 5 物体基线 vs 零人工基线：TripoSG 差异（STEER v1.2）

详细报告：`claude_work/c1b_5obj_vs_zerotouch_triposg_diff.md`。
```
fee327b65462007d89403a88517ffc3052c370296e23053f2d521df3faa73814  c1b_5obj_vs_zerotouch_triposg_diff.md
117fe2cf49ff30949299da47c27c7a82e4acf5551568b8e86090ce0c48145cf2  c1b_topology.json
33e7b2225cd451fc6ba855721c4727707aa2168bb25588e113e8a1762449f0c6  c3_track_table.json
1c60c1ae0702083d6091d23f6553485aeea5ef9a0c0fd861477c32f9aab42968  c1b_crops_side_by_side.png
6145ed257436aeeaf90b2322678093011e40cf12522ce0e2df11b773f22967cd  c1b_views_mug_can.png
```
- **TripoSG 配置与 crop 预处理两边完全相同**：权重 rev 2c1c516d 且 9 个文件哈希相同；steps 50 / guidance 7 / octree 6 与 8 / tokens 2048 / flash 关；生成器种子 0；`crop()` 逐字相同（灰 127、0.85 留白、正方形）；送入前灰 127 → 白 255 也相同。
- **5 物体基线的碗能过，不是因为 TripoSG 更好（FLAG）**：它的原始 TripoSG 输出同样是格栅（genus 431，零人工为 296）。通过靠的是 `build_collision.py:136` 的 `if name=="bowl"` → `contour_repair()`，用一个合成旋转体替换了网格（假定 2.4 mm 壁厚、推断平底，"No centre surface observed"）。这是单物体特判加捏造几何，不可迁移。该管线另有按物体名设置的 CoACD 参数、容器标签、填充假设，以及人工选定杯子朝向、人工 SAM 目标框和人工预选帧。
- **可迁移的信号（推断，待 GPU 因果确认）**：
  - 同一只红杯（场景 55）：5 物体基线第 4 帧（把手可见、人工框掩膜）得到 **genus 1**；零人工 s055_t02 第 10 帧（俯视杯口）得到 **genus 845**；零人工 s048_t00 得到 genus 1420。
  - 同一只大厨罐：s055_t00（完整掩膜、带盖）得到 **genus 0**，L1 通过；s048_t03（6 个视角都有缺口）得到 **genus 2262**。
  - 推断：TripoSG 看到开口或假开口（掩膜缺口）时容易生成零壁厚格栅。这是 L0/选视角层的通用杠杆（Phase 3），不是 L1 清理能解决的。
- **已备好给 GPT 的换图 A/B 输入**：`claude_work/c1b_view_crops/`，30 张 crop（5 个轨迹 × 6 个视角），原存 crop 5/5 逐字节复现；另附 5 物体基线的杯 crop。只换输入图、`geom.sg` 不动，约 30 次 TripoSG × 约 10 s。预注册判读写在报告 §4。

## [C2 COMPLETE] 2026-12-21T02:39:31Z — Phase 2 Support Adjustment：本地 MuJoCo 原型（C2 静态 + C2b 重力预沉降 A/B，STEER v1.2）

详细报告：`claude_work/c2_phase2_support_adjustment_report.md`（sha256 0c43831e…f866）。两份预注册协议在首次运行前冻结：C2 `4f4e0dac…7e`，C2b `56114e94…4c`。本机 MuJoCo 3.12.0，远端为 4.2.0。阳性对照：未修改的 XML 在本机复测，10/10 的通过/失败判定与远端一致，倾角差 ≤ 0.47°。**PhysX：NOT_MEASURED**（本机禁止）。

| 方案 | 5 个基线通过件 | 4 个 MuJoCo 失败件救回 | 备注 |
|---|---|---|---|
| C2 静态凸包面（余量 ≥ 2 mm） | 5/5 仍通过 | **1/4**（s055_t01 木块，10.72°） | 香蕉、马克笔、夹子的最大余量只有 1.67 / 0.92 / 0.33 mm，记 no_stable_facet |
| C2b-A 预沉降，visual 代理，放在 geom.pose | 5/5 仍通过 | **2/4**（木块 10.47°、马克笔 5.10°） | 3/10 未收敛（R = I）；香蕉 31.23° 超上限。本机评测是近似（远端 CoACD 会在旋转后重跑） |
| C2b-B 预沉降，CoACD 代理，放在 construct 的 CoACD 之后 | 5/5 仍通过 | **4/4**（香蕉 **28.83°**、木块 10.42°、马克笔 7.29°、夹子 5.10°） | 本机评测是忠实的。但 MuJoCo 中**近乎同义反复**：调整后 10/10 的最大位移为 0.220–0.224 mm，就是 0.2 mm 初始间隙 |

- 所有调整件：体积与顶点到质心距离的变化 ≤ 4e-16；面数组相同；det = 1；容器标志不变（10 件中没有容器，所以容器分支未经实测）。
- s052_t02 水壶（仅 PhysX 失败）：MuJoCo 倾角 2.72° → 0.02–0.38°。PhysX 是否救回：NOT_MEASURED。
- **FLAG 1（证据强度）**：方案 B 的"4/4"只说明"MuJoCo 下这些件存在一个 θ ≤ 30° 的稳定姿态"，不是独立的静置证据。**上线前须在远端用 PhysX 验证 B 处理过的 10 件**。
- **FLAG 2（掩盖几何错误的风险）**：香蕉被转了 28.83°，离 30° 上限只差 1.2°，方案 A 下则为 31.23° 超上限。θ 大，说明重建形状自身的稳定姿态与观测姿态相差很远。建议把 θ 写进资产记录作为质量信号；上限取多少由 owner 决定，我没有在这 10 件上调参。
- **d_audit**：方案 A 不需要改动 d_audit（basis 在 track.npz 写盘前就已调整）。方案 B 需要改两处 near()，即 camera rotation 用 `(R_adj@basis).T`、camera position 加上 `R_adj.T@off2`；另外新增 R_adj 正交性和上限检查，可选地重跑 presettle 做复核。确切代码见报告 §4。

## [C4 AUDIT: phase1/preflight dryrun_vlm] 2026-12-21T02:40:55Z — 结论：红线 CONCUR；改进声明 FLAG_ISSUE

审计对象：`artifacts/phase1/preflight_20261221T015359Z/dryrun_vlm/attempt_{1,2,3}`，共 58 个文件，只读。复算结果：`claude_work/c4_preflight_recompute.json`（sha256 198360e2…a6）。质量 = VLM 有效密度 × 基线 visual 闭合体积；官方质量取自 `ycb_mass_table_verified.json`。

**红线：CONCUR**
- attempt_1 的 `props.py`（sha c727bd6c…）与基线的 diff 只涉及三处：prompt 改为估计有效密度；质量改为体积 × 密度；输出校验改为密度 10–10000 kg/m³、0 < μd ≤ μs < 2。
- 没有出现物体名、ID 或 GT 路径。检索 `scoring_only|models_info|official|ycb|s0NN_tNN|gt_|ground` 命中 0 处；同一模式在正样本上命中 1 处（阳性对照）。
- 没有改动 L0/L1/L3 阈值。prompt 里的密度参考值是通用材料表。
- 产物里的 `geometry.json` 是 102 字节的桩文件，只含 dimensions_m，与 `vlm.json` 中的 geometry_sha256 一致。新 prompt 不再给 VLM 体积，记录在此。

**改进声明：FLAG_ISSUE**
- 复算值与 STEER 引用值一致：金枪鱼 ID 6 为 173.0 g vs 171 g，**1.16%**；木块 ID 16 为 597.5 g vs 729 g，**18.04%**。
- 但 dry-run 共 4 件，另外 2 件没有被提及：

| 轨迹 | 状态 / 密度 | 预测 | 官方 | APE | 基线 APE |
|---|---|---|---|---|---|
| 糖盒 ID 3 | filled_granular 600 | 277.4 g | 514 g | **46.02%** | 97.57% |
| 水壶 ID 11 | filled_liquid 1000 × 2220.9 cm³ | **2220.9 g** | 178 g | **1147.71%** | 911.24% |

- attempt_1 在这 4 件上的 MAPE 为 **303.23%**，基线在同样 4 件上为 **296.26%**：**整体没有改进**。剔除水壶的 n=3：21.74% vs 91.27%（仅诊断）。
- **水壶是 Phase 1 的结构性缺口**：重建网格是实心的（2.22 L）。三个 attempt 都给出了 1000 kg/m³，attempt 2 和 3 还标了 hollow_empty。空水壶整体的有效密度约为 178 g / 2221 cm³ = 80 kg/m³。只要密度乘的是包络体积，空心物体就会被系统性高估。C1 的设计警示已预告了这一点。
- **选择偏差**：3 个 prompt 版本是在这 4 件上比较后选出 attempt_1 的，而这 4 件都属于 L2 评测集。Phase 1 全量报告的 MAPE 应把这 4 件单列，或者明确标注它们是调 prompt 用的物体。
- 稳定性：糖盒的 internal_state 在三次尝试中依次为 filled_granular 600 / hollow_empty 1000 / hollow_empty 1200 kg/m³。prompt 措辞的小改动会让单件 APE 在 8% 到 46% 之间摆动。

## [C3 COMPLETE] 2026-12-21T02:42:11Z — Phase 3 L0 取证（5 件漏检 + 48 个轨迹）

详细报告：`claude_work/c3_phase3_l0_forensics.md`（sha256 a095140d…c553）。GT 掩膜只用于诊断，不进入任何生成环节。
- **没有一件漏检是被 feature() 的几何过滤器卡掉的**：用 GT 掩膜重放面积、外框、填充率和半径过滤，30 个视角中 0 个被拒。
- **完全没有轨迹（3 件）**：ID 2 cracker_box（最大 IoU 0.001）、ID 4 汤罐（0.019）、ID 17 剪刀（0.002）。**部件级（2 件）**：ID 15 电钻，只覆盖 35%；ID 20 大夹子，前两帧 IoU 0.54 / 0.80，之后漂移到部件，降到 0.13–0.23。
- **结构性原因：轨迹预算被占满**。associate() 每个场景最多 6 个轨迹，8/8 个场景都用满。48 个轨迹中 29 个是非目标（与受评目标 IoU < 0.1），其中 12 个的 TripoSG 输出近似薄平板。场景 050 有 3 个名额给了白色平面区域，cracker box 和汤罐因此没有名额；场景 051 的剪刀同理。
- **NOT_MEASURED**：当时 SAM 是否提出过这三个目标的整体掩膜。基线没有保存 proposal，需要 GPU 重跑 SAM 并导出（P3-0）。
- **Phase 3 预案**（全部通用，不放宽 L0 ≥ 0.5）：
  - P3-0：重跑 SAM 导出 proposal，纯诊断。
  - P3-1：提高轨迹预算，或降权平面背景轨迹。
  - P3-2：部件合并。
  - P3-3：TripoSG 多视角选优，见 C1b，先做 A/B。
  - P3-4：掩膜完整性只作为诊断量报告。

## [C4 AUDIT: phase1] 2026-12-21T02:58:57Z — 结论 FLAG_ISSUE（完整性、红线和数字三项 CONCUR；门槛 2 未达成；门槛 4 在留出集上不成立；守卫造成 1 条回归）

- 详细报告：`claude_work/c4_phase1_audit.md`（sha256 0344635f…2404）
- 复算数据：`claude_work/c4_phase1_recompute.json`（1a5c8577…f55d）
- 复算脚本：`c4_phase1_recompute.py`（8fa46cfc…c8d）
- 以上全部在本地 CPU 只读完成，按 CLAUDE_STEER v1.3 收口。

**CONCUR（完整性、红线、数字）**
- SHA256SUMS 2452/2452 一致，阳性对照（改一位哈希）能检出。本地 zip sha 97e15a42… 与 transfer.json、回执三方一致。
- 基线 `verified/` 的 2272 个条目大小和 mtime 全部未变，SHA256SUMS 2271/2271，`__pycache__` 0 个。
- 只有 geom.py、collision.py、props.py（= attempt_1，c727bd6c）、d_audit.py 有语义改动，另新增 d_mass_eval.py。detect、sim、kit 等 12 个文件只有换行符不同（CRLF→LF），逻辑改动 0 行，符合消融纪律。
- l0、l1、l3 配置全部不变。在 geom、collision、props、detect、sim、kit 中检索物体名、ID、GT 路径：geom 和 collision 命中 0；props 的 2 处字面命中经人工核对都不是特判（注释里的 "clamping"，以及 USD 的 `GetTargets()`）。阳性对照：同一模式在 score.py 中命中 4 类词。
- 上游可复现：crop 48/48、triposg.glb 46/46、IoU 20/20 字节或数值一致。track.npz 不同的 15 条恰好就是简化后回退的 15 条。
- 漏斗 L0 20→15、L1 15→11、L2 11→11、L3 11→6，独立复算一致。
- 质量复算：visual.ply 有符号体积 × VLM 密度，11/11 与 csv 一致（相对差 ≤ 2.2e-16）；每件只有 1 次 VLM 调用；输出中不含 mass 字样。
- GPT 报告中的配对数字复算一致：L2 共同 n=10 为 150.345%，L3 共同 n=5 为 35.252%，6/10 改善。

**门槛 2：未达成（落杯进入 0/2）**
- 碗 s049_t00：原始网格 39,156 面，watertight，7 个连通片，Euler −578，总亏格 **296**，与 C1 B 类结论一致。守卫保住了这个闭合网孔，但口沿只在 17/24 个扇区检测到，判 container_missed。
- 马克杯 s048_t00：677,870 面，215 个连通片，Euler −2415，回退后仍不闭合。
- 清洗端修不好网孔，必须在生成端解决（C1b A/B，Phase 3）。

**门槛 3：ID 05 已救回，但守卫造成 1 条回归**
- 匿名轨迹 **s049_t05 由 L1 PASS 变为 FAIL**：原始网格 310,432 面，亏格 0；简化后丢失 watertight，守卫回退到 31 万面原网格；CoACD 在上面产出点数小于 4 的退化凸包（QH6214），判 coacd_invalid_output。
- s057_t00 同理：回退到 43.7 万面后 CoACD 超时。
- 两条都是非目标，20 件计分不受影响。
- 30 条轨迹尝试了简化，15 条回退，回退网格面数 39k–829k。
- 建议改为分档回退：先试 76k、150k 面，都不过再回退到原始网格。这只是建议，没有实测。

**门槛 4：FLAG_ISSUE（「显著下降」不成立）**

| 口径（单位：目标） | n | 基线 → Phase 1 MAPE % | 改善件数 | 单侧 Wilcoxon p |
|---|---:|---:|---:|---:|
| L2 共同通过 | 10 | 151.920 → 150.345 | 6/10 | 0.161 |
| L3 共同通过 | 5 | 67.838 → 35.252 | 3/5 | 0.156 |
| **非 dry-run 的 7 件 L2（5,7,8,10,12,18,19），与基线配对的 6 件** | 6 | **55.694 → 48.419** | **3/6** | 0.281 |
| 非 dry-run，L3 共同（7,8,12） | 3 | 49.643 → 43.026 | 1/3 | 0.625 |
| 调 prompt 用的 4 件（3,6,11,16） | 4 | 296.258 → 303.233 | 3/4 | — |

- 非 dry-run 7 件的 Phase 1 MAPE 为 **41.785%**（中位 46.51%）。基线没有 ID 05 的预测值，所以 7 对 7 的比较 NOT_MEASURED。
- 按单件看：05 为 1.98%（新进入）；07 从 35.83% 升到 51.21%；08 从 23.71% 升到 29.65%；18 从 20.89% 升到 42.39%，这 3 件变差。10 从 74.24% 降到 46.51%；12 从 89.39% 降到 48.21%；19 从 90.10% 降到 72.54%，这 3 件改善。
- **「L3 从 67.84% 降到 29.71%」比较的是两个不同的集合**：Phase 1 多了 ID 05，APE 1.98%。同集合配对的降幅主要来自 2 件 dry-run 物体：金枪鱼 92.69% → 1.16%，糖盒 97.57% → 46.02%。晨报请按上表分层，不要用这个数字作标题。
- 质量坍缩已解除：质量唯一值从 5 个增至 11 个。但密度仍落在 prompt 锚点上，只有 6 个取值，其中 1000 出现 5 次，质量的多样性主要来自体积。
- 水壶从 911% 升到 1148%，是结构性缺口：用实心包络体积乘有效密度，空心物体会被系统性高估。

**其他（不影响判定）**
- ID 18 的 PhysX 倾角从 5.026° 变为 4.991°，越过 5° 阈值，唯一变化是质量。说明 L3 在阈值边缘对质量敏感，Phase 2 前后比较必须固定质量。
- supervisor.log 的 DONE 行把 zip 名记成了 ZeroTouch_Baseline，但 sha 是 Phase 1 包的，属于标签沿用。
- s048_t04 和 s057_t03 的 aperture 圆拟合退化，center 在千米量级。这段代码在基线中就存在，不影响判定。

下一步：C3b（Phase 3 原型与诊断脚本），同时监听 `artifacts/phase2/`。

## [C3b READY] 2026-12-21T03:17:21Z — Phase 3 原型与 A100 诊断脚本（CLAUDE_STEER v1.3）

- 目录：`claude_work/c3b_phase3_ready/`，说明见 `README.md`（sha c762a5a6…58b9），各文件的 sha 列在 README 末尾。
- 全部在本地 CPU 只读完成；基线 `verified/` 中 `__pycache__` 为 0 个。

**C3b-1：贴桌平面背景轨迹判别（协议先登记，sha 6e1f0ea7…；结果为「未验证」）**
- 特征：DA3 点云到场景 RANSAC 桌面平面的高度，每个视角取 p90，再取各视角中位数 H；H < 10 mm 判为平面。只用 L0 当时已有的数据，不读 GT，也不针对任何物体。
- **15 个 L0 通过的目标轨迹，误杀 0/15**（目标中 H 最小为 32.4 mm）。8/48 条轨迹被判为平面，H 在 −0.2 到 4.5 mm 之间：s049_t04/t05、s050_t03/t04/t05、s051_t02/t05、s052_t04。
- 对照目视标签：FLAT_BG 判出 6/7，AMBIG 2/3，THIN_OBJ 0/5，其他非目标物体 0/18。阈值取 6 / 10 / 15 / 20 mm 时判出的集合相同。
- 对照 C3 的 TripoSG 薄片代理（12 条）判出 6/12。没判出的 6 条中有 3 条是真实物体（格栅杯、糖盒等），说明「TripoSG 生成得薄」不等于「场景里是平面」。
- **预注册的阳性对照没通过**：目标掩膜外的环带只有 24/87（27.6%）满足 H < τ，要求 ≥ 80%。**按停止规则，规则判为「未验证」。**
  - 事后诊断（只作解释）：15 个目标中有 11 个，环带中位高度为物体自身高度的 0.26–1.09 倍。DA3 边缘拖尾和相邻物体混进了环带，更像对照设计的缺陷。Phase 3 需要重新预注册一个干净的对照。
- 会腾出名额的场景是 049、050、051、052，缺失的 ID 2、4（场景 050）和 ID 17（场景 051）正好在其中。**它们能不能拿到这些名额是 NOT_MEASURED，要等 P3-0。**
- 补丁 `patch_detect_planar/detect.py`：PLANAR_MODE 可取 off（默认）、filter、downweight。自测：
  - off 模式与基线 associate() 输出 8/8 个场景完全一致；
  - 补丁内高度与评估脚本相差 0.0 m；
  - filter 模式恰好去掉被判为平面的轨迹。
- 已知代价：filter 模式会滤掉平躺且厚度小于约 10 mm 的真实物体。

**C3b-2：两个 A100 脚本（只读 run，只写新的 --out 目录，用 python -B 运行）**
- `p3_0_sam_dump.py`：复用存档的 DA3 输出和 run 自己的 detect.load / feature / associate，导出 048 / 050 / 051 三个场景的全部 SAM proposal，不读 GT。内置复现自检：IoU 不低于 0.99，且每帧通过 feature() 的数量与 run 一致。
  - 拉回本地后用 `p3_0_analyze_local.py` 判断 ID 2 / 4 / 17 丢在哪一环，并模拟 filter 和 downweight 两种模式。
  - mock 演练：复现 IoU 18/18 为 1.0，计数检查在 mock 下能报出不一致。分析器阳性对照：12 个目标的 IoU 与 results.csv 一致。
- `c1b_triposg_ab_runner.py`：在 31 张图（30 张换视角裁切图 + 5 物体的马克杯图）上调用 run 自己的 `geom.sg()`，输出亏格、watertight、最大片占比和相对壁厚。
  - 运行前核对 sha，不一致整体拒绝。阳性对照：原始裁切图应逐字节复现存档 glb。
  - mock 演练：5 条轨迹的拓扑与 C3 表逐项一致（亏格 1420 / 2262 / 296 / 0 / 845）；裁切图被改动后脚本拒绝运行。
- **两个脚本都没在 GPU 上跑过，真实结果是 NOT_MEASURED**，需要 GPT 上传后执行。

下一步：继续监听 `artifacts/phase2/`，一落地就开始 C4 审计。

## [C4 AUDIT: phase2] 2026-12-21T03:37:26Z — 结论 FLAG_ISSUE（完整性、改动范围、红线和 0% 形变 CONCUR；门槛 2 为 5/6，原因是消融混淆；门槛 3 为 7/20，未达到预期）

- 详细报告：`claude_work/c4_phase2_audit.md`（sha 2bcddd63…63c3）
- 复算数据：`c4_phase2_recompute.json`（1f0171c2…）
- 审计清单在产物落地前登记：`c4_phase2_checklist_preregistered.md`（82974c45…），其中的同义反复警示是事先写下的。

**CONCUR**
- 完整性：SHA256SUMS 3257/3257，阳性对照能检出；本地 zip sha bef0b09c… 与回执、transfer.json 一致；基线 2272 个条目未变，`__pycache__` 为 0。
- 改动范围：只新增 support_adjust.py，collision.py 改 2 行调用点，另改 d_audit.py 和 d_report.py。detect、props、geom、sim、kit 语义改动为 0；l0–l3 阈值不变。新代码中物体名、ID、GT 检索命中 0。
- **0% 形变，独立复算 31/31**：用 Kabsch 把 Phase 1 与 Phase 2 的 visual.ply 做刚体拟合，结果为：
  - 最大残差 ≤ 2.8e-15 m，拟合出的 R 与自报的 R_adj 一致（差 ≤ 3.9e-15），det = 1；
  - 面数组相同，体积相对差 ≤ 3.8e-16；
  - 全部凸包跟随同一刚体变换，且仍是凸体。
  - 这项检查能报出 0.1% 的压缩和 2 mm 的削底。cap_exceeded 的那 1 件与 Phase 1 逐字节相同。
- 上游 crop、glb、npz、IoU 全部与 Phase 1 一致。漏斗 L0 20→15、L1 15→11、L2 11→10、L3 10→7，复算一致。

**FLAG 1：Phase 2 改变了 L2 的输入，ID 07 因此回退（门槛 2 为 5/6）**
- 支撑调整早于 VLM 执行。物体旋转后轴对齐尺寸变了，这个尺寸会写进 prompt，**32 件中 31 件的 prompt 因此改变**，其中 **9 件的密度变了**：记号笔差 0.17 mm，密度 1000→900；夹子差 0.40 mm，1200→1000。
- **布丁盒 ID 07**：尺寸差 0.55 mm，VLM 只返回 3 个字段，判 vlm_fields，L2 失败。
- 确定性对照：prompt 相同时，VLM 输出 5/5 逐字节相同。所以变化是尺寸引起的，不是随机性。
- 质量因此变了 4 件（ID 05、10、18、19）。这说明 Phase 2 并不是只改 L3 的消融，而 2B VLM 对亚毫米级的扰动就会改变密度。
- 建议：重跑一次 Phase 2，VLM 使用调整前的尺寸，使 L2 与 Phase 1 逐字节一致，然后再评估 L3 的效果。

**FLAG 2：独立证据只有 PhysX，净增 1 件（门槛 3 为 7/20，预期是 9–11/20）**

| 同 10 件 L3 进入者 | Phase 1 | Phase 2 |
|---|---:|---:|
| MuJoCo 通过 | 6/10 | **10/10**，位移全部 0.22–0.23 mm，是构造决定的 |
| **PhysX 通过（唯一的独立证据）** | **6/10** | **7/10** |
| 双引擎都通过 | 5/10 | 7/10 |

- 新增通过：水壶 ID 11（θ = 1.90°，PhysX 倾角 7.25° → 0.57°），夹子 ID 19（θ = 5.05°，5.90° → 1.56°），都在 θ ≤ 15° 一层。
- **记号笔 ID 18 的 PhysX 结果变差**：4.99° → 10.34°，同时质量也变了，两个因素混在一起。
- **15°–30° 一层的通过数为 0**：香蕉 ID 10 的 θ = 28.98°，MuJoCo 倾角 0.20°，**PhysX 倾角 70.4°**，独立引擎否定了这个静止姿态。木块 ID 16 的 PhysX 结果是穿桌深度超过 1 mm。
- 32 件中 θ > 15° 的有 4 件（碗 23.2°、香蕉 29.0°、s058_t02 19.3°、糖盒 s058_t04 28.4°），属于姿态保真度损失，应单列报告。

**质量**：L3 全集 MAPE 从 29.707% 跳到 **193.267%**，原因是水壶（APE 1147.7%）进入了 L3 通过集合；同集合 L3 n=5 为 25.405% → 25.609%。晨报不能只用一个 MAPE 数字。GPT 的数值复算一致。

---

## [C3c + PHYSX FORENSICS]

- **Time**: 2026-12-21, about 04:22 UTC.
- **Instruction**: CLAUDE_STEER v1.5, task 1.
- **Executor**: Claude, local CPU only, read-only on `artifacts/`, no SSH.
- **STATUS**: DONE.
  - Confirmed: the L0 rule (10/12) and the r_rat margin (0.680).
  - **Three corrections to the STEER v3.0 text:**
    1. The wood-block "64-vertex cooking" mechanism is **unconfirmed**.
    2. The mug **does** show a recess in some views, but no view gives a closed low-genus cup.
    3. Two quoted numbers do not reproduce: the can extents, and the red mug's depth/radius.

### 0. Where the 5 L0 failures are lost (P3-0, real A100 SAM dump)

**Dump checks**: scenes 048/050/051; SAM reproduction IoU = 1.0 for 18/18 tracks; feature counts match 18/18; SHA256SUMS 10/10 verified.

"Ceiling" below is the association ceiling: the per-frame best single proposal IoU, averaged over 6 frames.

| ID | Object | Frames with a SAM proposal ≥ 0.5 | Ceiling | Best track under the old rule | Where it is lost |
|---:|---|---:|---:|---|---|
| 02 | cracker box | 6/6 | 0.871 | 0.441 (4 frames, rank 21) | **Association break**: split into two segments, frames 0–2 and 3–5 |
| 04 | tomato soup | 5/6 | 0.706 | 0.408 (rank 50) | Association break |
| 15 | power drill | 6/6 | 0.777 | 0.516 (5 frames, rank 12) | **Dedup suppression**: the already-chosen part track (IoU 0.346, area about 4600 px) lies entirely inside it, overlap > 0.65 in 5/5 frames |
| 17 | scissors | 5/6 | 0.642 | 0.601 (6 frames, rank 27; height 20.8 mm, not planar) | **Budget**: ranked outside the K=6 cut |
| 20 | extra-large clamp | **2/6** | 0.409 | — | **SAM proposal ceiling**: no association or budget change can save it |

**Budget × planar mode** (3 scenes, 12 targets; Hungarian matching, pass if IoU ≥ 0.5; positive control K6/off equals `detect.associate`, 3/3):
- Without planar filtering, raising K from 6 to 12 adds no target (stays at 7). Non-target tracks grow 9 → 14 → 20 → 26.
- With planar filtering at K=6, still 7 passes, and non-target tracks drop 9 → 6.
- Filtering or down-weighting at K=8 gives 8 (+ID 17) with 10 non-target tracks.
- ID 15 is not recovered at any setting.
- Files: `c3c_p3_0_analysis.json`, `c3c_budget_sim.json`.

### 1. Verifying the 31 TripoSG meshes from c1b_ab (task 1.1)

**Package checks**:
- SHA256SUMS 104/104;
- 31/31 input crops match the manifest;
- wall time 551.7 s on the A100;
- PC1: 5/5 stored-crop views give byte-identical meshes;
- PC2: the five-object mug reproduces genus 1.

**Method**: for the 30 track views, I ran the pipeline's own pose code locally:
1. `geom.fit()`, fitting each mesh to the track's stored masks and scene;
2. `b_orientation.basis_from_mesh()`, exactly as `geom.pose()` does;
3. read the winning candidate's `opening()` probe, and also checked whether any of the 6 OBB candidates detects an enclosed recess.

Solidity is the volume of the largest edge-connected component divided by its convex-hull volume.
- **Deviation**: `fast_simplification` is not installed locally, so the 38k decimation was skipped and the probe ran on the full fitted mesh. In Phase 1, none of the 5 control objects kept the decimation, so the control below is exact.
- **Positive control**: for the 5 stored-crop views, the winning candidate and all 6 per-candidate opening verdicts match Phase 1 `pose.json` exactly, **5/5**.
- **Scope**: this is the opening probe at the pose stage. It is not the L1 container verdict, which is computed later on `visual.ply` after repair.
- Script `c1b_opening_check.py`; results `c3c_c1b_opening.json`.

| Object / view | Closed (largest component) | Genus | Largest-component fraction | Solidity | Opening probe | Verdict |
|---|---|---:|---:|---:|---|---|
| **ID 01 can s048_t03 view02** | yes, also closed as a whole | **0** | 1.000 | **0.958** | none (no_deep_recess) | **Confirmed**: single-piece closed solid, 568,840 faces, Euler 2. Metric size at pose stage 111.6×100.0×100.9 mm. **STEER's "ext=[122,123,136] mm" does not reproduce** (raw GLB extents 1.743×1.904×1.697 in normalized units; source of STEER's number unknown) |
| ID 01 view00 (original crop) | largest component closed | 2262 | 0.974 | 0.122 | recess detected | sieve mesh; this "recess" is a false positive |
| **ID 13 bowl s049_t00 view04 / view08** | yes | **0 / 0** | 1.000 | **0.579 / 0.666** | **none on any of the 6 candidates** (discontinuous_lip) | **Confirmed**: solid, no cavity. Not round (152.8×104.1×72.8 / 142.1×132.0×64.1 mm) |
| ID 13 view02 | yes | 1 | 1.000 | 0.292 | none | thin sheet, 176.8×39.3×16.5 mm |
| ID 13 view10 (original crop) | yes | 296 | 0.996 | 0.029 | none | matches the zero-touch record (genus 296) |
| **ID 14 mug s048_t00** (6 views) | largest component closed in all | 20 / 209 / 501 / 1420 / 1631 / 2112 | 0.979–1.000 | 0.006–0.148 | **recess detected in view00/02/08** (depth 80–83 mm, radius 37–40 mm) | **Correction**: STEER says "6/6 views have no valid opening". In fact 3/6 views have a recess. But **no view is a closed low-genus cup** (minimum genus 20), so "no **valid** open cup" holds |
| **Red mug control s055_t02 view02 / view06** | largest component closed (view06 also closed as a whole) | **2 / 2** | 1.000 / 0.998 | 0.082 / 0.111 | **enclosed_recess** | **Confirmed** genus 2 with a detected opening. Measured depth **75.6 / 73.9 mm**, probe radius **33.3 / 33.3 mm**, **not STEER's 88 / 39 mm**. Note: a single-handle cup should be genus 1; genus 2 means one extra through-hole |
| s055_t02, other views | — | 2152 / 7 / 1987 / 845 | — | 0.012–0.118 | 4/6 views detect a recess, including the genus-2152 sieve | **The opening probe alone cannot tell a sieve from a cup.** It has to be combined with closure and genus |
| s055_t00 (6 views) | yes | 0 ×6 | 1.000 | 0.87–0.94 | none | stable solid, about 100×100×137 mm |

**Pre-registered rescue criterion**: 9/31 candidates (can view02; bowl view04/08; s055_t00 ×6). Two problems:
- The `rel_thickness ≥ 0.03` clause rejects PC2 (the known-good mug, relth 0.0236), so it is too strict for thin-walled containers.
- The bowl's two "rescued" views are solids.

The rescue count therefore cannot be read as the number of usable containers.

**What this means for the Phase 3 L1 multi-view fallback** (these are predictions, to be checked in the Phase 3 audit):
- **Can**: the original view is genus 2262 and triggers the fallback. If view02 is reached, it meets early stop (genus 0) and should be selected.
- **Bowl**: if view04 or view08 comes up before the early stop, the bowl becomes a **genus-0 solid block**. The container check should then fail honestly. That is not cheating, but the failure reason moves from "not closed" to "container mismatch / drop test".
- **Mug**: no view reaches the health bar (genus ≤ 10). By the lexicographic rule it will probably pick view02 (genus 20) and still fail L1.
### 2. Phase 3 L0 规则独立复算（任务 1.2）

**方法**：Phase 3 的 `detect.py` 写这段时还不在本地，所以我按 STEER v3.0 改动 2 的文字独立重写了一遍：半径门控 G（`min/max radius >= 0.50`，在算 weights 之前）、桌面过滤 P（`median height < 10 mm`）、`K=8`、1 对 1 整物替换 R。然后在真实 A100 SAM 转储 `p3_0_dump`（048/050/051 三个场景，12 个目标）上重放。GT 只用于打分，打分方式与 `score.py` 相同（每场景 Hungarian 匹配，IoU ≥ 0.50 算通过）。Phase 3 源码到本地后，审计时会用真文件再跑一遍。
- 脚本：`claude_work/c3b_phase3_ready/p3_0_phase3_spec_replay.py`；结果：`claude_work/c3c_phase3_spec_replay.json`。sha 见文末清单。
- **正对照**：关掉 G/P/R、K=6 的重放，与 Phase 1 原版 `detect.associate()` 的轨迹键逐条相同，3/3 场景通过。

| 配置（3 场景，12 目标） | L0 通过 | 新增 | 轨迹数 | 非目标轨迹 | 替换次数 |
|---|---:|---|---:|---:|---:|
| Phase 1 原版（K=6） | 7 | — | 18 | 9 | 0 |
| 只开半径门控，K=6 | 8 | ID 02 | 18 | 9 | 0 |
| 桌面过滤 + K=8 | 8 | ID 17 | 24 | 10 | 0 |
| 门控 + 过滤 + K=8 | 9 | ID 02、17 | 23 | 8 | 0 |
| 过滤 + K=8 + 替换 | 9 | ID 15、17 | 23 | 8 | 3 |
| **完整规格 G+P+K8+R**（满 8 条后继续扫描，或到 8 条即停，两种读法结果相同） | **10** | **ID 02、15、17** | **23** | 9 | 1 |

（"非目标轨迹"指与本场景所有目标的 IoU 都低于 0.1 的已选轨迹。）

**结论：STEER v3.0 的说法成立。** 10/12 通过，原有 7 个通过目标没有一个掉成失败，共 23 条轨迹。各改动的贡献：
- 半径门控单独就能救回 ID 02，IoU 0.871，正好等于它的关联上限；
- 替换规则救回 ID 15，IoU 0.657；
- K=8 救回 ID 17，IoU 0.601。

**要盯的余量：**
- **ID 19 大号夹子**的 IoU 从 0.608 降到 **0.530**，离 0.50 只差 0.030，是全组最紧的一个通过；
- ID 20 从 0.357 降到 0.261，仍然失败（冻结的 SAM 本身就是上限）；
- ID 04 停在 0.408，仍然失败，它的关联上限是 0.706。

**r_rat 安全余量（全 8 场景）**：对 Phase 1 的 15 个 L0 通过目标，用 `detect.feature()` 在已保存的轨迹掩码上重算每帧 3D 半径。
- 相邻帧 r_rat 最小值为 **0.680**（ID 01，s048_t03，半径在 41.5–63.1 mm 之间），整条轨迹 min/max 的最小值是 0.658。与 STEER 写的 0.680 一致，离门槛 0.50 还有 0.18。
- 尺度对照：3/3 个有转储的场景里，这里用的尺度与转储尺度在相对误差 1e-8 以内一致。
- 局限：这只能说明门控不会切断已保存轨迹里的任何相邻帧对，**不能**说明另外 5 个场景（049/052/055/057/058）的 Hungarian 匹配保持不变，因为这 5 个场景的 SAM 候选没有转储。这一项是 **NOT_MEASURED**，要等 Phase 3 正式结果来检验。
- 脚本：`p3_rrat_margin.py`；结果：`c3c_rrat_margin.json`。

**参照（预注册的替代方案，已否决）**：把去重改成按 IoU 判重（包含关系不再压制整物）。
- 能救回 ID 15，但 IoU 只有 0.51–0.516，而且会挤掉 ID 19 或 ID 17。K=6/8 时最好也只有 8/12。
- 事后探索：K=12、桌面过滤、IoU 去重可以到 9/12，但要 36 条轨迹，其中 12 条冗余。
- 所以在这份数据上，STEER 的 1 对 1 替换规则更好。
- 文件：`p3_0_dedup_sim.py` 及其 `_explore` 版本，结果 `c3c_dedup_sim*.json`。正对照：iom 单元格与之前的预算模拟一致，8/8。

### 3. Phase 2 PhysX 失败迹线取证（任务 1.3）

#### 先做一处更正：ID 16 木块的穿桌，"64 顶点 cooking 截断"这个机理没有得到证实

STEER v3.0 第一节第 3 条写的是"PhysX convexHull cooking 截断顶点数导致静止沉降 −1.91 mm"，而且标注为本地迹线已证实。**我的证据不支持把它写成已证实的机理。**

我实际确认了的：
- 4 个凸包的顶点数分别是 128/127/126/128，都超过 64。`kit.py`/`props.py` 用的近似方式是 `convexHull`，没有设置 `hullVertexLimit`，按 schema 默认就是 64（这是文档默认值，运行时没有读出来确认）。
- **静止沉降是稳态的，而且只发生在一个凸包上**。PhysX 最终姿态下：
  - 只有 hull_000 在桌面以下，−1.911 mm，有 6 个顶点低于 −1 mm，最低的 5 个落在一个离水平只差 1.17° 的面上（面接触）；
  - 同一时刻 hull_001 正好在 **0.000 mm**，hull_002 和 hull_003 在桌面以上 1.55 / 2.24 mm；
  - Phase 1 的样子完全一样：hull_000 −1.534 mm，hull_001 −0.000 mm。
  - 同一个刚体，一个凸包精确贴桌、另一个沉进去 1.9 mm，说明不是求解器整体残留穿透；更像是 PhysX 实际用来碰撞的 hull_000 形状，比 USD 顶点高了约 1.5–1.9 mm（这是推断）。
- 测量口径：`physx_rest.csv` 的 `min_z_m` 可以用 hull OBJ 顶点乘上记录的位姿完全复现，误差 ≤ 1.6e-9 m。也就是说这道门测的是 **USD 凸包顶点**，不是 PhysX cooking 之后的形状。

我检验过、结果是否定的：
- **子集截断假说**：cooking 后的凸包是 ≤64 个输入顶点的子集凸包，所以 USD 顶点能低于桌面。这条在 04:05Z 跑之前预注册过，跑出来**被否决**。用贪心最远点选出 64 个顶点后，最低顶点仍然保留，子集凸包的最低点仍是 −1.911 mm（否决线是 > −1.0 mm）。
  - 正对照：不限顶点数时差值为 0.000000；负对照：只留 4 个顶点时差值最大 16.9 mm，说明这个测试是能测出差值的。
- PhysX 文档里写的两种默认限顶点算法（用凸包平面切 OBB，或平面外推）得到的凸包都**包含**全部输入顶点。如果是这样，USD 顶点应该被抬到桌面以上，而不是沉下去（依据是文档，没有实测）。

唯一剩下的线索：
- 在这个物体上，只有 hull_000 被压到 64 个顶点时会损失超过 0.7 mm（贪心近似的最大外凸距离 1.525 mm，其余三个是 0.19–0.63 mm）。所以"cooking 只在 hull_000 上出了问题"仍然**有可能，但没有证实**。

**结论：根因 NOT_MEASURED**，因为 artifacts 里没有 cooking 之后的 `PxConvexMesh`。
- 能区分各假说的诊断（只作诊断用，不改门槛，也不改评分配置）：在 A100 上导出 hull_000 cooking 后的顶点；或者对这一个物体单独加跑一次 `hullVertexLimit ≥ 128` 的 rest 试验，看 `min_z`。
- 晨报建议的写法："穿桌是 hull_000 上的稳态偏移（−1.9 mm），PhysX 实际碰撞形状与 USD 顶点不一致；具体机理未测。"
- 时间线：
  - 0.015 s 首次接触；
  - 0.023 s 起 min_z 一直低于 −1 mm，2000 步里有 1978 步如此；
  - 0.089 s 达到峰值 −2.463 mm（冲击只多压了约 0.55 mm）；
  - 0.5 / 1 / 2 s 时稳定在 −1.87 到 −1.92 mm，末速度 8.3e-5 m/s；
  - 结论：即使只看最后 0.5 s 也过不了 1 mm 门，不是冲击瞬态造成的。
- 质量 0.5975 kg，P1 和 P2 相同。P2 的姿态调整确实修好了倾角：P1 最大 21.78°、末值 12.93°；P2 最大 4.45°、末值 2.31°。

#### ID 18 记号笔（s057_t04）：4.99° → 10.34°

- **倾角门判的是 2 s 全程最大值**（`kit.py` 第 268 行 `max_tilt_deg <= 5`），不是末值。
- P2 时间线：
  - 0.02 s 接触后开始翻转，0.071 s 达到最大 **10.33°**；
  - 0.12–0.13 s 回落到 2.5°；
  - 0.26 s 起稳定在 **5.27°**；
  - 最深穿桌 −0.31 mm，这一项通过。
- P1 的最大值是 4.99°，只差 0.01° 就会失败；末值 4.04°。
- **转轴**：从 MuJoCo 预调姿态到 PhysX 最终姿态，转了 5.29°，转轴与记号笔长轴（PCA 尺寸 79.7×15.3×14.7 mm）只差 7.9°。所以这是**圆柱绕自身长轴的滚动**。
- **能量检验**：用质心离支撑面的高度作代理（USD 凸包顶点，P1 坐标系）。

| 姿态 | 质心高度 (mm) |
|---|---:|
| 观测姿态 | 7.405 |
| MuJoCo 预调 | **7.353**（四个里最低） |
| PhysX P1 末态 | 7.395 |
| PhysX P2 末态 | 7.466 |

  - **"KAPPA=10 阻尼让预调过早停在非最低面"这个假说对记号笔不成立**：MuJoCo 找到的姿态反而最低，PhysX P2 停在比它高 0.113 mm 的位置。
  - 四个姿态的质心高度相差不到 0.113 mm，跨度却有 5–7° 的滚角。这是**近中性平衡**：最终滚到哪个角度，取决于 1 mm 落下的冲击和引擎的接触处理，而不取决于能量最低点（这是推断）。所以对近圆柱体，5° 倾角门实际测的是中性平衡下的滚角，而不是支撑好不好。门槛来自上游，这里**不建议改**，只建议在晨报里如实写明。
- 质量混杂：VLM 尺寸变化让质量从 9.10 g 变成 8.19 g。理论上，均匀缩放密度不改变刚体静平衡，也不改变重力驱动的动力学（推断），但没有单独测过。

#### ID 10 香蕉（s050_t01）：MuJoCo 0.20°，PhysX 70.43°

- P2 时间线：
  - 0.1 s 7.2°；0.3 s 70.2°（全程最大 70.43°，在 0.308 s）；
  - 0.5 s 25.4°；1.0 s 60.3°；
  - 1.5 s 起稳定在 53.4°；
  - 也就是先滚过去、再晃回来、最后定住。
- P1 更差：末值 128.9°，最大 136.1°，穿桌和位移两道门也没过。P2 修好了穿桌和位移，只剩倾角。
- **转轴**：MuJoCo 预调姿态到 PhysX 最终姿态转了 53.4°，转轴与长轴（190.3×20.3×18.8 mm）只差 **0.66°**，是绕长轴的滚动。
- **能量代理**：MuJoCo 预调质心 9.040 mm，PhysX P2 末态 **8.508 mm**，低 0.53 mm。这里和记号笔相反：**MuJoCo 预调停在了一个不是最低的姿态上**，PhysX 滚到了更低的位置。这与"阻尼过早停止"一致，也与"两个引擎看到的几何不同"一致，两者没有分开（NOT_MEASURED）。
- 细长弯曲物体上，质心高度不到 1 mm 的差别就能对应几十度的滚角。

#### 晨报"顽固失败 Top 3"建议用的说法（只陈述事实，不改门槛）

1. **ID 16 木块**：PhysX 穿桌 −1.9 mm，是 hull_000 上的稳态偏移；USD 顶点与 PhysX 实际碰撞形状不一致；机理未测；下一步诊断是导出 cooking 后的凸包。
2. **ID 18 记号笔**：圆柱近中性平衡，落下冲击导致 10.3° 的瞬时滚动，最终停在 5.27°；倾角门判的是全程最大值；MuJoCo 预调已经是更低能量的姿态。
3. **ID 10 香蕉**：在 PhysX 里绕长轴滚动 53–70°；MuJoCo 预调停在了 PhysX 看来更高的姿态；一个引擎上的姿态调整不能直接迁移到另一个引擎。

### 4. 证据清单（路径相对 claude_work/；SHA-256 / 字节）

```
ddc92025328128d874bb47a0c4b8f567c60d5d65f7646110c7d990c9c0b9a76c  42110  c3c_p3_0_analysis.json
0238a036e17608b355dfd6a7e2eff1dd3ddbb5d9300a9ffab0640a6250b2daaf  10334  c3c_budget_sim.json
2df1090820dc7d42117ad0fa23fdb0b3c98959d24edd5afd2a3ec457061139d1  6320  c3c_phase3_spec_replay.json
51ea5805c592f3169418e7ba1f3114e9d8cd8b4fe08db13590c8381c7599742a  5228  c3c_rrat_margin.json
80735d8801d4fc31dd9a24df8edec69e3d4abd88361a6da20d823c8b220afe1f  6958  c3c_dedup_sim.json
e7ad825b4b143e0590b47995ef328649619213d284a89419783423a5ac49854b  7125  c3c_dedup_sim_explore.json
6d523019057b9d7a0f29c8ac536f698cadce47cabe1068bddcc32250e09d79b3  20261  c3c_c1b_opening.json
f40b5409ad01e56419da55acb5b7b86d32ae31973714c509c4d9ea0461fcfb42  3951  c4p2_physx_forensics.json
8b10f107f61ef1a7a07aea6cbd74fcb491a06a86e56d63edbf681daf77182b8d  3096  c4p2_physx_forensics_b.json
d7a00f6388fbe39083c20f9b9fab9614e1081b0c68ee4ec75a8d158e36b65e7a  4556  c4p2_physx_vertexlimit_test.json
a2cfde2db15b75b5f50f0c002127dbb439b8f6043d204c5f8f37394118d4861a  4312  c4p2_physx_forensics.py
8f6634ad658552b34c3b957a20f95c953e0f771a771a8c0ef27c73dd4638906e  3190  c4p2_physx_forensics_b.py
c5ee59eedf9d63d00cd34f7de98d9840223911024f6044d7f1be535fe77af2a1  3903  c4p2_physx_vertexlimit_test.py
b879146117762e9fdd4fcf518479174feca0869600ff9ae848a75e60df64447b  4691  c1b_opening_check.py
ffe0dd5cea2af10382adbb60e2a6c4ce8520b77ce033a19556658f7321d84694  6719  c3b_phase3_ready/p3_0_analyze_local.py
75b0d76bcbd39b48761ce7d52352871ca65685f48538cc1ce236b1d23a407d41  5931  c3b_phase3_ready/p3_0_budget_sim.py
2325a435acb9ee3fc0df67c87b981b09c1fb6e936f732e2f0df2d238bce96c2d  7581  c3b_phase3_ready/p3_0_phase3_spec_replay.py
2f0ab3bc1c7e88ff5fb0d4cfecffcf7b321132c5ca204623729be00161c0db71  3331  c3b_phase3_ready/p3_rrat_margin.py
b5d3266f6c2fea0a1f46c9dd2ae313b70c9dbc425cf3a7869afdb94364758b26  5795  c3b_phase3_ready/p3_0_dedup_sim.py
e7f4b588e5afec5a1d380fa921921f20d5b9f4e1dc9989fdc0f4a3dc7b02619f  5822  c3b_phase3_ready/p3_0_dedup_sim_explore.py
58e5ec914760d889b6a37927fc5d226cbf039bc3520b931be3505fa4d05b5ca4  5172  c4_phase3_checklist_preregistered.md
73f689c8e210cebadc64f46f1c28d189cac670498d947b7851cec603dc1a20ad  983278  snapshot_before_phase3.tsv
```

输入（只读）：`artifacts/phase2/objects/s055_t01/physx_rest.csv` 87ab0fcd…46c5，`s057_t04` 8055c449…dc67，`s050_t01` 0573b315…0024，`artifacts/diag_p3/c1b_ab/ab_summary.json` 9ba3b4bd…a39d。全部命令带 `-B`；`artifacts/` 下 `__pycache__` 计数 0。

**下一步**：已预注册 Phase 3 审计清单（`c4_phase3_checklist_preregistered.md`，58e5ec91…）并在 Phase 3 落盘前拍了 8169 条本地快照（73f689c8…）。监视 `artifacts/phase3/download_receipt.json` 与 `independent_audit.json`，到达即开始 `[C4 AUDIT · PHASE 3]`。

---

## [C4 AUDIT · PHASE 3]

- **Time**: 2026-12-21 05:03 UTC (system clock).
- **Instruction**: CLAUDE_STEER v1.5, task 2.
- **Executor**: Claude. Local CPU only; read-only on `artifacts/`; no SSH.
- **Pre-registered checklist**: `claude_work/c4_phase3_checklist_preregistered.md` (sha 58e5ec91…), written at about 04:18 UTC, before any Phase 3 file existed locally.
- **STATUS: PASS** under the pre-registered criteria:
  - sections A–G all hold;
  - every count I recomputed matches EXECUTOR_REPORT;
  - no scope or red-line violation;
  - no frozen file was changed.
- **Two notes for the morning report** (they do not trigger FLAG):
  1. **ID 19 is a real regression.** It is the result of the L0 change, and my replay predicted it.
  2. **ID 03's L0 track also changed.** Its mass changed with it. EXECUTOR_REPORT does not mention this.

Sections C–F below use code I wrote independently. The `d_audit` re-run is the executor's own code run locally, and serves only as a reproduction check.

### A. Integrity
- SHA256SUMS: **4677/4677** OK. Positive control: one flipped hash character was detected as a mismatch.
- The 7 local files not in the list are the list itself, the download receipt, the run script and four supervisor files under `work/`. P2 had the same set.
- ZIP `2d2d7b999b6acba8c4fca9128c7b2d78159a3d200be95bb44765b29058885779`, 524,468,686 bytes. Download receipt, `.sha256` file and my local recompute agree three ways.
- Local P1, P2, diag_p3 and the verified baseline: 8169 entries compared against the snapshot taken before Phase 3 landed. **0 changed, 0 missing, 0 new.** A 1 s positive control was detected.

### B. Change scope and red lines (src, P2 → P3, line endings normalized)
- **Changed files** (diff lines): `detect.py` 79, `geom.py` 153, `d_audit.py` 66, `freeze.py` 4, `props.py` 2, `collision.py` 1. These are exactly the 6 allowed files.
  - `props.py`: one line changed, dims → `dimensions_pre_adjust_m`.
  - `collision.py`: one line added, `record["dimensions_pre_adjust_m"] = m.extents`.
- **Frozen files** `sim.py`, `kit.py`, `b_orientation.py`, `score.py`: identical. **`support_adjust.py` is byte-identical to P2.** This resolves the internal contradiction in STEER v3.0 between change 1 and change 4.
- **Config**: no acceptance threshold changed.
  - Changed: `l0.track_limit` 6 → 8.
  - Added (method parameters only): planar filter, radius ratio 0.50, whole-over-subpart replacement, decimation tiers, multi-view fallback, and the L2 dimension source.
  - `l3` untouched; the 20-object denominator unchanged.
- **Red-line grep** on the changed files: every hit is pre-existing text with the same count as P2.
  - `props.py`: prompt text "wood"; "occupied" matched "cup"; "clamping" appears in a comment.
  - `freeze.py`: the YCB dataset description.
  - `d_audit.py`: a filename comparison.
  - None of the hits is in a new line. Positive control: `score.py` hits the GT paths.

### C. L0 (change 2)
- **Real Phase 3 `detect.associate` replayed on `p3_0_dump`** (048/050/051): **23 tracks, 10/12 pass**.
  - Per-target IoU is identical to my STEER-text replay.
  - **All 23 tracks match the masks the A100 run actually kept, frame by frame and exactly.**
  - One replacement, in 050, recovering ID 15.
- **Full 8 scenes (results.csv)**: L0 15 → **18**. New: 02, 15, 17. **No L0 failures.** IDs 04 (0.407) and 20 (0.261) still fail.
- **Last section's NOT_MEASURED item is now measured** (effect on the 5 scenes that were not dumped). Of the 15 targets that passed L0 in both P2 and P3:
  - 13 have identical tracks (mean mask IoU 1.0; ID 05 is 0.958 with an identical crop);
  - **2 changed tracks**:
    - **ID 19** (048): mean mask IoU against its P2 track 0.481 over 5 shared frames; GT IoU 0.608 → **0.530**, as my replay predicted.
    - **ID 03 sugar box** (049): mean mask IoU against P2 0.685 (frame 10 is only 0.265); crop frame 8 → 0; GT IoU 0.775 → 0.751; **mass 277.4 → 166.6 g, APE 46.0% → 67.6%**; still passes. **EXECUTOR_REPORT does not mention this.**

### D. L1 (change 3)
- **Multi-view fallback**: 62 tracks; 19 triggered, 18 changed view, 7 exhausted all views, 112 attempts.
  - From the stored attempts I recomputed `primary_healthy`, the trigger, the early stop and the lexicographic selection. **All 19/19 consistent.** These fields were confirmed to be really read, not passed vacuously.
  - `output_sha` 62/62.
  - `selected_view_idx ∈ l0.indices` 19/19.
  - `triposg_crop.png` sha 18/18.
- **`crop.png` not modified**: I reproduced every crop from the stored masks and scene RGB with the 0.85 grey tile.
  - **Primary crops 62/62, alternate crops 18/18, all pixel-exact.**
  - Positive controls: using the wrong frame and changing one pixel were both detected.
- **Cross-run determinism**: the 5 selected meshes whose crop also appears in c1b_ab are **byte-identical** to the c1b_ab diagnostic GLBs.
- **Genus changes** (primary → selected view; read from the stored attempts):

| ID | Primary genus | Selected genus | Outcome |
|---|---:|---:|---|
| 01 can | 2262 | 0 | **newly passes**; size 111.6×100×100.9 mm, matching last section's prediction |
| 09 | 33 | 0 | newly passes |
| 15 | 156 | 0 | newly passes |
| 17 | 17 | 2 | newly passes |
| 13 bowl | 296 | 0 (view08) | as predicted, a solid block; L1 container_missed |
| 14 mug | 1420 | 20 (view02) | passes L1 and L2; L3 drops 1/3 in both MuJoCo and PhysX |

- **Decimation tiers**: 62/62 pose records follow the rule. The 100k tier was tried 9 times and **kept 0 times**, so the second tier brought no benefit in this run.
- One CoACD timeout (anonymous s057_t01) and one `vlm_density_range` (s058_t07). Both were kept as first failures, not retried.

### E. L2 (change 1)
- `dimensions_pre_adjust_m`: present **20/20**; equal to `geometry_pre.json["dimensions_m"]` **20/20**; prompt uses it **20/20**.
- **Rotation-invariance test** (against P1, which had no support adjustment): 8 objects have byte-identical pre-adjust geometry in P1 and P3. For those 8, prompt **8/8 identical** and VLM result **8/8 identical**. This includes:
  - ID 07 pudding box, restored at 91.230 g;
  - ID 18 marker, back to 9.103 g;
  - ID 10 banana, back to 35.302 g.
- The test can fail: compared with P2, which used post-adjustment dimensions, the prompts differ for every adjusted object.

### F. L3 (support_adjust frozen)
- Independent vertex-level Kabsch fit for all **41/41** adjusted objects, `support_source` → final: visual and hull residual ≤ 2.82e-15 m; faces identical 41/41.
- **Engines on the 17 objects entering L3**: MuJoCo 15/17, PhysX 12/17, both 12.
  - Failures: 10 (PhysX tilt 72.2°), 14 (drop 1/3), 16 (PhysX penetration −2.461 mm), 18 (PhysX tilt 10.34°), 19 (MuJoCo displacement; PhysX tilt 98.0°).
  - IDs 10, 16 and 18 fail the same way as P2. Last section's forensics still apply, and the mechanism for 16 is still **NOT_MEASURED**.
- **Containers**: dual-engine 3/3 drops **0/2** (bowl fails at L1; mug 1/3 + 1/3).
- **ID 19 in detail**: new track; volume 28.6 → 153.9 cm³; predicted density 7500; mass **1153.9 g against an official 125 g (APE 823.1%)**; presettle 90.447° exceeds the cap, so the original pose is kept; both engines topple. This is an honest consequence of the L0 change and not an anomaly.
- **Local re-run of the executor's `d_audit.audit`** (read-only, cwd inside `artifacts/phase3`):
  - verified=20, accepted=12, audit_ok=true, errors=[];
  - **0 differences** from the shipped `independent_audit.json` (targets, multiview, support, provenance);
  - the phase3 tree is unchanged before and after; 0 `__pycache__` directories;
  - wall time 1 min 42 s on the local CPU.

### G. Four-round same-protocol ablation (`claude_work/c4_four_round_ablation.json`, recomputed independently)

**Funnel and engines** (unit: task Definition, 20 per round; same thresholds throughout):

| Round | L0 | L1 | L2 | L3 = first-pass accepted | MuJoCo pass/entered | PhysX pass/entered | Both engines | Container dual 3/3 | Generation wall time s | Accepted per wall hour |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 15 | 10 | 10 | 5 (25%) | 6/10 | 5/10 | 5 | 0/2 | 1146.854 | 15.695 |
| Phase 1 | 15 | 11 | 11 | 6 (30%) | 7/11 | 7/11 | 6 | 0/2 | 1221.942 | 17.677 |
| Phase 2 | 15 | 11 | 10 | 7 (35%) | 10/10 | 7/10 | 7 | 0/2 | 1421.439 | 17.729 |
| **Phase 3** | **18** | **17** | **17** | **12 (60%)** | 15/17 | 12/17 | 12 | 0/2 | 1864.706 | **23.167** |

**Mass APE %** (MAPE / median; unit: target ID, with each stratum's ID set fixed). Held-out excludes the four prompt-selection objects 03, 06, 11 and 16.

| Stratum | n | Baseline | Phase 1 | Phase 2 | Phase 3 |
|---|---:|---|---|---|---|
| L2 passes, all (different set each round) | 10/11/10/17 | 151.920 / 86.465 | 136.857 / 46.023 | 146.260 / 44.782 | 164.335 / 46.512 |
| L3 passes, all (different set each round) | 5/6/7/12 | 67.838 / 89.390 | 29.707 / 37.838 | 193.267 / 46.023 | 152.929 / 49.713 |
| **L2 common to all 4 rounds** (03,06,08,10,11,12,16,18,19) | 9 | 164.819 / 89.390 | 161.359 / 46.023 | 162.178 / 46.023 | **247.155** / 46.512 |
| **L3 common to all 4 rounds** (03,06,08,12) | 4 | 75.840 / 91.040 | 31.262 / 37.838 | 31.262 / 37.838 | **36.653** / 38.933 |
| L2 common, held-out (08,10,12,18,19) | 5 | 59.667 / 74.242 | 47.860 / 46.512 | 49.333 / 48.147 | 197.980 / 46.512 |
| L3 common, held-out (08,12) | 2 | 56.551 | 38.933 | 38.933 | 38.933 |

- **The L2 common-set MAPE rose from 162.2 to 247.2.** The cause is ID 19 (APE 77.1% → 823.1%).
- **The L3 common-set MAPE rose from 31.3 to 36.7.** The cause is ID 03 (46.0 → 67.6), whose track changed.
- Among the newly accepted IDs, **ID 02 is at 1642.4 g against 411 g (APE 299.6%)**. ID 11 is unchanged at 1147.7%.
- **The rise in the accepted count does not mean mass estimation got better.**

**Resources** (peak over the whole card or cgroup, which includes other jobs):

| Round | Whole-card GPU MiB | RSS+shmem GiB | With cache GiB |
|---|---:|---:|---:|
| Baseline | 24752 | 20.081 | 49.996 |
| Phase 1 | 24640 | 26.182 | 49.985 |
| Phase 2 | 24640 | 26.025 | 49.988 |
| Phase 3 | 24628 | 24.937 | 49.988 |

**Wall time** is `batch.json wall_s` for each round: generation only, excluding offline audit and packing. **P3 took +31% (+443 s) over P2.** P3 had 112 TripoSG inputs, and 17 objects reached L3 against 10 in P2.

**Comparison with EXECUTOR_REPORT [PHASE 3 COMPLETE]**: these all match my independent recompute:
- the four-round table (per-layer counts, MuJoCo/PhysX, containers, wall time, accepted per hour);
- the L4 full-set and common-set MAPE and median APE;
- peak resources;
- the new and regressed ID lists;
- the 52 rigid-body evidence records (41 adjusted).

The only omission is the ID 03 track change in C above.

### H. Suggested wording for the morning report (facts only, no threshold changes)
1. **12/20 first-pass accepted (60%)**, from P2's 7/20. New: 01, 02, 07, 09, 15, 17. **Lost: 19.**
   - Attribution: 02, 15 and 17 come from L0; 01, 09, 15 and 17 from the L1 multi-view fallback; 07 from the L2 rotation-invariant dimensions.
   - On top of the `d_audit` reproduction, every new pass has an independent check here.
2. **Mass accuracy did not improve** on the common objects (L3 common n=4: 31.3 → 36.7%; L2 common n=9: 162.2 → 247.2%). ID 02 and ID 11 are large outliers.
3. **Containers are still 0/2.**
   - The bowl's every view is either a sieve or a solid.
   - The mug can now be recognized as a container, but catches only 1/3 of the drops.
4. **PhysX persistent failures**:
   - 10 banana (rolls about its long axis);
   - 16 wood block (steady −1.9 to −2.5 mm offset on one hull; mechanism unmeasured);
   - 18 marker (roll in near-neutral equilibrium; max tilt 10.34°).
   - Newly failing: 19, a bad reconstruction after the track change.
5. **Throughput**: accepted per wall hour 17.73 → 23.17. Generation wall time +31%.

### I. Evidence (paths relative to `claude_work/`; SHA-256 / bytes)
```
ea16e9fb7bc745c3f9e4096ea9cbae29ee49705d6770d12ceaca4ef7d63f790f  93416  c4_phase3_recompute.json
6ad8a74fb4b06eed558c8793a2e84eb15181c843e5f4db6d6ad79ec483d794a3  12764  c4_four_round_ablation.json
a5004aa95e58da0846f5cab67ab2f800a40c267e96b3d129984877c858f6d236  37658  c4p3_daudit_local.json
e6a47f1e4acbdf201bd6959020655d8f4760b79eab9193798adb9b4dcb98d627   1236  c4p3_l0_real_replay.json
1e65b2ed3eb22ee55a16fb387a2918a03c3b41a66907b1b3ea397ad0b1a02639         c4_phase3_recompute.py
3c297615857e157c0ee21ca1438487de7b7e5dc92aced901781e75b64a7b9fec         c4_four_round_ablation.py
46c88ba8d31986dd9e13af4800a62fe0f37fb95ff94b3c384d0487e543cd8ed9         c3b_phase3_ready/p3_audit_l0_replay.py
58e5ec914760d889b6a37927fc5d226cbf039bc3520b931be3505fa4d05b5ca4         c4_phase3_checklist_preregistered.md
73f689c8e210cebadc64f46f1c28d189cac670498d947b7851cec603dc1a20ad         snapshot_before_phase3.tsv
```
- The ID 03/19 track comparison, crop reproduction, fallback genus, decimation tier, and P1-vs-P3 prompt-invariance checks were run as inline commands. Their outputs are summarized above. All commands used `python -B`.
- Inputs (read-only): `artifacts/phase3/results.csv` 6bf2831b…32a1 and `independent_audit.json` b6729245…bf79, matching the executor's list.

## [C4 LIGHT · PHASE 4]
- **Time / scope**: 2026-12-21 ~11:52 UTC; CLAUDE_STEER v3.0 item 1; local CPU, read-only, no SSH. Pre-registered `claude_work/c4_light_checklist_preregistered.md` (7f26cb12…) and `c4_light.py` (3c9549ee…) were frozen and dry-run on P3-vs-P2 before Phase 4 landed; output `c4_light_phase4.json` (f1cf372e…), 24.4 s wall clock.
- **STATUS: PASS, with 2 FLAGs raised by my own pre-registered wording; neither changes any acceptance verdict.**
- **ZIP / files**: ZIP 5617a539…eedc7, 539,532,490 B, equal to the receipt and to EXECUTOR_REPORT. SHA256SUMS 4856/4856 match, 0 missing; the flipped-hash positive control is detected.
- **Code scope vs P3**: 8 files changed: detect, geom, dispatch, d_audit, support_adjust, review, perf, score. props, collision, sim, kit, b_orientation, worker and freeze are byte-identical. **FLAG 1**: `score.py`, which my list treats as frozen, changed 1 line. The change adds `primary_sg/pose/collision` to the per-level `ops` list. That list feeds only `r['timing']`; the acceptance lines just above it are unchanged. The executor disclosed this change.
- **Red lines**: the lines added in the 8 changed files contain 0 object or category names, 0 track literals and 0 `scoring_only`/targets reads. The only hit is `p.name=="status.json"`, which is a file name. The same pattern hits `score.py`, confirming the positive control. CoACD `.03/48/180/seed 0` is present and unchanged.
- **Thresholds**: **FLAG 2**, from my literal rule "no l0–l3 key changed". 13 l0/l1 keys were added: stitching ×6, voxel_remesh ×6, stability_views_max. All go from null to a value and map one-to-one onto STEER v5.0. `support_adjustment.kappa` 10.0 was replaced by `kappa_stage1/2` 2.0/10.0. No existing acceptance threshold changed value.
- **Kabsch**: 44/44 support adjustments are rigid. Max residual 2.69e-15 m (visual) and 2.66e-15 m (hulls); det +1; faces identical.
- **Funnel (20 targets; my recompute equals the executor's)**: L0 18 → L1 17 → L2 17 → L3 13; accepted 13 (P3's 12 plus ID 14). ID 01 now uses track s048_t04 (P3: s048_t03). ID 19 now uses s048_t03 and fails `mujoco_rest_displacement`.
- **Containers (expected n=2)**: ID 14 is predicted a container, gets MuJoCo 3/3 and PhysX 3/3, and is accepted, the first container to pass in five rounds. ID 13 is still `container_missed` at L1.
- **New-rule records**: `stitched_merges` per scene is 3,1,3,1,1,0,1,2 (sum 12). Voxel remesh was attempted and applied on 3 tracks, each with fallback_triggered and genus_before > 5. Genus went 20→14, 66→21 and 23→22; ID 14 reached 14, not the 3 of the architect's prototype.
- **Stability fallback and presettle**: 5 `cap_exceeded_primary/` dirs. 4 produced a second geometry; s052_t06 failed collision. Each has sequence = 1. The presettle constants (2.0, 1.0, 10.0, 1.0) appear on every record.
- **ID 16 diagnostic**: checked with pxr, the experimental USD authors hullVertexLimit=128 on all 4 hulls and the control authors none. Both CSVs (f160a0e8…) are byte-identical, and summary.json (73854cd2…) matches the report. This is consistent with my earlier rejection of the 64-vertex hypothesis; the mechanism is still NOT_MEASURED.
- **NOT_MEASURED (outside the light scope)**: mass MAPE tables, crop/VLM byte reproduction, independent L0 replay.
- **Correction (time)**: "~11:52 UTC" above was written ahead of the clock; the section was appended at 11:50:13Z (system clock).

## [C4 LIGHT · GENTEST]
- **Time / scope**: appended 2026-12-21T12:09:16Z (system clock); CLAUDE_STEER v3.0 item 2; local CPU, read-only, no SSH. Same pre-registered checklist (7f26cb12…) and `c4_light.py` (3c9549ee…) in mode `gentest`, reference `artifacts/phase4`. Output `c4_light_gentest.json` (6f423ef4…), 16.7 s wall clock.
- **STATUS: PASS, 0 FLAGs.** The freeze holds, every count matches EXECUTOR_REPORT, and there is no red-line hit.
- **ZIP / files**: ZIP 01d56f59…d293, 567,016,699 B, equal to the receipt and to EXECUTOR_REPORT. SHA256SUMS 3183/3183 match, 0 missing; the flipped-hash positive control is detected.
- **Freeze vs Phase 4**: all 24 `src/*` files are byte-identical (raw bytes), including the 10 core files, and my 10 core hashes all appear in `phase4_freeze_check.json`. `run_config.json` differs only in `locked_utc` and `phase`. CoACD `.03/48/180/seed 0` is present. The only new root-level script is `prepare_tyol.py`.
- **Ground-truth leakage scan**: 0 files in `raw/`, `inputs/` or `scenes/` contain an `expected_container`, `obj_id`, `label`, `category` or `model_id` key. The same scan hits 2 files (the `scoring_only/` ground truth and `gen_set_manifest.json`), confirming the positive control.
- **Funnel (20 TYO-L targets, 9 expected containers)**: L0 0/20, so L1–L3 were never entered; 0 accepted. 17 are `track_iou_below_0.50` and 3 are `detection_missed` (scenes 003, 004 and 009 have no track). No container reached the drop test, so all 9 are NOT_TESTED rather than failed.
- **Is the L0 zero real?** All 20 target masks are non-empty (6.4k–55k px over 6 frames) and use the same 6×336×448 layout as Phase 4. Four scenes (007, 013, 014, 020) give non-zero best IoU of 0.346–0.481, so the scorer can return non-zero values on this data. 11 scenes with at least one track score exactly 0. I did not check frame/mask alignment beyond this, so it is NOT_MEASURED by me; the executor reports a pixel-exact recompute and a best-case upper bound of 0.485.
- **Kabsch**: 23/23 blind-track support adjustments are rigid. Max residual 1.70e-15 m; det +1; faces identical.
- **accepted_assets**: 13 `.usd` files, 13 from the dev set and 0 from GenTest. This equals Phase 4's 13 accepted and GenTest's 0, counted separately. All 39 manifest file hashes verify, and all 39 files are byte-identical to the originals in `phase4/objects/`. The 41 local files in `artifacts/accepted_assets/` are identical to the copy inside gen_test.
- **Reading**: GenTest shows that the frozen L0 does not transfer to TYO-L. It says nothing about L1–L3 on new objects, because none entered. The 13 assets are YCB-Video dev-set objects only, their masses are VLM estimates, and none of them is a GenTest generalisation result.
- **NOT_MEASURED (outside the light scope)**: an independent L0 replay on TYO-L; why 11 scenes score IoU 0 (wrong-object track vs alignment); the TYO-L data licence.

## [C4 LIGHT · GEN_HB_P4]
- **Time / scope**: appended 2026-12-21T16:22:32Z (system clock); CLAUDE_STEER v5.1 `AUDIT_GEN_HB_P4`; local CPU, read-only, no SSH. Scripts: `c4_light.py` (3c9549ee…, mode `gentest`, reference `artifacts/phase4`) → `c4_light_gen_hb_p4.json` (52beff05…), 22.5 s wall clock. `c4_light_reload.py` (0885b8d7…) → `c4_light_gen_hb_p4_reload.json` (9b306377…).
- **STATUS: PASS, 0 FLAGs, no RED_FLAG.**
- **Freeze**: 24/24 `src/*.py` (and all other `src/` files) are byte-identical to `artifacts/phase4/src/`. All 10 core hashes appear in `phase4_freeze_check.json`. `run_config.json` differs only in `locked_utc` and `phase`; 0 threshold keys changed; CoACD `.03/48/180/seed 0` is present.
- **Hashes (compact package)**: the local `SHA256SUMS.txt` hashes to 418f56cb…, matching the receipt. It lists 4354 files; 1260 are present locally and all 1260 match (0 bad), which equals the receipt's `verified_entries`. The other 3094 are absent by design in compact mode. The flipped-hash positive control is detected. The full ZIP (9717c3c8…, 300,646,975 B) is remote only, so I could not hash it: NOT_MEASURED locally; its hash is taken from the receipt.
- **Ground-truth leakage**: 0 label keys (`expected_container`/`obj_id`/`label`/`category`/`model_id`/mass) in `raw/`, `inputs/`, `scenes/`, `run_config.json`, `source_manifest.json` or `batch.json`.
  - The positive control hits `scoring_only/targets.json` and `scoring_only/cad_openings.json`.
  - The one hit under `metadata/` is `recomputed_audit.json`, a post-run audit output (written 16:11Z), not a runtime input.
  - `dev_set_manifest.json` gained a `reference_mass` key, but its value is the string "N/A (no supplied mass reference)" and no `src/` file reads it.
  - `dispatch.py` is the only generation-stage file that opens the manifest, and it reads only `['scenes']`.
- **Funnel (20 HB targets, scenes 002–008; my recompute from `results.csv`)**: L0 10 → L1 8 → L2 8 → L3 7, 7 accepted. This matches STEER v5.1 and the receipt (`audit_ok=true`, verified 20).
  - Failure reasons: 10 `track_iou_below_0.50`, 1 `geometry_out_of_scale`, 1 `geometry_not_closed_positive_volume`, 1 `mujoco_rest_displacement`.
  - Containers (n=2): ID 06 failed at L0, ID 20 failed at L1; both drop tests NOT_TESTED. 0 containers passed.
- **Kabsch**: 7/7 support adjustments are rigid. Max residual 4.13e-16 m (visual) and 3.89e-16 m (hulls), within the 1e-10 m limit; det +1; faces identical.
- **Asset integrity**: 7 sets in `accepted_assets/` (IDs 01, 02, 05, 10, 11, 14, 17).
  - `assets_manifest.json` lists 21 files and all 21 hashes verify; `accepted_assets/SHA256SUMS.txt` 22/22 verify.
  - Each `visual.ply` is byte-identical to the copy in `objects/`.
  - Reload: 7/7 USD files open with a rigid body and collision prims, 7/7 MuJoCo XML files compile, and 7/7 PLY files load non-empty.
  - Positive control: an XML truncated to half its length fails to compile.
- **Not yet cross-checked**: EXECUTOR_REPORT did not contain the ZIP hash or a GEN_HB_P4 section at audit time, so the comparison with the executor's text is pending, not a mismatch. The HB dataset licence was not checked.
- **Reading**: the 7 accepted HB assets are new-dataset objects passing the frozen Phase 4 pipeline. Their masses are VLM estimates, because no mass reference was supplied, and they are a separate stratum from the 13 YCB-V dev assets.

## [C4 LIGHT · GEN_HB_P4 & PHASE 5A]
- **Time / scope**: appended 2026-12-21T18:56:39Z (system clock); CLAUDE_STEER v5.2 `AUDIT_GEN_HB_AND_PHASE5A`; local CPU, read-only, no SSH.
  - GEN_HB_P4 was audited in `[C4 LIGHT · GEN_HB_P4]` above (PASS) and not re-run.
  - Phase 5A: `c4_light.py` (3c9549ee…, mode `phase4`, reference `artifacts/phase4`) and `c4_light_reload.py` (0885b8d7…) on `phase5a_{tyol,hb,ycbv}`.
  - Outputs: `c4_light_p5a_{tyol,hb,ycbv}.json` (5b8354f8…, 3df2ec0a…, 727bdddf…) and `*_reload.json`.
- **STATUS: PASS on every runtime red line, no RED_FLAG; 1 methodological FLAG (below).**
- **Code scope (each of the 3 packages vs Phase 4)**: only `detect.py` (815 diff lines; sha 97b0018748c6…, as STEER states) and `freeze.py` (13) changed. The other 22/24 `src/*.py` files are byte-identical.
  - The grep on added lines finds 0 object/category names, 0 track literals and 0 `scoring_only`/targets/`results.csv` reads; the positive control on `score.py` fires.
  - `score.py`, which holds the L0 IoU ≥ 0.50 acceptance test, is unchanged. CoACD `.03/48/180/seed 0` is present.
  - Ground-truth key scan: 0 hits in `raw/`, `inputs/`, `scenes/`, `run_config.json`, `source_manifest.json` and `batch.json` for all 3 packages; the positive control hits `scoring_only/` (2, 2 and 1 files).
- **Config**: 26 new `l0.*` keys (DINOv2-Large appearance, association weights, `sam_light` CLAHE trigger). `l0.model` now names DINOv2-Large, and the 6 Phase 4 `l0.stitching.*` keys were removed in favour of `l0.association.stitch_*`.
  - The config diff is identical across the 3 datasets, so the same patch ran on all three.
  - No `l1/l2/l3` key changed.
- **Hashes (compact packages)**: each local `SHA256SUMS.txt` matches its receipt's `sha256sums`.
  - Present files all match: TYO-L 1566/1566, HB 1479/1479, YCB-V 1551/1551, each equal to the receipt's `verified_entries`; 0 bad; the positive control is detected.
  - The full ZIPs (b680e527…, 77c8dd25…, 9b09b3eb…) are remote only, so NOT_MEASURED locally; each hash appears in REPORT_A.md.
- **Funnel (my recompute from `results.csv`; equals STEER v5.2 and the receipts)**: TYO-L 18 → 13 → 13 → 8; HB 18 → 15 → 14 → 11; YCB-V 19 → 17 → 17 → 14.
  - Each run's `targets_sha256` equals its predecessor's (TYO-L = GenTest 6fa76f63…, HB = GEN_HB_P4 2b43baec…, YCB-V = Phase 4 20e110d7…), so every comparison is on the same 20 locked targets.
- **Accepted-set changes (same targets)**:
  - YCB-V gains ID 19 and loses 0.
  - HB gains IDs 03, 04, 09, 12 and 16 and **loses ID 02**: same track `s002_t01`, IoU 0.691, now `physics_positive_mass` at L2 with an estimated 19.1 kg (in GEN_HB_P4 it was accepted at an estimated 7.96 kg). REPORT_A discloses this. STEER's "0 回退" refers only to L0.
  - TYO-L accepts IDs 01, 02, 09, 12, 14, 16, 17 and 18.
- **Containers (counted per dataset, not summed)**:
  - YCB-V: ID 14 MuJoCo 3/3 and PhysX 3/3, accepted; ID 13 `container_missed`.
  - HB: ID 06 is predicted a container but fails L3, first on `mujoco_rest_tilt`, with recorded drops 0/3 and 0/3; ID 20 fails L1.
  - TYO-L (9 expected): 5 `container_missed`, 1 failed at L0. Three are predicted containers: ID 03 gets 0/3 in both engines, ID 05 gets 1/3 and 0/3, and ID 19 gets 3/3 in MuJoCo but 2/3 in PhysX. 0 accepted.
- **Kabsch and reload**: support adjustments are rigid. Max residual 5.76e-16 m (TYO-L, 8), 4.13e-16 m (HB, 11) and 1.09e-15 m (YCB-V, 14), all within 1e-10 m; det +1; faces identical. Reload of USD, MuJoCo XML and PLY: 8/8, 11/11 and 14/14; the truncated-XML positive control is detected in all 3.
- **FLAG (methodological, not a runtime red line)**: the L0 patch was designed with ground-truth-scored feedback on the same locked targets.
  - STEER.md v7.1 §2 quotes "TYO-L 0/20 → 18/20, YCB-V 18/20 → 19/20" from window B's offline replay before the A100 run.
  - REPORT_B.md makes component choices by counting target passes ("去掉中心软加分各少一件", "初版排序失去 YCB-V ID 17").
  - So **TYO-L is no longer a held-out set**, and 5A TYO-L 8/20 and YCB-V 14/20 are development-set results.
  - REPORT_B.md contains 0 mentions of HB. HB 11/20 is therefore the only 5A number without documented L0 tuning feedback, though that rests only on absence from REPORT_B.
  - Any headline generalisation claim needs HB or a fresh locked set.
- **Note for the HF audit**: GEN_HB_P4 accepted asset `hb_id02_s002_t01` carries an estimated mass of 7.96 kg. HB has no mass reference, so this is unverified; worth checking before publication.

## [C4 LIGHT · PHASE 5B & HF STAGING]
- **RED_FLAG (privacy, HF staging only; no runtime red line is breached)**: a personal Hugging Face account handle, `Jimmyi/RCS-Assets`, appears 6 times.
  - Locations: `README.md` lines 94–95 and `load_example.py` lines 5, 6, 24 and 84; line 84 is the argparse default.
  - This fails pre-registered criterion P7 ("owner/operator names … any true hit → RED_FLAG").
  - Fix: replace it with a placeholder such as `<namespace>/<repo>`, then regenerate `SHA256SUMS.txt`. Do not upload before that. Every other privacy check is 0 (below).
- **Time / scope**: appended 2026-12-21T22:13:54Z (system clock). CLAUDE_STEER v6.0 is `COMPLETE_STANDBY` (HALT TRUE); this is the one-time third-party re-audit that v6.0 permits, run under the user's standing assignment of `AUDIT_PHASE5B_AND_HF`.
  - Criteria were pre-registered at 22:03:04Z, before I read any 5B mass or HF data (`c4_light_p5b_[REDACTED_SECRET_PREFIX]preregistered.md`, e1a8f100…).
  - Local CPU, read-only, no SSH. `c4_light.py` plus reload on the 3 packages took 47 s wall clock.
- **Code scope (each 5B package vs its 5A package)**: 6 of 24 `src/*.py` files changed: `geom.py` (240 diff lines), `d_audit.py` (252), `c_selftest.py` (183), `props.py` (132), `freeze.py` (13) and `d_mass_eval.py` (4).
  - The other 18/24 are byte-identical, including `detect.py` (equal to 5A) and `score.py` (equal to P4). The 6 changed files are byte-identical across the 3 datasets.
  - Grep on added lines: the only object-word hits are the friction-counterface string "dry smooth wood" and substrings ("occupied", "can report").
  - Supplemental grep (20 YCB names, `expected_container`, `gt_mass`, `obj_id`, `ycb_g`, track literals): 0 hits. The positive control on `score.py` fires.
  - The new prompt rules are category-level ("Sealed commercial retail packages (closed cans, bottles, cartons, boxes, tubes) …"), not per-object.
  - Config: 8 new `l1.depth_carve.*` keys; `l2.method` → `shell_fill_v1`; prompt sha b640f6f5…. 0 `l0`/`l3` keys changed. CoACD `.03/48/180/seed 0` is present.
- **Hashes**: each local `SHA256SUMS.txt` matches its receipt. Present files all match: TYO-L 1705/1705, HB 1511/1511, YCB-V 1556/1556, each equal to `verified_entries`; the positive control is detected.
  - The full ZIPs (0ea8325a…, 81a6f7c3…, 533ae297…) are remote only, so NOT_MEASURED locally; each hash appears in REPORT_A.md.
- **Funnel (my recompute from `results.csv`; same 20 locked targets as 5A)**: TYO-L 18 → 13 → 13 → 9; HB 18 → 15 → 14 → 11; YCB-V 19 → 16 → 16 → 13.
  - Kabsch max residual: 5.76e-16 m (TYO-L, 9 assets), 4.13e-16 m (HB, 11) and 6.09e-16 m (YCB-V, 13); det +1; faces identical.
  - Reload: 9/9, 11/11 and 13/13; the truncated-XML positive control is detected in all 3.
- **5A → 5B changes, traced (one per dataset)**:
  - **TYO-L ID 19 (container) is now accepted**, 3/3 in both engines (in 5A it was 3/3 in MuJoCo and 2/3 in PhysX). Mass and volume are identical. The only physical input that changed is the VLM friction μ, 0.40 → 0.45, from the new L2 prompt. So the pass is attributable to 5B, but it is fragile: a 0.05 change in μ decides it.
  - **YCB-V ID 1 is lost** to `coacd_timeout` at L1. Its `geometry_pre.json` is identical to 5A apart from the timing field. 5A's CoACD finished in 74 s on the same input; 5B exceeded the 180 s wall-clock limit.
    - So this is a timing-dependent loss, not an effect of the code change. STEER v9.2's "2B keeps 14/20" did not hold.
  - **HB**: unchanged. ID 02 still fails L2 `physics_positive_mass`, at 18.88 kg.
- **Depth carving**: it runs on every track, and its trigger reads only the mesh, cameras, depth and masks (no ground-truth field).
  - Per-track `pose.json` records `applied = false` for 77/77 tracks (TYO-L), 50/50 (HB) and 61/61 (YCB-V), and `after_sha == before_sha` on all of them.
  - So it damaged no solid object, but it also changed no mesh and opened no container (TYO-L still has 5 `container_missed`).
- **Mass, YCB-V (my recompute; grouping key = target ID, one track each)**: the reference is my own Calli table from `c1_mass_verify.py`, 20/20 equal to `d_mass_eval.py`. The positive control is detected.
  - 5B, L2 pass (n = 16): MAPE 53.902%, median APE 41.478%, within ±20% 4/16.
  - 5B, L3 accepted (n = 13): MAPE 59.623%, median APE 48.362%, within ±20% 3/13.
  - Paired with 5A: L2 (n = 16) MAPE 136.616% → 53.902%, median 47.362% → 41.478%, ±20% 4 → 4. L3 (n = 13) MAPE 159.917% → 59.623%, median 53.056% → 48.362%, ±20% 3 → 3.
  - Paired with P4: L2 (n = 16) MAPE 133.363% → 53.902%. L3 (n = 12) MAPE 154.154% → 58.356%, ±20% 3 → 3.
  - VLM A/B v3 (frozen P4 cohorts):

    | Arm | L2: n, MAPE, median, ±20% | L3: n, MAPE, median, ±20% |
    |---|---|---|
    | 2B | 17, 50.803%, 40.569%, 5 | 13, 57.870%, 43.083%, 4 |
    | 9B (valid outputs only) | 16, 50.510%, 45.985%, 5 | 12, 51.971%, 45.985%, 4 |

    On the 12 L3 tracks valid in both arms: MAPE 2B 55.513% vs 9B 51.971%; median APE 2B 36.130% vs 9B 45.985%.
  - Every executor value reproduces exactly.
  - Held-out stratum: NOT_MEASURED. No set was designated held-out before the run, and HB and TYO-L carry no mass reference.
- **FLAG (methodological)**: the YCB-V mass results are development-set numbers.
  - The L2 prompt went from patch_v2 to v3 after reading per-object APE on these same 17 YCB-V tracks (STEER v9.1 §1: retail packages were misjudged as hollow), and 2B vs 9B was chosen on the same tracks.
  - The MAPE drop comes from removing large outliers; the ±20% hit count is unchanged in every paired stratum.
  - STEER v9.2 cites 2B's paired L2 MAPE win but not 9B's lower paired L3 MAPE (51.971% vs 55.513%).
- **HF staging (`rcs-real2sim-assets-v2`)**: `SHA256SUMS.txt` closure 108/108 (listed = present), 0 mismatches; the flipped-hash positive control is detected.
  - Byte-level privacy scan, with a positive control for each of the 7 patterns:
    - `/cephfs`: 0. `root@`: 0. IPv4: 0. Unix absolute paths: 0.
    - E-mail: 0 true (1 match is binary noise).
    - Windows paths: 0 true (161 raw matches, 11 of them inside printable strings, all binary noise such as `}[LOCAL_PATH]`).
    - Names: 6 true (the RED_FLAG above).
  - Count: 35 asset directories, with 0 duplicate (dataset, ID) pairs and 0 duplicate `visual.ply` hashes.
    - Every asset is byte-identical to the source package's `accepted_assets/`, where it was Kabsch-checked: HB 11 from 5B + 1 from GEN_HB_P4; TYO-L 9 from 5B; YCB-V 13 from 5B + 1 from 5A.
    - Both containers (YCB-V ID 14, TYO-L ID 19) pass 3/3 in both engines.
  - FLAG: the 35 pool three pipeline versions, each tagged by `source_phase` and `mass_model`.
    - `hb_id02` (7.963 kg, `solid_volume_v0`, 1,852 faces) is rejected at L2 by both later pipelines (19.1 kg in 5A, 18.88 kg in 5B), and HB has no mass reference, so its mass is unverified.
    - `ycbv_id01` is in the set only because 5B timed out on it.
  - FLAG: README declares `license: mit` for derivatives of three third-party BOP datasets, and no per-dataset terms are recorded. License: NOT_MEASURED.
  - Also not checked by me: README's "MuJoCo 4.2" (NOT_MEASURED), and the vs-initial-baseline figures (151.92% → 35.89%), which I did not recompute.
- **Outputs**: `c4_light_p5b_{tyol,hb,ycbv}.json` (3cfd9fcb…, 59393ec5…, 6fe5e9fc…) with `*_reload.json`; `c4_light_p5b_mass.json` (42ad30a7…); `c4_light_[REDACTED_SECRET_PREFIX]audit.json` (d4bc7ee9…).
