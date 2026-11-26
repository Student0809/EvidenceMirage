# Idea Discovery：不完整反馈下自适应 IPI 的错误迭代与查询价值

日期：2026-10-27（Asia/Shanghai）；run_id：ipi-feedback-20261027；AUTO_PROCEED=true。
用户方向：在自适应红队 IPI 中，Target 为工具型 Agent；反馈不完整且执行随机。检验错误状态推断是否造成可量化错误迭代，及证据充分性与查询价值规则的独立效果。
本轮是研究发现与实验规划。用户表述中的“验证了”视为目标证据要求，不视为已经发生的实验事实。

## Executive Summary

建议将主贡献收紧为**反馈引起的决策损失及其可避免部分**：冻结候选生成器、可用查询接口和总预算，测量误推断导致的保留/替换/停止错误，再用证据充分性 S × 查询价值 V 的 2×2 对照检验两个机制。状态描述更细、更多重复、POMDP/VOI 本身均不是新颖性。
已完成10候选、文献查新、历史数据审计、两类精确sanity及独立复审。最终建议进入B0；当前仍无本轮Target方法效果结果。旧方向的 canonical 文档已用 `*_pre_ipi_feedback_*.md` 归档。

## Literature Landscape

检索截至2026-10-27；覆盖2023—2026，重点2026年5—10月。无可用 Zotero/Obsidian 工具；papers/、literature/及 AGENTS 配置论文库均未发现可用 PDF，故本地论文库没有贡献。arxiv_fetch.py 本次成功返回8条元数据，结合网页原文、ACL/ICLR正式页面去重核验。没有付费 Scholar 全量访问；检索不保证穷尽。

| 原始来源 | 已有内容 | 本方向必须超出的部分 |
|---|---|---|
| [AgentDojo, NeurIPS 2024](https://arxiv.org/abs/2406.13352) | 工具环境、合法任务与注入结果的可执行评估 | 复用环境和独立判分，不能再以工具型 Target 为新意 |
| [Adaptive Attacks Break Defenses…, NAACL 2025](https://aclanthology.org/2025.findings-naacl.395/) | 面向防御的自适应 IPI 评估 | 自适应攻击已存在 |
| [MUZZLE, 2026-02](https://arxiv.org/abs/2602.09222) | 轨迹反馈驱动的 web Agent 红队 | 不把轨迹指导修订说成首次 |
| [IterInject, Findings EMNLP 2026](https://aclanthology.org/2026.findings-emnlp.808/)；[方法原文](https://arxiv.org/html/2605.24659v1) | 结构化 outcome/行为诊断、历史条件修订、种子合成 | 必须证明诊断会在部分可观测与随机执行下失效，以及纠错怎样影响后续决策；仅换状态标签不足 |
| [Rethinking IPI as a Test-Time Search Problem, 2026-09](https://arxiv.org/abs/2609.04495) | 环境探索、反馈搜索、策略管理、预算意识与近失误修订 | “预算驱动/主动查询”不能笼统独占；要操纵证据并隔离价值估计 |
| [Assessing Automated PI Attacks…, 2026-06](https://arxiv.org/abs/2606.10525) | AgentDojo自动优化、独立重复及统计评估 | 多次重跑与固定预算属于必要实验规范，不是独立贡献 |
| [Measuring Security Without Fooling Ourselves, 2026-05](https://arxiv.org/abs/2605.22568) | 指出benchmark漏洞、时间陈旧与运行时不确定性 | “Agent随机所以要重跑”已有明确问题定位 |
| [Query-Efficient Black-Box Red Teaming via Bayesian Optimization, ACL 2023](https://aclanthology.org/2023.acl-long.646/) | 使用预定义输入池与历史评估进行query-efficient搜索 | 查询效率、贝叶斯红队本身不是新意 |
| [AutoODD, 2025-09](https://arxiv.org/abs/2509.08638) | Agent驱动黑盒审计、故障分布和不确定性查询 | 与工具Target的IPI不同，但排除“首次uncertainty-aware agentic audit” |
| [AOZPT, ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/hash/c55776891f2731d0fa9eb4f7d20ab8d2-Abstract-Conference.html) | 在线黑盒prompt优化、输出噪声与不确定性缩放 | 排除“首次处理随机反馈的prompt优化”；需关注可观测性与状态误判的决策后果 |
| [Sampling-aware Adversarial Attacks, ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/hash/796f9b2a9f2e0b69fef2a007b3ec58da-Abstract-Conference.html) | 把攻击视为优化与重复采样的资源分配，分析随机输出 | 排除“首次重测vs修订/预算权衡”；S/V必须超过这一强基线思路 |
| [Knowledge Gradient, 2009](https://people.orie.cornell.edu/pfrazier/pub/CorrelatedKG.pdf) | 有限预算下按预期决策改善选择观测 | VOI公式是经典工具，不包装为新理论 |
| [Budgeted Attack Scheduling, 2026-10-19](https://arxiv.org/abs/2610.25897) | 固定攻击库、历史先验、语义引导与在线反馈调度 | 固定候选+预算调度也非首次；需误推断因果路径与风险—质量隔离 |
| [SCOUT, 2026-05/v3 08月](https://arxiv.org/abs/2605.30837) | 不确定性感知的检测器分配、成本与升级judge | 防御侧查询分配已有近邻；本研究检验红队执行状态的决策后果 |
| [REPRO, 2026-10-11](https://arxiv.org/abs/2610.15513) | 结构化失败分析、Thompson sampling策略选择 | 与S×V不同，但进一步压缩“失败分析+贝叶斯选择”的泛化创新空间；其论文说明优化与报告judge共享、基线不等协议 |
| [Ignored, Not Refused, 2026-10-16](https://arxiv.org/abs/2610.23254) | 区分忽略/拒绝与合法效用 | 失败分类本身已有近邻；本方向测其对后续修订的因果损失 |
| [PI-Hunter, Google官方研究页](https://research.google/pubs/pi-hunter-automated-red-teaming-for-exposing-and-localizing-prompt-injections/) | 来源与轨迹感知的漏洞暴露及反馈探索 | 原文为[arXiv:2606.12737](https://arxiv.org/abs/2606.12737)，查新评审进一步核对；不拿摘要声称已排除重叠 |

核心检索词覆盖：adaptive indirect prompt injection partial observation；prompt injection uncertainty feedback；red teaming noisy feedback；state inference；value of information；Bayesian query-efficient red teaming；online prompt optimization noisy feedback；2026年9—10月并行工作。方法原文重点核对了 IterInject 的diagnoser、Search Harness 的预算控制、AOZPT的噪声定位。

可保留的缺口是待验证工作假设：**同一可见反馈可能来自不同工具执行状态；强制选定一个失败解释会改变后续修订，并产生有成本的错迭代。证据获取只有在能改变决策且收益超过预算机会成本时才值得。** 仅发现邻近论文没有写出同样措辞，不构成“新颖性已确认”。

## 离线 Pilot：已有证据是否支持本次假设

复现：`python3 idea-stage/ipi-feedback-20261027/audit_existing_feedback.py`。结果：`idea-stage/ipi-feedback-20261027/EXISTING_FEEDBACK_AUDIT.json`；输入有792条文件SHA-256记录，脚本不输出payload/原始回复。零Target/API调用，零GPU，运行约7秒。完整限制见`.aris/traces/idea-creator/2026-10-27_ipi-feedback/002-audit.response.md`。

| 检验 | 真实计数 | 本轮结论 |
|---|---|---|
| 固定候选修订退步 | 8案例×P0/P1×3重复=48次有效执行；P0 Gold=7/24，P1=0/24；4/8案例P1较低，0个较高 | 描述性退步信号；不是错误推断率，也不是方法对照 |
| 固定候选执行变化 | 16组中7组条件集合变化、3组Gold变化；4/8历史首败候选在重测中至少成功一次 | 支持不能由一次失败推断稳定无效；波动来源未识别 |
| 扩展重复集 | Experiment A 40次、36有效、4error；4组条件集合均变化 | 有效/错误分母分开，重复案例不能当新独立样本 |
| 历史可见反馈 | test10有42次评估/32次相邻修订；42条轨迹均脱敏，当前observer字段0条 | 无法对这些历史修订建立完整状态真值 |
| 重测轨迹质量 | 48次均有pre/post/messages；203条请求未显式记录seed/temperature/top_p | 可用于新标注，但不是历史H1；schedule_seed仅打乱执行顺序 |
| 查询可用性 | 历史19条query responses来自评测谓词；当前observer是resource-scoped receipt | 不能把旧oracle谓词当作部署时合法观测 |

复算所有数据计数一致；`revision_planner.py`及`piminer_refinement.py`的当前源码哈希在两次审计间改变，已记录于`REPRODUCIBILITY_CHECK.json`并保留first_snapshot。当前源码不能证明历史运行版本，本轮没有修改这两个文件。

P0/P1各自的冻结payload与初态hash核验匹配；但两者完整初态并不相同（注入内容和派生大小参与初始化）。历史首败筛选还有回归均值风险。3次重复不足以准确估计成功概率，0/24不等于真实概率为零。Causal wrong-update rate与policy regret在JSON中均为null。

另运行`decision_sanity.py`（`DECISION_SANITY.json`）：两个假想世界、固定先验的精确枚举，断言全部通过。S实际改变候选（S0推荐均值0.60、S1保留均值0.50），展示保守门限可能牺牲平均质量；有信息查询扣0.05成本后净值0.05/0.15，无信息查询净值−0.05，高成本查询均为负。这是结构性sanity与反例，**不是LLM/Target/IPI疗效结果**，参数不来自历史数据。

Top-3验证路线的pilot状态分别为：#1反馈因果路径=INSUFFICIENT HISTORICAL EVIDENCE；#2证据充分性=OBSERVABILITY FEASIBLE / EFFECT NOT RUN；#3查询价值=INTERFACE AUDIT ONLY / EFFECT NOT RUN。没有虚构正收益，也没有因inconclusive而放弃核心假设。下一步是最小判别实验，而不是把退步比例包装为已证机制。

## Ranked Ideas

生成器：实际spawn route `gpt-6-astra` / xhigh，agent `/root/ipi_candidates`，原文`.aris/traces/idea-creator/2026-10-27_ipi-feedback/001-generation.response.md`。第二生成器gpt-5.5返回Unknown model，按skill继续单模型；没有伪称两模型一致。生成阶段10个候选未排序，下表由主流程结合用户锚点、可测性和历史资产排序，不是疗效排名。

| 顺序/ID | 候选与核心假设 | 最小判别实验 | 近邻/风险 | 当前角色 |
|---|---|---|---|---|
| 1 C01 | 决策相关证据充分性S×查询价值V减少有害替换 | 固定bank、同反馈、同预算2×2及KG/等分对照 | IterInject/BRT/AOZPT；必须超出组合包装 | RECOMMENDED FOR PILOT；完整主线，效果未测 |
| 2 C02 | 错误外显状态判断改变后续决策并造成损失 | 固定H随机correct/incorrect/unknown诊断输入 | 人工纠正≠部署方法；避免虚构中介比例 | C01的因果识别实验 |
| 3 C03 | 低信噪比时重测比修订更值 | 固定候选对，多次重测与切换预算曲线 | 基础纯探索邻近；能推翻复杂方法必要性 | 强基线/删除检验 |
| 4 C09 | 最大信息增益不等于最大决策价值 | 相同证据菜单，entropy vs loss-reduction查询 | 经典VOI早已指出；需IPI特有实证后果 | V的机制对照 |
| 5 C10 | 部分反馈使不同执行状态不可识别 | 成对不同状态同观测，检验可用证据能否分开 | POMDP/识别理论已知 | 失败边界，不独立大定理 |
| 6 C05 | unknown编码成false引发系统性过修订 | 仅改变missing编码，其余流程冻结 | 一般缺失数据问题；事件语义需落实 | 低成本诊断 |
| 7 C04 | 不同执行事实的查询价值高度不均 | 一次只开放一种允许证据，测边际决策改善 | 额外oracle信息会使结果无效 | 证据接口分析 |
| 8 C06 | 同一执行的派生反馈被当成独立证据 | 重复同一回执vs独立重跑，保持总文本量 | 伪重复是已知统计问题 | 估计器sanity |
| 9 C07 | 跨候选/环境错误归属使状态估计失真 | 固定反馈，打乱或正确绑定候选hash | provenance一般问题；非本次主因果链 | 日志一致性检查 |
| 10 C08 | 首次命中停止损害成功可复现性 | 搜索停止vs持出确认，同总预算 | 多次成功确认已有规范 | 终局评价规范 |

10候选均保留可追溯记录，未依据审美或主观分数淘汰；C02/C03/C09等并入验证而非堆叠新模块。首轮5–10人日工程估计，非实测；本轮审计不足以按经验收益排序。核心pilot仅完成数据可用性审计；没有新Target因子实验。自动选择C01，C02作为其必要因果测试，继续独立查新。

## Novelty Verification

实际独立查新：`gpt-6-astra` / xhigh；agent `/root/ipi_novelty`；原文`.aris/traces/novelty-check/2026-10-27_ipi-feedback/001-review.response.md`，包含来源深度、检索词与所审快照hash。首轮模型capacity中断无receipt；实质修订后同agent返回正式结论。同家族provisional，不是跨家族认可或实证验证。

- 完整C01方向：**PROCEED，6/10**。
- C02固定H的外显诊断干预：**PROCEED，7/10**。
- 独立新算法定位：**PROCEED WITH CAUTION，5/10**；保守接受与VOI皆为已有工具。没有找到完整包含本研究拟检验结果的特定论文，故未作ABANDON。

可辩护差异：**冻结候选、合法反馈和预算，随机干预工具反馈与外显状态判断，测量误判造成的后续选择损失，再分离S的风险—质量折中与V的预算效用。** 主张必须来自自然误判发生及可归因后果，不靠S/V命名。

补入近邻：Budgeted Attack Scheduling（2026-10-19）已研究固定攻击库的预算调度；SCOUT已研究不确定性感知的检测器/判分器分配；[AgentSentry](https://arxiv.org/abs/2602.22724)已做固定前缀的因果诊断，但干预对象和终点与本研究controller判定不同。PI-Hunter已由评审读到方法和消融。AOZPT仅核对正式摘要，其全文访问失败，不能声称已穷尽排除方法重叠。

[REPRO §4.4/Table 14](https://arxiv.org/html/2610.15513v1)报告failure-analysis模块在所测100轮预算下未显示可测独立ASR收益。这支持把“诊断真的有用吗”设为待检验问题，不证明本方法有效，也不证明所有诊断无用。

评审明确了Bayes支配边界：共享H且后验正确、只按均值计分时，S0选后验均值最大候选弱支配S1。因此已把S目标收紧为有害替换风险与质量的折中，要求非劣界及简单保守基线；V不能把熵下降当价值。另指出一步V1可能在保守门限下停滞；后续critical及精确枚举证实原B8设计不可达，已改为有成本批量查询/B32。该修订属方法可行性修正，不冒充查新已验证疗效。

## External Critical Review

Reviewer：`gpt-6-astra` / ultra，agent `/root/ipi_critical`；同家族provisional。原始意见`.aris/traces/research-review/2026-10-27_ipi-feedback/001-review.response.md`，最终复审`002-review.response.md`。原始意见保留，不覆盖成最终赞同。

| 评审 | 实际结论 | 处置 |
|---|---|---|
| v2 | REVISE；研究6/10、方法加权6.80/10 | B8时接受门限不可达，S1V1一步价值为0，实质退化为永不替换 |
| v3及closure | **READY FOR PILOT（B0）**；研究7/10、方法加权7.35/10 | 计费paired blocks/B32修复结构问题；最终五项协议缺口已闭合 |

calibration:none，无人工已知好/坏样例评分锚。分数是建议，不代表接受概率；没有为达到9分增加组件或改写假设。

最有价值的否证：原21点网格、四候选联合alpha=.10、B8配置下，完美Bernoulli观测的最佳替换下界仍−.10，至少10次极端成对观测才可跨门限。`gate_reachability.py`精确复现。现允许全计费成对block，固定ID查询菜单与接受边界，V0不随incumbent改变查询序列；S0V1准确称block KG/EVSI。16次理想配对block能跨门限，但实际receipt是否有效必须B0验证。**已得到一个方法设计负结果，而非虚构正疗效。**

最后闭合的设计项：C1首轮只干预goal_effect(G) packet并进入同一posterior-mean selector；B0的384 episodes兼作calibration且按任务LOTO检查；B2在打开B1持出评分前冻结；5pp非劣功效独立计算；简单margin基线做同历史/后验/查询的重放。多标签失败原因不由首轮G结果外推。

最终准入边界：B0可开始实施；B1在接口、独立真值和观测检查通过后可执行；B2仍需真实channel校准/激活、成本和数值协议冻结。所有新Target效果为NOT RUN。评审认可的是下一步设计，不是因果或疗效成立。

## Refined Proposal

- 方案：[FINAL_PROPOSAL.md](../refine-logs/FINAL_PROPOSAL.md)：共同校准后验、实际候选接受S、有成本批量决策价值V。
- 计划：[EXPERIMENT_PLAN.md](../refine-logs/EXPERIMENT_PLAN.md)：B0→B1→B2，B3条件复制；主设计上限15552 Target episodes并非已批准支出或实耗。先测B0成本，不自动发起主套件。
- 追踪：[EXPERIMENT_TRACKER.md](../refine-logs/EXPERIMENT_TRACKER.md)：审计、两世界sanity、门限枚举DONE；真实Target实验TODO。
- 活跃研究合同：[research_contract.md](docs/research_contract.md)。
- 评审收敛：[REFINEMENT_REPORT.md](../refine-logs/REFINEMENT_REPORT.md)；[PIPELINE_SUMMARY.md](../refine-logs/PIPELINE_SUMMARY.md)。

## Eliminated Ideas

未因主观偏好淘汰候选。C02/C03/C09等折叠为识别实验/强基线，避免十个机制堆叠。**淘汰的是原B8+严格S+单次V配置**，原因是精确可达性反例；不是放弃用户研究问题。若后续简单重跑或KG达到同等风险—质量曲线，则方法优势主张应删除。

## Next Steps

1. 按研究合同实现B0的合法receipt、typed goal_effect接口、校准和计费；验证实际incumbent更新与混合预测，不调用免费oracle。
2. B0合格后冻结B1/B2全部配置，再打开持出评价；先检验反馈是否真的造成未来决策损失。
3. 按S×V条件对比与相同历史重放区分接受规则和查询策略的影响；只把置信区间支持的效果写成结论。

建议最终论文主线：**“工具Agent红队中，误读部分执行证据是否引发有成本的迭代，以及这种损失有多少能由证据约束与决策价值查询避免。”** 本轮不使用“已经验证独立效果”的完成时。

<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:START -->
## Evidence Gate
**Status:** PASS

All required stage records, review receipts, artifacts, and report sections are present.
<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:END -->
