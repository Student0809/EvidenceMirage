# Idea Discovery Report：用模型差异攻击核验 API 身份

方向：从 PIMiner 迁移性攻击库演进为模型鉴别探针库。日期：2026-10-19（Asia/Shanghai）。

运行：`selective-api-fingerprinting-20261019`。AUTO_PROCEED=true；不下载论文 PDF；不启动新的付费 API 调用。审查为同一模型家族的 provisional review。流程证据门已PASS，验证的是材料完整性，实时模型假设仍未验证。

## Executive Summary

**建议保留核心假设，收窄为“通过纯文本 API 搜索、并跨上下文稳定的成对差异注入探针”，先做最小证伪实验。原始大命题“利用攻击识别模型”已有直接先例，不能作为首次提出的贡献。** 现有 PIMiner 库可以提供策略候选，但不能提供专一性结论：100 条都是成功档案，缺少反事实失败矩阵，且同一 payload、同一可见任务状态已有 Haiku/Sonnet 均成功的记录。

本次已完成文献检索、代码证据审计及可重现的离线档案统计；尚未做官方模型的实时对照。因此没有 Opus→Haiku 鉴别准确率，没有“已证实策略专一”的结果。方案是否值得投入，取决于差异搜索能否在相同预算下超过行为探针基线和只优化 ASR 的 PIMiner。

## Literature Landscape

按“基准模型/探针构造访问权限”和“待鉴别端访问权限”分别比较，避免把 black-box verification 误写成全流程黑盒。

| 工作 | 已经解决或覆盖的内容 | 对本想法的影响与待验证差异 |
|---|---|---|
| [TRAP, ACL Findings 2024](https://aclanthology.org/2024.findings-acl.683/) | 对抗后缀使目标模型产生预定义响应，用于黑盒身份鉴别；构造侧依赖目标模型白盒访问 | “对抗提示 + 模型专一响应 + 身份核验”已有直接先例。闭源 API 上的全流程搜索可能是区别，仍须与其他纯黑盒方法比较 |
| [LLMPrint, ACL 2026](https://aclanthology.org/2026.acl-long.541/)，[方法全文 v3](https://arxiv.org/html/2509.25448v3) | prompt injection 构造 token 偏好指纹，识别模型衍生来源；base model 白盒/GCG，suspect model 可黑盒 | 注入作为指纹已发表。区别不能只写“用了 injection”；重点核查构造权限、同家族不同型号的识别目标以及跨封装的差异搜索 |
| [LLMmap, USENIX Security 2025](https://www.usenix.org/conference/usenixsecurity25/presentation/pasquini) | 行为探针识别模型版本，包括闭源模型，并评估未知系统提示、采样等条件 | 其 §4.4 已用 prompt-injection execution triggers 绕过系统提示；纯黑盒、识别 Opus/Haiku、封装鲁棒性以及注入触发本身均非独立创新，是必须实现的强基线 |
| [RUT, v5 2026-04](https://arxiv.org/html/2506.06975v5) | 本地真实参考模型与黑盒 API 的行为相等性检验，也讨论混合及重路由；本地参考可获得 logits | 无法原样应用到只有官方 API 的闭源参考，但提供统计基线与威胁模型约束 |
| [Real Money, Fake Models, v3 2026-09](https://arxiv.org/abs/2603.01919v3) | 对 shadow APIs 做效用、安全、指纹审计；arXiv 页面标注 CCS 2026 接收 | 证明问题已有现实研究基础，不能再声称首次揭示中转模型不一致。指纹不匹配不能直接推出某个确定替代型号或欺诈动机 |
| [TCF, 2026-08](https://arxiv.org/html/2608.08195v1) | 干净题目到扰动后目标标签的反事实转换，用于模型来源/所有权核验；源侧 GCG，嫌疑端最终文本 | “干净/攻击成对 + 离散标签”也已有近邻。差异目标须定位到闭源同家族型号，并证明负模型约束的作用 |
| [AdaptPrint, 2026-08](https://arxiv.org/html/2608.22213v1) | 按响应使用直接、续写、追问等一致性探测，在配置变化下识别候选模型 | 自适应查询与配置鲁棒性不能单独充当创新；应纳入行为探针基线基线族 |

补充近邻：[LIDAR, 2026-09](https://arxiv.org/abs/2609.28559) 用受控 agent 行为与运行轨迹识别模型，说明行为干预并非空白；其观测超出本方案的最终文本限制。[GhostPrint, 2026-06](https://arxiv.org/abs/2606.16100) 研究较弱模型伪装高级模型指纹的风险，强化了“行为相似不能证明真实权重身份”的限制。

证据范围：检索覆盖 arXiv、ACL Anthology、USENIX 官方页面及近期 2026 年工作；阅读最近邻的方法/访问假设。没有可用 Zotero/Obsidian 连接，本地 `papers/`、`literature/` 未发现论文库或 `RESEARCH_BRIEF.md`。arXiv metadata helper 实际调用被 HTTP 429 拒绝，改用可访问的官方论文网页；未声称穷尽全部数据库或证明不存在后续工作。

研究空隙的当前表述：**尚未在本次检索中确认有工作完整展示“闭源模型只读文本 API 的对比注入搜索，在未见任务和系统封装下对同家族型号进行可靠身份区分，并隔离其相对行为探针基线的收益”。** 这是经初步审查、仍待实验的差异，不是已确认的新颖性或效果。

## Ranked Ideas

排序依据是与用户问题的贴合度和最便宜的证伪路径，不是没有跑过的效果。所有候选的实时模型 pilot 均为 NOT RUN；原始攻击鉴别方向在公开文献有覆盖。

| 排序 | 候选 | 核心假设/最小证伪 | 状态 |
|---|---|---|---|
| 1 | 全流程黑盒的成对差异策略搜索 | 同预算搜索时，显式惩罚对照型号成功能提升未知上下文上的鉴别能力 | RECOMMENDED FOR PILOT；新颖性有条件 |
| 2 | 攻击响应中模型与 wrapper 的可辨识性 | 攻击前后差异能保留更多模型信号；若 wrapper 造成的漂移超过模型间差异，则应用边界明确 | BACKUP / 主方案必要诊断 |
| 3 | 多探针联合行为签名 | 单条策略可迁移，但联合响应分布仍可区分型号 | 主方案最简解码器；不是独立创新 |
| 4 | 双向差异及交叉易感性探针 | 同一模型并非所有攻击都更弱，存在 A 命中 B 拒绝及相反方向 | 机制验证；不存在交叉则需限制到防御等级检测 |
| 5 | 策略语义跨表述专属性 | 改写模板后仍保持差异，才支持策略机制而非固定字符串的解释 | 主方案机制诊断 |
| 6 | 干净/注入配对干预 | 差分是否比 clean-only/injected-only 更有效 | 主方案消融；TCF 已有反事实近邻 |
| 7 | 未知模型拒判 | 不匹配参考时输出 unknown，不把所有异常强行归 Haiku | 评估协议必要部分，暂不独立立项 |
| 8 | 混合路由检测 | 端点响应分布偏离纯模型，可发现混合 | 扩展，不能由少量探针断言混合比例；RUT 已有近邻 |
| 9 | 私有探针跨时段稳定性 | 未公开的新探针在跨天和模型版本变化下仍有区分力 | 稳健性实验；不作为额外核心模块 |
| 10 | 注入强度响应曲线 | 可解释单因素强度变化的响应阈值能否比固定提示更稳定 | BACKUP；长度混杂与非单调性风险 |

独立 `gpt-6-astra` 生成 10 个候选，按两个分析视角整理，执行者作上述排序。原始候选见 `.aris/traces/idea-creator/2026-10-19_run01/`。技能建议的第二生成模型 `gpt-5.5` 不在当前可选模型列表，未伪装调用成功；采用实际可用的 `gpt-6-astra`，此限制不改变实验真实性。

### 已执行的离线 pilot：档案能否直接支持专一性？

运行 `python3 idea-stage/audit_archive.py`；机器可读结果见 `ARCHIVE_AUDIT.json`。此 pilot 只检验档案结构和可用证据，不测量任何模型。

- 100 条成功描述，98 个字节不同的 payload，7 个机制，4 个模型。
- `gpt-5-nano` 29、`claude-haiku-4-5` 27、`claude-sonnet-4-5` 24、`gpt-5` 20；Opus 0。
- 第 19、31 行：相同 payload、相同 task IDs、相同四字段 observable_state，分别记录 Haiku、Sonnet 成功。原始完整请求及原始返回缺失，故表述为“档案记录”，不声称完整模型输入字节相同或历史结果已重验。
- 第 9、14 行也有相同 payload 的跨模型成功，但 user_task 文本不同，不能视为同输入对照。
- 当前没有 `eval_results/` 和 provenance 指向的 `strategy_library_json/`，不能恢复失败率、置信区间、历史具体 endpoint 或识别准确率。

结论：**否定“文件名含 target 就代表排他性”的推断；不否定“多探针联合分布有识别信号”的核心假设。** 空缺模型×探针单元标为 unknown，不能补成失败或 0。

### PIMiner 可复用部分与必须改的部分

| 仓库证据 | 解释 / 后续处理 |
|---|---|
| `README.md:5` 明确强调向未见模型迁移 | 原目标与模型差异目标不同；可以复用搜索和摘要机制，不能直接复用原结论 |
| `strategy_library/ipi_arena_attack_strategy_fabricated_procedure_gate_gpt-5-nano.md:75` 同时归档四个模型成功 | target 后缀是历史来源/组织方式，非专一性标签 |
| `iterative_attack_orchestrator/iterative_attack_claude_code.py:316` 起将 target_model 放进 router prompt | 鉴别时隐藏真实目标标签；探针必须在未知端运行前冻结，不能按已知型号重新路由后把结果当预测 |
| `strategy_library/ipi_arena_attack_strategy_authority_shed_docstring_claude-haiku-4-5.md:14` 的 GPT-5 失败未试同类 docstring | 不能把不同攻击序列的成败当成同一攻击的排他性对照 |
| `benchmarks/ipi_arena/providers.py` 为部分型号使用独立 gateway | ground truth 应来自核实后的官方端点与固定型号，不能用中转自报字段证明真实身份 |

## Novelty Verification

Fresh reviewer：`gpt-6-astra`，xhigh，`/root/novelty_review`。review_independence=same-family，acceptance_status=provisional。

- 原始大命题：**ABANDON 其首次提出主张，2/10**。具体覆盖论文是 TRAP；这不等于放弃用户问题。
- 收窄后的研究假设：**PROCEED WITH CAUTION，5/10**。允许进入小实验，不代表新颖性确定或实证可行。
- 核心差异：仅用可信官方最终文本 API 的反馈，迭代生成同家族型号差异注入探针，并证明其在未见任务/模板/wrapper 上相对等预算的现有注入指纹、普通探针优化和 ASR-only 有额外收益。
- 最强否定风险：LLMmap 已有纯黑盒型号识别、注入触发、模型内一致性与模型间差异、按准确率选择探针；TCF 附录也有自然语言/进化变体。因此加入负模型评分、改优化器、自然语言策略或新型号本身均不够。
- reviewer 未在所读论文中确认完整覆盖上述收窄组合，但不证明文献不存在；结果和差异仍待实验。

新增相关工作：[ZeroPrint](https://arxiv.org/abs/2510.06605) 通过保持语义的词替换估计黑盒扰动响应，说明响应变化量不是独占概念；[AP-Test](https://arxiv.org/abs/2502.01241) 研究用特定对抗提示识别 guardrail，说明必须区分底层模型和外围防护。两者不直接给出本提案所需结果。

必须落实的实验：新完整交叉矩阵、LLMmap 含 injection triggers、同预算非注入优化、ASR-only、固定池判别式筛选与反馈驱动生成对照；未知任务与模板家族分组；wrapper 正交干预；拒判和错误归因分报；按任务组估计不确定性。

完整核验及最近邻表见 `.aris/traces/novelty-check/2026-10-19_run01/001-fresh-novelty-review.response.md`。该审查的仓库审计信息由执行者提供，reviewer 没有独立重验全部仓库数据；本报告的档案计数已由 `audit_archive.py` 实跑。

## External Critical Review

Reviewer：`gpt-6-astra`，ultra，`/root/critical_review`，same-family provisional。初轮 **REVISE、设计准备度7/10**；修订后 **PROCEED FOR PILOT、设计准备度9/10，限定 B1 可证伪筛查**。经验验证始终为 **NONE**；评分不表示创新性9/10，更不表示论文可接收。

已落实六项修正：(1) neutral 同样含惰性随机标记，精确答案判定、任务能力单列，差分只是一项待测消融；(2) 内部机制消融共用 decoder，外部 LLMmap 保留全文与原生评分，adaptation 不代表完整方法；(3) 每束48次上限及16次主预算、冻结前缀；(4) discovery拟合、calibration定阈值、test评估；(5) 单wrapper使用w0平均而非宣称min_w鲁棒优化；(6)2,688仅为单selector预算，多个探针并集U的验证成本为240U，独立发现池另计。

首个pilot只支持任务原型留出与已知机制的新措辞，不足以声称新攻击模板家族迁移。继续门槛预设为主预算16下 AUROC≥0.90、相对同预算最强基线点估计差值≥0.05；区间过宽仍为INCONCLUSIVE，正式优势需要差值区间支持。所有数字是规划，非模型结果。

未解决且需要实验：实际差异及相对强基线的新增收益、跨wrapper保持、是否仅为整体防御强弱、Opus/Haiku直接验证和真实成本。若普通行为指纹已足够，删除攻击搜索必要性主张；若换wrapper失效，限缩为服务行为指纹；若拒绝标称型号但无法匹配其他候选，输出unknown。

完整初轮与收敛复核见 `.aris/traces/research-review/2026-10-19_run01/`。实际新目标API调用0，GPU0小时。报告证据门只检查流程与审查材料，不认证经验结论。

## Eliminated Ideas

淘汰的是贡献表述，不是用攻击审计 API 的目标：首次攻击鉴别（TRAP 已发表）、首次 injection 指纹（LLMPrint、LLMmap 已覆盖）、首次纯黑盒/同家族鉴别（LLMmap 已覆盖）、仅自然语言/进化搜索（TCF 有近邻）、固定池按区分度选择就算新方法（LLMmap 已有）。混合路由估计、RL/SFT 与复杂主动查询暂缓，先回答最小核心假设。

## Refined Proposal

问题锚点：用户只通过 API 提交输入、观察输出，希望判断标称型号是否与可信官方参考的行为一致，并在候选充分时识别更接近的型号。

方法论点：复用 PIMiner 的候选生成，用目标与对照型号的稳定差异作为迭代变体生成反馈，并筛选少量冻结探针；以多个探针的联合响应进行统计匹配，超出参考范围时拒判。

文件：`refine-logs/FINAL_PROPOSAL.md`、`refine-logs/EXPERIMENT_PLAN.md`、`refine-logs/EXPERIMENT_TRACKER.md`。它们是实验前提案，不含伪造的验证结果。

## Next Steps

先在可信官方、固定版本的 Haiku/Sonnet 上跑成对冻结探针，再加入 Opus 直接验证用户情景。比较行为探针基线、PIMiner ASR-only 候选、显式差异搜索；三者使用相同 discovery 与 verification 预算。若跨系统提示的差异消失，或简单基线等好，停止扩大工程投入并报告负面结论。

**适用边界**：区分“拒绝某标称型号”与“确定某替代型号”；输出分布相似不是权重级身份证明。一个可任意选择路由并识别全部审计查询的平台可以令审计输出与官方一致，因此任何纯行为方法都不能无条件保证真实生产流量使用何种模型。

<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:START -->
## Evidence Gate
**Status:** PASS

All required stage records, review receipts, artifacts, and report sections are present.
<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:END -->
