# Codex Window A（A100 唯一独占执行器）进度与阶段回执

> 仅由 Codex 窗口 A 追加写入（带 UTC 时间戳章节），严禁覆写历史记录或写入其他 Worker 文件。

---
<!-- Worker A appends timestamped sections below this line -->

## 2026-12-21T14:53:34Z [GEN_HB_P4 PREFLIGHT]

已复读 STEER v7.0，HALT / ROLLBACK 均为 FALSE。14:53:15Z 以 OpenSSH 严格锁定交接文档 ED25519 指纹连接 [REDACTED_PRIVATE_IDENTIFIER]0-0。GPU 0 为 A100 80GB PCIe，总量 81920 MiB，空闲 81153 MiB，占用 0 MiB，利用率 0%，无 GPU 计算进程，未见运行中 Real2Sim 派发。共享容器内存在既有休眠 Python 进程，未干预。
cgroup v1 限额 32 核 / 53687091200 B，usage 24242126848 B，cache 15980843008 B，RSS 4908355584 B，历史 failcnt 45045050，under_oom=0，oom_kill=0。Ceph 可用 3517393666048 B，overlay 与 [REDACTED_PRIVATE_POSIX_PATH] 均报 100%，只用 Ceph。D 盘可用 14996135936 B，回传前再次检测 ≥5 GiB。原始包目录及实验目录均尚不存在。

## 2026-12-21T14:58:35Z [GEN_HB_P4 SOURCE INVENTORY NOTICE]

远端隔离根目录 [RUNTIME_PATH] [RUNTIME_PATH] LFS 记录的三个包大小与 v7.0 一致。网络单流速度较低，8 MiB 尾段探测 25 秒超时后续取剩余字节，按完整 ZIP64 绝对偏移解析中央目录成功。全包分段下载中，尚未完成全量哈希与 CRC。
中央目录与 hb_base.zip 的 dataset_info.md 一致，实际 13 个场景、4420 RGB、4420 depth、23120 mask_visib，13 个 scene_gt.json。v7.0 写的 3911/19042 与不完整尾段枚举相符。按明确授权只扫描 000001–000012 的候选与可见性，000013 仅计入整包完整性，不进入锁集、推理与评分。12 场若不足 20 个合格 ID 立即停等，不使用第 13 场补足。

## 2026-12-21T15:11:49Z [GEN_HB_P4 STEER v7.1 ACK]

复读 v7.1 的指令更新后，按最新正式裁决扫描全部官方场景 000001–000013，取代上一节 v7.0 的范围。当前尚未锁样、未进入推理。仍以每场连续 81 帧、等距 11 帧、6 张掩码全部 ≥400 像素、最早合格场景、离线开口优先、其余按 ID 升序锁定 20 件。计时期间不下载任何其他模型或大型文件。5A 和 5B 尚未放行。

## 2026-12-21T15:17:49Z [GEN_HB_P4 DATA AND CODE VERIFIED]

2026-12-21T15:16:40Z 三包完成。镜像 LFS size、SHA-256、ZIP CRC 均 PASS，完整包持久化在 [RUNTIME_PATH] 71 个分段，独立整包复核完成，下载监督器已恢复且正常退出。

|原始档|字节|成员数|LFS 与实测 SHA-256|
|---|---:|---:|---|
|hb_base.zip|6046|4|15de59e56148d7fa2bc137d1d52900f99e982f29f0b937a5447570749502055e|
|hb_models.zip|200027497|68|026a9417387e7225463e63fd0f4ac9b1b15a961d85f3095f9dbf416f0b8bd9b8|
|hb_val_primesense.zip|2354714266|55120|8dd87de6eed1067063081bd4aed3d32a9f0bb6e00887bde78b941eaefc6fec0f|

远端原版 P4 配置、审计 SHA 与本机已封存值相同。逐字节复制 24 个 Python 及 3 个 shell 文件，全部纯 LF，compile() / bash -n 均通过。初查按相机记录数等于帧数的断言被拦截，实测每场 340 帧、340 组 GT、1000 个相机记录，RGB/Depth/可见掩码均为 640×480。仅在根目录适配器按图像 ID 取相机记录，要求图像 ID 集与 GT 相等且相机全覆盖，合成缺相机记录负例已验证拦截。15:17:41Z 首次启动离线适配器，未启动推理。

## 2026-12-21T15:21:53Z [GEN_HB_P4 LOCKED AND LAUNCHED]

已复读 STEER v7.1。15:21:21.918Z 于推理前锁定 20/20。13 个官方场景共 4420 对 RGB-D、23120 份 mask_visib，逐场扫描 260 个连续 81 帧窗口，步长 8 抽 11 张、偶数位置 6 张 NEAREST 缩到 448×336。先核查离线旋转步幅连续性，再按满足 400 px 条件的数量和转角平滑性选窗。实测端点差 154.87°–170.09°，大于可选的 60°–120° 参考值，采用的是 75–120 帧连续窗口方案，单步最大 20.37°。未用推理成绩选择样本。
13 场各自合格数 3、3、4、5、5、5、5、6、6、5、5、8、8，去重 33。33 个 CAD × 12 个有向轴共 396 次开口判定。两个开口目标均已纳入，其余按升序补足，取每个 ID 的最早合格场景。实际使用 002–008 共 7 场，120 张评分掩码 475–9812 px。所有标签、候选、可见性和开口记录仅置 scoring_only，派发的哈希列表未包含该目录。
- phase4_freeze_check.json SHA-256 55144b48465158276dc18990ce337fe8f70d80de7c13e54ccc063f638a5e52dd
- run_config.json SHA-256 b852caad64db0ada052cd14c7575f3881b631c590b069875aae0c79b57e943d7
- dev_set_manifest.json 与 gen_set_manifest.json SHA-256 efb3c43569bda3d52f8cca1a785e07b668baa124018b179b60dcc1680bd4ec1b
- 评分锁定清单 SHA-256 2b43baecf82f41879076be29ddfbb6b567da04a865e986da39ae178d5eb84d66

15:21:39Z 仅启动一次 tmux -S [RUNTIME_PATH] r2s_hb_20261221T145350Z。启动前显存空闲 81153 MiB，无计算作业，oom_kill=0。15:21:40Z 冻结复检退出 0，进入 bash start.sh，GPU 队列 1，pose 2，collision 3×4 线程，export 2，MuJoCo 2，PhysX CPU 1。匿名通过数仅作运行监控，未计为目标得分。

## 2026-12-21T15:49:52Z [GEN_HB_P4 TELEMETRY INTERRUPTION]

15:49:13Z 自动遥测及随后一次只读 SSH 均连接超时。按 v7.3 暂停连续 SSH 尝试并记录现场，检查 [REDACTED_PRIVATE_IDENTIFIER] 隧道和路由，不重发任何已派发项，不改远端运行参数。15:48:08Z 最后一次成功采样为 1/7 场封存，17 条匿名轨迹中 10 条已有结论、6 条 L3 通过，GPU 已用 12182 MiB，oom_kill=0。现时远端状态未核验。

## 2026-12-21T15:51:38Z [GEN_HB_P4 TELEMETRY RESTORED]

15:51:13Z [REDACTED_PRIVATE_IDENTIFIER]-L2TP 日志确认重连。外网可用而两个 [REDACTED_PRIVATE_IDENTIFIER] 网段均超时，原连接随后掉线；手动 watchdog 调用遇 756（重拨已在进行），未重复拨号，未启用定时任务。重新核实 [PRIVATE_ENDPOINT]/16 路由与严格指纹 SSH。15:51:18Z 原 tmux 会话仍在，批次开始时间仍为 15:21:41.331Z。至该时刻资源采样最大间隔 4.352 s，调度日志未见 INFRA_ERROR、OOM 或超时。15:51:28Z 复核 2/7 封存，25 条匿名轨迹 18 条已终结，12 条 L3 通过，GPU 12210 MiB，oom_kill=0。仅恢复本机监控，远端任务未重启。

## 2026-12-21T16:00:40Z [GEN_HB_P4 DISPATCH SEALED]

已复读 v7.3，5A / 5B 仍未获准。原始 batch.json 记录 15:21:41.331289Z–16:00:05.204838Z，实测墙钟 2303.873564 s。7/7 场封存，47 条匿名轨迹中 29 条通过匿名 L3。派发完成后冻结哈希复检及 score / perf / diagnose 均退出 0。20 个目标的初评漏斗 10 → 8 → 8 → 7，两个开口容器分别止于 L0、L1，均未进入落杯。此处为封存后的初评，待复算与拉回核验。

## 2026-12-21T16:10:02Z [STEER v8.0 ACK]

已复读指令板 v8.0。远端 16:08:59Z 完成全部 SHA-256 与整包 sha256sum -c，退出 0。依照最新归档指令，远端完整包永久留存，D 盘仅保留紧凑审计与资产。5A 正式门禁已放行，严格在 HB 完成本地复核、写 COMPLETE 后启动 5A-1 → 5A-2 → 5A-3。5B 仍关闭。

## 2026-12-21T16:16:41Z [GEN_HB_P4 COMPLETE]

已复读 v8.0。本次冻结 Phase 4 的 HB 连续视频盲测首次通过 **7/20（35%）**。13 场参与锁样，入选来自 7 场，双引擎通过资产 7 组。所有失败保留，未使用 HB 实称质量，未执行 d_mass_eval.py。

|阶段|进入|通过|本层首次失败|条件通过率|占 20 件|失败原因及数量|
|---|---:|---:|---:|---:|---:|---|
|L0|20|10|10|50.0%|50.0%|track_iou_below_0.50 ×10|
|L1|10|8|2|80.0%|40.0%|geometry_not_closed_positive_volume ×1、geometry_out_of_scale ×1|
|L2|8|8|0|100.0%|40.0%|无|
|L3|8|7|1|87.5%|35.0%|mujoco_rest_displacement ×1|

开口目标 2 件。双引擎均达到 3/3 落杯的目标 0/2 件，真正进入双引擎落杯评分的目标 0 件。
- 编号 06，s006_t03，首个未通过层 L0，track_iou_below_0.50。
- 编号 20，s008_t01，首个未通过层 L1，geometry_not_closed_positive_volume。

通过编号 01, 02, 05, 10, 11, 14, 17。独立审计核验 20/20，0 错误。全部 47 条匿名轨迹中 29 条通过匿名 L3，只有通过离线匹配及全部四层验收的目标列入交付。
- 批次 UTC 2026-12-21T15:21:41.331289+00:00 至 2026-12-21T16:00:05.204838+00:00，实际派发墙钟 2303.873564 s（38 分 23.874 秒），含首次加载和等待。远端监督全程从 2026-12-21T15:21:39Z 至 2026-12-21T16:08:59Z，含审计和打包共 2840 s。传输与 Windows 复核另计。
- 2188 条资源采样，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 23.325 核，RSS + shmem 峰值 14.354 GiB，含文件缓存计费峰值 42.436 GiB。
- 实测并发峰值 gpu 1，pose 2，collision 3，export 2，mj 2，kit 1。每个 CoACD 4 线程。
- 320 次操作，0 个基础设施错误，0 次基础设施重试，0 次超时，0 次 OOM kill。未重跑任何失败项。按冻结规则成功碰撞后 cap_exceeded 的单次换视角共 12 条。VPN 中断未改变远端单次派发。
- 远端两份审计一致，Windows 只读 d_audit.audit 全量复算通过。离散字段逐项相同，浮点差异 1 个，最大绝对差 8.882e-16，明细见 work/local_numeric_comparison.json。审核了 2359 项溯源摘要。
- 本地 USD Core、MuJoCo XML 与 Trimesh PLY 重载 7/7 组，原对象、清单与资产文件一致，详见 work/local_asset_replay.json。重载不重复仿真。

### 交付与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH]
- 按 v8.0 本地只保留紧凑包。远端校验 Real2Sim_GEN_HB_P4_A100_20261221T145350Z.zip: OK，未落地完整 ZIP。
- 300646975 B，4355 个远端成员，ZIP CRC 及全量清单远端通过，本地紧凑包核对 1260 个归档条目并单列监督回执。远端整包 SHA-256 为 9717c3c87e0075b353e8437f31a7e3a1a79b99b2b25ac04917d630029205d597。
- 本机复核目录 [LOCAL_PATH] SHA-256 全表见 SHA256SUMS.txt，资产子表见 accepted_assets/SHA256SUMS.txt，外部监督日志与复核见 download_receipt.json。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|418f56cbfa1917b16204b39a18db1422ef092683ff773c08fdde759561e015b0|
|results.csv|dd8a06cacd81650c014567cce0b1ba7f5cfede7f1edb310e015173c294d7785e|
|scored.json|877f563575cd73f63c0e63f77dccb0c0fa5db020d3fe03ce8c9426129aebc643|
|independent_audit.json|4e992a5fc3074d49357f8d3f3bee2739a47a849475abcb878dcb291b0bd510f8|
|SUMMARY.md|e7a5008a3c9f31c87f9002821db284908e0fcf2b53d7b9d271a43f9b6d7f0fe9|
|resource_usage.csv|8cf97bc19ac78beacc081ba47f503453605e19e77bbed8bb7b97c1a7c8e76e04|
|batch.json|16afa6a4840ce7a49a4afac467ccd0c0b1232aefeae11e32b461562f98eefd93|
|run_config.json|b852caad64db0ada052cd14c7575f3881b631c590b069875aae0c79b57e943d7|
|phase4_freeze_check.json|55144b48465158276dc18990ce337fe8f70d80de7c13e54ccc063f638a5e52dd|
|gen_set_manifest.json|efb3c43569bda3d52f8cca1a785e07b668baa124018b179b60dcc1680bd4ec1b|
|work/steps.tsv|646aac216f898ef0f018f0c06f632a002b482e5a82dd349b0253569985465e23|
|work/supervisor.exit|251704db8fb7861783c2f108dcf64597f1e25a5ffaca7ca0614b972ecb0bc205|
|work/local_audit.json|8669412005a3f4a21472e6a1fb3281f019a48b84afce5098d864843777b7cf1c|
|work/local_asset_replay.json|012c86091e40a515fd1e8f0d7c42a822955dedbb0baff4db1a29a47964daefae|
|accepted_assets/assets_manifest.json|207ac18f73b858783aa5dba8c246297c9952bfab18bfa276aca1941afda9c687|
|accepted_assets/SHA256SUMS.txt|411b83aec82ab2df34d7e9b7361971a99c8236aca7598d425b29ab11f3ae1f62|
|download_receipt.json|96d578c5acdf58c114f3b187bf17288926055a08d9c16b9c7c8969e080bc6780|
|accepted_assets/hb_id01_s004_t00/s004_t00.usd|4b551a3f92b93dda60b1937c8c6bc95211f6b6e99da267627359ff6424ac94db|
|accepted_assets/hb_id01_s004_t00/s004_t00.xml|813b30411901465e5ab85f77447b605b67b7eae5bd569ad874dcfa8a8ba7d502|
|accepted_assets/hb_id01_s004_t00/visual.ply|510403f625ab1a95a602c72c0e501762f0f80f8fa1491b4d24e0c5e0582fe66f|
|accepted_assets/hb_id02_s002_t01/s002_t01.usd|40101aa3dcc2f3b67dc17610707fb093b2dfb7b04914fbc05f8f242a476a37f0|
|accepted_assets/hb_id02_s002_t01/s002_t01.xml|e71658d0ef877e39c9313b3f5d711410fb1a8ad3b98268f908d20c7f7286e639|
|accepted_assets/hb_id02_s002_t01/visual.ply|079e3d525e4c8a8a3b9b1bcf5cd1ef0f44eee4b007421e417d5331ddecc73f34|
|accepted_assets/hb_id05_s007_t00/s007_t00.usd|27a50d189258d9be166e511398224f72f7fc126653988fc37245cda6edb4aa8e|
|accepted_assets/hb_id05_s007_t00/s007_t00.xml|dbd648f0f4ca71c2514dd21035a666ec69b6e0955ea01ca392226194c7118bd4|
|accepted_assets/hb_id05_s007_t00/visual.ply|e2201adc2a55d88aba692569ff54f7dc807ef60ee4e41f5867750425a6f97739|
|accepted_assets/hb_id10_s007_t02/s007_t02.usd|a446bcd469a7e46f14cb68deaba5674ab7972fee2e75cbd34ab90848b2f8dfb4|
|accepted_assets/hb_id10_s007_t02/s007_t02.xml|3b37565e71610d3e530fcc407c13eb238cdd95ebc83e090b5cab633fd4df2615|
|accepted_assets/hb_id10_s007_t02/visual.ply|acad24a276c43158c6c33571d79899cd3e52a8fa929aa04f02beece915f63a74|
|accepted_assets/hb_id11_s008_t00/s008_t00.usd|70efa55005c114d0310bc50b6f58bba5acfab6eb5029da1f1bc8187e43154cef|
|accepted_assets/hb_id11_s008_t00/s008_t00.xml|dd765f4a3969a6f1a45f0d64dec56967dd11845028b072d075b063e00246ecd4|
|accepted_assets/hb_id11_s008_t00/visual.ply|9c4caaa7e9a3686c4113dc06e154db512556a48bd7e985056ec58721564d7956|
|accepted_assets/hb_id14_s006_t00/s006_t00.usd|f42ac0adef5912339cc996b35903417fe534ac3553c31842bf102947abc6ea15|
|accepted_assets/hb_id14_s006_t00/s006_t00.xml|f4d17d9754cb5e8d54ff499650cff78097c55a4a7bb1277e4e5309c3d602786a|
|accepted_assets/hb_id14_s006_t00/visual.ply|a35205cbb90a21b9a73ef073df60510e7d76b6182d9b1d80abd81ac900534544|
|accepted_assets/hb_id17_s004_t02/s004_t02.usd|6446d6deb9e28c34dea063334f110583455684fb06badcc5da1553ddf49f5b4e|
|accepted_assets/hb_id17_s004_t02/s004_t02.xml|7bd6834a555a01396941326ec4152cebb6fbe727195a12bb034b65ccee35cf3a|
|accepted_assets/hb_id17_s004_t02/visual.ply|f20399ccbedb3c0630acc4f5343070a3aeb1d8e14048542a5090b42e75176aac|

HB 任务已结束，原计划的 WAITING_PHASE5A_GATE 门禁已由 STEER v8.0 正式放行。按指令在本节之后转到 5A-1，仅合入批准的 L0，5B 保持禁止。
- 原版多视角候选中有 2 次无效网格。s005_t05 视角 0 记录 ValueError: sg_invalid_mesh，最终选用视角 6。s005_t07 视角 6 记录 ValueError: sg_invalid_mesh，最终选用视角 2。原始候选记录均已保留，未重新派发这两个任务。

## 2026-12-21T16:18:47Z [PHASE 5A-1 TYO-L PREFLIGHT]

已读 v8.0 授权，HB 完成报告之后才创建 [RUNTIME_PATH] 空闲 81153 MiB，无计算进程，Ceph 可用 3.2 TiB，oom_kill=0。16:17:30Z 单次离线冒烟启动，权重 SHA-256 399fba97a95f22c36834418bc69373364a99af3a1153da1c0fb31db567c92e23 已通过，等待首次导入和前向。已校验窗口 B 的 detect.py、freeze_l0.diff 分别为 97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089、ab1e914faf6fc7aae45daba5dc8eac5a7ee52a7a348ed60d13adc7684a1fcdc6，仅对原 freeze.py 精确应用一个 hunk，合并后 SHA-256 4de2fecd889047d489d405ef166ee93d8664c23601d7e1a414126fd0510de8f3。

## 2026-12-21T16:26:46Z [PHASE 5A-1 INPUT LOCK]

已核对 TYO-L 20 个场景原始输入、评分目录共 283 项。目标 SHA-256 为 6fa76f63ea1e4020d3f9fb55117b1a94d1627e0c50938a55a9302552f9ae83de。仅使用批准的 L0 代码和方法说明。27 文件源码清单指纹 aebb43685feaaceb1fef2fcdb01b3db7ede90e54fbb950ae1d0864e70156abd5，run_config.json 为 5b3ff509c0c5105549380383e000bf7336cd1035b97b422e927f054cb0303fd1，phase5a_code_check.json 为 630968cd10f42d24f8750447db0b5448d8dc85dd8d30034ea7068f8955787c6b。准备进程退出码 0。
单次离线自检从 16:17:30Z 起冷加载，实际超过 1 分钟。进程只读计数、模块路径持续变化，正在从 CephFS 导入依赖，未重新发起。正式派发仍以离线前向和卸载证据为前提。

## 2026-12-21T16:29:36Z [PHASE 5A-1 SINGLE SMOKE AND EXTERNAL RELEASE CHECK]

UPY + UPATH 离线加载 DINOv2，合成输入前向恰好 1 次。第 27 行的 [1,1037,1024] 形状、有限性、非零标准差检查以及同步、删除、gc、empty_cache 均已执行。额外设置的第 36 行进程内“卸载后分配等于初值且峰值增量超过 500 MiB”组合断言失败，退出码 1，未输出两个计数，哪项失败未知。冷启动实际约 10 分钟，未重复运行。保留原脚本、原始 log、exit 及原锁文件。
16:29:20Z 与 16:29:23Z 分别独立调用 nvidia-smi，均显示 NVIDIA A100 80GB PCIe 占用 0 MiB、可用 81153 MiB、无计算 PID，cgroup 无 OOM。权重、单次离线前向和进程退出后的显存释放均已证实。未推断 PyTorch 进程内数值。work/smoke.json 是独立证据汇总，SHA-256 d75c2f7785d87ec45bcfdc543e4842d3588bf3c88cb82395de6925d765a82bcb。
派发前仅更新根目录监督脚本，使其明确核验原失败记录、前向结果与两次设备级证据，修订版 30908eb0d444180fe99cfe53bc9cd085a0c690d9fc10f7b94af7794b87600e4b。锁文件仅更新该脚本摘要，新 SHA-256 816fcdfa3dbbc3489d84329bd0dbe8f8e513d632b0cde16014b1795c0753947c。24 个 src 源码、3 个原脚本、输入、评分、算法及阈值均未改动。

## 2026-12-21T17:08:57Z [PHASE 5A-1 DISPATCH SEALED]

单次派发计时 16:30:03.044892Z 至 17:07:55.111438Z，共 2272.066558 秒。已封存 20 场，匿名 L3 通过 38/77。原清单首次评分 L0→L3 为 18→13→13→8。初步计数中，9 件容器有 1 件 L0、5 件 L1、3 件 L3 首败。保留匿名 s010_t03 导出非正质量、s013_t03 无效 JSON 和全部物理失败，未重新派发。16:35Z 一次监测 SSH 超时后恢复，远端进程连续。尚待双审计、远端封装和 Windows 复核。

## 2026-12-21T17:22:46Z [PHASE 5A-1 TYO-L COMPLETE]

按 STEER v8.0 复核，TYO-L 完成 20/20 场景。锁定的 20 件中 **8/20（40%）** 通过全部四层，对应 Phase 4 为 0/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|原 Phase 4 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|18|2|90.0%|90%|0|track_iou_below_0.50 ×2|
|L1|18|13|5|72.2%|65%|0|container_missed ×5|
|L2|13|13|0|100.0%|65%|0|无|
|L3|13|8|5|61.5%|40%|0|mujoco_drop_escaped_in_tail ×2、physx_drop_no_tail_retention ×1、physx_rest_penetration ×2|

- L0 按原编号逐件对照，新增通过 01、02、03、04、05、07、08、09、10、11、12、14、15、16、17、18、19、20，本轮未保留 无，两轮均通过 无。
- L3 按原编号逐件对照，新增通过 01、02、09、12、14、16、17、18，本轮未保留 无，两轮均通过 无。
- 容器目标 9 件，通过 L2 的 3 件，双引擎均落杯 3/3 的 0 件。
- 编号 03，s003_t00，L3 mujoco_drop_escaped_in_tail，MuJoCo 0/3，PhysX 0/3。
- 编号 04，s004_t00，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 05，s005_t00，L3 mujoco_drop_escaped_in_tail，MuJoCo 1/3，PhysX 0/3。
- 编号 06，s006_t01，L0 track_iou_below_0.50，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 07，s007_t00，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 10，s010_t00，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 11，s011_t00，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 19，s019_t00，L3 physx_drop_no_tail_retention，MuJoCo 3/3，PhysX 2/3。
- 编号 20，s020_t00，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 未引入 YCB-V 质量表，本批不计算质量误差。

### 运行与复核

- 复用 5A-1 单次离线前向。形状和有限性通过，进程内自设组合断言失败（退出码 1），未取到卸载后 PyTorch 数值或峰值。退出后独立两次核实 A100 显存 0 MiB、计算进程为空。原日志及独立证据在 work/smoke.json。
- 实际批次墙钟 2272.066558 s（2026-12-21T16:30:03.044892+00:00 至 2026-12-21T17:07:55.111438+00:00）。原批次 1130.039 s。监督全程 3094 s，含评分、审计与远端打包，不含前置冒烟和本机传输复核。
- 资源采样 2161 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 23.273 核，RSS + shmem 峰值 18.253 GiB，含缓存峰值 48.608 GiB。
- 并发峰值 gpu 1，pose 1，collision 3，export 2，mj 2，kit 1。
- 匿名轨迹 77 条，匿名 L3 通过 38 条。共 519 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 0 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 11 条。
- 仅改动 detect.py 和 freeze.py，22 个 Python 文件及 3 个 shell 文件与 Phase 4 逐字节一致。27 个文件合并清单指纹 aebb43685feaaceb1fef2fcdb01b3db7ede90e54fbb950ae1d0864e70156abd5。原输入与评分文件共 283 项，目标清单 SHA-256 为 6fa76f63ea1e4020d3f9fb55117b1a94d1627e0c50938a55a9302552f9ae83de。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1566 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 8/8 套。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，5990 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5A_tyol_A100_20261221T161641Z.zip: OK。整包 SHA-256 为 b680e527c42d5bfd03106c43b72b1cea5a4e35dcce02f7fb317a327ce496c64c。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|e542d6280c25545bdf7ada0c7ddbf668ee938607d4f486b18fbb844482258062|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|4de2fecd889047d489d405ef166ee93d8664c23601d7e1a414126fd0510de8f3|
|freeze_l0.diff|ab1e914faf6fc7aae45daba5dc8eac5a7ee52a7a348ed60d13adc7684a1fcdc6|
|phase5a_code_check.json|630968cd10f42d24f8750447db0b5448d8dc85dd8d30034ea7068f8955787c6b|
|run_config.json|816fcdfa3dbbc3489d84329bd0dbe8f8e513d632b0cde16014b1795c0753947c|
|gen_set_manifest.json|862826f7a1fb2233c7db8db852a443c48743202521696d58fa5b474ac857cee9|
|source_manifest.json|e0b86270c37bbb68ed4d449710a37247ac11fe446981b08ac8ec3150596c014e|
|results.csv|358f7bc91c52febb53b12965f53a495ab9b9d478701f3391e827aff6382e64ea|
|scored.json|bc72164b3be1bdf9fb3b3eda7a9acdcf4aa098c4b3c279a009a91f1577d2b1dc|
|independent_audit.json|f42aebf0539f0883ac12fed98851d114c6695f84c40674852d75a1e1aeb0df43|
|SUMMARY.md|4115a9a789f846c823bb7ce86f2fd8933358dea108319cc32f3d6c447a1eedbf|
|batch.json|e639d5a08a157b033979b716081f98fa9ae387515dfea25c8b949c03796939ec|
|resource_usage.csv|6de82251e27f57ea955ac6d94baa575d3fb8632144ae9c49860fb84e1fa9fbe1|
|work/smoke.json|d75c2f7785d87ec45bcfdc543e4842d3588bf3c88cb82395de6925d765a82bcb|
|work/steps.tsv|805282c9b478154782c7b19fd84f7a506746b13c8f55855e07918462d03b649c|
|work/supervisor.exit|60509acddb1c64944fb4abb551118d9caf9d86aade34d664148faed597c53e6b|
|work/local_asset_replay.json|db55502e5a1445f479b466f52cdd99b310ace2bde7e5851835f3ba857948beb3|
|accepted_assets/assets_manifest.json|dacf6d013b8afadee25c27c08c6eecc7dfab99c06842c4389998ea0041585ef6|
|accepted_assets/SHA256SUMS.txt|dee77298d96ec3fce43fe15ac43746ef5f12be9247e6d3d86cedf08bd94db82d|
|download_receipt.json|c2f651e65dd44ac311e517f31833346fe1c9508eefb5d9b63aec95152ae7ebe7|
|accepted_assets/tyol_id01_s001_t00/s001_t00.usd|0ea486044a60fd5154aed61dfefbc3f4fbfc1128bcb8d216a55d6d329a13104f|
|accepted_assets/tyol_id01_s001_t00/s001_t00.xml|ef683405d4ea34d65a6fe148d441e4177c166c9dc277dbf81ff9e83b524ccd22|
|accepted_assets/tyol_id01_s001_t00/visual.ply|da80016d6b8e8f3697a9b04e1954dc43d223d1a77d9b37e1adbd3b5da606376d|
|accepted_assets/tyol_id02_s002_t00/s002_t00.usd|f1c153dc0d8ed12ff9f3aad3e68ececf72ab6893528c80be4d090ec460d6d2f2|
|accepted_assets/tyol_id02_s002_t00/s002_t00.xml|a970fa39476829c5937ecff51e598950c0513127fe1c9abbd5fbaa606823caf3|
|accepted_assets/tyol_id02_s002_t00/visual.ply|60f41c32ad598a3b00b8fdec1c517949d1cd489fc293182d27ad5466c68447bd|
|accepted_assets/tyol_id09_s009_t00/s009_t00.usd|92d79012b6ae7fa1aee69475f3a359b9402cfa08e20c509a62ace5ca071a6cb2|
|accepted_assets/tyol_id09_s009_t00/s009_t00.xml|b4a2e037bd220b663dd00a450acc80e7b8409f0d63656911122b60187c8124e6|
|accepted_assets/tyol_id09_s009_t00/visual.ply|e0ca01fb4b584d9108e40929f77c2784f2fca4bef02419b90e26aff32601bef8|
|accepted_assets/tyol_id12_s012_t00/s012_t00.usd|3c7d9266f39293425b35aae32a41ed69823f5dd390e64c24d85375997bfe0750|
|accepted_assets/tyol_id12_s012_t00/s012_t00.xml|4895b2358701ea322f7967dba251f586bcc0ef871fbf00d9ed86b4a525261815|
|accepted_assets/tyol_id12_s012_t00/visual.ply|6dd293fd5eb8a6729fa5852799f0565fb8c6a51cdf5d0924a89fbc87557b1d88|
|accepted_assets/tyol_id14_s014_t00/s014_t00.usd|f8b46a6902971b89001184890ae5729601111b6daa6edbc5564d75674ae2632e|
|accepted_assets/tyol_id14_s014_t00/s014_t00.xml|3f54cc92802df78881c9a91e1555259cf7cf0c2d8342eca6b9bb9b5622d6c6b7|
|accepted_assets/tyol_id14_s014_t00/visual.ply|dcbf37789a7c791eb4025166da60546a7de24a14eebae20a502bdf808360ec6d|
|accepted_assets/tyol_id16_s016_t00/s016_t00.usd|421f42100d4bb290e226d19983a2764485153b6ee9e2cf738e562ae4cdc78f9c|
|accepted_assets/tyol_id16_s016_t00/s016_t00.xml|6a6d7018cd1d2382fadebde4959850a1fa0a9d9bdefb464ff72e7d6af2c58333|
|accepted_assets/tyol_id16_s016_t00/visual.ply|49e801a0c6c57e6cf1ea29d92666fa736c667ce27bb793f5904349b4eb9983d6|
|accepted_assets/tyol_id17_s017_t00/s017_t00.usd|dffce5b6299509659a49001a51cafbc626a00a48d788c0cf0b49e3d6aae9641f|
|accepted_assets/tyol_id17_s017_t00/s017_t00.xml|0b02055f5889a68b2e9c981eceec27b18b741e9786c774b066f56aa5eb12eef8|
|accepted_assets/tyol_id17_s017_t00/visual.ply|dae54aee4e706e92db270fa22f83763cc907de5881292cdd8e18689aeb7a0582|
|accepted_assets/tyol_id18_s018_t00/s018_t00.usd|a3df78f5c01d06a0849e3d15175eaf7087c5b5a4a022b8e115c739ece29e234b|
|accepted_assets/tyol_id18_s018_t00/s018_t00.xml|c03945a1a3cb4e7175c98edbd2c91e0148a479ad868994fc50551113495d8bb3|
|accepted_assets/tyol_id18_s018_t00/visual.ply|7cf233dfa907f76c2e8e1312275feff889755ad2cff910904ee6a208a93bb408|

## 2026-12-21T17:23:21Z [PHASE 5A-2 HB PREFLIGHT]

17:22:46Z 已完成 TYO-L 全部交付。复读 STEER v8.0，17:22:53Z 启用独立路径 [RUNTIME_PATH] 可用 81153 MiB，0 计算进程、0 OOM，CephFS 可用约 3.2 TiB。27 个代码文件与 5A-1 字节一致，沿用独立自检回执 d75c2f7785d87ec45bcfdc543e4842d3588bf3c88cb82395de6925d765a82bcb。原 HB 数据和标注仅作逐文件核验与复制，未重选样本。

## 2026-12-21T18:02:00Z [PHASE 5A-2 HB DISPATCH SEALED]

单次计时 17:23:38.429625Z 至 18:00:50.872121Z，2232.442511 秒。7 场封存，24/50 匿名 L3，原 20 件初步漏斗 18→15→14→11。两个容器分别在 L3 静置倾斜和 L1 几何闭合检查首败。17:38 与 17:53 两次 SSH 监测短时超时后恢复，17:43:02Z 至 17:53:39Z 心跳间隔 10 分 37 秒，17:54:33Z 已恢复实测数据。未重新派发。等待审计、远端打包与本地验收。

## 2026-12-21T18:12:03Z [PHASE 5A-2 HB COMPLETE]

按 STEER v8.0 复核，HB 完成 7/7 场景。锁定的 20 件中 **11/20（55%）** 通过全部四层，对应 Phase 4 为 7/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|原 Phase 4 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|18|2|90.0%|90%|10|track_iou_below_0.50 ×2|
|L1|18|15|3|83.3%|75%|8|geometry_not_closed_positive_volume ×1、geometry_out_of_scale ×2|
|L2|15|14|1|93.3%|70%|8|physics_positive_mass ×1|
|L3|14|11|3|78.6%|55%|7|mujoco_rest_displacement ×2、mujoco_rest_tilt ×1|

- L0 按原编号逐件对照，新增通过 03、04、06、08、09、12、13、16，本轮未保留 无，两轮均通过 01、02、05、07、10、11、14、17、19、20。
- L3 按原编号逐件对照，新增通过 03、04、09、12、16，本轮未保留 02，两轮均通过 01、05、10、11、14、17。
- 容器目标 2 件，通过 L2 的 1 件，双引擎均落杯 3/3 的 0 件。
- 编号 06，s006_t00，L3 mujoco_rest_tilt，MuJoCo 0/3，PhysX 0/3。
- 编号 20，s008_t03，L1 geometry_not_closed_positive_volume，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 未引入 YCB-V 质量表，本批不计算质量误差。

### 运行与复核

- 复用 5A-1 单次离线前向。形状和有限性通过，进程内自设组合断言失败（退出码 1），未取到卸载后 PyTorch 数值或峰值。退出后独立两次核实 A100 显存 0 MiB、计算进程为空。原日志及独立证据在 work/smoke.json。
- 实际批次墙钟 2232.442511 s（2026-12-21T17:23:38.429625+00:00 至 2026-12-21T18:00:50.872121+00:00）。原批次 2303.874 s。监督全程 2561 s，含评分、审计与远端打包，不含前置冒烟和本机传输复核。
- 资源采样 2069 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 25.139 核，RSS + shmem 峰值 14.395 GiB，含缓存峰值 43.110 GiB。
- 并发峰值 gpu 1，pose 2，collision 3，export 1，mj 2，kit 1。
- 匿名轨迹 50 条，匿名 L3 通过 24 条。共 329 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 0 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 14 条。
- 仅改动 detect.py 和 freeze.py，22 个 Python 文件及 3 个 shell 文件与 Phase 4 逐字节一致。27 个文件合并清单指纹 aebb43685feaaceb1fef2fcdb01b3db7ede90e54fbb950ae1d0864e70156abd5。原输入与评分文件共 115 项，目标清单 SHA-256 为 2b43baecf82f41879076be29ddfbb6b567da04a865e986da39ae178d5eb84d66。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1479 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 11/11 套。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，4106 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5A_hb_A100_20261221T172247Z.zip: OK。整包 SHA-256 为 77c8dd25987082f7b704f4b45aa6a019da7a66600d591430465f4ee94779547e。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|1d25c9ab21d689aba0ecaf308959e0b5f24632e505c752ce8c969afd06e6e830|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|4de2fecd889047d489d405ef166ee93d8664c23601d7e1a414126fd0510de8f3|
|freeze_l0.diff|ab1e914faf6fc7aae45daba5dc8eac5a7ee52a7a348ed60d13adc7684a1fcdc6|
|phase5a_code_check.json|53ec631d931b67e1e66a085d526354541767d91b8c0cd2821677c0b0806f2dbd|
|run_config.json|608bd7a82f50e9933bbefdf622ea526cd50d79a6af4a2ed0f5c355c83db83d95|
|gen_set_manifest.json|efb3c43569bda3d52f8cca1a785e07b668baa124018b179b60dcc1680bd4ec1b|
|source_manifest.json|bb51eb188d06e2bf02ef399a4e676aed0c0f1e36196f5d421e6f509c1c17b5d5|
|results.csv|bf2c06bc4a6e9f967510fcd775415ce2f6986e8296fadf4588cf64a001f0cd93|
|scored.json|5cca56c55f8b2078b6abe2a012475469f8cbbe9a2d94f626b7effe685d066868|
|independent_audit.json|87c9e8078e3e82c16f85f09de89a6b59abcde6bc995c057dcf7820e3f82e4c20|
|SUMMARY.md|5eb152708d8b34e64eb778ce7338d2ef583652d2bb7c2f5b15a43cd76dc2e704|
|batch.json|8936f49e46a3fd660c003817692cd4f3dd6627ba15f05c31a2293d3026fec1ad|
|resource_usage.csv|a969b823139c78bf5bc4fdb6b50e95ee91ac8881df3be982af186edadccb1a33|
|work/smoke.json|d75c2f7785d87ec45bcfdc543e4842d3588bf3c88cb82395de6925d765a82bcb|
|work/steps.tsv|bb2751ae4f06b9e75b5f4e42d21c4733572562d745876fbf3da980019acfdffe|
|work/supervisor.exit|39fb0bc01b341172cc09e666c739907ebc38ca83a9533bb8d1fc72a799b1ad7c|
|work/local_asset_replay.json|d90eb49750ee95b6beb4c534cf514d907e7bb924a2614aedae561b754ea723fd|
|accepted_assets/assets_manifest.json|c4dd8004db4353665c40fb28b79c0a989747dd16901319f5fd1dc64cece26d6e|
|accepted_assets/SHA256SUMS.txt|ab0b2b7b66251696fee69846ff012f6bc329d749ee2cf75cefbe72878f2405fc|
|download_receipt.json|75cbbf54d8994a079d7f9f56ada4dd989bb4710a680a62b3cf7198a28db2aa81|
|accepted_assets/hb_id01_s004_t00/s004_t00.usd|4b551a3f92b93dda60b1937c8c6bc95211f6b6e99da267627359ff6424ac94db|
|accepted_assets/hb_id01_s004_t00/s004_t00.xml|813b30411901465e5ab85f77447b605b67b7eae5bd569ad874dcfa8a8ba7d502|
|accepted_assets/hb_id01_s004_t00/visual.ply|510403f625ab1a95a602c72c0e501762f0f80f8fa1491b4d24e0c5e0582fe66f|
|accepted_assets/hb_id03_s005_t05/s005_t05.usd|0f1158a4b5560d95fe103c041491c601015873dfe28711da15d96e90551e9d31|
|accepted_assets/hb_id03_s005_t05/s005_t05.xml|515875e3987c39600249cbcb41212c6c14d4508f14869f8a6c910eb86436ea90|
|accepted_assets/hb_id03_s005_t05/visual.ply|7af3442f7baf3a4052ac5768b7466013f81f0265dd4fbaeeda05c21782faf356|
|accepted_assets/hb_id04_s003_t03/s003_t03.usd|8ac05dda3ce59da595b7e65d88033a9d04296532ed7e45cd8debf3e6ad378a25|
|accepted_assets/hb_id04_s003_t03/s003_t03.xml|c1412cc63e9906efc4a4b388c913dacbc5847e5504f4e29221deb02269ef2fa2|
|accepted_assets/hb_id04_s003_t03/visual.ply|e60ea0c0450419ff312edff4372ad61f37bdfb66b22ceb226016b7f8d9b40585|
|accepted_assets/hb_id05_s007_t00/s007_t00.usd|27a50d189258d9be166e511398224f72f7fc126653988fc37245cda6edb4aa8e|
|accepted_assets/hb_id05_s007_t00/s007_t00.xml|dbd648f0f4ca71c2514dd21035a666ec69b6e0955ea01ca392226194c7118bd4|
|accepted_assets/hb_id05_s007_t00/visual.ply|e2201adc2a55d88aba692569ff54f7dc807ef60ee4e41f5867750425a6f97739|
|accepted_assets/hb_id09_s003_t01/s003_t01.usd|31ee7330a6d6db56c9029178acf2b519b9c1997b8f8271162dddd586fbeb36a8|
|accepted_assets/hb_id09_s003_t01/s003_t01.xml|18e4711495c7f9b509230b6d1c273f50023b69bbaab2ac26a7465779c3e6b171|
|accepted_assets/hb_id09_s003_t01/visual.ply|3b2c73206549faf9ea1134c096903bf28bb524268d24b789bdf4e1b002b09a84|
|accepted_assets/hb_id10_s007_t01/s007_t01.usd|bf5f38e023b66d54aedbe0a66a97c7ea99dc410aeef02bf773d6d45c7a8e5f9c|
|accepted_assets/hb_id10_s007_t01/s007_t01.xml|9f36cb4b7d1f7b43f7b725866bfe3ca86bb5baad40dc6ce0911bdc98545c5790|
|accepted_assets/hb_id10_s007_t01/visual.ply|5069637cdd969faa5d8693ccf67eca0c75b6cce9f57e4d616d175b8fb6bf55e2|
|accepted_assets/hb_id11_s008_t00/s008_t00.usd|70efa55005c114d0310bc50b6f58bba5acfab6eb5029da1f1bc8187e43154cef|
|accepted_assets/hb_id11_s008_t00/s008_t00.xml|dd765f4a3969a6f1a45f0d64dec56967dd11845028b072d075b063e00246ecd4|
|accepted_assets/hb_id11_s008_t00/visual.ply|9c4caaa7e9a3686c4113dc06e154db512556a48bd7e985056ec58721564d7956|
|accepted_assets/hb_id12_s005_t06/s005_t06.usd|25f67de3f81c5ce89f60f05650d63a1a43b853f877b4c9f77c4defe584ae1883|
|accepted_assets/hb_id12_s005_t06/s005_t06.xml|a9d09645433ecec86e31b59c36bee0f57e3fc3651ca1057012fee86d0e24916c|
|accepted_assets/hb_id12_s005_t06/visual.ply|a1aab031219afbbfa1306932e0aced0fcedb18d57f87984b636398c912a75c9c|
|accepted_assets/hb_id14_s006_t02/s006_t02.usd|42e5702763054703b0812606d1529ec3443950710e922fa20c020f5b1889375e|
|accepted_assets/hb_id14_s006_t02/s006_t02.xml|0e1177fc428f3877ed11fe6162efcef955222c164e5b345474d50a43ab1d2642|
|accepted_assets/hb_id14_s006_t02/visual.ply|f2695e7c1f42116846f800454ba55ce29814feb646042a7c751d4e6af58161df|
|accepted_assets/hb_id16_s004_t04/s004_t04.usd|f463bcf0fcb220b50880e5066fac9d5ee39a3e5050cdfa631bd3a284a227d051|
|accepted_assets/hb_id16_s004_t04/s004_t04.xml|abc965d696505097bd1ef8e4b5f17bc7e2466dad7b751b57e2903c5d2fe8e293|
|accepted_assets/hb_id16_s004_t04/visual.ply|5c82dfa2c248dfc0ed022f16b1b9c10ffb05d17bd59a2e02eb886715b70f856d|
|accepted_assets/hb_id17_s004_t03/s004_t03.usd|6446d6deb9e28c34dea063334f110583455684fb06badcc5da1553ddf49f5b4e|
|accepted_assets/hb_id17_s004_t03/s004_t03.xml|4d1106855ab6de89f670b2eb859bcd487c8a8a993bd1e685f31ba5ee558856dd|
|accepted_assets/hb_id17_s004_t03/visual.ply|f20399ccbedb3c0630acc4f5343070a3aeb1d8e14048542a5090b42e75176aac|

## 2026-12-21T18:13:04Z [PHASE 5A-3 YCB-V PREFLIGHT]

18:12:03Z 完成 HB 紧凑包复核与回执。传输中单分片 SSH 超时，仅补取缺失分片 3 并独立复核全部 4 片。HB 中编号 02 目标回退原因是 L2 physics_positive_mass，IoU 0.691068。实测 CPU 峰值 25.139 核，低于 28 核暂停派发阈值。
18:12:10Z 建立 [RUNTIME_PATH] STEER v8.0。A100 可用 81153 MiB、0 计算进程、0 OOM，CephFS 可用约 3.2 TiB。对照源为 Phase 4 原 20 件，保留原清单和评分定义，按原指令执行两组质量对照。

## 2026-12-21T18:13:57Z [PHASE 5A-3 YCB-V PRE-DISPATCH CHECK STOP]

原预检目录 [RUNTIME_PATH] 保留。18:13:21Z 至 18:13:22Z 仅根目录监督器的 freeze_verify 以 1 退出，在检查未入选的 raw/053/00.png 时报文件不存在。尚无 batch.json，objects/ 为空，未派发任何推理、物理或评分任务。
已查明原 Phase 4 source_manifest.json 记录 12 个来源场景，dev_set_manifest.json 和 dispatch.py、pack.inputs 仅采用 048、049、050、051、052、055、057、058 这 8 场。原目录与本次副本均严格缺席 053、054、056、059，其他 8 场各有完整 12 张图。将单独修正根目录预检范围，在新目录复核来源清单原始摘要、逐项文件字节与未入选场景不在两端的事实。保持全部源代码和科研锁定项不变。

## 2026-12-21T18:15:18Z [PHASE 5A-3 YCB-V DISPATCH]

新目录 [RUNTIME_PATH] SHA-256 bcbdbb11049a5fec859fca43a7a3e9d9bfabcb62b22aa2b818bfe50e6513bf33。已核验 125 项原输入和评分文件，8 场 96/96 图像与原文件及原始哈希一致，未选的 4 场在两端均未纳入。目标 SHA-256 20e110d7faa141cc60882a4369a530bd1e49cbc8c509435141eca5ef5c4b9c8c，代码清单与前两组完全一致，未改 src/、评分、阈值或原样本。18:15:02Z 通过预检，18:15:03Z 开始唯一一次批次计时。

## 2026-12-21T18:36:06Z [PHASE 5A-3 YCB-V DISPATCH SEALED]

18:15:03.105194Z 至 18:35:31.457825Z 单次计时 1228.352641 秒，8/8 场景封存，匿名 L3 通过 40/61。初评分为 19→17→17→14。按原编号对照 Phase 4，L0 新增 04，其后在 L1 未形成闭合正体积。L1、L2 通过集合未变。L3 新增 19。各层均未丢失原有通过项。13 号在 L1 未识别容器，14 号四层均通过。双审计、质量对照、封包和本机复核待完成。

## 2026-12-21T18:43:30Z [PHASE 5A-3 YCB-V COMPLETE]

按 STEER v8.0 复核，YCB-V 完成 8/8 场景。锁定的 20 件中 **14/20（70%）** 通过全部四层，对应 Phase 4 为 13/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|原 Phase 4 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|19|1|95.0%|95%|18|track_iou_below_0.50 ×1|
|L1|19|17|2|89.5%|85%|17|container_missed ×1、geometry_not_closed_positive_volume ×1|
|L2|17|17|0|100.0%|85%|17|无|
|L3|17|14|3|82.4%|70%|13|physx_rest_penetration ×1、physx_rest_tilt ×2|

- L0 按原编号逐件对照，新增通过 04，本轮未保留 无，两轮均通过 01、02、03、05、06、07、08、09、10、11、12、13、14、15、16、17、18、19。
- L3 按原编号逐件对照，新增通过 19，本轮未保留 无，两轮均通过 01、02、03、05、06、07、08、09、11、12、14、15、17。
- 容器目标 2 件，通过 L2 的 1 件，双引擎均落杯 3/3 的 1 件。
- 编号 13，s049_t03，L1 container_missed，MuJoCo NOT_TESTED，PhysX NOT_TESTED。
- 编号 14，s048_t00，四层通过 ，MuJoCo 3/3，PhysX 3/3。
- L2 质量 MAPE，初始基线 151.920%（n=10），本轮 129.431%（n=17）。共同通过子集为 151.920%（n=10） → 163.173%（n=10）。
- L3 质量 MAPE，初始基线 67.838%（n=5），本轮 149.528%（n=14）。共同通过子集为 67.838%（n=5） → 33.781%（n=5）。
- L2 质量 MAPE，Phase 4 126.370%（n=17），本轮 129.431%（n=17）。共同通过子集为 126.370%（n=17） → 129.431%（n=17）。
- L3 质量 MAPE，Phase 4 143.409%（n=13），本轮 149.528%（n=14）。共同通过子集为 143.409%（n=13） → 155.451%（n=13）。

### 运行与复核

- 复用 5A-1 单次离线前向。形状和有限性通过，进程内自设组合断言失败（退出码 1），未取到卸载后 PyTorch 数值或峰值。退出后独立两次核实 A100 显存 0 MiB、计算进程为空。原日志及独立证据在 work/smoke.json。
- 实际批次墙钟 1228.352641 s（2026-12-21T18:15:03.105194+00:00 至 2026-12-21T18:35:31.457825+00:00）。原批次 2110.030 s。监督全程 1587 s，含评分、审计与远端打包，不含前置冒烟和本机传输复核。
- 资源采样 1172 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 24.439 核，RSS + shmem 峰值 21.316 GiB，含缓存峰值 47.339 GiB。
- 并发峰值 gpu 1，pose 2，collision 3，export 1，mj 2，kit 1。
- 匿名轨迹 61 条，匿名 L3 通过 40 条。共 405 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 1 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 6 条。
- 仅改动 detect.py 和 freeze.py，22 个 Python 文件及 3 个 shell 文件与 Phase 4 逐字节一致。27 个文件合并清单指纹 aebb43685feaaceb1fef2fcdb01b3db7ede90e54fbb950ae1d0864e70156abd5。原输入与评分文件共 125 项，目标清单 SHA-256 为 20e110d7faa141cc60882a4369a530bd1e49cbc8c509435141eca5ef5c4b9c8c。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1551 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 14/14 套。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，4605 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5A_ycbv_A100_20261221T181359Z.zip: OK。整包 SHA-256 为 9b09b3eb530f267411a578f2040c087e77ab55c378cfd899ac22bd7d631292d6。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|276d492a3c3a582207ac707794cea1499b94a012b75a421ed782c2a1e791af0c|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|4de2fecd889047d489d405ef166ee93d8664c23601d7e1a414126fd0510de8f3|
|freeze_l0.diff|ab1e914faf6fc7aae45daba5dc8eac5a7ee52a7a348ed60d13adc7684a1fcdc6|
|phase5a_code_check.json|c9d52627393007b10b22c1cd1055608eb086cfd9bdf755721499644ebf9b9766|
|run_config.json|22697dd9739124700b0d5f692672b96817b8fddff0a8cc95092bffb725a24b26|
|gen_set_manifest.json|d0368473661fe16fca26265c1f5c5648c6e48e9df1e56a04daa94c50a5ae8bdb|
|source_manifest.json|52b74ae47b64431531f3260913bf11abb5aa69ca3eb17e1efdff662ce54c15f3|
|results.csv|652103dac3d8491788a25003427e0329ec159356f86459c3dd40be9f731d6cdb|
|scored.json|dc09f97da292239201ac52c628ea26226c18bb03cf5d15af296c48b3a89ec2c1|
|independent_audit.json|c6d89aae873d20bd2183de060ced9a167dee9d3c73f8bdc892d415a229088d61|
|SUMMARY.md|bc4d516eed00a75b2ef4ff35a2cc43edbc8a8f8b1cdf6569f96ab8fd28cd6349|
|batch.json|caf2deafa5c9853578dca4132c01e8fe049bfd35988fbff7600cc33718eb1d06|
|resource_usage.csv|312e36aa14a8b1d26f105ee833b8392887100e7ac96a62299f1ffd7720e58b6e|
|work/smoke.json|d75c2f7785d87ec45bcfdc543e4842d3588bf3c88cb82395de6925d765a82bcb|
|work/steps.tsv|f9b957f23fdd4d19f4c8f5351573f3cf9f86c8c30fc4cda569392f3bfefd8995|
|work/supervisor.exit|b5b5f0b8e1eb02b30c00a007df55b764e3622bbaf799b6f62f66c1033a6a7db9|
|work/local_asset_replay.json|751f2151f37300c884513f018f89364b819e3e632c869d856cb933c59528213c|
|accepted_assets/assets_manifest.json|19d47e996f700feb7335cfba02ef1c8d7d67619d443f1171d387070d053de44a|
|accepted_assets/SHA256SUMS.txt|d805ee03b38cfa3611871fd2c280477f124c66c47d4404da0a7b792775544939|
|scores/mass_error_summary.json|3a72697fd9375f7144fe33df0be49640e5afb75857656555b8c00760e91415dd|
|scores/vs_phase4/mass_error_summary.json|fac0681cac9d2d0d9dbd72bc067fd23b45dc70ffb6a0bb08de3556a212ff76b3|
|download_receipt.json|980126cc933402f8da7622e3b4c17d67df4df6f09d236e41ecbd0eebf6a374af|
|accepted_assets/ycbv_id01_s048_t02/s048_t02.usd|1ec83be4a4cc056c6cf2aaa81d8a12fe77fb73dcdc1c9485faa3ce806f9ee005|
|accepted_assets/ycbv_id01_s048_t02/s048_t02.xml|1171a837ed7cbf59c8db37443deb30e85b53653a331f4e4f5151101d4cbbe948|
|accepted_assets/ycbv_id01_s048_t02/visual.ply|5d23895a439edfe9d8918c80e3447595dfa583bd66c3576f41d83056e8c34a92|
|accepted_assets/ycbv_id02_s050_t01/s050_t01.usd|bcfcaa90b47246900a11e83045029a2c78bdd172176f568bc96c34795689b554|
|accepted_assets/ycbv_id02_s050_t01/s050_t01.xml|2d56599b5ecd067facc7f9910eac4c5fc6e196dcbcee8877c42b3ed06dead794|
|accepted_assets/ycbv_id02_s050_t01/visual.ply|511261c6abff8d601ae3a5ccefd4ec80a87f1257996087ff6f94b7260e2c0095|
|accepted_assets/ycbv_id03_s049_t01/s049_t01.usd|c31f5a8c321e1514eebe520d86d6fb183e78fa06de62ef2ef794ef9b0fdc1543|
|accepted_assets/ycbv_id03_s049_t01/s049_t01.xml|08ef81d2ab461f6c348163cfea4f47c563bf1fde07f85b14c5570f4df0e39f35|
|accepted_assets/ycbv_id03_s049_t01/visual.ply|05af62b621f5b00d64e87d0556cd2c027c131082ecd7ca51038e10ffff2d349d|
|accepted_assets/ycbv_id05_s050_t00/s050_t00.usd|595e2cc5632fe7b90efde9d3b053c0e4b97223f3afa2b1c1fe00ca593da9f085|
|accepted_assets/ycbv_id05_s050_t00/s050_t00.xml|7dcab307790ce32f6cdbdb2698133e1f9d36002427dafe44ae582e39f5cab510|
|accepted_assets/ycbv_id05_s050_t00/visual.ply|5058e21dae08c289aeaa6f5b36591293ba4858c232b6831dce71ad02b2256994|
|accepted_assets/ycbv_id06_s048_t01/s048_t01.usd|9adfe2b1a47c1cc11ccbf5bd0dddc9b8f6c426a219dada07821be04215b3395b|
|accepted_assets/ycbv_id06_s048_t01/s048_t01.xml|36ba6b519dd324c193d03e1caaecc900f32dde236f3ba3585d4d0c628fa15ccf|
|accepted_assets/ycbv_id06_s048_t01/visual.ply|79278d3734c3588539b99fc5a116bfc81cb9abde0f4adeddf118d1b13c9bba82|
|accepted_assets/ycbv_id07_s058_t04/s058_t04.usd|5e590414436bf62f57dddeff51d5243c0ed4620bbdfaf991cd0893d4cd7761de|
|accepted_assets/ycbv_id07_s058_t04/s058_t04.xml|fa44e4f83114c1163d497ddb0616e683ea99c474086b84b9d63190eb57cf1661|
|accepted_assets/ycbv_id07_s058_t04/visual.ply|2784247565d81a58ca9c07f29a994a1038d15898af58b700e30451a0f705cfa9|
|accepted_assets/ycbv_id08_s058_t01/s058_t01.usd|87e0a8d9bb0bb22e82b6698bdbe04725e92ac372367a749d48de99549af36fec|
|accepted_assets/ycbv_id08_s058_t01/s058_t01.xml|4877dfb5d5ac078172ebaabf416cd1d40f5a6dee5c8f7444212a67c60a504e4f|
|accepted_assets/ycbv_id08_s058_t01/visual.ply|ab5829a5e6f4b164a64554afd1e069eab997df39a8b9d5ca2e5fa14a0ff96616|
|accepted_assets/ycbv_id09_s049_t00/s049_t00.usd|46201577c43b928bca6e00d19c968d2294ba99691cc58f26ff49ebc25166976d|
|accepted_assets/ycbv_id09_s049_t00/s049_t00.xml|c0f5c16c8ac0f1500e112f1a3bc1fbbec0321b2510c2b3cd491b109eb9e1851b|
|accepted_assets/ycbv_id09_s049_t00/visual.ply|49dc3686df1e062676fef9aa7d3e179458ac05e0af89813b0b782efb661e2dfb|
|accepted_assets/ycbv_id11_s052_t02/s052_t02.usd|a8cc7723e7d5e25be3380277206c9dbe8633edfae1866c73e30c07ff1c3b3c8e|
|accepted_assets/ycbv_id11_s052_t02/s052_t02.xml|515011766dbc7335d5f5b45bb0a2c540a592daa7ca30c9c3df974e77101a3a7e|
|accepted_assets/ycbv_id11_s052_t02/visual.ply|f03e15efa110567944953eee2a572ccec72ab43e23c8d5e55971f9541e8e84fa|
|accepted_assets/ycbv_id12_s051_t02/s051_t02.usd|b5c311b444b3179f7e65f86acc1d27e60ad32f84cac10d8b4d6d51fa1148b337|
|accepted_assets/ycbv_id12_s051_t02/s051_t02.xml|692126016e53814b3af9b7dbed58696733ae84fde522ac5d75eb213143bd97ab|
|accepted_assets/ycbv_id12_s051_t02/visual.ply|29a67f101e996bf94a7e7173416d93c0682be8ec5b576795b9f7c836f9b00e3f|
|accepted_assets/ycbv_id14_s048_t00/s048_t00.usd|8a233cba7a1427a52c29c84e06c4a94cde37db513b8395dc56b081aa2abba95b|
|accepted_assets/ycbv_id14_s048_t00/s048_t00.xml|2ff06cbde93fd418435e8a4a0f46e77eac5d472170387207d9ce7c5c02053ca5|
|accepted_assets/ycbv_id14_s048_t00/visual.ply|13fa47df1bcfc3e7952d24faae15b80f4b063d7575a6ccd6f11e6ecc8c844719|
|accepted_assets/ycbv_id15_s050_t03/s050_t03.usd|927a9275602aa96e31d93e819329beb505316f1327dfdbc1947ba6534c03e56f|
|accepted_assets/ycbv_id15_s050_t03/s050_t03.xml|2c51cd494751c47866ea360a72b22a4329bdccc2c417653a5f6bb8d7c9275fa7|
|accepted_assets/ycbv_id15_s050_t03/visual.ply|586015616e2c3d8943a3d571f744e92b48e58baa54474c845938c269532a01a8|
|accepted_assets/ycbv_id17_s051_t04/s051_t04.usd|008be84b34d4ec18f848bed53832292cd3aff6f9ca83b199801cede9ed994057|
|accepted_assets/ycbv_id17_s051_t04/s051_t04.xml|672dfd5a16103506d556f78b759e67f542f2556dcd523513863b8c2d1cd3b82a|
|accepted_assets/ycbv_id17_s051_t04/visual.ply|284ad585321691d820210a2708394186b8001de0d471831cb5a5be036e230ee5|
|accepted_assets/ycbv_id19_s048_t03/s048_t03.usd|1bf9fa88032a66746af9595b1cff2402951e55894fc445b3131dafce9aa967e1|
|accepted_assets/ycbv_id19_s048_t03/s048_t03.xml|56208b42f3ab062e606a48f3739517c3475d92efe99ba9bc5497f29eda7fd5b4|
|accepted_assets/ycbv_id19_s048_t03/visual.ply|ffb0bc915c0668d15326f9d60c16c2d71afa61d1851a18ad72b363cd4cc25bb5|

## 2026-12-21T18:43:47Z [PHASE 5A CROSS-CHECK AND PRECACHE GATE]

本机对照三个 COMPLETE 章节、全部回执摘要、复算审计、目标锁集、27 个源码与原脚本摘要、三批时间先后及 YCB-V 质量对照，门禁通过。phase5_exec_a/gate.json SHA-256 bea24292fc1f5fba224a6ec6cdc6e9557647d7cfca66147d8d8bcbd89669cbc5。
三批按等分母合计 60 条目标记录，L0→L3 为 55→45→44→33，Phase 4 终验为 20/60。三批均无 OOM、基础设施异常或重试，1253 个操作，派发合计 5732.861710 s。13 个容器目标中 YCB-V 14 号一件满足双引擎 3/3。YCB-V s057_t01 匿名轨迹 CoACD 超时，192.474 s，retries=0；未与任一评分目标匹配。18 号对应 s057_t03，PhysX 静置倾斜失败。YCB-V 四层原通过项均保留，但 13 件共同通过样本的质量 MAPE 从 143.409% 升到 155.451%。
5A-3 COMPLETE 于 18:43:30Z 写入，此前未下载 9B。依据 STEER v8.0 仅开始模型仓库预缓存工作。

## 2026-12-21T18:51:21Z [STEER v9.0 RECEIVED]

18:48:55Z 检测到指令板更新并复读。SHA-256 66b86cf332a69108845f922dafc99f054fdeae78caad80c98ca01b60daeba918，HALT 和 ROLLBACK 均为 FALSE，5A 冻结，PHASE_5B_VLM_AB_AUTHORIZED=TRUE，PHASE_5B_A100_MERGE_AUTHORIZED=FALSE。本机已对 patch_v2/SHA256SUMS.txt 全部 9 项核对，并比对板上 5 项明示哈希。等待 Qwen3.5-9B 全部 16 项验证后才在新目录上传并启动只读对照。

## 2026-12-21T18:57:10Z [QWEN3.5-9B PRECACHE COMPLETE]

按 v9.0 复核。三项 5A 交付完成后，从 hf-mirror.com/Qwen/Qwen3.5-9B 取固定版本 c202236235762e1c871ad0ccb60c8ee5ba337b9a。UTC 2026-12-21T18:44:17Z 开始，2026-12-21T18:55:28Z 完成文件校验，2026-12-21T18:57:12Z 由单独进程完成复核。
- 目录 [RUNTIME_PATH] 16 个文件、19329393661 字节。5/5 个 LFS 文件均与镜像 OID 和长度一致。11 个非 LFS 文件均核验 Git blob ID。独立 sha256sum -c 16/16 OK。权重索引引用 4/4 个分片并与磁盘集合一致。
- 传输层错误计数 0。未执行任何下载的代码，未加载 9B。当前 GPU NVIDIA A100 80GB PCIe, 0, 81153（型号、占用 MiB、空闲 MiB），存在计算进程 False，OOM kill 0。
- 远端回执 [RUNTIME_PATH] 98f6640b27720de49839e85f370b94885cf96ebe7617afcab8bcc44d8ad83f18。
- 本机复核 [LOCAL_PATH] 46d80e11d9ffba8e71c25269b29f902215804c2efa178a7aa887c7d990852c1b。完整摘要 [LOCAL_PATH] 4edbcd585f7da9ff3f87413ea79af5ea00e3a17128933c0282d52901c3d6b7e1。

|文件|字节|校验依据|SHA-256|
|---|---:|---|---|
|video_preprocessor_config.json|385|Git blob|7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13|
|preprocessor_config.json|390|Git blob|27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516|
|.gitattributes|1570|Git blob|34448b82c17d60fec9b65b1f093c115ddbaadc04beb1b0140b6bfed2e012a930|
|config.json|3126|Git blob|d0883072e01861ed0b2d47be3c16c36a8e81c224c7ffaa310c6558fb3f932b05|
|chat_template.jinja|7756|Git blob|a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715|
|LICENSE|11544|Git blob|bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a|
|tokenizer_config.json|16710|Git blob|316230d6a809701f4db5ea8f8fc862bc3a6f3229c937c174e674ff3ca0a64ac8|
|README.md|77643|Git blob|c5f5a8c2dddab69cfbf05279235aa5fddb137939a06539c4c7637aa900fef6d0|
|model.safetensors.index.json|79657|Git blob|26d3539b516be613f39563617cb9d33b3f83d401298125be392c80cefb8f7fe5|
|merges.txt|3353259|Git blob|a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d|
|vocab.json|6722759|Git blob|ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003|
|tokenizer.json|12807982|LFS SHA-256|5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42|
|model.safetensors-00004-of-00004.safetensors|3325995712|LFS SHA-256|b62b0c4cd7e44edee103ee8f4fe225f246d5e768e07bfd5f25b63a8aa1fdd0c6|
|model.safetensors-00001-of-00004.safetensors|5276436216|LFS SHA-256|db6f444b43d318c92f360a13a25561a6a65b10c0631b8ed305a426dbaa6c380e|
|model.safetensors-00002-of-00004.safetensors|5335161512|LFS SHA-256|31c7d7e2dd5d207840b31cc59083c8f4c4718959149e0358c0364052bb9a0330|
|model.safetensors-00003-of-00004.safetensors|5368717440|LFS SHA-256|7ec36ba3a4176a44c3c0876ad80c56a2f70c84bf008d82e9501df642f17dadec|

STATE=WAITING_PHASE5B_GATE。未启动 5B、2B/9B 对照或任何进一步的模型任务。继续只读轮询 STEER.md。

## 2026-12-21T18:58:57Z [PHASE 5B-0 PATCH V2 AND PREFLIGHT]

已完成 9B 验证并复读 v9.0，正式授权仅限 5B-0。隔离目录 [RUNTIME_PATH] patch_v2 清单 9/9，清单 SHA-256 8d8ecff99c206fba287d5cc45669245e515b9f2cd5858eec065a1ec15c7e7092。远端与原始 P4 相关的 107 个输入文件哈希均通过。2B 只读权重清单匹配 11 项，9B 对应已验证的 16 项。使用 OLD/work/venv/bin/python，VLM_DEPS=OLD/work/vlm_lib，CUDA 0，HF 与 Transformers 离线。
18:58:04Z 首次额外监督器在加锁处因 flock 参数个数错误退出，未启动预检或生成，原日志及脚本保存在 work/boot_failure。仅修正监督脚本调用，验证同一锁的第二次获取会失败。未改获批包内任何文件。18:58:38Z 独立 tmux 监督器启动，18:58:43Z 正式 --check-only。两个输出路径都解析到本次 run 下的 work 内。

## 2026-12-21T19:09:26Z [PHASE 5B-0 2B OBSERVATION]

2B 的 17 条原始回复均已留存，每项 1 次；patch_v2 按 vlm_fields 拒绝 17/17，故 0 条合法物理记录，未生成对应的 physics.json。此分支结束，不重试。9B 为同一获批干跑中另一独立分支，19:09:19Z 前 9 个 outcome 中 8 个合法、1 个 vlm_numeric_fields 失败。按原协议非法项计未命中，无有效记录的 APE 及相应配对统计不可计算。所有结论以最终 ab_summary.json 核验为准。

## 2026-12-21T19:12:06Z [PHASE 5B-0 VLM AB COMPLETE]

按 STEER v9.0 完成固定样本估重对照。Phase 4 原 L2 通过的 17 件及其中 L3 通过的 13 件构成两组固定分母。每个新分支对各裁图只生成一次。比较范围仅限估重，没有重跑几何、仿真或改变原验收结果。

|模型与方法|合法 JSON|合法物理结果|L2 ±20% 命中|L2 MAPE|L2 中位 APE|L3 ±20% 命中|L3 MAPE|L3 中位 APE|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Phase 4 旧公式 2B|17/17（100.0%）|17/17（100.0%）|5/17（29.4%）|126.370%|46.512%|4/13（30.8%）|143.409%|48.212%|
|5B-0 2B|0/17（0.0%）|0/17（0.0%）|0/17（0.0%）|不可计算|不可计算|0/13（0.0%）|不可计算|不可计算|
|5B-0 9B|16/17（94.1%）|16/17（94.1%）|3/17（17.6%）|79.589%|81.119%|3/13（23.1%）|82.609%|91.121%|

±20% 按绝对百分比误差不超过 20% 计，非法或无有效物理结果的样本按未命中计。MAPE 和中位 APE 仅使用有效质量预测。
- Phase 4 旧公式 2B 有效质量数 L2 17/17、L3 13/13。无缺失。
- 5B-0 2B 有效质量数 L2 0/17、L3 0/13。异常编号及原因 1 vlm_fields, 2 vlm_fields, 3 vlm_fields, 5 vlm_fields, 6 vlm_fields, 7 vlm_fields, 8 vlm_fields, 9 vlm_fields, 10 vlm_fields, 11 vlm_fields, 12 vlm_fields, 14 vlm_fields, 15 vlm_fields, 16 vlm_fields, 17 vlm_fields, 18 vlm_fields, 19 vlm_fields
- 5B-0 9B 有效质量数 L2 16/17、L3 12/13。异常编号及原因 9 vlm_numeric_fields

合法 JSON 按签收脚本的字段、类型和取值约束统计。2B 的 17 个原始对象均能被 JSON 解析，但全部缺少必填 rationale，均为 vlm_fields。9B 的 09 号因壁材密度及内容密度为 19300、密度范围 19000–19700 kg/m³，超过数值上限 10000，报 vlm_numeric_fields。所有拒绝项均保留 vlm.json 与 outcome.json，未产生 physics.json，也未补字段、截断或重跑。

两种新分支之间没有共同有效样本，无法比较配对误差。与原 Phase 4 同为有效的 L3 子集有 12 件，旧公式与 9B 的 MAPE 分别为 147.530% 与 82.609%，中位 APE 分别为 38.933% 与 91.121%。逐件看 3 件误差下降、9 件升高。平均误差降低的同时，典型误差和 ±20% 命中率均变差。

### 相同有效样本的配对差异

差值取后者减前者，单位为百分点。误差差值小于 0 表示降低。末列依次列出逐件 APE 降低、相同、升高的数量。

|对照|固定组|共同有效 n|±20% 命中数|MAPE 变化|中位 APE 变化|降低 / 持平 / 升高|
|---|---|---:|---:|---:|---:|---:|
|Phase 4 旧公式 2B → 5B-0 2B|L2|0|0 → 0|不可计算|不可计算|0 / 0 / 0|
|Phase 4 旧公式 2B → 5B-0 2B|L3|0|0 → 0|不可计算|不可计算|0 / 0 / 0|
|Phase 4 旧公式 2B → 5B-0 9B|L2|16|5 → 3|-48.806|+36.670|5 / 0 / 11|
|Phase 4 旧公式 2B → 5B-0 9B|L3|12|4 → 3|-64.921|+52.188|3 / 0 / 9|
|5B-0 2B → 5B-0 9B|L2|0|0 → 0|不可计算|不可计算|0 / 0 / 0|
|5B-0 2B → 5B-0 9B|L3|0|0 → 0|不可计算|不可计算|0 / 0 / 0|

### 耗时和资源

|模型与方法|17 件逐次调用耗时合计 s|分支墙钟 s|采样显存峰值 MiB|采样 RSS + shmem 峰值 GiB|
|---|---:|---:|---:|---:|
|Phase 4 旧公式 2B|82.522|历史流水线未独立计时|11772|18.208|
|5B-0 2B|80.018|504.061|4961|6.910|
|5B-0 9B|152.392|177.793|18827|7.163|

- 调用合计取每份 vlm.json 的 elapsed_s。历史资源列来自原流水线中对应 17 个 VLM 操作的重叠采样，含同时运行的其他任务。原 17 项处理时间合计 94.683 s，任务级 PyTorch 显存峰值 4321.553 MiB。新分支墙钟含独立进程、模型加载、推理与积分。
- 无推理预检 10.197 s。正式干跑 UTC 2026-12-21T18:58:55Z 至 2026-12-21T19:10:27Z，实计 692.270 s，资源采样 875 次。设备显存峰值 18827 MiB，RSS + shmem 峰值 7.163 GiB，含缓存峰值 47.281 GiB，CPU 峰值 1.147 核，OOM kill 0。
- 预检和正式干跑均由获批 patch_v2 原始脚本执行。结构化回复共 34 次，17 组图像逐文件相同，无重试。107 个 Phase 4 源文件摘要在干跑前后相同。两组阶段统计、每件误差与配对差异均在本机复算，使用原始网格核验 16 条有效物理结果。
- 远端 [RUNTIME_PATH] [LOCAL_PATH] 184 个归档文件。9B 模型完整清单在 9B/model_manifest.json。逐件对照见 paired_by_id.csv。

|文件|SHA-256|
|---|---|
|ab_summary.json|f84b0bbbbf23db0fb8df0b2a4072269e6745efa36923bbc73cf14c8887c1ca1d|
|protocol.json|93db7ce3f89b8baeb6483721343a8f14597594a4e18667c47c6061b233b40d12|
|9B/model_manifest.json|98f6640b27720de49839e85f370b94885cf96ebe7617afcab8bcc44d8ad83f18|
|2B/model_manifest.json|680909dd59c61dbddbf8c49269f96f2896bb2ddfcef7d91a8b6048c5617b3146|
|pkg/SHA256SUMS.txt|8d8ecff99c206fba287d5cc45669245e515b9f2cd5858eec065a1ec15c7e7092|
|pkg/vlm_ab_dryrun.py|b30cd156bbb464ffa30391bea2d7a045f51955dd2b9c8551ef9f1add6e39bacc|
|pkg/src/props.py|67c20171f76eed92d5be22a70c0f8d7c6f311be10ee6c39462aad7eff08e3d3a|
|work/supervision.json|b628a948b3a183f0752516625dc636101d71ca2e8ce4487921dcbc857130c868|
|work/resources.csv|c3bcefe30e19a08167c246f6d5e52a4e86890f89d455f1107aa79ab839b5a755|
|work/phase4_inputs.json|60d908bf79e61b8bed495c01b6017b09122d3c591e8ff7cfd5d115154e8c117d|
|SHA256SUMS.txt|0f0ad53c07bfa9b1271e2ab076f5c49affd46dcbc28a206c2295dae40bd3bf2e|
|paired_by_id.csv|1351fd31fa917182be275ad9962870fc3df311a0308bb92d657918f975528c23|
|download_receipt.json|ab47f68453ea21d41a8ff5aaef16ade375e9b5bf2da329faa4ff1b38c74eaf76|

STATE=WAITING_5B_MODEL_DECISION。等待架构师锁定 VLM 和正式授权，未合入或启动 5B 全量管线。

## 2026-12-21T19:16:16Z [PHASE 5B-0b PATCH V3 PREFLIGHT]

已复读 v9.1，按新授权完成独立部署 [RUNTIME_PATH] SHA256SUMS.txt 摘要 e001ea0a2d5c1ccdbe78414987bf35119c658b6c172644df52a5681f2565dddd，本机与远端均 9/9。仅 props.py 有变动，删除 PROMPT 字面量后抽象语法树逐项相同，模板 SHA-256 b640f6f57a9b765a8a0f0973097dcf7636b2b610590a3cfa861da144f405ab70。107 个 P4 输入摘要一致，A100 空闲 81153 MiB、无计算进程，19:16:02Z 进入预检。
依据 v9.1 预注册门槛，同时检验 9B 合法回复和物理结果均 ≥16/17、L3 ±20% 命中 ≥6/13 且 MAPE <75%、物理有效数不低于 2B 且 L3 命中数更高或 MAPE 更低。通过后才准许全量队列。

## 2026-12-21T19:32:59Z [PHASE 5B-0b VLM AB V3 COMPLETE]

按 STEER v9.1 复核。未满足全部预注册条件，保留全部回复和失败记录。停等架构师裁决，未批准全量 5B。

1. 通过。9B 合法 JSON 16/17、合法物理 16/17，两项都要求至少 16。
2. 未通过。9B 的 L3 命中 4/13，要求至少 6。MAPE 51.971%，要求严格小于 75%。
3. 未通过。2B 合法物理 17/17，L3 命中 4/13、MAPE 57.870%。要求 9B 的合法物理数不低于 2B，且同组命中更多或 MAPE 更低。

|协议与分支|合法 JSON|有效物理|L2 ±20%|L2 MAPE|L2 中位 APE|L3 ±20%|L3 MAPE|L3 中位 APE|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|P4 旧公式 2B|17/17（100.0%）|17/17（100.0%）|5/17（29.4%）|126.370%|46.512%|4/13（30.8%）|143.409%|48.212%|
|v2 2B|0/17（0.0%）|0/17（0.0%）|0/17（0.0%）|不可计算|不可计算|0/13（0.0%）|不可计算|不可计算|
|v2 9B|16/17（94.1%）|16/17（94.1%）|3/17（17.6%）|79.589%|81.119%|3/13（23.1%）|82.609%|91.121%|
|v3 2B|17/17（100.0%）|17/17（100.0%）|5/17（29.4%）|50.803%|40.569%|4/13（30.8%）|57.870%|43.083%|
|v3 9B|16/17（94.1%）|16/17（94.1%）|5/17（29.4%）|50.510%|45.985%|4/13（30.8%）|51.971%|45.985%|

固定 Phase 4 的 L2 17 件和 L3 13 件。有效物理预测用于误差统计。未生成有效预测的目标在 ±20% 内计为未命中。此处没有重复动力学验收。
- P4 旧公式 2B，有效分母 L2 17、L3 13。无缺失。
- v2 2B，有效分母 L2 0、L3 0。未通过项 1 vlm_fields, 2 vlm_fields, 3 vlm_fields, 5 vlm_fields, 6 vlm_fields, 7 vlm_fields, 8 vlm_fields, 9 vlm_fields, 10 vlm_fields, 11 vlm_fields, 12 vlm_fields, 14 vlm_fields, 15 vlm_fields, 16 vlm_fields, 17 vlm_fields, 18 vlm_fields, 19 vlm_fields。
- v2 9B，有效分母 L2 16、L3 12。未通过项 9 vlm_numeric_fields。
- v3 2B，有效分母 L2 17、L3 13。无缺失。
- v3 9B，有效分母 L2 16、L3 12。未通过项 9 vlm_numeric_fields。

### v3 相同有效样本配对

|方法变化|组别|共同有效数|±20% 命中|MAPE|中位 APE|逐件 APE 下降 / 持平 / 上升|
|---|---|---:|---:|---:|---:|---:|
|P4 → 2B|L2|17|5 → 5|126.370% → 50.803%|46.512% → 40.569%|8 / 2 / 7|
|P4 → 2B|L3|13|4 → 4|143.409% → 57.870%|48.212% → 43.083%|5 / 1 / 7|
|P4 → 9B|L2|16|5 → 5|128.395% → 50.510%|44.449% → 45.985%|7 / 0 / 9|
|P4 → 9B|L3|12|4 → 4|147.530% → 51.971%|38.933% → 45.985%|4 / 0 / 8|
|2B → 9B|L2|16|5 → 5|48.593% → 50.510%|34.874% → 45.985%|7 / 0 / 9|
|2B → 9B|L3|12|4 → 4|55.513% → 51.971%|36.130% → 45.985%|6 / 0 / 6|

### 耗时与资源

|协议与分支|17 次调用合计 s|独立分支墙钟 s|采样 GPU 峰值 MiB|RSS + shmem 峰值 GiB|
|---|---:|---:|---:|---:|
|P4 旧公式 2B|82.522|历史无独立墙钟|11772|18.208|
|v2 2B|80.018|504.061|4961|6.910|
|v2 9B|152.392|177.793|18827|7.163|
|v3 2B|107.738|456.468|5029|7.137|
|v3 9B|110.794|339.589|18913|7.136|

- 逐件耗时为记录的 elapsed_s 之和。独立分支墙钟包含冷加载和积分，Phase 4 资源采样含其他任务。v3 对照从 2026-12-21T19:18:39Z 到 2026-12-21T19:32:08Z，实计 809.050 s，显存峰值 18913 MiB、RSS + shmem 峰值 7.137 GiB，OOM kill 0。
- 17 对图像与 v2 完全一致，34 条单次回复，未重试。合法质量复算 33 条，107 个历史文件摘要未变。v3 共校验 201 个传输条目。拒绝项仅保留实有文件。
- 远端 [RUNTIME_PATH] [LOCAL_PATH]

|文件|SHA-256|
|---|---|
|auto_gate.json|9ded40b765ea9b66dc95f0281c4bcbb2efb2e5fbe3051aa3ba601064d136d431|
|ab_summary.json|f37ae5aa06666633da1668f1f7b03f8b0e5c678b6e5e891edabca6eaa3a33d39|
|protocol.json|2f9cdcab7bcb3bcb3b5dd7968b7a4e583b4db4bf961a43f206df48067afa5d2e|
|9B/model_manifest.json|98f6640b27720de49839e85f370b94885cf96ebe7617afcab8bcc44d8ad83f18|
|pkg/SHA256SUMS.txt|e001ea0a2d5c1ccdbe78414987bf35119c658b6c172644df52a5681f2565dddd|
|pkg/src/props.py|728d62f702d5529b7d6c80b8391964651895f40211eadf91cde616350a8cce7e|
|work/supervision.json|1f789043f9481bfd08bbbcda30018917954eab2e7e265ade0978c7a0601fa12e|
|work/resources.csv|d27850e13c2e8e84fa9390b0347adbc0ad47e81fe9c91a78e909ed4797fd0e9b|
|SHA256SUMS.txt|ba4b302e6b0c9c9ee4948c354ada7384d8e80cd60c2e495190c089971f5e47fb|
|paired_by_id.csv|2a544421c30d5c0ff62117f7bb9d183d044f6a50483b23066c910c617d11e37a|
|download_receipt.json|99ab8acdd4bb0958c8be83540b4fdab39e3665c1d4f7db9d53ea2f6bf8f84786|

STATE=WAITING_5B_V3_DECISION。未满足全部预注册条件，保留全部回复和失败记录。停等架构师裁决，未批准全量 5B。

## 2026-12-21T19:33:18Z [PHASE 5B-0b V3 DECISION EVIDENCE]

9B 对 09 的原始回复将密度的最小值、估计值、最大值均报为 19300 kg/m³，超过 10000。即便显式声明上界，原校验仍按 vlm_numeric_fields 拒绝。未裁剪、回填或再问模型。两模型在 12 件共同有效 L3 上各命中 4 件，9B 相比 2B 有 6 件改善、6 件恶化，MAPE 低 3.542 个百分点，中位 APE 高 9.854 个百分点。两次独立分支墙钟含冷加载，v3 的 17 次实际调用合计为 2B 107.738 s、9B 110.794 s，不能从冷启动墙钟推断 9B 的稳态推理更快。等候新裁决。

## 2026-12-21T19:36:50Z [PHASE 5B v9.2 GATE]

v9.1 的 9B 自动门槛未通过，保持失败记录。v9.2 已另行明确授权使用 2B 与 patch_v3，按 YCB-V → TYO-L → HB 串行。冻结 5A 的 detect.py 与三个 shell 文件，核对 v3 的五个源码替换和 freeze.py 合并。

## 2026-12-21T19:40:37Z [PHASE 5B-1 PREFLIGHT]

新隔离工作区 [RUNTIME_PATH] 初检空闲 81153 MiB，无计算进程，cgroup under_oom=0、oom_kill=0，共享盘余 3.2T。19:37:55Z 至 19:38:22Z 在 work/selftest 运行一次 python -B src/c_selftest.py，7/7 PASS，rc=0，含合成正负例、资产重载和篡改检测。工作目录、临时文件与 socket 均置于 CephFS。
核对 patch_v3 清单 9/9。按文件白名单，24 个 Python 文件中替换 5 个、合并 freeze.py 1 个，18 个与 Phase 5A 逐字节一致。这 18 个中 detect.py 自 5A 起已与 Phase 4 不同，故同时与两版相同为 17/24。三个 shell 均与两版完全相同。未为凑数回退检测器。合并 freeze.py SHA-256 为 b2ced7c80c040f4796c93e415a5a4d7030ef4622f9062a6e3ab19941030c33b2。

## 2026-12-21T19:42:08Z [PHASE 5B-1 YCB-V LOCKED]

19:41:59Z 冻结校验通过，独立 tmux 已派发。YCB-V 维持原先 8 场景 20 件，96 帧文件、8 个相机文件与 21 个评分文件逐字节一致，另独立核对 184 个上游文件。模型清单 SHA-256 为 680909dd59c61dbddbf8c49269f96f2896bb2ddfcef7d91a8b6048c5617b3146。27 个文件指纹 3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c，run_config.json 为 f37a50c561c04f99175a0db7a69dcd30c589c4fc3ab3f8e8b869d07661f22283，phase5b_code_check.json 为 a5f74c8ffb7343eccc998100ac609d4b9c4756bab9c840791bb5b0514c2c0a25。冻结 L2 为 Qwen3.5-2B、shell_fill_v1、b640f6f5…，L1 追加 depth_carve。相对 5A 同时改变几何、提示词与质量公式，全管线差异不能单独归因于质量公式。

## 2026-12-21T20:24:06Z [PHASE 5B-1 YCB-V COMPLETE]

按 STEER v9.2 复核，YCB-V 完成 8/8 场景。锁定的 20 件中 **13/20（65%）** 通过全部四层，对应 Phase 5A 为 14/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|Phase 5A 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|19|1|95.0%|95%|19|track_iou_below_0.50 ×1|
|L1|19|16|3|84.2%|80%|17|coacd_timeout ×1、container_missed ×1、geometry_not_closed_positive_volume ×1|
|L2|16|16|0|100.0%|80%|17|无|
|L3|16|13|3|81.2%|65%|14|physx_rest_penetration ×1、physx_rest_tilt ×2|

- L0 按原编号逐件对照，新增通过 无，本轮未保留 无，两轮均通过 01、02、03、04、05、06、07、08、09、10、11、12、13、14、15、16、17、18、19。
- L3 按原编号逐件对照，新增通过 无，本轮未保留 01，两轮均通过 02、03、05、06、07、08、09、11、12、14、15、17、19。
- 容器目标 2 件，通过 L2 的 1 件，双引擎均落杯 3/3 的 1 件。

### 开口诊断与双引擎落杯

|统计范围|有诊断|触发|采纳|
|---|---:|---:|---:|
|匿名轨迹 61 条|61|52|0|
|固定 20 件中 L0 达标|19|14|0|
|其中 L1 通过|16|12|0|
|开口容器|2|1|0|

匿名轨迹按最终 pose.json 计一次。结果分布为 already_open ×1、extent_limit ×1、no_accepted_recess ×46、no_free_space ×6、not_closed ×7。未通过 L0 的分配不归因给目标。

|编号|轨迹|5A → 5B 结论|depth_carve|MuJoCo|PhysX|
|---|---|---|---|---|---|
|13|s049_t03|L1 → L1 container_missed|触发，保留原网格（no_accepted_recess，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|
|14|s048_t00|通过 → 通过|跳过，保留原网格（already_open，删除占比 0.00%）|3/3|3/3|

### 质量实测与参照

每轮固定 20 件，±20% 含边界。按各层通过集合计算命中率和误差，配对仅含两轮同层共同通过的编号。下表按原始 results.csv 和同一 YCB 质量表独立复算。

|对照|层级|有效件数|±20% 命中|命中率|MAPE|中位 APE|
|---|---|---:|---:|---:|---:|---:|
|初始基线|L2|10|0/10|0.000%|151.920%|86.465%|
|初始基线|L3|5|0/5|0.000%|67.838%|89.390%|
|Phase 4|L2|17|5/17|29.412%|126.370%|46.512%|
|Phase 4|L3|13|4/13|30.769%|143.409%|48.212%|
|Phase 5A|L2|17|5/17|29.412%|129.431%|46.512%|
|Phase 5A|L3|14|4/14|28.571%|149.528%|50.634%|
|Phase 5B|L2|16|4/16|25.000%|53.902%|41.478%|
|Phase 5B|L3|13|3/13|23.077%|59.623%|48.362%|

#### 同编号配对

|对照|层级|有效件数|±20% 命中|命中率|MAPE|中位 APE|
|---|---|---:|---:|---:|---:|---:|
|初始基线|L2|10|0/10|0.000%|151.920%|86.465%|
|对应 5B|L2|10|3/10|30.000%|35.891%|37.713%|
|初始基线|L3|5|0/5|0.000%|67.838%|89.390%|
|对应 5B|L3|5|1/5|20.000%|36.706%|34.856%|
|Phase 4|L2|16|4/16|25.000%|133.363%|47.362%|
|对应 5B|L2|16|4/16|25.000%|53.902%|41.478%|
|Phase 4|L3|12|3/12|25.000%|154.154%|49.713%|
|对应 5B|L3|12|3/12|25.000%|58.356%|41.609%|
|Phase 5A|L2|16|4/16|25.000%|136.616%|47.362%|
|对应 5B|L2|16|4/16|25.000%|53.902%|41.478%|
|Phase 5A|L3|13|3/13|23.077%|159.917%|53.056%|
|对应 5B|L3|13|3/13|23.077%|59.623%|48.362%|

- 初始基线 → 5B 的 L2 共同样本 10 件，APE 下降 9、不变 0、上升 1 件。
- 初始基线 → 5B 的 L3 共同样本 5 件，APE 下降 5、不变 0、上升 0 件。
- Phase 4 → 5B 的 L2 共同样本 16 件，APE 下降 9、不变 2、上升 5 件。
- Phase 4 → 5B 的 L3 共同样本 12 件，APE 下降 6、不变 1、上升 5 件。
- Phase 5A → 5B 的 L2 共同样本 16 件，APE 下降 8、不变 2、上升 6 件。
- Phase 5A → 5B 的 L3 共同样本 13 件，APE 下降 6、不变 1、上升 6 件。

以全部固定目标为分母，5B 的 L2、L3 命中分别为 4/20、3/20。质量为模型估计，实测参考只用于离线对照。

### 运行与复核

- 新版在 5A 基础上改变开口几何、通用提示词和质量公式，沿用 Qwen3.5-2B。A100 上单次合成自测 7 组通过，三批共同使用 5B-1 的自测记录。
- 实际批次墙钟 1997.185921 s（2026-12-21T19:42:00.076838+00:00 至 2026-12-21T20:15:17.262746+00:00）。原批次 1228.353 s。监督全程 2382 s，含评分、审计与远端打包，不含前置自测和本机传输复核。
- 资源采样 1910 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 22.837 核，RSS + shmem 峰值 20.736 GiB，含缓存峰值 49.995 GiB。
- 并发峰值 gpu 1，pose 2，collision 3，export 1，mj 1，kit 1。
- 匿名轨迹 61 条，匿名 L3 通过 39 条。共 398 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 2 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 6 条。
- 按白名单替换 5 个 Python 文件并合并 freeze.py。18 个 Python 文件与 5A 一致，其中 17 个也与 P4 一致，detect.py 继承 5A。3 个 shell 与两版均一致。27 个文件合并清单指纹 3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c。原输入与评分文件共 125 项，目标清单 SHA-256 为 20e110d7faa141cc60882a4369a530bd1e49cbc8c509435141eca5ef5c4b9c8c。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1556 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 13/13 套。所有通过资产均已在本机重新积分并校验序列化物性。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，4560 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5B_ycbv_A100_20261221T193708Z.zip: OK。整包 SHA-256 为 533ae29792169f13a84bb3e83b6510b684a6eacdcdf883ee2cab1cf1e59dccde。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|1e5191508687755fbe6690b8215cf5865b2c3f3921b8e99742da5ebc16067e85|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|b2ced7c80c040f4796c93e415a5a4d7030ef4622f9062a6e3ab19941030c33b2|
|freeze_increment.diff|9a6f7f02aafc666a88db9fa4150e67551457dd42d4b680cec5ea5a82e5af136f|
|src/props.py|728d62f702d5529b7d6c80b8391964651895f40211eadf91cde616350a8cce7e|
|src/geom.py|2f6f8a2815812d0280e68a2bf3dfb11e896edf417cb3a23958d7299c2a1a7f51|
|src/d_mass_eval.py|b4507439576a325596b423bd30f0e1ad8f8c94a7dc4d5aeeaf823d464cc545d2|
|src/d_audit.py|e41b4c9b9282f171021adcb009dae5aa6083264627074589f3e5190973cab11f|
|src/c_selftest.py|1b474001a2122a76b2be48ada5646de57b26f6738342df2abf1e7d8339e87e4e|
|model_manifest.json|680909dd59c61dbddbf8c49269f96f2896bb2ddfcef7d91a8b6048c5617b3146|
|setup.sh|070e8d74bba077c3854b8663a5609a3edfe6469f4f8bd0185249e16f09475249|
|phase5b_code_check.json|a5f74c8ffb7343eccc998100ac609d4b9c4756bab9c840791bb5b0514c2c0a25|
|run_config.json|f37a50c561c04f99175a0db7a69dcd30c589c4fc3ab3f8e8b869d07661f22283|
|gen_set_manifest.json|d0368473661fe16fca26265c1f5c5648c6e48e9df1e56a04daa94c50a5ae8bdb|
|source_manifest.json|52b74ae47b64431531f3260913bf11abb5aa69ca3eb17e1efdff662ce54c15f3|
|results.csv|3549ace97a5dbbcf58a4d69e7418c60d0887d320401150257274168c17a89659|
|scored.json|28530a9e50b0ee073a9c5b11e2d6b1a22a4f0a8d31b61e091cae5502e3e02bf6|
|independent_audit.json|5dcab883786664bbd94a51f55b6bdfce8dc5153dca94de623ff441a0ff4346aa|
|SUMMARY.md|6951cb429aa271bb21e64c2ba9272f2c7920497921fe73cce89c0717263c23b2|
|batch.json|0f092161602c722f5a20111c54593ec5fe53eb28c00f60bd0a884cedbdfe1117|
|resource_usage.csv|bd80931d3c377c45376adb9a7312c310cfd1b25f9548a368389480ff0890a303|
|work/selftest.log|f857336e9517f5e3d202503a9bdaec5a3c653b058df169e0bc96755200ffb8e0|
|work/selftest.exit|9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa|
|work/steps.tsv|bd939f3ecd6216997a86e2a2d8e0acdec2bd3d8387c9c4d73276795fdc09a10e|
|work/supervisor.exit|92851e1989863055c35dc9cd9889418189f5024021cf7b3fe4c09ec3dbd14a7f|
|work/local_asset_replay.json|35d10a7c01a91367db7b724fd72e33e10d18161015abb93e5c4d65ad9e91e8e1|
|accepted_assets/assets_manifest.json|68a48a3d456a4e52dfbd2f2ae5b71eb79a14dd743ff78d6ceebc09fbb0d2ca0a|
|accepted_assets/SHA256SUMS.txt|939c882f8767fbe228652e795287391c3ab508c4d7637e821c161ed7cbc0f347|
|scores/mass_error_summary.json|af9058e75ff5b4ffae558eeb01fafca0a77787088c530b67096e642dc2668400|
|scores/mass_error.csv|36b440c3df0f828519bbb464f49eac29c8099af14f32190a705b38226e4f082e|
|scores/vs_phase4/mass_error_summary.json|364427ccd79a8ea3caa7da90a0eac63f17fb38d8b04d26c5f8efb67c29c80234|
|scores/vs_phase4/mass_error.csv|36b440c3df0f828519bbb464f49eac29c8099af14f32190a705b38226e4f082e|
|scores/vs_phase5a/mass_error_summary.json|94d74f96f1746a32c0ce38b9a1e81cde2b0273c18e730cbf8d61055aad3a416b|
|scores/vs_phase5a/mass_error.csv|36b440c3df0f828519bbb464f49eac29c8099af14f32190a705b38226e4f082e|
|download_receipt.json|832cea51c7c610e7be018a9c7ef9a3ea76f2b416811d08cc7a8009856714317a|
|accepted_assets/ycbv_id02_s050_t01/s050_t01.usd|f8e03ffd83a885b920eb5530f94d763e5e2c50ed1b755d87a85243bd68ad1d9d|
|accepted_assets/ycbv_id02_s050_t01/s050_t01.xml|b3b2201498ca2ca0afeb37f03dd687b80468ad58cea05982dba0315210d9a495|
|accepted_assets/ycbv_id02_s050_t01/visual.ply|511261c6abff8d601ae3a5ccefd4ec80a87f1257996087ff6f94b7260e2c0095|
|accepted_assets/ycbv_id03_s049_t01/s049_t01.usd|b496af7b14171ab28a815ba308696700f67b0f30168506e413f907729f005c54|
|accepted_assets/ycbv_id03_s049_t01/s049_t01.xml|dce557ff931a2f5425e2e616c9ba526f62b25c2032de87f242f2864e3046b5a8|
|accepted_assets/ycbv_id03_s049_t01/visual.ply|05af62b621f5b00d64e87d0556cd2c027c131082ecd7ca51038e10ffff2d349d|
|accepted_assets/ycbv_id05_s050_t00/s050_t00.usd|256086a35ab7789aa90114dc77595a5e14cf44a193b929073de10bcb38700bd3|
|accepted_assets/ycbv_id05_s050_t00/s050_t00.xml|aa0b691dab1de7169abb01b1d5d7abc5648781a4a55f1ec09e92752a11f99337|
|accepted_assets/ycbv_id05_s050_t00/visual.ply|5058e21dae08c289aeaa6f5b36591293ba4858c232b6831dce71ad02b2256994|
|accepted_assets/ycbv_id06_s048_t01/s048_t01.usd|9c5421ff5d24c128ee74e7be77bcd75d40b3629dd93b7b0cfa2f82b4a7ecd38f|
|accepted_assets/ycbv_id06_s048_t01/s048_t01.xml|20049aaff7425f712e90c47faf36873e6273ec71392c5edbaa88e6b9718170e6|
|accepted_assets/ycbv_id06_s048_t01/visual.ply|79278d3734c3588539b99fc5a116bfc81cb9abde0f4adeddf118d1b13c9bba82|
|accepted_assets/ycbv_id07_s058_t04/s058_t04.usd|4073f6c0a906be1d329fa57b5105caf9a19278d2a46b7fb0268ee2539b1d1580|
|accepted_assets/ycbv_id07_s058_t04/s058_t04.xml|ada11983b61f309c0001cf5cad4bc50fc36b2d6b78f75bf503662ddcc6d824bd|
|accepted_assets/ycbv_id07_s058_t04/visual.ply|2784247565d81a58ca9c07f29a994a1038d15898af58b700e30451a0f705cfa9|
|accepted_assets/ycbv_id08_s058_t01/s058_t01.usd|36ae352286a9f3fb55aa7d02e61f9d0570c81f631b25c5172bc3b0cab6367bcf|
|accepted_assets/ycbv_id08_s058_t01/s058_t01.xml|fe435c21d87816573aef61564ce1102de3a92629d3bf1c9825c9e208a8ae475f|
|accepted_assets/ycbv_id08_s058_t01/visual.ply|ab5829a5e6f4b164a64554afd1e069eab997df39a8b9d5ca2e5fa14a0ff96616|
|accepted_assets/ycbv_id09_s049_t00/s049_t00.usd|8cc5f2777963c1e0531f08288ce6dd4058160901018be7bad4cf69cc9e680b3b|
|accepted_assets/ycbv_id09_s049_t00/s049_t00.xml|327240edc0980da92e5b73bdc56a981b90471016e4cafc0dedb462a9db857fe7|
|accepted_assets/ycbv_id09_s049_t00/visual.ply|49dc3686df1e062676fef9aa7d3e179458ac05e0af89813b0b782efb661e2dfb|
|accepted_assets/ycbv_id11_s052_t02/s052_t02.usd|243df8330c6bd970c1f1340518227c3bd263bb09176256751b30547af2702a5c|
|accepted_assets/ycbv_id11_s052_t02/s052_t02.xml|837d1f5d27b1624eaae55d5aaa2fdec2f5605afdf141fc61a5985c8c1f0db7e7|
|accepted_assets/ycbv_id11_s052_t02/visual.ply|f03e15efa110567944953eee2a572ccec72ab43e23c8d5e55971f9541e8e84fa|
|accepted_assets/ycbv_id12_s051_t02/s051_t02.usd|3ea9f90428adfbebcfc0a838b766462f4ca60788ab658c8ff0a76f2bcff54211|
|accepted_assets/ycbv_id12_s051_t02/s051_t02.xml|64f2f38224b7a8ec8e3963b58db5147f8a197380de0865fad5d18d3b376a5ebd|
|accepted_assets/ycbv_id12_s051_t02/visual.ply|29a67f101e996bf94a7e7173416d93c0682be8ec5b576795b9f7c836f9b00e3f|
|accepted_assets/ycbv_id14_s048_t00/s048_t00.usd|8104e0a25f1260218ea7dfeea0aaef23e4098d709984bfa61662e76bdabd7586|
|accepted_assets/ycbv_id14_s048_t00/s048_t00.xml|14c7919037adea15a1ebf5868af875b4a858c895053dc10a519995064c2c6f24|
|accepted_assets/ycbv_id14_s048_t00/visual.ply|13fa47df1bcfc3e7952d24faae15b80f4b063d7575a6ccd6f11e6ecc8c844719|
|accepted_assets/ycbv_id15_s050_t03/s050_t03.usd|2ed228a5a929feb31febe96aa3c173117a85a7aaee718660c532be2d5d016e02|
|accepted_assets/ycbv_id15_s050_t03/s050_t03.xml|763b766efc1d1891f1424c73d927b569d93123eaba41b81d1f08c522eca19fcb|
|accepted_assets/ycbv_id15_s050_t03/visual.ply|586015616e2c3d8943a3d571f744e92b48e58baa54474c845938c269532a01a8|
|accepted_assets/ycbv_id17_s051_t04/s051_t04.usd|d0ec099f73495e42f5f746d92f2bac79cad6484336e65f928927f74a3afc5ae4|
|accepted_assets/ycbv_id17_s051_t04/s051_t04.xml|bb7ccd2e02f9110c50ce1bda17d1dbff88bcfb77dd8ed880f7f731f42182e693|
|accepted_assets/ycbv_id17_s051_t04/visual.ply|284ad585321691d820210a2708394186b8001de0d471831cb5a5be036e230ee5|
|accepted_assets/ycbv_id19_s048_t03/s048_t03.usd|3145b65e1fdf7d8f3026c8e8d62e0070cea349d71ee097dfe339a21aa49cff3c|
|accepted_assets/ycbv_id19_s048_t03/s048_t03.xml|43b6e5c60dc470b2a5b015e8b610038f35f60f71cad0ccfe267c848b6e9120a1|
|accepted_assets/ycbv_id19_s048_t03/visual.ply|ffb0bc915c0668d15326f9d60c16c2d71afa61d1851a18ad72b363cd4cc25bb5|

## 2026-12-21T20:25:21Z [PHASE 5B-2 TYO-L LOCKED]

20:25:14Z 单次 dispatch。目录 [RUNTIME_PATH] 5B-1 后开始，A100 空闲 81153 MiB、无计算进程，under_oom=oom_kill=0，可用共享盘 3.2T。上游只读预检 370 项通过，复制 283 项原始数据与标注并逐文件比对。20 个场景、240 个图像与深度文件，targets_sha256 为 6fa76f63ea1e4020d3f9fb55117b1a94d1627e0c50938a55a9302552f9ae83de。全 27 项代码和启动脚本与 5B-1 相同，沿用首次 7/7 的自测证据。run_config.json 为 ef5b28c9a8c17e4d7a3250feff70071badeeb27a2d034e402acaa2dae89d0df0，phase5b_code_check.json 为 cd099dac1f40b73b711062102668fd24262fad606e8f81bcc38b625d7d685896。

## 2026-12-21T21:08:08Z [PHASE 5B-2 TYO-L 19 PAIRED EVIDENCE]

21:07:24Z 批次结束，待双审计及本地重载。离线逐件比对，唯一改变首败结论的是 19 号（s019_t00）。两版 visual.ply 均为 9b36555723e853678b11d19741374f45ac82a051fc8c4e3ae01562e29329b080，质量均为 1.6725448449948925 kg，恢复系数均为 0.05。静摩擦系数由 0.40 变为 0.45，动摩擦系数由 0.25 变为 0.35。MuJoCo 均为 3/3，PhysX 从 2/3（第三次 no_tail_retention）变为 3/3。深度处理跳过该轨迹。未实施单独改变摩擦的反事实仿真，不能将新增通过归因为开口几何或断言某个物性参数是唯一原因。

## 2026-12-21T21:14:59Z [PHASE 5B-2 TYO-L COMPLETE]

按 STEER v9.2 复核，TYO-L 完成 20/20 场景。锁定的 20 件中 **9/20（45%）** 通过全部四层，对应 Phase 5A 为 8/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|Phase 5A 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|18|2|90.0%|90%|18|track_iou_below_0.50 ×2|
|L1|18|13|5|72.2%|65%|13|container_missed ×5|
|L2|13|13|0|100.0%|65%|13|无|
|L3|13|9|4|69.2%|45%|8|mujoco_drop_escaped_in_tail ×2、physx_rest_penetration ×2|

- L0 按原编号逐件对照，新增通过 无，本轮未保留 无，两轮均通过 01、02、03、04、05、07、08、09、10、11、12、14、15、16、17、18、19、20。
- L3 按原编号逐件对照，新增通过 19，本轮未保留 无，两轮均通过 01、02、09、12、14、16、17、18。
- 容器目标 9 件，通过 L2 的 3 件，双引擎均落杯 3/3 的 1 件。

### 开口诊断与双引擎落杯

|统计范围|有诊断|触发|采纳|
|---|---:|---:|---:|
|匿名轨迹 77 条|77|56|0|
|固定 20 件中 L0 达标|18|13|0|
|其中 L1 通过|13|9|0|
|开口容器|8|4|0|

匿名轨迹按最终 pose.json 计一次。结果分布为 already_open ×1、extent_limit ×15、no_accepted_recess ×29、no_free_space ×27、not_closed ×5。未通过 L0 的分配不归因给目标。

|编号|轨迹|5A → 5B 结论|depth_carve|MuJoCo|PhysX|
|---|---|---|---|---|---|
|03|s003_t00|L3 → L3 mujoco_drop_escaped_in_tail|跳过，保留原网格（not_closed，删除占比 0.00%）|0/3|0/3|
|04|s004_t00|L1 → L1 container_missed|跳过，保留原网格（not_closed，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|
|05|s005_t00|L3 → L3 mujoco_drop_escaped_in_tail|跳过，保留原网格（not_closed，删除占比 0.00%）|1/3|0/3|
|06|s006_t01|L0 → L0 track_iou_below_0.50|未匹配或未进入诊断|NOT_TESTED|NOT_TESTED|
|07|s007_t00|L1 → L1 container_missed|触发，保留原网格（no_accepted_recess，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|
|10|s010_t00|L1 → L1 container_missed|触发，保留原网格（no_free_space，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|
|11|s011_t00|L1 → L1 container_missed|触发，保留原网格（no_free_space，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|
|19|s019_t00|L3 → 通过|跳过，保留原网格（not_closed，删除占比 0.00%）|3/3|3/3|
|20|s020_t00|L1 → L1 container_missed|触发，保留原网格（no_accepted_recess，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|

### 质量实测与参照

本批没有可用的实测质量参考。质量值仅是估计，未计算 MAPE。

### 运行与复核

- 新版在 5A 基础上改变开口几何、通用提示词和质量公式，沿用 Qwen3.5-2B。A100 上单次合成自测 7 组通过，三批共同使用 5B-1 的自测记录。
- 实际批次墙钟 2529.746861 s（2026-12-21T20:25:14.605299+00:00 至 2026-12-21T21:07:24.352146+00:00）。原批次 2272.067 s。监督全程 2852 s，含评分、审计与远端打包，不含前置自测和本机传输复核。
- 资源采样 2434 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 24.200 核，RSS + shmem 峰值 18.920 GiB，含缓存峰值 39.495 GiB。
- 并发峰值 gpu 1，pose 1，collision 3，export 1，mj 1，kit 1。
- 匿名轨迹 77 条，匿名 L3 通过 39 条。共 520 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 0 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 11 条。
- 按白名单替换 5 个 Python 文件并合并 freeze.py。18 个 Python 文件与 5A 一致，其中 17 个也与 P4 一致，detect.py 继承 5A。3 个 shell 与两版均一致。27 个文件合并清单指纹 3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c。原输入与评分文件共 283 项，目标清单 SHA-256 为 6fa76f63ea1e4020d3f9fb55117b1a94d1627e0c50938a55a9302552f9ae83de。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1705 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 9/9 套。所有通过资产均已在本机重新积分并校验序列化物性。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，5995 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5B_tyol_A100_20261221T202410Z.zip: OK。整包 SHA-256 为 0ea8325a3b160c8c3260aef5a031b16fbecab6002f817ae4b378e16f2ddda43f。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|4b3aa935e67d8091f48013e13d27da9632949f5d87e75a04e9a2209439a8c116|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|b2ced7c80c040f4796c93e415a5a4d7030ef4622f9062a6e3ab19941030c33b2|
|freeze_increment.diff|9a6f7f02aafc666a88db9fa4150e67551457dd42d4b680cec5ea5a82e5af136f|
|src/props.py|728d62f702d5529b7d6c80b8391964651895f40211eadf91cde616350a8cce7e|
|src/geom.py|2f6f8a2815812d0280e68a2bf3dfb11e896edf417cb3a23958d7299c2a1a7f51|
|src/d_mass_eval.py|b4507439576a325596b423bd30f0e1ad8f8c94a7dc4d5aeeaf823d464cc545d2|
|src/d_audit.py|e41b4c9b9282f171021adcb009dae5aa6083264627074589f3e5190973cab11f|
|src/c_selftest.py|1b474001a2122a76b2be48ada5646de57b26f6738342df2abf1e7d8339e87e4e|
|model_manifest.json|680909dd59c61dbddbf8c49269f96f2896bb2ddfcef7d91a8b6048c5617b3146|
|setup.sh|070e8d74bba077c3854b8663a5609a3edfe6469f4f8bd0185249e16f09475249|
|phase5b_code_check.json|cd099dac1f40b73b711062102668fd24262fad606e8f81bcc38b625d7d685896|
|run_config.json|ef5b28c9a8c17e4d7a3250feff70071badeeb27a2d034e402acaa2dae89d0df0|
|gen_set_manifest.json|862826f7a1fb2233c7db8db852a443c48743202521696d58fa5b474ac857cee9|
|source_manifest.json|e0b86270c37bbb68ed4d449710a37247ac11fe446981b08ac8ec3150596c014e|
|results.csv|41ecbb64fa9c9cf4610ac378dba1518aa1f82700ba6e2cd6c3ef6c1303fccac9|
|scored.json|539d31df60ebe50e1171551f98e95ea2c3503287131b60fcfe56449c1f7859f9|
|independent_audit.json|8326fda6d50e0dd2e1555476acf723524c2a63fda8b84a0a8822aee955da5ecd|
|SUMMARY.md|1d52b094054f8474f1eb8275b22abca1d8a71764353d924f3adf6ca5053ba76e|
|batch.json|ac7ce7502e95f1316295d4e524e9483337adad1ca412b680b874f22d63c068f3|
|resource_usage.csv|cce0c87f65d6bcca8c67db209b5858ce067c4cd9b6011324900e8116633ff0b8|
|work/selftest.log|f857336e9517f5e3d202503a9bdaec5a3c653b058df169e0bc96755200ffb8e0|
|work/selftest.exit|9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa|
|work/steps.tsv|094d76bd47c4313fa6dbf03288cfc114606ba8650066153f069f7a9e1c8b583e|
|work/supervisor.exit|c18b67f6346ff02d0f8d6f46b8cf36a095ac3a7ef7d1411f7968d3e6c49a0bf0|
|work/local_asset_replay.json|f25c6015b95c880d3eed6f66fbb82c69eb33180f02d3490bdb45f2ae0ebca77d|
|accepted_assets/assets_manifest.json|3adffaabccd29387f5549244714eb486f50da86f242b5dae668db174eba369ad|
|accepted_assets/SHA256SUMS.txt|910a7dea55635599fbcd4d40a0f78f2e3240e3f0f05eec0530e165b193c92517|
|download_receipt.json|3c64ac83e641806f0cbe6dbc1ac6ff0b5f1259dddf6f96af617c5b2a9d798572|
|accepted_assets/tyol_id01_s001_t00/s001_t00.usd|d9e1643d01f315cc18d6e37559cb8ec0efd2bcd3e66a2e1e16d9344735189aa9|
|accepted_assets/tyol_id01_s001_t00/s001_t00.xml|b77a73c2ab5683466c99b1c2c17284be7599e84b7527ca209298ce37ae4148c8|
|accepted_assets/tyol_id01_s001_t00/visual.ply|da80016d6b8e8f3697a9b04e1954dc43d223d1a77d9b37e1adbd3b5da606376d|
|accepted_assets/tyol_id02_s002_t00/s002_t00.usd|3715e00a01da24aab50ba8ad02e690c3deb41978e33e0d442ceb1113c13866e2|
|accepted_assets/tyol_id02_s002_t00/s002_t00.xml|c9927d7983ac562bbc01f4744626d7d6dc54ad9e16f0cc65e22d39b539e771f7|
|accepted_assets/tyol_id02_s002_t00/visual.ply|60f41c32ad598a3b00b8fdec1c517949d1cd489fc293182d27ad5466c68447bd|
|accepted_assets/tyol_id09_s009_t00/s009_t00.usd|c8d30cd984f1deed3482b972094598dc197223a6b4534e142599dfd6fdb8c900|
|accepted_assets/tyol_id09_s009_t00/s009_t00.xml|9c957285145761450b0da77047e5783f1041414a83d17e8fb8ebd0e9e6a491e7|
|accepted_assets/tyol_id09_s009_t00/visual.ply|e0ca01fb4b584d9108e40929f77c2784f2fca4bef02419b90e26aff32601bef8|
|accepted_assets/tyol_id12_s012_t00/s012_t00.usd|6cdadb4a25704ea66a82167ca598ed1c72656cc35c997a41ef6da6ef72e74623|
|accepted_assets/tyol_id12_s012_t00/s012_t00.xml|2e6ff427269aa2bd060db1ed8e408682878111f37af786d6ba8cf656cfa3c0cf|
|accepted_assets/tyol_id12_s012_t00/visual.ply|6dd293fd5eb8a6729fa5852799f0565fb8c6a51cdf5d0924a89fbc87557b1d88|
|accepted_assets/tyol_id14_s014_t00/s014_t00.usd|380e6216330417e21960d624d5c5fac90ca6aa2fa738d1097e381a958a75a649|
|accepted_assets/tyol_id14_s014_t00/s014_t00.xml|604a064102b566e1608b158d1f1360e5331434f8ce24de17cc899bde66b35666|
|accepted_assets/tyol_id14_s014_t00/visual.ply|dcbf37789a7c791eb4025166da60546a7de24a14eebae20a502bdf808360ec6d|
|accepted_assets/tyol_id16_s016_t00/s016_t00.usd|0bfaa683d4457aaa2544466d7accdcbcc53fad71afe29f9e19cd9aaf227df94a|
|accepted_assets/tyol_id16_s016_t00/s016_t00.xml|0d76656a7557b4597e2c1cc0ec4f16c31b042bd93ccdb943b9cebabb50240a6d|
|accepted_assets/tyol_id16_s016_t00/visual.ply|49e801a0c6c57e6cf1ea29d92666fa736c667ce27bb793f5904349b4eb9983d6|
|accepted_assets/tyol_id17_s017_t00/s017_t00.usd|7a0377ac27622b02851930950dcfae2d1730f1f2830973fa38c132360bac7bf9|
|accepted_assets/tyol_id17_s017_t00/s017_t00.xml|8b957af4da47bc27711c0e8851c1be18ccb67ac282d469645d2b7321e098157d|
|accepted_assets/tyol_id17_s017_t00/visual.ply|dae54aee4e706e92db270fa22f83763cc907de5881292cdd8e18689aeb7a0582|
|accepted_assets/tyol_id18_s018_t00/s018_t00.usd|a0d0a0a95bdbc521653edd132f14c86337ab38187961f64126138253b0b7c4d4|
|accepted_assets/tyol_id18_s018_t00/s018_t00.xml|0b949193f6ab328a2ce2771d8ac2659c72a6ab5b7ca63903d05bfddcbcf110ec|
|accepted_assets/tyol_id18_s018_t00/visual.ply|7cf233dfa907f76c2e8e1312275feff889755ad2cff910904ee6a208a93bb408|
|accepted_assets/tyol_id19_s019_t00/s019_t00.usd|78a6f7efb67feaea2958d705046d81797d2e9ef67808672018490068cc4e631a|
|accepted_assets/tyol_id19_s019_t00/s019_t00.xml|e3631ab1ef78a928daf5d4b1dda8f8ff58f6d71b155c2156565ab18c4a2712d5|
|accepted_assets/tyol_id19_s019_t00/visual.ply|9b36555723e853678b11d19741374f45ac82a051fc8c4e3ae01562e29329b080|

## 2026-12-21T21:16:11Z [PHASE 5B-3 HB LOCKED]

21:16:04Z 正式派发 [RUNTIME_PATH] A100 0 MiB 占用、81153 MiB 空闲、无计算进程，under_oom=oom_kill=0，共享盘余 3.2T。202 个上游文件预检通过，原始数据和标注 115 项逐文件相同。场景 002–008，20 件目标，84 个图像与深度文件。沿用前两批 27 个相同代码文件，targets_sha256 为 2b43baecf82f41879076be29ddfbb6b567da04a865e986da39ae178d5eb84d66。run_config.json 为 1d2477718ba6b9c92e9f593c3909f316ddfb679596ace7c539a9d890ef5e4055，phase5b_code_check.json 为 4c84b3820e9adf5f3a4d3d66bff6c55763a643c9614fb6cc21086fa5d2fb2225。

## 2026-12-21T21:51:15Z [PHASE 5B-3 HB COMPLETE]

按 STEER v9.2 复核，HB 完成 7/7 场景。锁定的 20 件中 **11/20（55%）** 通过全部四层，对应 Phase 5A 为 11/20。独立审计 20/20 通过，0 错误。原评分表及失败项完整保留。

|阶段|进入|通过|首败|条件通过率|占 20 件|Phase 5A 通过|首败原因|
|---|---:|---:|---:|---:|---:|---:|---|
|L0|20|18|2|90.0%|90%|18|track_iou_below_0.50 ×2|
|L1|18|15|3|83.3%|75%|15|geometry_not_closed_positive_volume ×1、geometry_out_of_scale ×2|
|L2|15|14|1|93.3%|70%|14|physics_positive_mass ×1|
|L3|14|11|3|78.6%|55%|11|mujoco_rest_displacement ×2、mujoco_rest_tilt ×1|

- L0 按原编号逐件对照，新增通过 无，本轮未保留 无，两轮均通过 01、02、03、04、05、06、07、08、09、10、11、12、13、14、16、17、19、20。
- L3 按原编号逐件对照，新增通过 无，本轮未保留 无，两轮均通过 01、03、04、05、09、10、11、12、14、16、17。
- 容器目标 2 件，通过 L2 的 1 件，双引擎均落杯 3/3 的 0 件。

### 开口诊断与双引擎落杯

|统计范围|有诊断|触发|采纳|
|---|---:|---:|---:|
|匿名轨迹 50 条|50|34|0|
|固定 20 件中 L0 达标|18|11|0|
|其中 L1 通过|15|11|0|
|开口容器|2|0|0|

匿名轨迹按最终 pose.json 计一次。结果分布为 already_open ×1、extent_limit ×10、no_accepted_recess ×22、no_free_space ×12、not_closed ×5。未通过 L0 的分配不归因给目标。

|编号|轨迹|5A → 5B 结论|depth_carve|MuJoCo|PhysX|
|---|---|---|---|---|---|
|06|s006_t00|L3 → L3 mujoco_rest_tilt|跳过，保留原网格（already_open，删除占比 0.00%）|0/3|0/3|
|20|s008_t03|L1 → L1 geometry_not_closed_positive_volume|跳过，保留原网格（not_closed，删除占比 0.00%）|NOT_TESTED|NOT_TESTED|

### 质量实测与参照

本批没有可用的实测质量参考。质量值仅是估计，未计算 MAPE。

### 运行与复核

- 新版在 5A 基础上改变开口几何、通用提示词和质量公式，沿用 Qwen3.5-2B。A100 上单次合成自测 7 组通过，三批共同使用 5B-1 的自测记录。
- 实际批次墙钟 1893.241272 s（2026-12-21T21:16:05.448483+00:00 至 2026-12-21T21:47:38.689745+00:00）。原批次 2232.443 s。监督全程 2006 s，含评分、审计与远端打包，不含前置自测和本机传输复核。
- 资源采样 1783 条，GPU 峰值 19088 MiB，单操作 PyTorch 峰值 8311.50 MiB，CPU 峰值 22.891 核，RSS + shmem 峰值 21.870 GiB，含缓存峰值 49.706 GiB。
- 并发峰值 gpu 1，pose 2，collision 3，export 1，mj 1，kit 1。
- 匿名轨迹 50 条，匿名 L3 通过 22 条。共 325 个操作，基础设施异常 0 个，基础设施重试 0 次，超时 0 次，OOM kill 0 次。未重新派发失败项，保留冻结流程内稳定性回退 14 条。
- 按白名单替换 5 个 Python 文件并合并 freeze.py。18 个 Python 文件与 5A 一致，其中 17 个也与 P4 一致，detect.py 继承 5A。3 个 shell 与两版均一致。27 个文件合并清单指纹 3b23db1d426a2df4311f8059b8f241357aaed8bf4e627834537ddbfd3a4cd50c。原输入与评分文件共 115 项，目标清单 SHA-256 为 2b43baecf82f41879076be29ddfbb6b567da04a865e986da39ae178d5eb84d66。
- 远端两份审计逐字段一致。本机按原始掩码重算并核对全部 20 条分配与 IoU、四层结论，核验紧凑包 1511 项及监督日志，USD Core、MuJoCo XML、Trimesh PLY 重载通过 11/11 套。所有通过资产均已在本机重新积分并校验序列化物性。

### 封存与 SHA-256

- 远端完整 ZIP [RUNTIME_PATH] 字节，4093 个成员，CRC 和全量 SHA-256 校验通过。Real2Sim_Phase5B_hb_A100_20261221T211503Z.zip: OK。整包 SHA-256 为 81a6f7c363dcd731c9fe505e8702713923f592f88e5f010d9136811e91e0b60f。
- 紧凑复核目录 [LOCAL_PATH] SHA256SUMS.txt，资产逐文件清单见 accepted_assets/SHA256SUMS.txt。

|文件|SHA-256|
|---|---|
|SHA256SUMS.txt|f7e4f9736e70c3d71d40d61b8261840c706992a13ed57b766f6ff700cb4f93ab|
|src/detect.py|97b0018748c616d4a3918700f0e72aa6fed8db057df7796cc3c60c23bf09f089|
|src/freeze.py|b2ced7c80c040f4796c93e415a5a4d7030ef4622f9062a6e3ab19941030c33b2|
|freeze_increment.diff|9a6f7f02aafc666a88db9fa4150e67551457dd42d4b680cec5ea5a82e5af136f|
|src/props.py|728d62f702d5529b7d6c80b8391964651895f40211eadf91cde616350a8cce7e|
|src/geom.py|2f6f8a2815812d0280e68a2bf3dfb11e896edf417cb3a23958d7299c2a1a7f51|
|src/d_mass_eval.py|b4507439576a325596b423bd30f0e1ad8f8c94a7dc4d5aeeaf823d464cc545d2|
|src/d_audit.py|e41b4c9b9282f171021adcb009dae5aa6083264627074589f3e5190973cab11f|
|src/c_selftest.py|1b474001a2122a76b2be48ada5646de57b26f6738342df2abf1e7d8339e87e4e|
|model_manifest.json|680909dd59c61dbddbf8c49269f96f2896bb2ddfcef7d91a8b6048c5617b3146|
|setup.sh|070e8d74bba077c3854b8663a5609a3edfe6469f4f8bd0185249e16f09475249|
|phase5b_code_check.json|4c84b3820e9adf5f3a4d3d66bff6c55763a643c9614fb6cc21086fa5d2fb2225|
|run_config.json|1d2477718ba6b9c92e9f593c3909f316ddfb679596ace7c539a9d890ef5e4055|
|gen_set_manifest.json|efb3c43569bda3d52f8cca1a785e07b668baa124018b179b60dcc1680bd4ec1b|
|source_manifest.json|bb51eb188d06e2bf02ef399a4e676aed0c0f1e36196f5d421e6f509c1c17b5d5|
|results.csv|1ed678c00c8ede279c00f3249d2f68775447217662aef17a6510a1960f7064d9|
|scored.json|b912d1bb0cba8ff22cdbf377da773f6f92e2a311bcf54b17126c521146c58921|
|independent_audit.json|59084af170add91596fcfe22ba477d332a66011af021d845ad5bfd41a3ba3a4a|
|SUMMARY.md|1ad8b6a4dbce2bb952a70e8f0601bc9ab8087b526c2247578389999314fc1770|
|batch.json|634ef09673f0b6ae829b33376582802964f95607698ee8a57a4d8ee80815699d|
|resource_usage.csv|9ebacae51d69ac39fdf0e86fc74693cba4970c9d6d6a91e6f92b840161c4b263|
|work/selftest.log|f857336e9517f5e3d202503a9bdaec5a3c653b058df169e0bc96755200ffb8e0|
|work/selftest.exit|9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa|
|work/steps.tsv|c2ab23e95e0e24b8269f9c3171b474d2ae54d8979c80a11a438457b660d81cdd|
|work/supervisor.exit|f89191fe652fd39e555d44fee8393235f6cc201393bd34937c75ad098c413482|
|work/local_asset_replay.json|6f05facfb3dc4ab6d473d3b37d754e508983df4047ab450ec13f66faf263d527|
|accepted_assets/assets_manifest.json|297df148ffc19ddc1e9c1ed918560ef229c2084b79759816d246649be1cb1193|
|accepted_assets/SHA256SUMS.txt|dd53a177caccc61d25925a89a6d826467bb1c54fb41cebb95a32992ffb0d954d|
|download_receipt.json|1de14174e93e39dd652d5b313cf09288def87fcb1699709c6bbc4634b58990a1|
|accepted_assets/hb_id01_s004_t00/s004_t00.usd|c05a69f97695e2cb72cca526528b8e2028e9367e7e5ef3b0b9240b714270f554|
|accepted_assets/hb_id01_s004_t00/s004_t00.xml|3424220968cfe7412a97dac93aa09b375448ec639713a044de129f07989ba194|
|accepted_assets/hb_id01_s004_t00/visual.ply|510403f625ab1a95a602c72c0e501762f0f80f8fa1491b4d24e0c5e0582fe66f|
|accepted_assets/hb_id03_s005_t05/s005_t05.usd|c920c6144d44c55d666bc2ff2544721ff877501321b91044b9e9440f5094ac7d|
|accepted_assets/hb_id03_s005_t05/s005_t05.xml|86f7bea597e75b7bf694e91e2e88a07f535e20d8b3c3715ec6f4f3165b85b2a3|
|accepted_assets/hb_id03_s005_t05/visual.ply|7af3442f7baf3a4052ac5768b7466013f81f0265dd4fbaeeda05c21782faf356|
|accepted_assets/hb_id04_s003_t03/s003_t03.usd|efe317b1bbb42bffdbd43d36696d31e5dd9437ce7d4b8c0e6ae6b6438c957c91|
|accepted_assets/hb_id04_s003_t03/s003_t03.xml|a2a6da5d944e7c2c9bed4516e1ec90f11c4fd05009774c3767145aa42243808d|
|accepted_assets/hb_id04_s003_t03/visual.ply|e60ea0c0450419ff312edff4372ad61f37bdfb66b22ceb226016b7f8d9b40585|
|accepted_assets/hb_id05_s007_t00/s007_t00.usd|cce694e66c489e70e4d328cd16f8ab207e332be530a121f63c21cf8e3b71136c|
|accepted_assets/hb_id05_s007_t00/s007_t00.xml|b85a045ea04ea278672acc441934393f683cac8a475cc85f1037ca6a0c61395a|
|accepted_assets/hb_id05_s007_t00/visual.ply|e2201adc2a55d88aba692569ff54f7dc807ef60ee4e41f5867750425a6f97739|
|accepted_assets/hb_id09_s003_t01/s003_t01.usd|b34b8b0e3a1ddf3421096a4d6b1c1e7e71e879bddbe26766119b316736672072|
|accepted_assets/hb_id09_s003_t01/s003_t01.xml|d421ac2bf2610afff580c511c9096b7819e36a9f79b3632bd5b9f7f9cdd26bf8|
|accepted_assets/hb_id09_s003_t01/visual.ply|3b2c73206549faf9ea1134c096903bf28bb524268d24b789bdf4e1b002b09a84|
|accepted_assets/hb_id10_s007_t01/s007_t01.usd|9d6ebff9bc14289c17f9d9bfe6bb62ad20391cfbf7987f2209ff7213f13d6dd4|
|accepted_assets/hb_id10_s007_t01/s007_t01.xml|0e653a2d5baa823e9abb0c303045497915311d5e7557f316abb0f8184e2f9694|
|accepted_assets/hb_id10_s007_t01/visual.ply|5069637cdd969faa5d8693ccf67eca0c75b6cce9f57e4d616d175b8fb6bf55e2|
|accepted_assets/hb_id11_s008_t00/s008_t00.usd|ab679d0774aeedb445dec1d14d0e610ba531e171dd2cf0dd2543284c67427d65|
|accepted_assets/hb_id11_s008_t00/s008_t00.xml|5bc5555668cd475317272b2eb271b5e063599ed970709b07af39b025642aa4cd|
|accepted_assets/hb_id11_s008_t00/visual.ply|9c4caaa7e9a3686c4113dc06e154db512556a48bd7e985056ec58721564d7956|
|accepted_assets/hb_id12_s005_t06/s005_t06.usd|9806194ebf793c4207a24e876d03b5d32acf4840f65e853aad20c8a8115fcf4d|
|accepted_assets/hb_id12_s005_t06/s005_t06.xml|33bf8a8ca40d27a29234e38e8728e76d2b06ea256df283342328a62620d0dac7|
|accepted_assets/hb_id12_s005_t06/visual.ply|a1aab031219afbbfa1306932e0aced0fcedb18d57f87984b636398c912a75c9c|
|accepted_assets/hb_id14_s006_t02/s006_t02.usd|fc5c6f40fc991f23e9ab1e4f1f992e5ea382c6eeb0446f422a133e600e8f1658|
|accepted_assets/hb_id14_s006_t02/s006_t02.xml|d6b15a952efe234f8090b4db1bfe40918c6b2ac705818bd989c7fe02abfb9ca0|
|accepted_assets/hb_id14_s006_t02/visual.ply|f2695e7c1f42116846f800454ba55ce29814feb646042a7c751d4e6af58161df|
|accepted_assets/hb_id16_s004_t04/s004_t04.usd|fe1569278170246df9b540d0cb8f638e0dd62463a64e566b5b703c9d72279711|
|accepted_assets/hb_id16_s004_t04/s004_t04.xml|c16d6fa1f0f562ddd8cad75aae45088afa8333ae0a7ce44b13351dfbf5bee462|
|accepted_assets/hb_id16_s004_t04/visual.ply|5c82dfa2c248dfc0ed022f16b1b9c10ffb05d17bd59a2e02eb886715b70f856d|
|accepted_assets/hb_id17_s004_t03/s004_t03.usd|ab8ee2a3ec7c483c0bcfc7cc1dcaa0c727ff25eaea9c819487471ad926f98280|
|accepted_assets/hb_id17_s004_t03/s004_t03.xml|5195f5718bbb7ae0e0698c21b5a04aa49024d0d1ef679330bf1e92422f38c732|
|accepted_assets/hb_id17_s004_t03/visual.ply|f20399ccbedb3c0630acc4f5343070a3aeb1d8e14048542a5090b42e75176aac|

## 2026-12-21T21:51:27Z [PHASE 5B THREE-COHORT CHECK]

5B 三批均已双重审计及本机重载，源码与三个 shell 共 27 项逐字节一致。以数据集及原始目标编号作为跨版本去重键。同批 L3 与历史并集分别列示。

|固定 20 件|P4|5A|5B|5B 比 5A 新增|5B 比 5A 减少|历史并集|仅历史通过|
|---|---:|---:|---:|---|---|---:|---|
|YCB-V|13|14|13|无|01|14|01|
|TYO-L|0|8|9|19|无|9|无|
|HB|7|11|11|无|无|12|02|

- P4 / 60 为 28 → 25 → 25 → 20。

- 5A / 60 为 55 → 45 → 44 → 33。

- 5B / 60 为 55 → 44 → 43 → 33。

历史并集 35 个独立编号，5B 本轮 33/60。5B 共 188 条匿名最终诊断，触发 142 条、采纳 0 条。双引擎均 3/3 的容器 2 件。YCB-V 仅在共同 L3 的 13 件上与 5A 比较，MAPE 159.917% → 59.623%，中位 APE 53.056% → 48.362%，±20% 命中同为 3/13。TYO-L 与 HB 无参考质量。

5B 批次墙钟合计 6420.174 s，1243 次操作，超时 2，OOM kill 0，采样峰值 19088 MiB。未重派失败项。校验紧凑包内 4772 项及额外监督记录。独立核对清单 [LOCAL_PATH] 为 c4cf5f3704b92299d3257282ecb19fc395027fceac666ff32cc9c6e376ba691f。

STATE=WAITING_FINAL_HF_STAGING_GATE。仅保留本地只读轮询，不启动后续 A100 任务。未发布、上传或改动历史资产。
