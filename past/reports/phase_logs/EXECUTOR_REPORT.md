# RCS Real2Sim 夜间执行器进度与阶段回执（仅由执行器追加写入）

> **格式规范**：每次重要节点（Preflight 完成、代码修改与 Dry-Run 完成、批量任务启动、异常/告警、某 Phase 全部完成并验收完毕）请在文件末尾**追加**一个带 UTC 时间戳的新章节，严禁覆盖或删改历史记录。
> **心跳文件**：运行期间请每 10–15 分钟覆写 `[LOCAL_PATH]`（单行，纯 LF）。

---
<!-- Executor appends timestamped sections below this line -->


## [PREFLIGHT] 2026-12-21T01:42:39Z · v1.0

**BLOCKED_PREFLIGHT**。未取得现时远端证据，禁止 Phase 1 派发。没有远端命令成功执行，未创建实验目录、启动推理或改变基线。v1.0 的 HALT_REQUESTED 为 FALSE，Phase 2 和 3 均为 FALSE。

| 检查 | 实测与结论 |
|---|---|
| SSH 与 ED25519 | 本机 known_hosts 第 31 行唯一 ED25519 与 [HOST_FINGERPRINT] 一致。按手册参数并限定 ssh-ed25519，StrictHostKeyChecking=yes，[PRIVATE_ENDPOINT] 连接超时，退出 255。未到握手，远端实时指纹未验证。 |
| 主机与时钟 | hostname、date -u 未返回。 |
| GPU 与共享进程 | nvidia-smi 未返回。型号、总量、空闲 ≥ 18432 MiB、利用率与其他任务全部未核实。 |
| cgroup 与存储 | CPU 配额、内存上限与占用、[RUNTIME_PATH] ≥ 50 GiB、[REDACTED_PRIVATE_POSIX_PATH] 和 /tmp 均未核实。 |
| 历史目录 | [RUNTIME_PATH] 下 real2sim_zerotouch/20261221T003829Z、real2sim_5objects/20261220T233457Z 远端状态未知。 |
| 模型 | DA3-LARGE-1.1、SAM ViT-B、TripoSG、Qwen3.5-2B 远端完整性未知。 |
| 运行环境 | 主 venv、da3_env、Isaac Sim 5.1 与兼容 loader 未能检查。 |
| 断线保护 | tmux / screen 可用性未知。没有本轮会话、scheduler.log、events.jsonl 或 resource_usage.csv。 |
| 侦察 A | [RUNTIME_PATH] 与 [RUNTIME_PATH] 无法列举，较大本地 VLM 的有无未知。未下载权重。 |
| 侦察 B | 本地完成，详见下表。 |

连接证据（本机 UTC）。rasdial 无连接，缺少 [PRIVATE_ENDPOINT]/16 活动路由。[REDACTED_PRIVATE_IDENTIFIER]-L2TP 配置中分流及两条私网路由已存在。日志显示背景拨号反复 789，01:37:59 手动 watchdog 与已有拨号冲突返回 756，背景拨号在 01:38:12、01:41:12 返回 789。按 INFRA.md 临时切到 IDCZ 同机房 idcz1，等待其他拨号退出后手动运行 watchdog，01:42:24 仍报 IPsec 789，已核实恢复原 idcz2 及分流。另见 DNS_PIN_REFRESH_FAILED（hosts 写入权限不足），未自行改 hosts、系统路由、其他 VPN 或计划任务。两次手动恢复均未成功，按止损规则停止继续改动，只监看连接与 STEER，等待复检指令。F 盘未挂载，归档工具当前不可用。

### 独立预检 B · 参考质量（只用于离线评分）

核实来源为 [Calli 等 2015 表 II 及续表](https://people.eecs.berkeley.edu/~pabbeel/papers/2015-RAM-YCB-object-set.pdf#page=7)、[2017 表 1](https://personalrobotics.cs.washington.edu/publications/calli2017ycb-data.pdf#page=3)、[NVlabs 类序](https://github.com/NVlabs/PoseCNN-PyTorch/blob/main/lib/datasets/dex_ycb.py) 和 [BOP YCBV](https://bop.felk.cvut.cz/datasets/)。以 BOP 顺序索引 1..20，对照表按 YCB 原始编号连接。11 为壶身，不含盖。21 号不在锁定集。论文数值是参考样品质量，本地模型 ZIP 不含实称质量列。

本地 [LOCAL_PATH] 内 models、models_eval、models_fine 三份 models_info.json 一致，核对 1..20 的文件项、外形尺度和直径。zt_20261221/verified/scoring_only/targets.json 含唯一 ID 1..20，20 份 NPZ 字节哈希逐一匹配。targets_sha256 为 20e110d7faa141cc60882a4369a530bd1e49cbc8c509435141eca5ef5c4b9c8c，source_sha256 为 52b74ae47b64431531f3260913bf11abb5aa69ca3eb17e1efdff662ce54c15f3，与本地冻结清单一致。

| BOP | 场景 | YCB 编号与名称 | 表 II 质量 g | BOP 直径 mm |
|---:|---:|---|---:|---:|
| 1 | 048 | 002_master_chef_can | 414 | 172.06 |
| 2 | 050 | 003_cracker_box | 411 | 269.57 |
| 3 | 049 | 004_sugar_box | 514 | 198.38 |
| 4 | 050 | 005_tomato_soup_can | 349 | 120.54 |
| 5 | 050 | 006_mustard_bottle | 603 | 196.46 |
| 6 | 048 | 007_tuna_fish_can | 171 | 89.80 |
| 7 | 058 | 008_pudding_box | 187 | 142.54 |
| 8 | 058 | 009_gelatin_box | 97 | 114.05 |
| 9 | 049 | 010_potted_meat_can | 370 | 129.54 |
| 10 | 050 | 011_banana | 66 | 197.80 |
| 11 | 052 | 019_pitcher_base | 178 | 259.53 |
| 12 | 051 | 021_bleach_cleanser | 1131 | 259.57 |
| 13 | 049 | 024_bowl | 147 | 161.92 |
| 14 | 048 | 025_mug | 118 | 124.99 |
| 15 | 050 | 035_power_drill | 895 | 226.17 |
| 16 | 055 | 036_wood_block | 729 | 237.30 |
| 17 | 051 | 037_scissors | 82 | 203.97 |
| 18 | 057 | 040_large_marker | 15.8 | 121.36 |
| 19 | 048 | 051_large_clamp | 125 | 174.75 |
| 20 | 048 | 052_extra_large_clamp | 202 | 217.09 |


## [STEER v1.1] 2026-12-21T01:45:23Z · v1.1

收到本地暂存与三分钟探活指令。远端仍处于预检门禁。仅在 phase1_staging 写入本地代码与测试结果，不修改冻结目录，等待 C1 证据再评估额外拓扑修复。探活只读，不主动拨号或调整系统网络。归档 annotate 返回 Errno 2，待导入正文保留在本地工作区。


## [L4 BASELINE] 2026-12-21T01:47:45Z · v1.1

已在 phase1_staging/src/d_mass_eval.py 实现独立离线评估，使用指定 E 盘 Python 与 --baseline-only 读取本地冻结 scored.json、results.csv 和 VLM 结果。核对 ID、分层、接受状态与质量/体积/密度一致性。另用 PowerShell 按 100 × |预测克数 / 参考克数 − 1| 独立复算均值和最大值，两套结果吻合。分母仍为 20。

| 基线集合 | n | MAPE | APE 中位数 | 最大 APE | 质量唯一值 |
|---|---:|---:|---:|---:|---:|
| L2 PASS | 10 | 151.919584% | 86.464508% | 911.235955% | 5 |
| L3 accepted | 5 | 67.837658% | 89.389920% | 97.568093% | 2 |

协议里的 67.8% 对应最终通过的 5 件。L2 中 ID 11 的预测 1800 g 对壶身参考 178 g，单件 APE 911.236%，保留该值。12.5 g 和 120 g 合占 L2 的 7/10、L3 的 5/5。后续同时报告各层全集与共同 ID 交集，避免因通过集合变化误读效果。输出位于 phase1_staging/baseline_scores/mass_error.csv 和 mass_error_summary.json。results.csv SHA-256 为 e8a35bc41f664b7a575f89cf3afc983356895dcac84c5a8b0224e46dd1f17c5b。

首版探活命令因本机字符串拼接解析失败，修正后 01:46:14 UTC 发出首轮 5 秒探针，SSH 255 超时，未拨号。


## [STEER v1.2] 2026-12-21T01:51:05Z · v1.2

收到磁盘保护及四图 Dry-Run 增量。远端已连通，两个 ZIP、两组文件清单和四套权重已完成校验。继续核对几何环境依赖路径、共享区模型目录。只在新阶段目录存放缓存和 scratch，启动前按指令检查 C1。


## [PREFLIGHT RECOVERED] 2026-12-21T01:53:44Z · v1.2

**远端硬门禁全部通过**。01:49:10 UTC 探活看到 [REDACTED_PRIVATE_IDENTIFIER]-L2TP 和 10.210 路由恢复，SSH 退出 0。正式批处理仍须完成单测、四图试跑及 STEER 复查。

| 项 | 现场证据 |
|---|---|
| SSH | [PRIVATE_ENDPOINT]。known_hosts 唯一 ED25519 为 [HOST_FINGERPRINT]，强制 ssh-ed25519、StrictHostKeyChecking=yes，禁用主机密钥自动更新，正常握手并执行只读预检。 |
| 主机、时间 | [REDACTED_PRIVATE_IDENTIFIER]0-0，date -u 为 2026-12-21 01:49:43 UTC，01:53:17 UTC 再查。 |
| GPU | NVIDIA A100 80GB PCIe #0，总 81920 MiB，已用 5670，空闲 75484 ≥ 18432，利用率 38–44%。PID 64411 占 5625 MiB，C 与 C+G 显示同一 PID。按其他共享任务保护。 |
| cgroup v1 | CPU 3200000/100000 = 32 核。内存限 53687091200 B，首次占用 45768847360 B，cache 30349078528，RSS 11959050240，shmem 1373425664，RSS+shmem 约 12.42 GiB。历史 failcnt 44797130，不能归因本轮。 |
| 存储 | [RUNTIME_PATH] 余 3517393666048 B，约 3276 GiB。[REDACTED_PRIVATE_POSIX_PATH] 与 /tmp 所在 overlay 各报 10412052480 B，约 9.70 GiB，利用率取整 100%。HOME、TMPDIR、XDG_CACHE_HOME 已核对 setup.sh，指向本轮 CephFS work，tmux 将使用专属 socket。 |
| 冻结目录 | BASE 和 OLD 两处路径均存在。核对 BASE 清单 2271 个路径、OLD/delivery 459 个路径，源码、原始及计分输入和顶层文件哈希匹配，两个 ZIP 对应 sidecar 全量 SHA-256 均通过。BASE ZIP 为 7dc8d66eabdbd11364a4c7ce3a7827dc850e9768aa6980f9b62cd1a934889237，OLD ZIP 为 e68b0c42780d68f1efec73d4abbeaf4f3455d3b591159ac97ae45097c9d2ccb2。 |
| 权重 | 对照 info.json、weight.json、release.json、delivery/environment.json 实算 DA3-LARGE-1.1、SAM ViT-B、TripoSG 9/9 和 Qwen3.5-2B 11/11 文件摘要，全部一致。 |
| 运行环境 | 主 venv Python 3.11.16，PyTorch 2.11.0+cu128、Trimesh 5.2.5、CoACD 1.0.14、MuJoCo 4.2.0、USD Core 26.8。da3_env Python 3.11.16，首次裸环境查不到 fast-simplification，按 dispatch.py 的 UPATH 重查并导入 NumPy 1.26.4、Trimesh 4.5.1、fast_simplification 0.2.0。原兼容 loader 调用 Isaac Python 成功，isaacsim 与 extscache-physics 5.1.0.0，未启动仿真。 |
| 会话 | /usr/bin/tmux 3.0a 可用，默认 socket 未见运行会话，screen 不可用。 |
| 侦察 A | [RUNTIME_PATH] 七个可读配置中仅 Qwen3.5-2B 有 vision_config，Mistral-7B、Qwen2.5-7B-Instruct、Llama 2 三种与 Llama 3 70B 均为文本架构。另一个 llama-3-8b-hf 链接不可解析，未计可用。[RUNTIME_PATH] 顶层及代码、环境、迁移、备份、产物等 12 处目录未发现额外 VLM 候选，限定深度的补充搜索仍在进行。锁定 [RUNTIME_PATH] 离线试跑，未下载权重。 |
| 侦察 B | 前述 20 行 ID 表与质量来源不变。远端 targets.json、source_manifest.json、results.csv 实算 SHA-256 与本地逐项一致。 |

STEER v1.2 的 HALT_REQUESTED、ROLLBACK_REQUESTED、Phase 2/3 均为 FALSE。未改动已存在的远端目录、模型或环境。


## [PHASE 1 TESTS] 2026-12-21T01:59:35Z · v1.2

已在 [RUNTIME_PATH] 仅复制指定的 src、setup.sh、start.sh、raw、source_manifest.json、scoring_only。复制后根目录清单无旧输出、配置或 dev_set_manifest。HOME/TMPDIR/XDG_CACHE_HOME 与 tempfile 实测均在该目录的 work 下。

- 本地 E 盘及远端 Python 语法与单测通过。L1 实际简化 39156 → 38000 面后闭合性和正体积丢失，Euler −578 → −577，守卫保留原闭合网格。原清洗误删 2 面案例回退后保留 38000 面、Euler 2、0.0006157003184180701 m³。碎片、越界尺寸拒绝测试通过。
- L2 九键、枚举、数值、重复字段、上下界与摩擦负例能拒绝。合成体估算 0.1154999996 kg，独立子进程 USD/XML 重载及独立四面体复算通过。篡改 physics 质量、提示词哈希或 XML 质量均触发拒绝。
- 本地与远端四份待改源码最初哈希一致。发现 12 个冻结脚本为 CRLF，已在隔离副本仅转 LF，逐份 AST 一致，记录在 work/preflight/lf_only.json。L0 与 L3 无逻辑改动。四图试跑已在 work/dryrun_vlm/attempt_1 启动。
- 共享区附加 6 层全树查找长时间等待 CephFS 元数据。为降低共享 I/O，在核对 PID 和完整命令后只终止了本轮附加 find（首次 pidfd_open 接口不可用，改用精确命令核对，退出 143）。定点检查未发现更大 VLM，未对深层任意目录作穷尽结论。


## [VLM DRY-RUN 1] 2026-12-21T02:05:40Z · v1.2

work/dryrun_vlm/attempt_1。Qwen3.5-2B 本地离线，严格 9 键 JSON 通过 4/4。按指令顺序 s049_t01、s048_t02、s052_t02、s055_t01 分别给出 plastic / filled_granular_or_dry 600，aluminum can with food contents / filled_granular_or_dry 1000，plastic / filled_liquid 1000，wood / solid 600 kg/m³。实测试跑脚本计时 455.49 s（含冷导入），PyTorch 分配峰值 4321.55 MiB，末次整卡空闲 70692 MiB。2 档数值，第三张的理由把标签图案当作真实装液的依据，照片中没有可见填充证据。按 v1.2 的物理合理性要求，改用通用的可见证据和占空体积规则复测，保留第一轮。未使用分数或参考质量调参。C1 暂未产出。


## [VLM DRY-RUN 2] 2026-12-21T02:07:59Z · v1.2

通用提示词第一次修订试跑 4/4 JSON 合法，顺序同前。s049_t01 cardboard / hollow_empty 1000 [1000,1000]，s048_t02 aluminum can / filled_granular_or_dry 900 [800,1000]，s052_t02 plastic / hollow_empty 1000 [1000,1000]，s055_t01 wood / solid 600 [500,800] kg/m³。总计时 32.88 s，PyTorch 峰值 4329.82 MiB，末次空闲 70642 MiB。尽管程序完成，语义与密度未能一致，两个 hollow_empty 使用了壁材级密度。判定第一次提示词修复未通过物理合理性检查，保留 attempt_2，按止损上限只再改一次通用提示词。依赖导入检查在 CPU 上通过，耗时 304.3 s。


## [STOP LOSS · VLM DRY-RUN 3] 2026-12-21T02:14:24Z · v1.2

**已停止此方向并冻结现场，尚未放行正式批处理**。通用提示词第二次修订 4/4 严格九键通过，4 个点估计互异。两轮修订均未解决内部状态与密度矛盾。按用户绝对红线第 5 条及 v1.2 物理合理性门禁，不再改提示词，不填值、不改密度、不择样、不派发 20 件。请审核官通过 STEER 明确后续处置。结构检查的 ok=true 只代表合法 JSON 且存在不同密度，不能代表物理合理性。

| 顺序 | 轨迹 | 材质与内部状态 | kg/m³ | 区间 | 静/动摩擦 |
|---|---|---|---:|---|---|
| 1 | s049_t01 | plastic · hollow_empty | 1200 | 1000–1200 | 0.35 / 0.25 |
| 2 | s048_t02 | steel can with plastic label · filled_granular_or_dry | 950 | 800–1100 | 0.35 / 0.25 |
| 3 | s052_t02 | polymer · hollow_empty | 1000 | 1000–1000 | 0.35 / 0.25 |
| 4 | s055_t01 | wood · solid | 600 | 500–800 | 0.35 / 0.25 |

一次统一解码的两个空心样本都给出接近实心壁材的有效密度，第三张仍给退化区间。参考量纲中的空心薄壁件为 50–250 kg/m³，此处仅据语义和量纲诊断，不作为生成阈值。三次试跑总计时分别为 455.49、32.88、222.58 s。第三次 GPU 分配峰值 4321.49 MiB，末次整卡空闲 70692 MiB。未观测到 OOM。末版 src/props.py SHA-256 为 0f30e15f311d15882d7efa5cd85dd443cf08d39ee4860e8f1758181e7a914d24。远端 [RUNTIME_PATH] 下保留 dryrun.log、summary.json、objects/*/vlm.json 与输入图。脚本 run_phase1_all.sh 已通过语法检查但未执行。没有正式 batch.json、tmux 会话或阶段 ZIP。Phase 2/3 均未触碰。


## [DRY-RUN EVIDENCE] 2026-12-21T02:16:20Z · v1.2

三轮实测的 54 个文件已从服务器只读拉回 [LOCAL_PATH] SHA-256 与远端一致（父目录 evidence.sha256）。每个 attempt_N 下另附从冻结源码和各次改动还原的 props.py，3/3 与该轮 summary.json 里的 props_sha256 字节一致。02:14:41 UTC 复核正式 inputs/、objects/ 仍为空，batch.json、调度日志及运行会话均未创建。C1 截至 02:15:56 未见。等待新 STEER，保留止损状态。


## [STEER v1.3] 2026-12-21T02:25:26Z · v1.3

按裁决解除试跑止损。已在本地恢复 attempt_1 版 props.py，SHA-256 和 LF 校验通过。停止调提示词，保留遮挡与不可见内容物误差。其他已测脚本不调整。远端恢复及启动前校验进行中。


## [PHASE 1 LAUNCHED] 2026-12-21T02:25:53Z · v1.3

02:25:41 UTC 已在 [RUNTIME_PATH] 通过 tmux -S [RUNTIME_PATH] 的专属会话 r2s_20261221T015359Z 启动 bash run_phase1_all.sh。freeze 退出 0。入口 work/steps.tsv、work/supervisor.log 记录状态和退出码。启动实测空闲 75628 MiB、CephFS 3275.83 GiB，RSS+shmem 11.86 GiB，CPU 约 1.48 核，HOME / TMPDIR / XDG_CACHE_HOME / tmux socket 全在 work 内。正式对象、输入与日志启动前为空。

两端恢复的首轮 props.py 实算 c727bd6c1ba4bdf0984a9b8ef9384a8853cf282c666f6aa23713d6e2d46c3450，d_audit.py 实算 80aa4e6b807e6945a0507ad1398a428ebd04fc15ef7d7e65fc38749fd23b2d72，原首轮的独立重载、积分及篡改负例已通过。启动前复读 v1.3，未改网格策略或判定条件，不启动后续阶段。


## [PHASE 1 MONITOR] 2026-12-21T02:36:43Z · v1.3

02:36:35 UTC，tmux 活跃。批次已运行约 647 s，3 个场景完成 L0 生成，1/8 场景封存。15 条匿名轨迹已完成重建和位姿，10 次碰撞几何通过，8 次 VLM 与导出已通过。尚未进行目标评分。已有几何未封闭、尺度、静置位移和倾角失败，未见基础设施错误或 OOM。627 个样本中 GPU 已用峰值 24628 MiB，CPU 峰值 23.004 核，RSS+shmem 峰值 21.435 GiB，含文件缓存计费峰值 49.985 GiB。共享环境计费峰值接近 50 GiB，非文件占用未触发 40 GiB 背压。


## [PHASE 1 OBSERVATIONS] 2026-12-21T02:37:08Z · v1.3

02:36:57 UTC 只读查看预检关注轨迹的生成证据，不回馈模型。s050_t00 触发 raw 回退，CoACD 10 块，双引擎均 PASS。s049_t00 简化触发失去闭合、体积与 Euler 变化保护，最终闭合，CoACD 48 块，几何判断 is_container=false，两引擎均静置位移未过。s048_t00 与 s048_t03 均触发 fragmentation 回退，最终仍未形成闭合正体积。此为轨迹状态，计分归属以封存后的独立评分为准。cgroup 内存控制 under_oom=0，oom_kill=0。


## [GENERATION SEALED] 2026-12-21T02:46:29Z · v1.3

02:46:10.454348 UTC 八场景 48 条候选已封存。batch.json 墙钟 1221.942037 s。start、冻结哈希复查、score 和 perf 退出 0。初评分 6/20，L0 首败 5、L1 首败 4、L2 首败 0、L3 首败 5。perf 统计 280 个调度任务，基础设施错误/重试清单为空。独立审计和打包进行中，暂不作为验收结论。

保留匿名轨迹异常。s057_t00 触发冻结的 CoACD 180 s 限制，含前后处理的 collision 时间 188.143 s，日志以 TIMEOUT 结束。s049_t05 的 CoACD 输出仅有 3 点，Qhull 要求至少 4 点。s050_t04 与 s050_t05 的 TripoSG 输出 None，pipeline_triposg.py 第 315 行 astype 异常。均由冻结判据记录为 FAIL，没有重跑、绕过或改参数。


## [PHASE 1 COMPLETE] 2026-12-21T02:52:11Z · v1.3

**实测 6/20（30%），较基线多 1 件、增加 5 个百分点。执行与完整性审计通过，容器落杯门槛未达成，等待审核官裁决。** 新增通过 ID 05，保留原通过 ID 03、06、07、08、12。已按 v1.3 锁定 attempt_1，未继续调参。没有改动或启动 Phase 2/3。

### 20 件冻结口径

| 层 | 基线进入 → 通过 | 本轮进入 → 通过 | 本轮首败 | 上游未过 | 基础设施错误 |
|---|---:|---:|---:|---:|---:|
| L0 | 20 → 15 | 20 → 15 | 5 | 0 | 0 |
| L1 | 15 → 10 | 15 → 11 | 4 | 5 | 0 |
| L2 | 10 → 10 | 11 → 11 | 0 | 9 | 0 |
| L3 | 10 → 5 | 11 → 6 | 5 | 9 | 0 |

- ID 05 的清洗保护保住原 38000 面闭合体和 10 个 CoACD 块，591.07 g，双引擎通过。碗 ID 13 的简化保护保住 39156 面源网格，碰撞处理通过，但 aperture_screen 报 discontinuous_lip（17 个扇区），判 container_missed。马克杯 ID 14 和 ID 01 回退后仍不闭合。ID 09 尺度未过。**落杯进入 0/2，双引擎 3/3 通过 0/2，两个容器的两侧结果均为 NOT_TESTED**。匿名候选运行的普通静置不计为容器试验。
- L0 五件 ID 02、04、15、17、20 仍未过六帧 0.50。L3 首败中 ID 10 的 MuJoCo 位移 26.67 mm，ID 11 的 PhysX 倾角 7.25°，ID 16、18、19 的 MuJoCo 倾角依次 19.93°、8.36°、5.42°。匿名轨迹异常另见 GENERATION SEALED，均原样保留。

### L4 离线 YCB 质量误差

| 口径 | n 基线 → 本轮 | MAPE % | APE 中位 % | 最大 APE % | 质量唯一值 |
|---|---:|---:|---:|---:|---:|
| 各轮 L2 全集 | 10 → 11 | 151.920 → 136.857 | 86.465 → 46.023 | 911.236 → 1147.711 | 5 → 11 |
| 各轮 L3 全集 | 5 → 6 | 67.838 → 29.707 | 89.390 → 37.838 | 97.568 → 51.214 | 2 → 6 |
| L2 共同通过 | 10 → 10 | 151.920 → 150.345 | 86.465 → 46.268 | 911.236 → 1147.711 | 5 → 10 |
| L3 共同通过 | 5 → 5 | 67.838 → 35.252 | 89.390 → 46.023 | 97.568 → 51.214 | 2 → 5 |

本地独立按两份 results.csv 与同一官方表复算。L2 的 11 个预测全部不同、有效密度 6 种。共同 L2 样本中 6/10 的绝对百分比误差下降，均值只降 1.575 个百分点。ID 11 采用 filled_liquid 先验，2220.92 g 对壶身参考 178 g，APE 1147.711%，保留在全集内。L3 通过集合的改善不能外推到全部目标。参考表、来源、缺值和交集见 scores/mass_error.csv、scores/mass_error_summary.json。

### 时间、资源与审计

- batch.json 开始 02:25:48.512319 UTC，结束 02:46:10.454348 UTC。墙钟 1221.942 s（20 分 21.94 秒），基线 1146.854 s，增加 75.088 s。合格产出 17.68 件/时。未加总各步骤，预检、试跑、评分、打包、下载另计。总控在 02:25:41 UTC 启动，02:47:34 UTC 退出 0，14 个步骤退出码全部为 0。tmux 已正常结束。
- 1177 个样本中整卡已用峰值 24640 MiB，最少空闲 56514 MiB，利用率峰值 100%，单任务 PyTorch 记录最大 8311.50 MiB。容器 CPU 峰值 25.135 核，RSS+shmem 26.182 GiB，含缓存计费 49.985 GiB，oom_kill=0。共享读数含其他进程，约 1 Hz。按任务区间独立复算实际并发峰值 / 上限 GPU 1/1、pose 1/2、collision 3/3、export 2/2、mj 2/2、kit 1/1。CoACD 线程上限 4。
- 远端 review.py verify 退出 0。本地解压后用 E 盘 Python 再运行 d_audit.audit，均为 audit_ok=true、verified=20、accepted=6、errors=[]、infrastructure_retries=0、infra_errors=[]。48 条匿名轨迹，280 个调度任务，1640 个文件摘要。scored.json SHA-256 为 a95be986e7dd1dee19eb03b2274896f25a706c565d3abde9d2ade3ea3df0d333。
- 仅 geom.pose 增边邻接、封闭性、体积、Euler 和退化面守卫，collision.geometry 保留清洗前闭合体，props 单次预测语义和密度，Python 按有符号体积计算质量与惯量，d_audit 独立复核原答、模板、积分和 USD/XML，新增离线 d_mass_eval。冻结源码比较只列上述四个原文件和一个新增文件，其余仅 LF 规范化。锁定 8 场景和 20 件输入 SHA 与基线一致，原 CoACD、开口、L0、L3 逻辑和阈值均保持。

### 交付与校验

- 远端 [RUNTIME_PATH]
- 下载前 C 盘可用 10696118272 B。已保存 [LOCAL_PATH] 及 .sha256。两端 ZIP 422965479 B，SHA-256 **97e15a42e8dcb972676ae40aa7219e146f2192e8c83f9aa6af531bd1486ed5e4**。压缩包使用原 pack.py 生成，校验后以 Phase1 文件名交付。
- 本地 [LOCAL_PATH] 已核验提取 2453 项，其中 SHA256SUMS.txt 所列 2452 项全部匹配。先按远端清单核对关键文件 207 份。按 REPRODUCE.md 的布局从 ZIP 内 metadata/run_phase1_all.sh 恢复工作根目录的同哈希入口，逐个校验 run_config.json 所列源码。补充文件为 download_receipt.json、work/steps.tsv、work/supervisor.exit、work/supervisor.log、work/transfer.json 和试跑证据目录。
- 完整清单 SHA256SUMS.txt 的 SHA-256 为 3cc0dbe530429012e4c7c9e58d0db8697cf707f0508f74d08f804c4122d5c5b5。关键文件如下。

| 路径 | SHA-256 |
|---|---|
| SUMMARY.md | 8c65a95cddcb7720f4249fff180e04cd17d86aef067f9b979f80fae9cd18a60b |
| results.csv | 0a1ffe6ede43ebf6ab1fe0857e537014479121a14daeb3da5e57aa4a621bbecf |
| failure_breakdown.csv | 6ee0ca59f3a8aa1d0dd393f9f904ed849da372fcba95461b388f6d3dc57d4542 |
| independent_audit.json | 89ba782e730e374e01ef580718c8edd8aa718ab060b350d62cd51e637ec2b789 |
| performance.md | a082791de756a2da378e4c6d2dbb24dd82fedc95372542f4a6e94df89cbbabe9 |
| scores/mass_error.csv | 1ad89f773802a426b3902c026bb6214570d8544764a44584a8e210a10271659d |
| scores/mass_error_summary.json | 92399c8295a19ae2022e812597c4d541368eaa08e73424985df5ed3f995726ec |
| run_config.json | 9e4d78a9b28f4bcb21197982854d4f5d2da56416f332402ac38104ee01c81ca5 |
| batch.json | dac2a83592f1b2f92be993fa15b30c7af34d7096e6c7d1a12b71225f936aa159 |

转入 WAITING_AUDIT_PHASE1，等待 STEER。


## [STEER v2.0] 2026-12-21T02:55:01Z · v2.0

收到 Phase 1 独立审核放行。Phase 1 目录已作为只读对照。按 C2b-B 开始独立 Phase 2 预备，只加刚体预沉降、配套几何核验与报告，模型、CoACD 参数和 L3 判据冻结，不启动 Phase 3。


## [PHASE 2 LAUNCHED] 2026-12-21T03:03:43Z · v2.0

按 v2.0 新建 [RUNTIME_PATH] P1 的 src 源文件、setup.sh、start.sh、raw、source_manifest.json 及封存的 scoring_only。缓存、套接字、临时目录和 HOME 全在 work/。冻结与独立锁定检查退出 0，8 场景、20 个目标。生成工人不读取评分数据。2026-12-21 03:03:10 UTC 启动 tmux r2s_20261221T025749Z，03:03:12 UTC 开始 start.sh，已见 048/l0 运行记录。启动前整卡可用 75612 MiB，非文件内存 11.88 GiB，CephFS 剩余 3275.83 GiB。监控 work/steps.tsv、work/supervisor.log、logs 和 resource_usage.csv。未进入 Phase 3。

- 先读原型 SHA-256 a224195789a56a66a38790ad1ee378e923e7a82b1c6aaf2ff8b4403300e1d857 与 C2b 报告全文，采用 B。视觉网格用双精度 PLY，所有碰撞片按同一 R 变换。保留原始网格副本与散列，落盘复读后核对顶点、面数组、颜色、体积、凸性和开口。独立审计复算相机外参及刚体约束，另逐个复核匿名 geometry.json。报告分列独立 PhysX 和两档实转角。P1 的 L0、geom、props、sim、kit、d_mass_eval 等文件逐字节保持，CoACD 函数未改。
- 仅新增 support_adjust.py 8a533751e1b54c26933dd4f5c4a4dd0ea088b9f7d42ea97db80809f581642807。改动 collision.py 32a7d1fc779222fa72730565b86bd8263cd2aae8fb4e8b8668a90bd0c771b518、d_audit.py ee890d80a34a958332fe3cfea1e37fff6a4cb6e75dcfc3a3836b7fd257a04c60、d_report.py 46cc12ded33390d5dd4a2d9045025e69f10c1e7ee6a80c3796b3e5311bc5002a。外层 run_phase2_all.sh 5057f58fcf2a40d105ea6850addb2e105981f53fe89025edc1a9bfe6bd1f04ec。
- 本地与远端语法、纯 LF 和 SHA 通过。隔离单测只在临时目录读取两个 P1 盲几何样本，用合成密度测试导出，未作 VLM 推理或 L3 验收。s055_t01 / s049_t01 在本地 MuJoCo 3.12 为 10.42054° / 1.33599°，远端 4.2 为 10.74389° / 1.34431°。远端视觉网格相对体积变化 0 / 0，凸包最大 6.91e-16。d_audit.geometry 与 props.verify 独立子进程及直接重载均 2/2 通过，篡改 R、体积、相机位置及角度上限全部被拒绝。用模拟开口与空腔回调验证容器两向保护，真实容器效果待测。日志见 work/preflight/support.tests.log、本地 phase2_staging/local.tests.log。


## [PHASE 2 BLIND DIAGNOSTICS] 2026-12-21T03:25:00Z · v2.0

03:24:37 UTC，6/8 场景已封存。匿名候选有 25 条 geometry.json，其中调整 24、超限回退 1，最大实际调整 28.9761°，最大视觉相对体积差 3.01e-16。s049_t05 在 CoACD 生成后构建凸包时触发 QH6214，3 点不足以产生四面体。s052_t01 的 coacd_01.log 记录库内计算 125.553 s 后 48 块，随后 TIMEOUT，冻结的子进程上限 180 s，整个碰撞任务耗时 210.495 s。s050_t04 与 s050_t05 在 TripoSG 各自出现 NoneType.astype。均保留首次 FAIL，无修复或重跑。这里统计匿名候选，最终 20 件结果以离线评分为准。当前没有 INFRA_ERROR 或 OOM。


## [PHASE 2 GATE SHORTFALL] 2026-12-21T03:29:00Z · v2.0

8/8 封存。生成实测 1421.439 s。初评 7/20，独立审计 audit_ok=true，verified=20，errors=[]，0 次基础设施重试。新增 ID 11 和 19，P1 仅保住 5/6，未达 v2.0 的 6/6 与 9–11/20 预期。ID 07 在 L2 首次调用返回仅 category/material/internal_state 三字段，vlm_fields，未手补、未重试。两轮 crop 与 VLM 输入散列均相同，模板和生成参数冻结，实转 0.51969° 后尺寸占位内容从 [106.31,35.79,90.43] 变为 [106.09,35.79,90.98] mm。ID 10 和 18 的 PhysX 最大倾角 70.432° 和 10.343°，ID 16 的 PhysX 穿透 2.463 mm，均维持失败。ID 11 实测稳定但约 1147.71% 质量误差进入通过集，L3 MAPE 上升到 193.267%。未启动 Phase 3。等待 ZIP 完整核验和审核官裁决。


## [PHASE 2 COMPLETE] 2026-12-21T03:34:03Z · v2.0

**执行与文件核验完成，v2.0 科研放行条件未满足。** 20 个锁定目标通过 7 个，较 P1 净增 1。原 6 件保住 5 件，未达到 6/6 和预期 9–11/20。通过 ID 为 03、05、06、08、11、12、19。保留全部首次结果，等待审核。没有启动 Phase 3。

### 三轮同口径比较

|轮次|L0 → L1 → L2 → L3 通过数|首次通过率|MuJoCo 通过/实测|独立 PhysX 通过/实测|双引擎容器 3/3 达标数|批处理墙钟 s|件/小时|
|---|---|---:|---:|---:|---:|---:|---:|
|Baseline|15 → 10 → 10 → 5|25%|6/10|5/10|0/2|1146.854|15.70|
|Phase 1|15 → 11 → 11 → 6|30%|7/11|7/11|0/2|1221.942|17.68|
|Phase 2|15 → 11 → 10 → 7|35%|10/10|7/10|0/2|1421.439|17.73|

三轮两件目标容器均未进入计分落杯测试。P2 的 ID 13 盲开口探测原本就为阴性，旋转 23.1633° 后仍为阴性，离线按 container_missed 失败。当时按盲判非容器采用 30° 上限。ID 14 网格未闭合。20 件 IoU 与 P1 逐项相同，02、04、15、17、20 低于 0.50。其他 L1 失败为 01 未闭合、09 超出尺寸范围。

### 角度与跨引擎证据

|ID|相对 P1|实转 °|MuJoCo 最大倾角 °|PhysX 最大倾角 °|PhysX 最大位移 mm|PhysX 穿透 mm|
|---|---|---:|---:|---:|---:|---:|
|11|新增通过|1.90165|0.05667|0.56787|1.02708|0.08113|
|19|新增通过|5.04954|0.26330|1.55964|1.18673|0.10206|
|10|仍失败，PhysX 倾角|28.97613|0.20221|70.43200|5.54301|0.65631|
|16|仍失败，PhysX 穿透|10.74389|0.41553|4.45350|1.92096|2.46255|
|18|仍失败，PhysX 倾角|6.77951|0.53384|10.34346|1.09558|0.30777|
|07|从通过回退到 L2 失败|0.51969|未测|未测|未测|未测|

- 通过 L0 的 12 个目标实际施加旋转。0° < θ ≤ 15° 共 10 件，MuJoCo 9/9，独立 PhysX 7/9，双引擎 7/10。15° < θ ≤ 30° 共 2 件，MuJoCo 1/1，独立 PhysX 0/1，双引擎 0/2。其余 8 件未计调整。预沉降和验证共用 MuJoCo，因此 10/10 只说明同引擎静置通过。PhysX 未通过的 3 件全部判失败。
- 全部匿名几何 32 份，31 个 adjusted、1 个 cap_exceeded 原姿态回退。原面数组与顶点颜色一致，逐顶点刚体关系及凸包性质均通过。视觉网格最大 |ΔV|/V 为 3.00625e-16，凸包最大 5.84309e-15。严格小于 1e-8。实际轴对齐包围尺寸随刚体旋转更新。
- P1 对 P2 的 12 个匹配调整件，旋转前 visual.ply 和每个 hull 的散列均相同，输入裁剪、VLM 图片、模型路径、提示模板及生成参数均相同。模板中的实测尺寸会改变。ID 07 从 [106.31,35.79,90.43] 变为 [106.09,35.79,90.98] mm，单次输出只有 category、material、internal_state，缺少 6 个字段。保留 vlm_fields，无人工补全、重试或旧值替换。05、10、18、19 的有效密度也发生变化，因而本轮同时受姿态与重新估计的物性影响。

### L4 官方参考质量误差

|轮次|L2 n|L2 MAPE %|L2 中位 APE %|通过集 n|通过集 MAPE %|通过集中位 APE %|
|---|---:|---:|---:|---:|---:|---:|
|Baseline|10|151.920|86.465|5|67.838|89.390|
|Phase 1|11|136.857|46.023|6|29.707|37.838|
|Phase 2|10|146.260|44.782|7|193.267|46.023|

三轮共同 L2 n=9 的 MAPE 为 164.819% → 161.359% → 162.178%，共同通过 n=4 为 75.840% → 31.262% → 31.262%。仅对 P1→P2 共同 L2 n=10 为 145.421% → 146.260%，共同通过 n=5 为 25.405% → 25.609%。ID 11 预测 2220.925 g，参考 178 g，误差 1147.711%，P1 与 P2 预测值相同，进入 P2 通过集后显著抬高均值。完整清单 scores/mass_error.csv，比较见 scores/mass_error_summary.json 及 scores/vs_phase1/mass_error_summary.json。

### 执行、资源与完整性

- 03:03:12.724–03:26:54.163 UTC 真实生成墙钟含预热和排队，03:03:10–03:29:14 UTC 含冻结、评分、审计及打包共 1564 s（秒级时间戳）。8 场景、48 条匿名候选、273 次操作。15/15 个外层步骤退出码 0，infrastructure_retries=0，infra_errors=[]。另有 s057_t00 发生第二个匿名 CoACD 超时，未重跑。无 OOM。
- 1365 个样本，共享整卡峰值 24640 MiB，最低空闲 56514 MiB，单任务 Torch 记录峰值 8311.503 MiB。cgroup CPU 峰值 32.025 核，RSS+共享 26.025 GiB，含缓存计费 49.988 GiB。并发峰值 GPU 流水 1、姿态 1、碰撞 3、导出 1、MuJoCo 1、PhysX 1。
- 服务端与本地只读重算 audit_ok=true，verified=20，accepted=7，errors=[]。两侧 32 个匿名几何证据、计分判定、1613 份文件核验结果一致。用逐行结果独立复算三轮 MAPE、交集、并发和资源峰值。初次预拉 204 份文件后全量核对因尚缺 scored.json 正确中断，完整解压后重验 PASS。
- 服务器 [RUNTIME_PATH] [LOCAL_PATH] work/steps.tsv、supervisor.log、supervisor.exit 和 transfer.json，四份散列与远端一致。下载前 C 空闲 10265329664 字节。[LOCAL_PATH] 共 442534249 字节，远端 sha256sum -c 及本地完整 SHA-256 一致。3257 个清单条目全部复核，连同 SHA256SUMS.txt 共 3258 个归档成员逐个落盘校验。download_receipt.json 记录核验回执。
- SHA-256 清单如下。

|文件|SHA-256|
|---|---|
|Real2Sim_Phase2_A100_20261221T025749Z.zip|bef0b09ce5d3037f529643d61ba93a0dd5c7c9fc609d66b950bdfd5ff707179a|
|SHA256SUMS.txt|d949e97b9d11fa833898ce174dc885d4add86851911df5dbaaa3fb766e648803|
|results.csv|61bafdcbe1a3a34d0113cdb698ed75af9301f7c93323c9f576ccc32ea0c1e6f0|
|independent_audit.json|c5849a7e067c89490bddcd274aff8ae111164416e94fa6a4314320b23066001c|
|SUMMARY.md|5ad0bf68fb87a9b6fbc6e1ab7998fad136fe0ed8d18236df6714017c259d5ad7|
|scores/mass_error_summary.json|e759e880cf749e64f4c94dc2ff0b636937047b6af5e065d74417353462b67ad0|
|scores/vs_phase1/mass_error_summary.json|c687a0f7b4210919bf81de43f18d30a92da8406c25bfb9b4425c8f4dae8e21d8|
|work/steps.tsv|b1f1bf8a85b2e166c9c82808a58231161b170ad2647d5b297459359688fb05e4|

转入 WAITING_AUDIT_PHASE2，保留 P2 首轮现场。等待 STEER 新版本。


## [STEER v2.5] 2026-12-21T03:37:38Z · v2.5

收到封存裁决，P2 已设为只读对照。仅执行授权的 P3-0 SAM 诊断与 C1b 31 图 TripoSG 拓扑 A/B，全量未授权。


## [PHASE 3 DIAGNOSTICS START] 2026-12-21T03:39:36Z · v2.5

隔离目录 [RUNTIME_PATH] README 核验 SAM 脚本 63e158cd8d2cb63d6e30a2b5219bfc5854c6b815627355f848214ad5d24e0526、A/B 脚本 4536b542dbfeafa1ada19c4a511ea19292a1bca3edff251f614fc18091bc06bc、manifest.json 6083c121752346002bb11b2a1fc12bf3e6a11c25c2ca8522823d20e20e58d904。30 张裁切图与清单一致，5 张原视角与 P1 对应 crop.png 字节匹配，额外对照图 71b5a6e4… 匹配。远端 stage.sha256 34/34，语法与 LF 通过。在新目录 source 冻结 P1/setup.sh，UPY -B、PYTHONPATH=UPATH，HOME/TMPDIR/XDG 缓存和 tmux socket 位于新目录 work 下。03:39:23 UTC 开始 P3-0，限定 048 050 051，无 GT。外层 run_diag.py 单独记录两项退出码、墙钟和资源并监视异常。


## [P3-0 READY] 2026-12-21T03:43:58Z · v2.5

P3-0 退出 0。A100 80GB PCIe，UPY Torch 2.11.0+cu128。03:39:23.584–03:43:06.879 UTC 墙钟 223.296 s，脚本内部 162.165 s（load 120.214 s），Torch 峰值 4345.58 MiB。212 条共享采样峰值 10713 MiB，最低空闲 70440 MiB。三个场景 18 帧共 2284 个候选，1413 个通过特征筛选。18/18 条轨迹 repro_mean_iou 全部 1.0，3/3 feature_pass_counts_match_run=true，SAM_NONDETERMINISM 全 false。已逐个验证 JSON、NPZ 及日志 SHA-256，在本地解包 masks 后逐个核对面积与各帧数量，未读 GT。产物 [LOCAL_PATH] 已就绪。summary.json SHA-256 b47a1981ef50e2ecd59993aa36e6f0da582a984cd80f39600bd4bfe1fdc6be90。 C1b 31 张对照已于 03:43:16 UTC 开始。


## [PHASE 3 DIAGNOSTICS COMPLETE] 2026-12-21T03:54:21Z · v2.5

两项均退出 0。没有读取 GT、评分文件或实物质量。远端 [RUNTIME_PATH] [LOCAL_PATH] 与 P2 保持冻结。03:39:23.584 至 03:52:27.951 UTC 的两个进程墙钟合计 775.037 s，含切换间隔共 784.367 s。未启动 Phase 3 全量。

### P3-0 SAM

P3-0 退出 0。A100 80GB PCIe，UPY Torch 2.11.0+cu128。03:39:23.584–03:43:06.879 UTC 墙钟 223.296 s，脚本内部 162.165 s（load 120.214 s），Torch 峰值 4345.58 MiB。212 条共享采样峰值 10713 MiB，最低空闲 70440 MiB。三个场景 18 帧共 2284 个候选，1413 个通过特征筛选。18/18 条轨迹 repro_mean_iou 全部 1.0，3/3 feature_pass_counts_match_run=true，SAM_NONDETERMINISM 全 false。已逐个验证 JSON、NPZ 及日志 SHA-256，在本地解包 masks 后逐个核对面积与各帧数量，未读 GT。产物 [LOCAL_PATH] 已就绪。summary.json SHA-256 b47a1981ef50e2ecd59993aa36e6f0da582a984cd80f39600bd4bfe1fdc6be90。

|场景|候选数|feature 保留|重放平均 IoU|逐帧数量匹配|SAM 秒|
|---|---:|---:|---|---|---:|
|048|505|248|6/6 均 1.0|是|9.722|
|050|902|595|6/6 均 1.0|是|13.269|
|051|877|570|6/6 均 1.0|是|13.773|

这里验证存档轨迹重现性，未作额外的目标匹配或 GT 分析。

### C1b 31 图 TripoSG

03:43:16.209–03:52:27.951 UTC 墙钟 551.741 s，内部计时 540.733 s，逐图 sg 推理及导出累计 252.590 s。各图 Torch 峰值最大 4201.65 MiB，524 条整卡采样峰值 10351 MiB，最低空闲 70802 MiB。31/31 均生成 GLB 和参数 JSON，无逐图异常。PC1 原图 5/5 与 P1 的 GLB 逐字节相同。PC2 额外五物体马克杯图复现最大片亏格 1，但相对厚度 0.023552 未达 0.03，且整体未闭合。

预登记诊断口径要求最大连通片闭合、面数占比 ≥ 85%、亏格 ≤ 1、相对厚度 2V/(A·最大轴长) ≥ 0.03。总计 9/31 满足。逐项结果按原始帧号列出。此处没有进行 L1 开口、净空或 L3 落杯验收，不将这些候选计入正式通过数。

- s049_t00 碗 2/6。04、08 单片闭合，亏格均为 0，相对厚度 0.100053、0.136890。02 闭合且亏格 1，但相对厚度仅 0.014418。
- s048_t00 马克杯 0/6。最小亏格 20，出现在 02。
- s048_t03 大罐 1/6。02 单片闭合，亏格 0，相对厚度 0.296271。08 虽然最大片亏格 0，占比仅 12.865%，厚度也未达标。
- s055_t02 红杯 0/6。02 和 06 的最小亏格均为 2。
- s055_t00 对照 6/6。表中闭合区分整网格与最大片，占比四舍五入到 0.001 个百分点。

|轨迹|视角|原图 PC1 字节|面数|整体闭合|Euler|片数|最大片占比 %|最大片闭合|最大片亏格|相对厚度|候选|
|---|---:|---|---:|---|---:|---:|---:|---|---:|---:|---|
|s048_t00|00|—|887086|否|-4210|9|99.975|是|2112|0.003464|否|
|s048_t00|02|—|14034|否|-31|7|99.287|是|20|0.031868|否|
|s048_t00|04|—|109000|否|-395|12|98.622|是|209|0.002015|否|
|s048_t00|06|—|198008|是|-980|12|99.282|是|501|0.002978|否|
|s048_t00|08|—|815410|是|-2860|202|99.295|是|1631|0.005219|否|
|s048_t00|10|是|677870|否|-2415|215|97.903|是|1420|0.002041|否|
|s048_t03|00|是|751738|否|-4318|123|97.419|是|2262|0.022546|否|
|s048_t03|02|—|568840|是|2|1|100.000|是|0|0.296271|是|
|s048_t03|04|—|31802|是|-252|43|31.262|是|37|0.014294|否|
|s048_t03|06|—|14158|是|-48|28|61.110|是|51|0.009224|否|
|s048_t03|08|—|3218|是|84|42|12.865|是|0|0.014463|否|
|s048_t03|10|—|227814|否|-742|247|60.089|是|436|0.001585|否|
|s049_t00|00|—|11300|是|-224|8|97.735|是|120|0.011703|否|
|s049_t00|02|—|75872|是|0|1|100.000|是|1|0.014418|否|
|s049_t00|04|—|11100|是|2|1|100.000|是|0|0.100053|是|
|s049_t00|06|—|267276|否|-30|7|99.967|是|21|0.009688|否|
|s049_t00|08|—|21368|是|2|1|100.000|是|0|0.136890|是|
|s049_t00|10|是|39156|是|-578|7|99.612|是|296|0.005984|否|
|s055_t00|00|是|415472|是|2|1|100.000|是|0|0.242910|是|
|s055_t00|02|—|420844|是|2|1|100.000|是|0|0.232201|是|
|s055_t00|04|—|403360|是|2|1|100.000|是|0|0.230189|是|
|s055_t00|06|—|422304|是|4|2|99.996|是|0|0.213176|是|
|s055_t00|08|—|437528|否|3|2|100.000|是|0|0.203263|是|
|s055_t00|10|—|408704|否|5|5|99.999|是|0|0.228231|是|
|s055_t02|00|—|865098|否|-3488|525|96.019|是|2152|0.015322|否|
|s055_t02|02|—|906130|否|12|12|99.967|是|2|0.016698|否|
|s055_t02|04|—|912248|否|11|13|99.924|是|7|0.023831|否|
|s055_t02|06|—|867576|是|24|14|99.811|是|2|0.022564|否|
|s055_t02|08|—|849556|否|-3164|419|94.665|是|1987|0.003083|否|
|s055_t02|10|是|828680|是|-808|565|76.594|是|845|0.004554|否|
|fiveobj_mug|04|—|906032|否|11|9|99.973|是|1|0.023552|否|

### 交付校验

所有 JSON、压缩掩膜 NPZ、逐任务日志、退出时间、共享资源采样、输入图、GLB 及运行脚本均已拉回。两个传输包 SHA-256 和解包内容 10/10、104/104 一致。逐文件摘要见两子目录 SHA256SUMS.txt，路径以 diag_p3 为根。

|文件|SHA-256|
|---|---|
|p3_0_dump/summary.json|b47a1981ef50e2ecd59993aa36e6f0da582a984cd80f39600bd4bfe1fdc6be90|
|p3_0_dump/SHA256SUMS.txt|03f9ccd68944e241d1b806e23e5fd9a48818eff09d0efd138185737913018107|
|c1b_ab/ab_summary.json|9ba3b4bd11ceda4a8ccaf728d435e58c8231989c8568bb9b4e4775a4f0a6e39d|
|c1b_ab/SHA256SUMS.txt|64a361dad01386bc8f687dca6f33d67ee598e3b4d67d42474faf563f2040db2c|
|resource_usage.csv|c122a9a733d1f1c758be345feb386fa564e1f149b80ec1c92c58f4a7ac30f425|

两项原始诊断完成，转入 WAITING_PHASE3_DESIGN。另在本地只读复核 GLB 拓扑。STEER v3.0 前不改造或派发 Phase 3 全量。


## [P3 DIAGNOSTIC LOCAL REPLAY] 2026-12-21T03:55:40Z · v2.5

本地只读重载 31/31 GLB 及 5 份 P1 原图对应 GLB，复算面数、Euler、连通片数、整体与最大片闭合性、最大片占比与亏格、相对厚度及联合候选标记全部一致。逐图种子、参数、裁切图及 GLB 的 SHA-256 核对通过。PC1 5/5 字节一致且拓扑一致，PC2 最大片亏格 1。保持 WAITING_PHASE3_DESIGN。


## [STEER v3.0] 2026-12-21T04:04:47Z · v3.0

收到 v3.0 全量授权。控制头已改为 Markdown 格式，执行端读取兼容并按全文散列锁定。仅在新目录集成规定的 L0、L1、固有尺寸和配套元数据/复核，保持 support_adjust.py、仿真、阈值及 20 件分母。23 条匿名轨迹、视角选择、提示尺寸及篡改拒绝、资源全部过检再启动。


## [PHASE 3 LAUNCHED] 2026-12-21T04:13:00Z · v3.0

已按 v3.0 放行并完成开跑前门禁。[RUNTIME_PATH] r2s_20261221T040514Z，唯一 socket work/supervisor.sock。P2 继承仅限干净 src、setup/start、raw、source_manifest 与封存的评分数据。04:12:29 UTC 冻结，check_lock 退出 0，04:12:32.626 UTC 已见 048/l0 RUNNING，20 目标、8 场景。启动前整卡空闲 75610 MiB、CephFS 空闲 3275.83 GiB、RSS+共享 11.527 GiB、CPU 2.374 核。实时资源、事件、外层步骤分别写入 resource_usage.csv、logs/events.jsonl、work/steps.tsv。无人工重试。

- 本地与服务器均核验 LF、Python 编译和脚本 SHA。与 P2 恰有 6 处文件差异，分别是 detect.py、freeze.py、geom.py、collision.py、props.py、d_audit.py。外层执行器 run_phase3_all.sh SHA-256 e478b658bab3780470e8652323a55069082cd7e037de36fd746a1e9143a9ad31。support_adjust.py 仍为 8a533751e1b54c26933dd4f5c4a4dd0ea088b9f7d42ea97db80809f581642807。上游 SAM、SG 配置、CoACD 参数、GENERATION 和模板 AST 与 P2 相同。冻结模块 sim、kit、score、b_orientation、d_mass_eval、dispatch 未改。
- 本地与上游 UPY 均各跑 2 次无 GT 重放。048/050/051 分别 8/8/7，共 23 条，050 有 1 次整物替换。四次掩膜与帧序散列完全一致，日志 work/preflight/replay.tests.log。
- 视角门禁使用实际 A100 诊断的 6 份盲 GLB 与预存健康网格作输入，未重跑模型。s048_t03 的 6 张裁切图逐字节匹配，依次尝试 00、10、02，亏格 2262、436、0，在 02 单片正体积闭合时早停。s049_t01 仅主视角 08，亏格 0。原 crop.png 不变。合成降面负例拒绝 38000 后才走 100000，模拟 OOM 向上抛出。篡改选图、输出和裁切图散列均被拒绝。
- 实测 collision.construct + 冻结盲分解单测，预调尺寸与 geometry_pre 完全一致。s049_t01 旋转后 VLM 提示逐字节相同，模板 SHA-256 b621f93a0160043421ea2868172521ba3a3413c6a5d495f1bd512203e0f9e419。预调尺寸、现尺寸及 triposg.json 篡改全部拒绝。证据 work/preflight/views.tests.log、dimensions.tests.log。


## [PHASE 3 SEALED] 2026-12-21T04:45:32Z · v3.0

首轮 dispatch 真实墙钟 1864.706 s，8 场景封存，62 条匿名轨迹、399 次操作，112 张重建输入、19 条回退、18 条换图、7 条试完全部视角。score 与首轮独立审计退出 0，audit_ok=true、verified=20、errors=[]、基础设施重试 0。初评 12/20。对 P2 新增 01、02、07、09、15、17，回退 19。ID 13 换至 08 仍有 discontinuous_lip。ID 14 换至 02 后识别 enclosed_recess，静置双过，MuJoCo 与 PhysX 落杯各 1/3，失败记录均出现 through_bottom。ID 19 的匹配轨迹、原图 SHA 与 P2 不同，本次盲预沉降 90.447° 超限回退，双引擎均倾覆。匿名 s057_t01 凸分解超时，s058_t07 为 vlm_density_range，按首次失败保留。未更改任何阈值，未重试。等待完整双端与四轮复算核验。


## [PHASE 3 COMPLETE] 2026-12-21T04:54:07Z · v3.0

**首次通过 12/20（60%），较 Phase 2 净增 5 件。** Phase 1 的 6 件全部保留。双引擎合格产出从基线 15.695 件/小时提高至 23.167 件/小时。两件容器均未达成双引擎落杯 3/3，质量误差仍大。下面的表格按每轮封存的 20 个 ID 重新计算。L4 仅在该层有预测且计分通过的集合上计算，单件 APE 为 100 × |预测克数 − 参考克数| / 参考克数。没有将缺失值计零，没有剔除异常值。

### 四轮实测

|轮次|L0|L1|L2|L3|首次通过率|MuJoCo 通过/实测|独立 PhysX 通过/实测|容器双 3/3 达标|生成墙钟 s|合格件/小时|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Baseline|15|10|10|5|5/20 (25%)|6/10|5/10|0/2|1146.854|15.695|
|Phase 1|15|11|11|6|6/20 (30%)|7/11|7/11|0/2|1221.942|17.677|
|Phase 2|15|11|10|7|7/20 (35%)|10/10|7/10|0/2|1421.439|17.729|
|Phase 3|18|17|17|12|12/20 (60%)|15/17|12/17|0/2|1864.706|23.167|

### L4 各轮层内全集

|轮次|L2 n|平均 APE %|中位 APE %|L3 n|平均 APE %|中位 APE %|
|---|---:|---:|---:|---:|---:|---:|
|Baseline|10|151.920|86.465|5|67.838|89.390|
|Phase 1|11|136.857|46.023|6|29.707|37.838|
|Phase 2|10|146.260|44.782|7|193.267|46.023|
|Phase 3|17|164.335|46.512|12|152.929|49.713|

### 资源与并发峰值

|轮次|资源样本|整卡峰值 MiB|最低空闲 MiB|Torch 单任务峰值 MiB|CPU 核峰值|RSS+共享 GiB|含缓存 GiB|并发 GPU/姿态/碰撞/导出/MuJoCo/PhysX|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|Baseline|1098|24752|56402|8311.503|25.177|20.081|49.996|1/2/3/1/1/1|
|Phase 1|1177|24640|56514|8311.503|25.135|26.182|49.985|1/1/3/2/2/1|
|Phase 2|1365|24640|56514|8311.503|32.025|26.025|49.988|1/1/3/1/1/1|
|Phase 3|1797|24628|56526|8311.503|28.146|24.937|49.988|1/1/3/2/2/1|

### 同一批 ID 的 L4 配对比较

|轮次|层级|共同 n|共同 ID|各轮 MAPE %|各轮中位 APE %|
|---|---|---:|---|---|---|
|Baseline → Phase 1 → Phase 2 → Phase 3|L2|9|03、06、08、10、11、12、16、18、19|164.819 → 161.359 → 162.178 → 247.155|89.390 → 46.023 → 46.023 → 46.512|
|Baseline → Phase 1 → Phase 2 → Phase 3|L3|4|03、06、08、12|75.840 → 31.262 → 31.262 → 36.653|91.040 → 37.838 → 37.838 → 38.933|
|Baseline → Phase 3|L2|10|03、06、07、08、10、11、12、16、18、19|151.920 → 227.561|86.465 → 47.362|
|Baseline → Phase 3|L3|5|03、06、07、08、12|67.838 → 39.565|89.390 → 48.212|
|Phase 1 → Phase 3|L2|11|03、05、06、07、08、10、11、12、16、18、19|136.857 → 207.037|46.023 → 46.512|
|Phase 1 → Phase 3|L3|6|03、05、06、07、08、12|29.707 → 33.270|37.838 → 38.933|
|Phase 2 → Phase 3|L2|10|03、05、06、08、10、11、12、16、18、19|146.260 → 222.619|44.782 → 44.449|
|Phase 2 → Phase 3|L3|6|03、05、06、08、11、12|212.626 → 216.020|37.838 → 38.933|

对 Baseline，L3 新增 01、02、05、09、11、15、17，无回退。
对 Phase 1，L3 新增 01、02、09、11、15、17，无回退。
对 Phase 2，L3 新增 01、02、07、09、15、17，回退 ID 19。
L0 较 Phase 2 新增 02、15、17，无回退。
Phase 3 通过 ID 为 01、02、03、05、06、07、08、09、11、12、15、17。

### 逐件核验

|ID|轨迹|IoU|主图→选图 (尝试次数)|支撑旋转 °|PhysX 倾角 °|位移 mm|最小 z mm|质量 g|首个失败或通过|
|---|---|---:|---|---:|---:|---:|---:|---:|---|
|01|s048_t03|0.619|0→2 (3)|1.021|0.546|1.017|-0.055|473.923|通过|
|02|s050_t00|0.871|10→10 (1)|1.714|1.104|1.182|-0.559|1642.353|通过|
|03|s049_t01|0.751|0→0 (1)|10.033|1.240|1.086|-0.203|166.594|通过|
|04|s050_t06|0.408|—|—|—|—|—|—|L0 track_iou_below_0.50|
|05|s050_t01|0.922|10→10 (1)|0.346|0.135|1.007|0.000|592.177|通过|
|06|s048_t02|0.890|10→10 (1)|0.224|0.012|1.005|0.000|172.982|通过|
|07|s058_t03|0.782|8→8 (1)|0.520|0.571|1.214|-0.085|91.230|通过|
|08|s058_t01|0.934|8→8 (1)|2.005|1.624|1.314|-0.547|125.763|通过|
|09|s049_t03|0.569|0→6 (3)|19.945|2.129|1.319|-0.090|22.330|通过|
|10|s050_t02|0.934|10→10 (1)|28.976|72.219|5.904|-0.667|35.302|L3 physx_rest_tilt|
|11|s052_t02|0.592|10→10 (1)|1.902|0.568|1.027|-0.081|2220.925|通过|
|12|s051_t03|0.846|0→0 (1)|0.852|2.120|1.198|-0.258|585.719|通过|
|13|s049_t00|0.891|10→8 (3)|13.555|—|—|—|—|L1 container_missed|
|14|s048_t00|0.808|10→2 (6)|0.000|3.793|2.190|-0.316|84.400|L3 mujoco_drop_escaped_in_tail|
|15|s050_t03|0.657|10→4 (3)|5.429|0.193|1.000|0.000|924.015|通过|
|16|s055_t01|0.790|6→6 (1)|10.744|4.450|1.936|-2.462|597.502|L3 physx_rest_penetration|
|17|s051_t05|0.601|10→6 (6)|0.447|0.028|1.010|-0.042|19.243|通过|
|18|s057_t04|0.703|4→4 (1)|6.780|10.339|1.095|-0.308|9.103|L3 physx_rest_tilt|
|19|s048_t04|0.530|10→10 (1)|0.000|98.028|37.332|-1.337|1153.924|L3 mujoco_rest_displacement|
|20|s048_t05|0.261|—|—|—|—|—|—|L0 track_iou_below_0.50|

### L0 到 L3 的变化与限制

- L0 从 15 提高至 18。048、049、050、051、052、055、057、058 的轨迹数为 8、7、8、7、8、8、8、8。仅 050 记录一次严格一对一整物替换。ID 04 的匹配轨迹覆盖 4/6 帧，3 帧 IoU ≥ 0.50，六帧均值 0.408。ID 20 覆盖 5/6 帧，1 帧达标，均值 0.261。均按原判据失败。
- 62 条盲轨迹均有合法重建输出。43 条未触发回退，19 条触发，18 条换图，s058_t04 试完后仍选主图。合计 112 张图，7 条用尽视角，逐视角异常 0。通过 L0 的 6 个换图目标按最大片亏格分别为 ID 01 的 2262→0、09 的 33→0、13 的 296→0、14 的 1420→20、15 的 156→0、17 的 17→2。其中 01、09、15、17 双引擎通过。正式选图按 v3.0 纯拓扑顺序，未使用诊断候选标记、厚度阈值、物体身份或 GT。62 份 pose 记录中 35 份无需降面，17 份接受 38k，9 份两级均拒绝后保留原网格，1 份仅拒绝 38k 后保留原网格。
- ID 07 使用 [106.31,35.79,90.43] mm，提示词和原始回答与 P1 完全一致，预测 91.230 g，恢复通过。P3 的 12 个通过件质量 MAPE 152.929%，中位 APE 49.713%。ID 11 预测 2220.925 g 对 178 g，误差 1147.711%，ID 02 预测 1642.353 g 对 411 g，误差 299.599%。二者贡献通过集 APE 总和的 78.87%。P2、P3 共同通过 6 件的 MAPE 由 212.626% 到 216.020%，不能用全集均值下降推断同物体估重改善。
- ID 13 即使改用亏格 0 的网格，开口仍为 discontinuous_lip，按 L1 container_missed 失败，未计落杯。ID 14 主视角未闭合，换至 02 后实际检测到 enclosed_recess。候选姿态未通过容器复核，保留原姿态，两引擎均通过静置。MuJoCo 仅第三次、PhysX 仅第一次落杯成功，各 1/3。MuJoCo 失败两次均见 escaped_in_tail 和 through_bottom，PhysX 失败两次均见 through_bottom。双引擎容器总体仍为 0/2。
- ID 19 从 P2 的 s048_t05（IoU 0.608，裁切帧 02）变为 s048_t04（IoU 0.530，帧 10），体积从 28.61 升为 153.86 cm³，预测密度从 1000 变为 7500 kg/m³，L2 质量误差 823.139%。预沉降 90.447° 超限，回退原姿态，MuJoCo 和 PhysX 最大倾角分别 99.878° 和 98.028°。ID 10 和 18 仅 PhysX 倾角失败，ID 16 仅 PhysX 穿透 2.462 mm 超限。没有通过修改阈值、重试或修改碰撞块消除失败。
- 52 份匿名刚体证据中，41 条调整、5 条超限、3 条未收敛、2 条无需调整、1 条未过容器复核。视觉与凸包最大相对体积差分别 4.105e-16 以内和 7.569e-15 以内。按实际调整角度，0° < θ ≤ 15° 的 14 个计分目标中独立 PhysX 11/13、双引擎通过 11 件。15° < θ ≤ 30° 的 2 件中独立 PhysX 1/2、双引擎通过 1 件。另有 2 件施加 0°，均未通过。MuJoCo 与预沉降共享引擎。
- 墙钟包含预热及共享资源竞争，不包括离线审计及打包。生成从 04:12:31.999 至 04:43:36.705 UTC。外层从 04:12:29 至 04:47:37 UTC 共 2108 s，含冻结、评分、审核及封包，全部 18 步退出 0。并发由任务起止区间重建，整卡和 cgroup 资源含其他作业，仅 Torch 是逐任务观测。匿名 s057_t01 触发冻结的 CoACD 180 s 超时，整条碰撞任务 187.889 s。s058_t07 首次 VLM 返回密度范围不合格。两者均未重跑。零 OOM、零基础设施重试。

### 独立复算与交付

- 服务器在评分、最终报告两次重算审计结果完全一致。本地使用 [LOCAL_PATH] -B 从解压目录只读执行 d_audit.audit，audit_ok=true，verified=20，accepted=12，errors=[]，infrastructure_retries=0，infra_errors=[]。核验 2509 份文件、399 次操作，20 件判定、全部视角记录及刚体证据与远端一致。四轮耗时、并发、通过集合、全集和共同 ID 的质量误差均已在本地重算，比较脚本见 phase3_staging\verify_four.py。
- 从原始场景与轨迹掩膜按顺序重建 112 张实际输入，裁切图 SHA-256 112/112 一致。52 份 VLM 记录的主图散列、预调整尺寸及提示词复算均匹配。P2→P3 仅获准的六个文件变化，所有解压源码与本地发送版本核对一致。
- 远端 [RUNTIME_PATH] r2s_20261221T040514Z 已正常结束。本地 [LOCAL_PATH] C 盘余量 9810407424 字节。完整包 [LOCAL_PATH] 及同名 .sha256 已下载。524468686 字节，服务端 sha256sum -c、本地 SHA-256 及服务端校验文件一致。4677 份清单条目及清单文件共 4678 个归档成员全部落盘验证。另拉回 work/steps.tsv、supervisor.log、supervisor.exit、transfer.json，四份散列与远端一致。回执见 download_receipt.json。

|文件|SHA-256|
|---|---|
|Real2Sim_Phase3_A100_20261221T040514Z.zip|2d2d7b999b6acba8c4fca9128c7b2d78159a3d200be95bb44765b29058885779|
|results.csv|6bf2831bba07736518fe2d103ce9a38d8ece0fb71b7a2344fc6890c2b3a232a1|
|independent_audit.json|b67292450a64afdc9d191eaab347560714be426e63bdc2a224ecdb677b63bf79|
|SUMMARY.md|e7f85ad4b53f27576ef56454112ee236657025c82fb23e21d8b0167f41fb72f8|
|scores/mass_error_summary.json|a89dd067035c0fe2f08e26e9c33a22a0ab6c935b40f76b69359719c361768d29|
|scores/mass_error.csv|2d537893ec4de24bd8ab1a09b787f5aede74fed011a83455b2b2473fb8780335|
|scores/vs_phase1/mass_error_summary.json|0577f737dd9a96a9eb38067f8acd77875879bafe5d9e9402171b79ac2cc0e96f|
|scores/vs_phase2/mass_error_summary.json|916f78f02187616b1a676f8fd698ffd42285a48542b28adb8caa44d9789805a9|
|run_config.json|d8289e83da61c2ef9f510642511faa1b82f7809cde5ad2425b2f4de0092e0fe9|
|scored.json|00143def0a22accc57f331bb1ca609607bc70567a470427705fc0310c9c5808e|
|resource_usage.csv|8dc612358f2bb5fdcabe24db7b9a3ea5a534114c4132f5a3fa0a450f08332926|
|work/steps.tsv|c3c9da69a570d65a738e4a70f67dd1224912113bf2192b2261f3ae28d0e9cb1e|
|SHA256SUMS.txt|f2797aba75cf2000b689ad4763c898560a4f21278e58a864a98dfe388a6f9972|

**已停在 WAITING_AUDIT_PHASE3。** 未追加试跑或修改冻结现场，等待 Gemini Neon 与 Claude C4 独立审核。


## [STEER v4.0] 2026-12-21T05:02:30Z · v4.0

收到 STEER.md v4.0 的 HALT_REQUESTED=TRUE、ROLLBACK_REQUESTED=FALSE 与 COMPLETE_STANDBY 终审指令。指令板确认 Gemini Neon、Claude C4 与执行器的复算结论一致。Phase 3 核验 20/20，首次通过 12/20，审计错误、基础设施重试及 OOM 均为 0。保留已记录的超时、VLM 失败、容器 0/2 及估重误差。

已设置单行 LF 心跳 COMPLETE_STANDBY。最后一次确认本轮 tmux 已自然结束，18 个外层步骤均正常退出。触发终审停机后不再连接 A100、不再派发任务，不回滚、不修改任何已封存目录或压缩包。心跳显存填 N/A，未在停机后采样。


## [STEER v5.0] 2026-12-21T10:30:26Z · v5.0

解除待命。已复读指令板与 PROTOCOL，先在全新目录对冻结 USD 副本做 CPU PhysX cooking A/B 诊断，再按实测裁决进入通用改动。GenTest 以 Phase 4 审计、20 件核验、无错误、零 OOM 为前提。


## [PHASE 4 COOKING DIAGNOSTIC] 2026-12-21T10:37:22Z · v5.0

新隔离根目录 [RUNTIME_PATH] ED25519 指纹，[REDACTED_PRIVATE_IDENTIFIER]0-0 A100 80GB 空闲 81153 MiB，CephFS 约 3.2 TiB 可用。仅复制 Phase 3 的 USD 和物理参数。源文件和对照副本 SHA-256 均为 c91994cca8c635669c4215401c6e35c3f4f2335467437177c8472f5b9a83dc66。

- main_py USD Core 26.8 成功将 PhysxConvexHullCollisionAPI 与 128 写入实验副本的四个碰撞凸包，Kit 中四项均读回 128。对照组未施加该 API，安装的 schema 默认值 64。
- 两组均使用原 kit.trial 的 CPU PhysX 107.3.26，刚体质量 0.5975022912 kg、4 个碰撞形状、各 2000 步。两者最小 z 均为 −2.461620 mm，末 500 步均值 −1.909812 mm。CSV 逐字节一致，SHA-256 f160a0e8145dcaf56f42dfc225d50606909b7a83a1499453a279e2cd968f3857。
- 源顶点数 128、127、126、128。第一次同步查询仅注册 Stage，返回 RESULT_ERROR_NOT_READY，无效。改在已挂接 CPU 仿真并推进 3 步的同构场景请求 cooking 数据，全部 8 次均 RESULT_VALID。两组顶点数均为 35、37、41、36，逐凸包坐标 SHA-256 完全相同。最大值 41 低于默认上限，实验未支持“64 点上限导致穿透”的假设，进一步原因未判定。实际 Kit 启动、额外 cooking 取证及网络耗时另计，未纳入正式生成墙钟。
- 按 v5.0 失败分支保留 P3 的 props.py、kit.py、CoACD 和原 1 mm 判据。证据在 work/diag_id16/summary.json（SHA-256 73854cd2641c809fce974bf019284ce0e6c94b8aedfd1ef759b5aab736a68b1d）、两组 CSV、日志和脚本。L0 匿名双回放 048/050/051 得 8/8/7 条，缝合 3/3/1 次，两遍逐场景掩膜摘要一致。


## [PHASE 4 LAUNCHED] 2026-12-21T10:40:49Z · v5.0

已复读 v5.0，10:40:34 UTC 在 [RUNTIME_PATH] 通过 tmux -S <run_dir>/work/supervisor.sock 启动 r2s_20261221T103057Z，执行 bash run_phase4_all.sh。起跑前空闲显存 81153 MiB，CephFS 可用约 3.2 TiB，cgroup OOM kill 计数 0。代码与控制脚本纯 LF，Python 编译及 Bash 语法通过。5 组正式自检日志均以 PASS 收尾。

- 轨迹缝合保留原分配与半径、平面、K=8 和一对一整物替换，三场景两遍完全一致。
- da3_py 实测 skimage 0.25.2、scipy 1.15.3、fast_simplification 0.2.0。s048_t00 在 fit 后按 1.5 mm 步长闭合，最大连通片亏格从 20 降至 14（架构师原型为 3，现场结果保留），80166 面、单片闭合正体积。原 CoACD 48 凸包。调姿后开口深度 82.430 mm，视觉探测半径 36.432 mm，有效空腔半径 31.461 mm。中心 ±14 mm 的 9 × 9 垂直射线实底 81/81，opening 和 cavity 均通过。此项未做落杯，不代表正式 L3。
- 阻尼测试记录 8000 次实际步进，前后各 4000 步，后段自由度阻尼是前段的 5 倍。独立 Kabsch、体积、顶点/颜色和碰撞检查通过。改动四项阻尼参数、刚体矩阵、单顶点、体积、平移、单次请求序号及归档证据均被拒绝。首次调度单测将选图放入 main_py，因缺少 cv2 中止，已保留失败日志。修正测试环境后用正式的 da3_py 子进程选图，单次未用视角及重复请求拒绝通过。未在共享环境安装包。
- 相较 P3 仅改动 detect、geom、support_adjust、dispatch、d_audit、review、score、perf。后两项只为准确计入失稳首次归档的操作耗时。单次换图在碰撞通过且 cap_exceeded 时才允许。首次输入、对象与任务记录保存在 cap_exceeded_primary，原主图保留。模型、生成种子、分母及所有验收参数保持冻结。运行器 SHA-256 9e1df679d40029b5d432d22efa559d03e2d0b4d7cb72c40a491ad32e5b344943。


## [PHASE 4 COLD START] 2026-12-21T10:44:57Z · v5.0

10:40:46.613 UTC 开始实测 dispatch。第一条 048/l0 进入 CPU 导入与共享盘读取，10:42:23 到 10:44:44 UTC，同一 worker 的 rchar 由 25251479 增到 68682972 字节，RSS 由 456888 增至 573600 KiB。未进入 GPU 前 0 MiB 占用，cgroup OOM kill 仍为 0。正在低优先级串行复核原始模型文件哈希。冻结的 600 秒任务看门狗及所有验收门槛保持不变。不会因观测等待重跑。


## [STEER v5.1] 2026-12-21T10:47:37Z · v5.1

已读新版。阶段 A 原样运行。阶段 B 锁定恰好 20 件、编号 01–20，离线核对全部开口容器且至少 3 件。采用三位数字场景名和真实 depth_scale，6 帧可见掩膜与原计分协议对齐。只在根目录做输入格式适配，全部 src/*.py 与 Phase 4 按字节比较，包括 freeze、score、d_audit、review。无该数据集的实测质量表，GenTest 不运行 YCB d_mass_eval。沿用 A 完整通过审计、核验 20、零错误及零 OOM 后放行 B 的硬门禁。048/l0 首次 PASS 耗时 329.817 s，8 条轨迹，当前进入 TripoSG。


## [PHASE 4 MONITOR] 2026-12-21T10:51:32Z · v5.1

10:51:27 UTC 复核 tmux 正常，048 的匿名首两条均通过 sg→pose→collision，当前 s048_t01/vlm。终态操作 7 PASS、0 FAIL，未封存场景，未读取离线计分。整卡峰值 9895 MiB，RSS+共享峰值 11.191 GiB，OOM kill 0。低优先级原始模型文件顺序核验完毕，DA3、SAM、TripoSG 的 VAE、图像编码器、扩散模型共 5/5 个文件与发布哈希一致，记录见 work/weights_readonly.tsv。


## [PHASE 4 BLIND OBSERVATIONS] 2026-12-21T10:59:26Z · v5.1

10:59:19 UTC，048 和 049 正在处理。s048_t00 的 tests.json、physx.json 均记录静置通过、落杯 3/3，事件 mj 与 kit 分别于 10:55:59、10:56:49 UTC 为 PASS。未作离线 ID 指派。s048_t07 首次预沉降 32.175410° 超限，由原视角 10 盲选未试视角 08，触发 sequence=1，首次清单 SHA-256 2712ae3937ef8aadeb867f6631346a771daa0a420a5721b7555c952c260c6423。第二视角完成调姿，MuJoCo 过、PhysX 倾角未过，原样保留。其余盲候选中的尺寸越限、位移、穿透和倾角失败均按首次观测计入，未以正式通过率上报。


## [PHASE 4 TIMEOUT] 2026-12-21T11:15:21Z · v5.1

11:14:05.830 UTC 匿名候选 s057_t01/collision 首次任务以 coacd_timeout 结束，操作总时间 189.852 秒，CoACD 子进程上限 180 秒未动。保留 objects/s057_t01/coacd_01.log 和 geometry_error.json，未重跑。场景 057 于 11:14:06.382 UTC 封存。11:15:16 UTC 已 7/8 封存，仍在处理 058。


## [PHASE 4 BATCH SEALED] 2026-12-21T11:17:00Z · v5.1

11:15:56.643 UTC 全部 8 场景封存，dispatch 实测 2110.030 秒，出口 0。2010 份资源采样显示整卡峰值 19088 MiB、RSS+共享峰值 19.007 GiB、含缓存 39.009 GiB、CPU 峰值 25.36 核，整卡及容器指标包含其他作业。事件 413 条操作，381 PASS、32 FAIL，5 次已记录的单次失稳换图，0 INFRA_ERROR、1 CoACD 超时、0 OOM。s057_t01 的 coacd_01.log 末行 TIMEOUT，geometry_error.json 为 coacd_timeout。L0 逐场景缝合 3/1/3/1/1/0/1/2 次，共 12 次。初评分 18→17→17→13，ID 14 获双 3/3，ID 19 的 IoU 0.6082 但静置不通过。尚待独立审计及交付。


## [GENTEST GATE OPEN] 2026-12-21T11:18:58Z · v5.1

11:18:09 UTC 已核实正式 independent_audit.json 与报告前独立审计内容一致，audit_ok=true、verified=20、accepted=13、errors=[]，2572 个依赖散列、62 条匿名轨迹、413 次操作，0 重试、0 基础设施错误、0 OOM，review verify 和四组质量对比退出 0。复读 v5.1 后进入阶段 B，在 [RUNTIME_PATH] 建立隔离根目录，按字节复制 P4 src，hf-mirror.com 三个指定 URL 返回 302 及各自 x-linked-size、x-linked-etag。下载在 [RUNTIME_PATH] CRC 三重验证。P4 封包及本地交付并行收尾，后续按指令逐项核验冻结状态。


## [PHASE 4 TRANSFER RATE] 2026-12-21T11:23:44Z · v5.1

远端 11:19:04 UTC 已正式封包，Real2Sim_Phase4_A100_20261221T103057Z.zip 共 539532490 字节，SHA-256 为 5617a53996e4ab5e96470930cf963bbf8423c4f1230ada10c37cb549b55eedc7，远端 sha256sum -c OK，4857 个成员。开始下载前 C 盘空闲 8340303872 字节。11:19:47 到 11:23:25 UTC 本轮 scp 进程写入约 10.07 MB，单流约 45 KiB/s。相同目标、相同 SSH 指纹和鉴权的 2 MiB ZIP 区间实读 53.60 秒。正在尝试有限并发的 SSH 分段回传和逐块验证，仅处理已封存 ZIP，不通过第三方中转。A 的本地下载、解包、复算尚未完成。TYO-L 三档已全部通过大小、源 SHA 与 CRC，离线全 21 个模型开口判据命中 9 件（原始 3/4/5/6/7/10/11/20/21），优先全部保留，再按编号升序取 11 件其余目标，排除原始 19，未基于生成表现选择。


## [GENTEST LAUNCHED] 2026-12-21T11:24:46Z · v5.1

11:24:11 UTC 锁定，11:24:23 UTC 复读 v5.1，11:24:28 UTC 在 [RUNTIME_PATH] 以 tmux 会话 r2s_gen_20261221T111826Z 启动，freeze_verify 出口 0，11:24:29 进入 dispatch。A100 起跑前空闲 81153 MiB，OOM kill 0。全部 24 个 src/*.py 与 Phase 4 两端 SHA-256 和内容均相同（含 freeze.py、score.py、d_audit.py、review.py），setup.sh、start.sh 及 src/finish.sh 也一致。原始冻结脚本输出后仅同步真实数据集的清单描述、数据来源散列及 P4 已锁定配置。阈值、调度配额、L0–L3、预沉降和重试策略逐项对比一致。根目录 prepare_tyol.py 只负责格式、离线标签、元数据锁定和代码比对。

- 三个镜像包均按 x-linked-size、SHA-256、ZIP CRC 核验。tyol_base.zip 为 5786 B，ae06accd6b3542d2051cc9e5f5a79423863ac61bb36a8ea4c209b7e83e8581f9。tyol_models.zip 为 54356730 B，a200a97b26adecd9dc38da2fa0e9841048d898def7d25741ec7fd67bfd864390。tyol_test_all.zip 为 893777484 B，353341d5d67a4a5752aebdce9c019c768f4a114fa8367c53a5ec94c1280d5e4d。
- TYO-L 实测 21 个场景、各 75–85 帧。用原 opening 函数对 21 个离线 CAD 的 OBB 与 CAD 坐标系各 6 个有向轴复核。原始 ID 03、04、05、06、07、10、11、20、21 命中。先保留全部 9 个标记，再按原编号递增取 11 个非容器。原始 19 被排除，20/21 依次映射为计分 ID 19/20。此决定早于任何盲推理，不依据分数。20 个独立目标各 11 帧等距原始 RGB (640×480) 及首帧 16 位深度，真实 depth_scale 均为 1.0。6 帧 mask_visib 使用原评分端的 NEAREST 到 448×336，120 张均非空，像素数 606–15941。标签、映射与逐轴几何数据仅置于 scoring_only。无适用质量参考，不运行 YCB d_mass_eval。
- gen_set_manifest.json 与 dev_set_manifest.json 同 SHA-256 862826f7a1fb2233c7db8db852a443c48743202521696d58fa5b474ac857cee9。phase4_freeze_check.json 为 53704d646a388baccf83b8d3cf756cf8e97fdd5feef6b459788d07b1dc70b3ad。run_config.json 为 7e542800fdc6d7681fbb131522274026dd305a108e9384b0493e751fd1f1c7c4。


## [GENTEST MONITOR / PHASE 4 TRANSFER] 2026-12-21T11:35:03Z · v5.1

本轮 11:34:51 UTC 复查 tmux、调度日志与事件流、GPU、cgroup 和 598 个资源样本。GenTest 已封存 6/20，累计 15 条匿名轨迹，003 与 004 未生成轨迹，仍按原分母纳入。事件中出现 5 个算法或物理步骤失败，尚未做 GT 匹配。按冻结逻辑保留，不做人工补救。GPU 峰值 19088 MiB，RSS 与共享内存峰值 12.345 GiB，0 OOM、0 基础设施错误。

Phase 4 远端已封包，普通 SCP 单流实速约 40 KiB/s。经固定指纹 SSH 只读获取压缩区间和逐段 SHA-256，复用历史 ZIP 里相同压缩载荷，11:34:55 已核 97/129 段。已验证前 40 MiB 后，仅停止本机本轮重复的 SCP 进程，部分文件留在 phase4_staging/p4_parts。GenTest 本机仅缓存公开 raw 和已封存预测以减少后续传输时间。两包均须通过远端整包哈希与本地逐文件验算后才会报交付。


## [GENTEST SCORED / L0 0 OF 20] 2026-12-21T11:44:14Z · v5.1

11:43:20 UTC 已封存全部 20 个场景。batch.wall_s 为 1130.038823 s，共 37 条匿名轨迹。11:43:29 UTC 冻结评分首次结果为 L0–L3 全部 0/20。未匹配 3 个，已匹配但六帧平均 IoU < 0.50 共 17 个，最高约 0.481。20 个物体全部计入分母。11:43:54 UTC 预审 d_audit 返回 audit_ok=true、verified=20、errors=[]。独立审计验证的是判定一致性，未放行任何 Gen 资产。已保留失败证据，未更改任何代码和阈值，未重试。后续继续核原始帧与掩膜对齐、逐帧覆盖率、资产与归档交付。


## [PHASE 4 COMPLETE] 2026-12-21T11:47:18Z · v5.1

**Phase 4 通过 13/20（65%），较 Phase 3 新增 ID 14，原 12 件全部保留。** 远端评分前后两份独立审计相同，本地重放再次得到 audit_ok=true、verified=20、accepted=13、errors=[]。本次 62 条匿名轨迹、413 次操作、2572 项溯源哈希，0 OOM、0 基础设施错误或重试，保留 s057_t01 的一次 CoACD 超时（180 s 截止，含进程开销实测 189.852 s），没有放宽阈值或重跑失败项。

- 服务器目录 `[RUNTIME_PATH]`。正式生成 10:40:46.613 至 11:15:56.643 UTC，2110.030 s。控制器 10:40:34 至 11:19:04 UTC，2310 s，19 个步骤退出码均为 0。诊断、单测与传输单列，未计入生成墙钟。A100 采样峰值 19088 MiB，2010 条资源记录。正式生成较 Phase 3 多 245.324 s，合格件数增加，按生成墙钟折算从 23.167 降到 22.180 件/小时。
- ID 16 诊断实际耗时包含额外 cooking 查询和 Kit 启动，超出原定 2 分钟。写入上限 128 后四个凸包仍为 35、37、41、36 点，与默认对照逐点相同。两条 2000 步轨迹完全一致，最小 z 为 −2.461620 mm，末 500 步均值 −1.909812 mm。保留原导出与 1 mm 穿透门槛，问题未解决。归档内有 metadata/diag_id16/summary.json。
- 8 个场景缝合数按场景顺序为 3、1、3、1、1、0、1、2，共 12。L0 通过集合不变。23 条轨迹触发多视角保护，22 条更换选图。本机逐次核对 118/118 张候选图的字节、51 份 VLM 输入来源与统一提示词，全部相符。3 次 1.5 mm 体素闭合的亏格变化为 20→14、66→21、23→22。ID 14 的亏格没有降到架构师原型的 3，单测仍命中实底 81/81，正式 MuJoCo 与 PhysX 各 3/3 落杯成功，首次通过。ID 13 开口仍漏判。
- 5 条轨迹触发一次 cap_exceeded 换视角，首轮归档与单次限制均验证，第二次碰撞构建 4 过、1 败。ID 19 的 IoU 从 0.530 增至 0.608，换图后支撑仍超限，MuJoCo 位移 18.242 mm，仍失败。两段阻尼保持总长 2 s。51 份支撑记录中，44 调整、5 超限、1 已稳定、1 未收敛。Kabsch、正交性、点序和体积核验通过，视觉与单凸包最大相对体积误差分别为 4.94×10⁻¹⁶ 和 2.20×10⁻¹⁴，符合刚体约束。
- 在同一组 17 个 L2 目标上，质量 MAPE 从 164.335% 降至 126.370%，中位 APE 保持 46.512%。P3/P4 共同通过 L3 的 12 件质量 MAPE 均为 152.929%。当前 13 件达到 L3 的 MAPE 为 143.409%，最大单项误差 1147.711%。通过双引擎的物体仍需独立核验估算质量。
- 下载文件 `[LOCAL_PATH]`，同目录附 .sha256。实长 539532490 B，远端、分块重组、本机 Downloads 完整 SHA-256 均为 `5617a53996e4ab5e96470930cf963bbf8423c4f1230ada10c37cb549b55eedc7`。11:19:47 UTC 开始尝试单流，11:42:26 分块核验重组完成，11:42:57 Downloads 复验完成。此段与 GenTest 并行。解包至 `[LOCAL_PATH]`。4857 个条目通过安全路径与落盘校验，4856 项 SHA256SUMS 全部匹配。另取 work/steps.tsv、supervisor.log、supervisor.exit、transfer.json 逐份与远端比对。仅为本地重放从包内 metadata 复制同哈希 run_phase4_all.sh 到根目录。结果表 SHA-256 为 570434c16365ccb76f2f1933fa07f6c58fe7190628231f1062e9ff88191c12fe，审计为 10f70b7257d442379aaa4d680dc99ef7469a893b2c524f904b74d4b725b925da。

### 五轮实测

|轮次|L0|L1|L2|L3|首次通过率|MuJoCo 通过/实测|独立 PhysX 通过/实测|容器双 3/3 达标|生成墙钟 s|合格件/小时|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Baseline|15|10|10|5|5/20 (25%)|6/10|5/10|0/2|1146.854|15.695|
|Phase 1|15|11|11|6|6/20 (30%)|7/11|7/11|0/2|1221.942|17.677|
|Phase 2|15|11|10|7|7/20 (35%)|10/10|7/10|0/2|1421.439|17.729|
|Phase 3|18|17|17|12|12/20 (60%)|15/17|12/17|0/2|1864.706|23.167|
|Phase 4|18|17|17|13|13/20 (65%)|16/17|13/17|1/2|2110.030|22.180|

### L4 各轮层内全集

|轮次|L2 n|平均 APE %|中位 APE %|L3 n|平均 APE %|中位 APE %|
|---|---:|---:|---:|---:|---:|---:|
|Baseline|10|151.920|86.465|5|67.838|89.390|
|Phase 1|11|136.857|46.023|6|29.707|37.838|
|Phase 2|10|146.260|44.782|7|193.267|46.023|
|Phase 3|17|164.335|46.512|12|152.929|49.713|
|Phase 4|17|126.370|46.512|13|143.409|48.212|

### 资源与并发峰值

|轮次|资源样本|整卡峰值 MiB|最低空闲 MiB|Torch 单任务峰值 MiB|CPU 核峰值|RSS+共享 GiB|含缓存 GiB|并发 GPU/姿态/碰撞/导出/MuJoCo/PhysX|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|Baseline|1098|24752|56402|8311.503|25.177|20.081|49.996|1/2/3/1/1/1|
|Phase 1|1177|24640|56514|8311.503|25.135|26.182|49.985|1/1/3/2/2/1|
|Phase 2|1365|24640|56514|8311.503|32.025|26.025|49.988|1/1/3/1/1/1|
|Phase 3|1797|24628|56526|8311.503|28.146|24.937|49.988|1/1/3/2/2/1|
|Phase 4|2010|19088|62066|8311.503|25.36|19.007|39.009|1/1/3/2/2/1|

### 同一批 ID 的 L4 配对比较

|轮次|层级|共同 n|共同 ID|各轮 MAPE %|各轮中位 APE %|
|---|---|---:|---|---|---|
|Baseline → Phase 1 → Phase 2 → Phase 3 → Phase 4|L2|9|03、06、08、10、11、12、16、18、19|164.819 → 161.359 → 162.178 → 247.155 → 175.365|89.390 → 46.023 → 46.023 → 46.512 → 46.512|
|Baseline → Phase 1 → Phase 2 → Phase 3 → Phase 4|L3|4|03、06、08、12|75.840 → 31.262 → 31.262 → 36.653 → 36.653|91.040 → 37.838 → 37.838 → 38.933 → 38.933|
|Baseline → Phase 4|L2|10|03、06、07、08、10、11、12、16、18、19|151.920 → 162.950|86.465 → 47.362|
|Baseline → Phase 4|L3|5|03、06、07、08、12|67.838 → 39.565|89.390 → 48.212|
|Phase 1 → Phase 4|L2|11|03、05、06、07、08、10、11、12、16、18、19|136.857 → 148.300|46.023 → 46.512|
|Phase 1 → Phase 4|L3|6|03、05、06、07、08、12|29.707 → 33.270|37.838 → 38.933|
|Phase 2 → Phase 4|L2|10|03、05、06、08、10、11、12、16、18、19|146.260 → 158.008|44.782 → 44.449|
|Phase 2 → Phase 4|L3|6|03、05、06、08、11、12|212.626 → 216.020|37.838 → 38.933|
|Phase 3 → Phase 4|L2|17|01、02、03、05、06、07、08、09、10、11、12、14、15、16、17、18、19|164.335 → 126.370|46.512 → 46.512|
|Phase 3 → Phase 4|L3|12|01、02、03、05、06、07、08、09、11、12、15、17|152.929 → 152.929|49.713 → 49.713|

对 Baseline，L3 新增 01、02、05、09、11、14、15、17，回退 无。
对 Phase 1，L3 新增 01、02、09、11、14、15、17，回退 无。
对 Phase 2，L3 新增 01、02、07、09、14、15、17，回退 19。
对 Phase 3，L3 新增 14，回退 无。
L0 较 Phase 3 新增 无，回退 无。
Phase 4 通过 ID 为 01、02、03、05、06、07、08、09、11、12、14、15、17。

### 逐件核验

|ID|轨迹|IoU|主图→选图 (尝试次数)|支撑旋转 °|PhysX 倾角 °|位移 mm|最小 z mm|质量 g|首个失败或通过|
|---|---|---:|---|---:|---:|---:|---:|---:|---|
|01|s048_t04|0.619|0→2 (3)|1.021|0.546|1.017|-0.055|473.923|通过|
|02|s050_t00|0.871|10→10 (1)|1.714|1.102|1.188|-0.558|1642.353|通过|
|03|s049_t01|0.751|0→0 (1)|10.033|1.240|1.086|-0.203|166.594|通过|
|04|s050_t06|0.408|—|—|—|—|—|—|L0 track_iou_below_0.50|
|05|s050_t01|0.922|10→10 (1)|0.346|0.135|1.007|-0.000|592.177|通过|
|06|s048_t02|0.890|10→10 (1)|0.224|0.012|1.005|-0.000|172.982|通过|
|07|s058_t03|0.782|8→8 (1)|0.520|0.499|1.201|-0.088|91.230|通过|
|08|s058_t01|0.934|8→8 (1)|2.005|1.624|1.314|-0.547|125.763|通过|
|09|s049_t03|0.569|0→6 (3)|19.945|2.129|1.319|-0.090|22.330|通过|
|10|s050_t02|0.934|10→10 (1)|28.976|73.521|6.185|-0.676|35.302|L3 physx_rest_tilt|
|11|s052_t02|0.592|10→10 (1)|1.902|0.568|1.027|-0.081|2220.925|通过|
|12|s051_t03|0.846|0→0 (1)|0.852|3.635|1.170|-0.432|585.719|通过|
|13|s049_t00|0.891|10→8 (3)|13.555|—|—|—|—|L1 container_missed|
|14|s048_t00|0.808|10→2 (6)|1.760|0.233|1.160|-0.257|152.430|通过|
|15|s050_t03|0.657|10→4 (3)|5.429|0.193|1.000|-0.000|924.015|通过|
|16|s055_t01|0.790|6→6 (1)|10.744|4.450|1.936|-2.462|597.502|L3 physx_rest_penetration|
|17|s051_t05|0.601|10→6 (6)|0.447|0.028|1.010|-0.042|19.243|通过|
|18|s057_t04|0.703|4→4 (1)|6.780|10.339|1.095|-0.308|9.103|L3 physx_rest_tilt|
|19|s048_t03|0.608|0→4 (3)|0.000|87.999|16.034|-1.224|346.287|L3 mujoco_rest_displacement|
|20|s048_t05|0.261|—|—|—|—|—|—|L0 track_iou_below_0.50|


## [GENTEST REMOTE AUDIT / L0 DIAGNOSIS] 2026-12-21T11:49:18Z · v5.1

A100 控制器 11:45:22 UTC 正常退出，回执为 0。最终审计与报告前预审一致，verified=20、audit_ok=true、accepted=0、errors=[]。独立验证覆盖 1656 项溯源哈希、37 条匿名轨迹、274 次操作。0 OOM、0 基础设施错误或重试，未触发后续生成。13 套资产均来自 Dev，已在服务器逐项复核。远端 `[RUNTIME_PATH]` 大小 567016699 B，共 3184 个条目。sha256sum -c 成功，SHA-256 为 `01d56f5915bb8d3b37a923ec5cbbc0a03050f58abca89738882360d064a7d293`。本地回传及解包核验尚在进行。

### 0/20 的专项核查

- 11:43:20 UTC 所有场景封存后才回查源标注。直接从 tyol_test_all.zip 逐一对照按帧号重算的 11 帧索引、220 个 RGB 和 20 个首帧深度 PNG 的原始字节、深度倍率以及 120 个 mask_visib 记录的原始实例 ID、散列与像素。120 帧均仅有一个标注实例。OpenCV 解码原掩膜后按原 score_lock.py 的 Pillow NEAREST 缩放至 448×336，120/120 与离线 NPZ 逐像素相同，单帧 606–15941 像素。另行用数学取整模拟像素中心时，和 Pillow 在 18063360 个像素里存在 2343 个取样差异，未用于改分。
- 把 DA3 输出 RGB 与同场景原图全部 11 帧分别缩小至 64×48，逐一查找像素平均绝对差最小的原图。Gen 的 220 帧和 Dev 的 88 帧最邻近索引均与预期相符，Gen 同帧 RGB 平均绝对差最大 0.3671/255。未发现帧次序错位。
- Gen 3 件无轨迹、8 件全部封存候选与 GT 完全无交集、9 件仅部分重叠。后者中有 3 件的三张已跟踪帧分别都达 IoU 0.50，但其余三帧缺失，冻结的六帧均值为 0.4644、0.4809、0.4786。按每帧遍历已保留的任一轨迹，IoU ≥0.50 的帧仍只有 13/120，Dev 为 100/120。没有更换匹配或分母。目标掩膜像素占比中位从 4.293% 降至 1.259%，本次观测无法单独证明原因。


## [GENTEST COMPLETE] 2026-12-21T12:06:01Z · v5.1

**开发集通过 13/20，TYO-L 通过 0/20。交付 13 套双引擎合格资产，均来自开发集。** 服务器两次审计与 Windows 本机独立重放一致，两组均为 audit_ok=true、verified=20、errors=[]、0 OOM、0 基础设施重试。GenTest 的全部首个失败都在 L0，没有目标进入下游验收，无法从本轮判断新数据上 L1–L3 的条件通过率。

|指标|Phase 4 · YCB-Video|GenTest · TYO-L|
|---|---:|---:|
|锁定目标 / 其中开口容器|20 / 2|20 / 9|
|L0 轨迹 IoU ≥ 0.50|18/20|0/20|
|L1 几何与容器|17/20|0/20|
|L2 物理属性|17/20|0/20|
|L3 双引擎全通过|13/20（65%）|0/20（0%）|
|预期容器中双引擎均 3/3 的件数|1/2|0/9（均未进入落杯验收）|
|L4 通过 L3 集合的质量 MAPE|143.409%|不适用，无官方实称表|
|平均 / 中位六帧 IoU|0.72193 / 0.76676|0.10379 / 0|
|单帧 IoU ≥ 0.50|100/120|13/120|
|轨迹数 / 缝合次数 / 单次失稳换图|62 / 12 / 5|37 / 20 / 8|
|操作数 / 资源采样数|413 / 2010|274 / 1078|
|生成墙钟 / 控制器墙钟 s|2110.030 / 2310|1130.039 / 1253|
|整卡 / Torch 单任务采样峰值 MiB|19088 / 8311.503|19166 / 8311.503|
|CPU 核峰值 / RSS+共享 GiB / 含缓存 GiB|25.360 / 19.007 / 39.009|22.755 / 16.941 / 48.403|
|超时 / OOM / 基础设施错误|1 / 0 / 0|0 / 0 / 0|

### 跨数据集的三个问题

1. **保留轨迹偏离目标。** 8 件（01、05、08、12、15、17、18、19）的全部保留候选与目标掩膜六帧均零交集。把所有已保留候选逐帧检查，也只能找到 13/120 个 IoU 达标帧。目标像素占比中位数从 Dev 的 4.293% 降为 1.259%，仅为同时出现的现象。
2. **跨帧覆盖不足。** 9 件与目标有交集却未达六帧均值门槛。全部 20 件中 12 件恰好只覆盖三帧。07、13、14 这三件的三个命中帧各自均达到 0.50，但另外三帧缺失，均值分别仅 0.46437、0.48094、0.47863。开发集有 17 件覆盖全部六帧，GenTest 仅 1 件。此项发生在估重或物理判定之前。
3. **部分场景没有轨迹。** 03、04、09 的封存轨迹列表为空，按 detection_missed 计失败。其余 17 件按 track_iou_below_0.50 计失败，分母未改。未按对象调参、修改阈值、补跑或手工选择视角。

### 源数据、冻结和计时复核

- 11:24:30.255 至 11:43:20.294 UTC 完成 GenTest 生成，20 场景全部封存。11:24:29 至 11:45:22 UTC 的监督流程包含评分、复核、汇总及发布，17 步均退出 0。峰值并发按 GPU、姿态、碰撞、导出、MuJoCo、PhysX 顺序为 1、1、3、2、1、1。无新任务在运行。
- 本机直接比对两个包中的 24 个 Python 文件和 3 个 shell 文件，全数逐字节相同，冻结阈值及调度约束一致。独立复算 40 件目标的六帧 IoU 矩阵及一对一匹配，与归档逐项一致。GenTest 54/54 次候选图字节、31/31 份统一提示与原始主图来源核对通过。匿名任务中确有一次 VLM 非法 JSON、一次非正质量检查失败、4 次尺度越界、2 次碎片化、12 次双引擎仿真步骤失败，均保留现场。这些是匹配前的匿名步骤计数，不另作为 20 件目标失败。
- 两个包的 DA3 帧序复查与服务器诊断一致。120 个 GenTest 掩膜按冻结的 Pillow NEAREST 与原始文件复算逐像素相符。对数学像素中心取整差异另作界限核查，设每帧差异像素数 d、原交并面积 I 和 U，最有利情况下单帧 IoU 不超过 min(1,(I+d)/max(1,U−d))，无预测时仍为 0。逐轨取六帧均值后的最高上界为 0.485329，仍低于 0.50。此检查不改写原始掩膜、匹配或评分。
- 可检查本地 gen_test/scores/masks.html 的 120 张对照、scores/per_view.csv 及 work/local_l0_diagnostics.json 的两组指标和轨迹覆盖。GenTest results.csv SHA-256 为 c1370ea968f5014f2abf8a81ad2d7e9605148937a52d0b95f5589182cc683a20，independent_audit.json 为 7ff42e6023a6f2ca4f900e3585c4a577aca4c14413079b3ed9fe33f7c5e92763。

### 交付与验收

- A100 目录 `[RUNTIME_PATH]`。下载 `[LOCAL_PATH]`，同目录附 .sha256。远端、136 个分块重组及 Downloads 整包 SHA-256 一致，为 `01d56f5915bb8d3b37a923ec5cbbc0a03050f58abca89738882360d064a7d293`，实长 567016699 B。12:02:29 UTC 重组通过，12:03:02 UTC Downloads 复验。已解包至 `[LOCAL_PATH]`。3184 个条目均通过安全路径及落盘校验，3183 个清单项全部命中。另核对服务器 work/steps.tsv、supervisor.log、supervisor.exit、transfer.json。
- 远端与 GenTest ZIP 内均有 accepted_assets。已同步到 `[LOCAL_PATH]`。按 40 件的判定重新生成应收集合，逐件核对原始模型、远端审计、ZIP 清单和本机汇总。共 13 个 USD、13 个 XML、13 个 visual.ply、1 个 assets_manifest.json 和 1 个 SHA256SUMS.txt，合计 41 个文件。assets_manifest.json 的 SHA-256 为 `43c32e8006b7433d5c8e523b0a5c3bcc6b3769b5680bca712c58469c54e735b8`。
- 本机使用 USD Core、MuJoCo 和 trimesh 逐个打开 13 套资产。USD 组合、刚体与质量、碰撞凸包数、MuJoCo XML 编译、网格数及带顶点色 PLY 均通过，记录见 gen_test/work/local_asset_replay.json。资产加载复核没有重新运行动态试验。质量仍为估计值。已完成执行器交付，等待架构师独立终审。


## [STEER v6.0] 2026-12-21T12:11:09Z · v6.0

收到 STEER.md v6.0。指令板已确认三方终审通过，Phase 4 与 GenTest 均锁定为 FROZEN_COMPLETED，HALT_REQUESTED=TRUE，ROLLBACK_REQUESTED=FALSE。执行器于 12:06:01 UTC 完成交付并进入 WAITING_FINAL_AUDIT_P4_GENTEST，于 12:10:55 UTC 检测到终审版本，已退出轮询，最终心跳为 COMPLETE_STANDBY。没有未结束的本轮 tmux、下载或验算进程。最后一次巡检 12:05:29 UTC，A100 空闲 81153 MiB，未在停机后重新取样。

保留 Dev 13/20、Gen 0/20 及全部失败证据。服务器独立审计和本机复算均核对 20/20，各无审计错误，合格资产共 13 套。两个交付包和全部封存目录保持不变。停机后不再连接 A100 或派发任务，未回滚，等待用户下一轮指令。
