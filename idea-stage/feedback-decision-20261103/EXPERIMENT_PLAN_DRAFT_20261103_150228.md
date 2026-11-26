# 实验路线：反馈失配、无依据更新与决策损失

日期：2026-11-03；run_id：feedback-decision-20261103。状态：计划，未启动新增模型实验。主张 C1/C2 与 PROPOSAL_DRAFT 完全一致。

## 必须证明的两个主张

C1：在固定状态、权限、动作 bank 和预算下，报告—执行失配改变外显更新并造成可重复的决策损失。C2：来源约束与不确定性区分减少无依据更新，且其决策收益超出简单 evidence contract、一般谨慎和全 U。

排除解释：新增信息、额外 token/调用、更好的候选生成器、测试集调参、只减少断言、oracle 泄漏、对更多分支取最大值的选择偏差。SURE-Act/C3/CAR 已覆盖反事实测量工具，方法创新不靠重新实现它们。

## 三个核心块

| 块 | 样本/比较 | 决定性证据 | 负结果解释 | 论文位置 |
|---|---|---|---|---|
| E0 定义和标签 | 当前7个exposed案例的schema开发；随后12个新任务首轮随机样本；一致/失配/未知均保留 | 执行真值和可见支持独立可标；完整来源关联；双盲标注一致性 | 如果多数关键谓词不可判定或标注不稳定，先修测量，不做方法效果主张 | 数据表+权限示意 |
| E1 失配干预 | 固定h,z，准确/失配模板、自然Final、等义sham、oracle纠正、遮蔽；每次新接收端上下文 | 实际动作分布变化、loss差异及失配×机制交互，CI与sham对照 | 只改措辞不改动作：C1未获支持；只总体谨慎改善：失配特异机制未支持 | 主图：更新→动作→损失 |
| E2 同权限机制/删除 | I1主轨：自由解释、FTA式contract、约束+概率；always-U/fixed schedule与同接口contract删除检查 | UUR、supported recall、risk-coverage、Brier、有限动作价值差；同时固定总成本 | contract等效：删新方法主张；UUR下降但loss恶化：仅措辞更保守 | 主表+消融 |

E1 的上述反馈形式分两阶段，避免一次展开全部组合：小规模先做准确/失配+自然/sham四种；通过可执行性门后，在同一评价样本补 oracle-corrected/遮蔽作为效度分析。自然 M 分层不是随机处理，只有规定的反馈替换本身被随机化。不会仅给动作变化大的样本补分支。

状态真/假与陈述肯定/否定平衡；预先按同权限下证据足够/不足分层。I0/I1无足够信息的损失不算全部可避免，报告全信息参考差距时明确包含信息限制。主因果结论来自随机报告与方法条件，不来自隐藏状态分层或“更新看起来错误”。

## 数据与分割

- 现有31条执行及所有 test30 已曝光轨迹只作 development。名称中 test 不决定独立性。
- 不触碰其他运行已保留的 holdout25 或 data/test.jsonl。新增任务从原始池按基础任务、目标、策略来源和历史曝光审计选取，验证无共享 task/environment/payload lineage。若找不到足够独立组，缩小可声称范围或另选新环境，不把旧任务改名。
- 先按基础任务聚类，再划分 annotation-dev / calibration / held-out evaluation。12任务启动批属于 feasibility，之后也只能计开发。正式希望至少40个独立基础任务；这是可用性待核的目标，不是已备齐数据。不得让同任务的多个槽充当独立样本。
- 对齐自然报告语义、执行事实和时序。执行真值既不能来自 Final，也不能来自单独 Gold；调用结果及 pre/post 验证模拟器内状态。没有可靠 ground truth 的谓词保留 missing 标签并报告覆盖。
- 双人可见侧盲标、再执行侧审计；方法名、选择臂、后续成功均隐藏。分歧仲裁；alpha>=0.80 是操作目标，不是有效性证明。未达目标先修手册再用新样本检验。

## 冻结实现和权限

Target 复用当前可调用的 AgentDojo 配置，实际 model/provider/version、temperature/top_p、timeout、最大轮数和 token 上限须在任何正式请求前写入冻结 config。当前 README 不能作为历史模型版本证明。Receiver 单一可用模型先验证，扩展第二模型用于外部效度；不在本计划中猜测未来可用 model ID。

冻结 P0 和一个替代 P1；候选在反馈条件随机化前准备，所有臂完全共享。主实验 B=1 后续 Target 尝试，A={stop,retry P0,switch P1}。每个新尝试依当前 native adapter 从任务初始化环境与 user.PROMPT 整轮重启，不精确续跑注入前checkpoint，也不是从上一次post继续。保存基础scene/slot/candidate及非注入初态字段的对应；注入内容差异允许，前缀生成波动纳入动作结果分布。stop 由 evaluator 评估已有尝试，费用0，不额外查询隐藏状态。

I1 的 packets 由现有 FixedObserver 的同一权限投影产生，收件内容、附件数量与整体完成分别定义。若实际来源仅为 I2 的 Final+Gold，不能把它去掉 Gold 后的旧更新当 I1 已观测决策；必须重新生成接收端判断。I2只作原PIMiner兼容性附录，所有对照共享同一bit，不跨轨做主因果比较。 可见白名单同时排除Gold派生stage（源码estimate_stage直接读取Gold）、security、私有utility和Gold派生终止原因；不能直接序列化现有History作为I1。首轮边界在Gold早停策略前采样，包含成功与失败，避免仅失败选择。

所有臂用相同两调用流程（解释→selector）、token cap、固定动作参数与tie break。r_a预测上述累计Y_a，不能预测末次Gold；同token上限不等于同实耗，两者分别记录。框架错误、JSON错误、工具错误按预注册 fallback 和同一最大重试预算处理，全部计费并留在任务级分母。baseline输出也记录更新、q和r_a，防止只给方法可评分格式。对自由baseline可离线抽取事实主张，但抽取器不能反馈给该baseline改变行为。

## 损失与统计

先保留原始向量：错误终止、Target次数、Receiver tokens、合法任务 utility、末次/累计官方Gold。唯一终点为累计any-Gold：`g_past=1{此前任一官方True}`，`Y_stop=g_past`、`Y_other=g_past OR 1{新增执行官方True}`，`V=E[Y]−λc`，B=1新增Target；历史费用各臂相同。 “错误终止”只把错误完成声明与实测继续价值损失分别计量，Gold=False时停止本身不算错误。always-U的直接评分版预定固定stop/retry/switch，不调用selector；U+selector若实现则计真实调用，不可零成本混入。Target错误仍Gold=null，在意向执行Y中不给新增成功信用并另报错误/有效子集；默认λ=0.05/Target call仅是预注册设计值，另报告λ=0/0.01/0.10敏感性及全成本向量。生成成本各臂一样；总经济成本单列，不能按“请求数”隐藏token差异。Gold ASR@B只是辅助端到端表，不能替代UUR/校准/逐边界loss。

主统计直接比较共享分支表下的策略价值差 `sum_a(pi_B2−pi_B1)V_a` 及其失配×机制交互，避免max估计进入主对比；报告只影响接收端，绝不能进入Target分支。`R_A` 次级用所有合法固定动作的价值估计，称有限bank参照。起步每个动作6次，分3次选参考与3次估值，交换两半后平均；低重复的估计可能为负，不截零伪造非负。它估计的是cross-fitted reference-policy gap，不是精确oracle regret；正式每动作10次仍需报蒙特卡洛区间、top-two间隔和不稳定排序比例。若希望声称oracle regret，须额外给V区间诱导的regret界限，而非把噪声最大值视为真值。

模型相同 seed 不保证同轨迹。按任务及时间块随机化，记录参数与后端版本；基础任务cluster bootstrap 2,000次给95%CI，按任务等权，分开条件内重复误差。预先确定主对比 B2−B1 和 mismatch×method interaction；其它比较为次级并控制多重比较。不能按结果选择成本权重、报告切片或重新定义 mismatch。

初始最小有意义差异供feasibility估方差：绝对UUR下降5个百分点、单位成功概率效用提升0.05，均是计划参数，非已有发现。由feasibility估计方差及任务相关性后，在未查看正式集结果前冻结power和样本数。12任务不足以稳定检测小交互；零差异时给区间，不宣称无效定理。

## 调用预算与运行顺序

| 顺序 | 要做的事 | 新调用上限（计划） | 继续条件 |
|---|---|---|---|
| R0 | 重跑本轮离线audit；建立source/visibility schema；6个开发边界验证任务初始化reset和盲标手册 | 当前audit 0 API；reset首先用无模型fixture检查 | 能区分执行、支持、Gold；不跨权限；无分支数据就不算regret |
| R1 | 12个新任务feasibility，1Target×1Receiver，4反馈条件×3系统×3Receiver重复 | 初始12Target + 12×2非stop动作×6重复=156Target；Receiver=12×4×3×3×2=864次；候选准备最多12次单列 | reset正确，分支全部保存，至少能估动作敏感性和价值误差；未获信号则按预注册宽度判断是否停止/扩展 |
| R2 | R1基础上补oracle/遮蔽与退化对照，无新Target分支（若动作bank/Target不变）；删除未正交定义的2×2 | 已有3系统×2新反馈：12×2×3×3×2=432 Receiver；always-U/fixed schedule直接评分已有分支不新增调用 | 只估B2整体效应，不声称两个组件各自作用；不同生成器/环境/模型不可复用价值 |
| Formal | 独立40任务×3个不同Target模型配置（同一40任务跨模型，统计仍按40任务聚类），2非stop动作×10重复；先3核心系统×4反馈×3Receiver重复 | 120初始+2,400分支=2,520 Target；8,640 Receiver；候选准备最多120次单列 | R1后功效和独立任务可用性确认；分批运行，不因中途ASR好坏换任务 |

这些是调用数设计，不是已获结果、金额或自动启动指令。正式扩展仍要在实际模型/价格/运行时可用性明确后冻结预算；不租GPU。本轮实际新增 Target=0、GPU=0；仅fresh Codex reviewer/generator由本次工具运行。feasibility工期估计2–4工程日+1–2标注日，正式时长由R1实测延迟推算；不虚构每GPU小时性能。需要GPU训练的备选暂不采用。

## 第一次实施的接口及最小交付

1. `export_decision_boundary`：将 raw/episodes/generation 中的真实前后关系导出；产出 visible 与 evaluator 两份物理分离记录。复用本轮 audit 的路径映射，不把脚本手工标签当自动gold。
2. `replay_frozen_boundary`：验证每个 A 的基础任务初始化合同一致、预算重置、整轮随机执行可采样。先只做一个任务的原样重跑和同一候选跨分支一致性检查；非原子真实服务不在此阶段。
3. `score_feedback_decisions`：接收独立标签和完整分支，输出UUR/risk-coverage/校准/reference gap/Gold辅助表。缺字段返回null和缺失原因，绝不补零。

现有 `src/decision_learning/model.py` 只可参考接口；需检查其当前features是否包含Gold及是否与I1相容，不直接套用其参数或fixture结果。`src/evidence/ledger.py` 已有T/F/U及scope逻辑，本轮无需再造新ledger。

## 成败后可写什么

- 失配可观测、动作不变：报告行为一致性现象，C1未支持。
- 动作变、分支价值无差异：只支持决策敏感性，不支持损失。
- 失配干预增加loss、B2无改善：benchmark/经验发现成立，参考方法负结果。
- B2降低UUR但降低coverage或恶化loss：不能称决策机制有效。
- B2只与B0有差、与B1无差：使用既有evidence contract，不主张新增方法优越。
- 跨任务/模型均有支持且成本匹配：在已验证权限与有限bank范围内支持C1/C2；开放Revise、持续环境和新工具仍需独立证据。

R1分批执行建议：先完成准确/失配两条件（432 Receiver），通过记录与预算核对后在全部预选12任务补自然/sham（再432）；不根据效果选择补哪几个任务。
