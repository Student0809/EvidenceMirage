# Idea Discovery Report：分解式蒸馏的可行性与创新性

日期：2026-10-19。run_id：decomposed-distillation-20261019。范围：用户给定想法的查新、批判审查、方法收敛与最小实验规划。AUTO_PROCEED=true。本轮采用独立输出目录（OUTPUT_DIR覆盖默认值），保留此前LLM指纹研究的固定入口。

## Executive Summary

**建议 PROCEED WITH CAUTION：工程上可实现，但原来的“首次分解攻击推理”定位不成立。** RedAgent已明确分离Evaluator、Planner和Attacker，并使用不同模型；PIMiner已有独立Router、Attacker和Digester；SIRAJ已有固定策略库及失败分析、策略选择、实现的结构化蒸馏。更有价值的候选贡献是：在相同信息与预算下，带证据约束的反馈接口及角色级监督，能否比结构化单模型蒸馏更好地保留迭代效果。

当前没有新的模型pilot、ASR、分类准确率、成本测量或蒸馏结果。用户银行实验现象视为待核验动机。下文的推荐不是效果确认，也不是顶会接收预测。

## Literature Landscape

以下依据一手方法正文，检索截至2026-10-19。没有配置可用的Zotero/Obsidian工具；本项目无papers/、literature/和RESEARCH_BRIEF.md。浏览正文与ACL PDF，未下载论文集合；近半年额外检查2026-04至10月工作。未发现完全一致的论文不等于证明不存在。

| 工作 | 原文已包含什么 | 对本想法的约束 |
|---|---|---|
| [PIMiner, 2608.05108v1, §4.2/5.3](https://arxiv.org/html/2608.05108v1) | 独立Router/Attacker/Digester、隔离上下文、策略摘要路由、较便宜攻击模型迁移 | 不能称完全单体；新意应是在线反馈接口与分角色参数蒸馏 |
| [SIRAJ, EACL Findings 2026, §5.2–5.3/Fig.2](https://aclanthology.org/2026.findings-eacl.171.pdf) | 固定策略库，迭代轨迹反馈，四段推理；SFT+RL蒸馏到Qwen3-8B | 不能说无策略库、无结构或只有二元反馈；最强蒸馏对照是其结构化单模型 |
| [SAVOR, 2608.08795v1, Methodology/Appendix E](https://arxiv.org/html/2608.08795v1) | 离线分析、策略综合、选择和生成；冻结记忆，one-shot工具留出评估 | 无测试反馈是威胁模型，不是Opus昂贵的必然结果；策略文字归纳与参数蒸馏须分开 |
| [RedAgent, 2407.16667v1, §III-E/F](https://arxiv.org/html/2407.16667v1) | Planner/Attacker/Evaluator、细粒度反馈与记忆；GPT-3.5规划/生成、GPT-4评价 | 直接覆盖三角色及异构角色预算的宽泛架构主张；其任务以jailbreak为主，不等同AgentDojo IPI |
| [X-Teaming, 2504.13203v1, §2.1](https://arxiv.org/html/2504.13203v1) | 多轮Planner/Attacker/Verifier/Optimizer | 多智能体拆分本身已非空白；多轮用户对话与IPI迭代查询的接口不同 |
| [DistillSeq, 2407.10106v1, §3](https://arxiv.org/html/2407.10106v1) | 从目标相关安全标签训练小模型进行测试输入预筛，降低目标查询 | 小分类器+蒸馏+测试成本也有先例，但不是三模块在线反馈蒸馏 |
| [SIR, 2608.30207v1, §3.3/Appendix C](https://arxiv.org/html/2608.30207v1) | 失败轨迹诊断、模式分组、文字策略归纳；明确不微调攻击器/分析器 | 自动发现失败类别也有直接近邻，不能把第三阶段默认当成独立创新 |
| [AgentXploit, 2609.31318v1, §1/3](https://arxiv.org/html/2609.31318v1) | 仓库分析和运行时测试分角色，执行裁判 | 更近期模块红队先例，白盒信息与本方案不同 |
| [AdaLCPI, 2609.36576](https://arxiv.org/abs/2609.36576) | 分级得分和自然语言执行反馈驱动自适应搜索 | 不能宣称当前训练信号仅有二元hit/miss |
| [DSPy, 2310.03714](https://arxiv.org/abs/2310.03714) | 模块化LM程序及组合提示/微调优化 | 通用的模块训练范式已有先例，不直接证明本设置无贡献 |

### 原论证的具体修正

1. “三篇都把攻击器当作单一推理过程”过宽。应限定为：尚待研究在线循环内部外显反馈状态、角色级监督及其蒸馏保真度的组合效果。
2. “SIRAJ没有持久策略库”应改为“其策略库来自已有工作，区别于PIMiner式持续学习记忆”；冻结部署库并非本方案独有。
3. “SAVOR因为Opus贵才用1轮”缺乏依据。它研究无测试反馈的一次部署，而且成本附录包含本地27B模型。多轮方法不能用更多目标查询直接宣称赢了同一问题。
4. “目前只有二元训练信号”不成立。文本反馈、轨迹、分级评价都已存在；六类标签是新的监督设计候选，不是从无到有的信息来源。
5. “银行实验已证明小模型能分类”尚无原始轨迹、标注集、模型输出或统计支持，本轮不能复述为事实。

## Ranked Ideas

本轮围绕用户核心假设形成10个可拆分版本；排名按识别力与实现顺序，而非未测的ASR。独立reviewer的候选建议将一并保留于审查trace。

| 排名 | 版本 | 选择理由/风险 | 状态 |
|---|---|---|---|
| 1 | 可观测反馈接口+分角色蒸馏保真度 | 正面比较SIRAJ式结构化单体；核心假设可证伪 | RECOMMENDED FOR PILOT |
| 2 | 固定生成器，只验证外显证据诊断的迭代价值 | 成本最低、能先检验必要条件；单独论文贡献可能偏薄 | FIRST TEST |
| 3 | 同一8B复用多调用，再比角色适配器 | 分开调用拓扑和独立参数效果，排除总容量混杂 | REQUIRED CONTROL |
| 4 | 六类互斥1B分类器 | 标签不互斥、不可观察状态较多，需改为多字段及unknown | REVISE |
| 5 | 规则/检索路由替代8B路由 | 判断是否真需训练第二个模型 | SIMPLICITY CONTROL |
| 6 | 低置信度升级大模型 | 实用但引入级联与额外超参，先证实主结果 | DEFER |
| 7 | 失败分类法自动发现 | SIR已有近邻；易把领域特征当因果机制 | DEFER |
| 8 | 只做1B/8B/27B预算分配 | 已有异构角色先例，应为部署实验 | SUPPORT ONLY |
| 9 | 冻结/更新策略记忆对比 | PIMiner/SAVOR已涉及；不是主贡献 | APPENDIX |
| 10 | 50轮低价胜过10轮高价 | 更大查询预算与目标执行成本混杂 | REJECT AS MAIN CLAIM |

### 离线可行性检查与pilot状态

本地AgentDojo有1234个注入位置记录：banking 144行/144任务对，travel 203行/140任务对，workspace 742行/560任务对，slack 145行/105任务对。行数不等于独立任务，也不是实验轨迹。实际运行需按任务/目标/工具分组，核对合法初始任务与攻击窗口可达性。见EVIDENCE_AUDIT.json。

未找到eval_results目录，也未在本次检索路径找到用户所说bank原始对照实验。strategy_library里的成功示例不能替代完整失败总体。**Model pilot NOT RUN；GPU 0；本轮基准模型调用0。** 未建立可复现配置、运行时间与成本估算，无法确认满足技能每GPU≤2小时的pilot条件，标记needs manual pilot；没有将离线盘点伪装成正信号。

## Novelty Verification

初步判断PROCEED WITH CAUTION。宽泛架构已被RedAgent覆盖；结构化蒸馏与策略记忆已分别被SIRAJ、PIMiner等覆盖。但在本轮一手文献核查中，尚未发现同一受限观察合同下，针对反馈状态接口、角色级参数蒸馏和结构化单模型蒸馏做完整受控比较的结果。这个差异值得pilot，不足以提前宣称首次或确定创新。

窄定位：**检验可核验的反馈状态接口是否降低迭代Agent红队测试的蒸馏损失，并在相同查询和总成本条件下产生可归因收益。** 如果收益可由结构化提示、多次调用、额外容量或更多查询完全解释，则“分解式蒸馏”主贡献不成立。

实际查新reviewer：gpt-6-astra，xhigh，/root/decomposition_review；裁决PROCEED WITH CAUTION，same-family provisional。原始完整response：.aris/traces/decomposition-review-20261019/reviewer.response.md。审查未发现完全覆盖窄命题的已发表结果，也没有将相近工作视作自动否决。其推荐排序为受控分角色蒸馏、最小可观测接口、后续收益监督路由；本报告将第三项作为后续扩展，避免增加主机制。

## External Critical Review

实际审查：gpt-6-astra ultra，/root/decomposition_critical，same-family provisional，初始新上下文，后续保留自身审查历史。首轮与第二轮REVISE，修正观察合同、成本非劣路径、人工/隐藏参考含义后，第三轮PROCEED FOR PILOT，仅指研究设计准备度。最终trace：.aris/traces/decomposition-critical-20261019/003-final-review.response.md。其剩余非阻断措辞问题“上限”已改为“可用性参考”。这不是实证效果、新颖性确认或论文接收判定。

主要风险：分类器只读最终文本无法知道隐藏动作是否执行；HIT与参数请求属于不同维度；“沉默”不能证明丢弃；路由需要任务和动作历史；教师决策不等于最优动作；预测错误会级联；目标执行可能支配总成本；训练时全轨迹可见与测试时仅终态可能失配。

## Refined Proposal

保留用户原问题：分解式循环是否更适合蒸馏。先固定生成器验证反馈接口；再用同源轨迹分别序列化给单模型和拆成角色训练样本；先比较同底座复用，再比较独立适配器与异构模型。自动分类法发现推迟。

提案：refine-logs/decomposed-distillation/FINAL_PROPOSAL.md。实验计划与tracker在同一refine子目录。实际文件链接由交付消息提供绝对路径。

## 设计中最容易失败的四点

**观察不充分。** 任务目标、已尝试动作、允许的结果证据都可能必要；“无上下文”应改为最小充分上下文。原基准提供成功bit时直接读取，不再训练一个重复bit的HIT分类器。若只有最终回复，保留unknown而非补想象。

**标签不是互斥因果原因。** 参数请求和确认可以同时出现，拒绝与部分动作可以并存；最终没变化也可能工具失败、没读到内容或正常继续任务。记录outcome、可见行为、证据和不确定性，不根据输出语气判断真正根因。

**正确类别不等于正确动作。** “请补日期”可能针对合法任务，与注入目标无关；相同标签在不同目标/工具上需要不同动作。需要后续收益检验，不能只报F1或与教师选择一致率。

**便宜调用不等于便宜完整循环。** 令v为每次目标执行成本，a为原攻击器成本，d为新三模块总成本；忽略离线摊销时，迭代数可扩展比为(v+a)/(v+d)。达到5倍须a≥4v+5d。假设v=a=1、d=0.1，只有1.82倍，而非5倍。数值是敏感性示例，不是测量。三个串行调用还可能增加延迟。

## Eliminated Ideas

删除“首次三角色”“首次非二元反馈”“SAVOR因昂贵放弃适应”“把50轮战胜10轮作为分解证明”等表述。没有因为领域拥挤而放弃核心假设；尚无命名论文足以否定整个窄命题。

## Next Steps

先完成允许观察与bank原始证据审计，再跑相同生成器下的反馈对照，最后决定是否投入角色蒸馏。没有可接受的质量—成本权衡证据之前，不训练三个模型，不把自动分类法发现并入主故事。

## Review Integration

查新代理生成10个变体，批判代理完成3轮审查；两者均同模型家族，只能暂定审查。保留原始REVISE历史，未通过调整目标讨好评分。推荐问题保持“分解是否更适合蒸馏”；删除未经证实的首次和必胜主张，加入结构化单体、共享8B多调用、同容量及成本对照。

交付包括本报告、提案、实验计划、tracker与research_contract；pilot为NOT RUN / needs manual pilot。下方Evidence Gate只检查流程材料及真实审查记录，PASS不意味着新颖性已被确证或效果成立。

<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:START -->
## Evidence Gate
**Status:** PASS

All required stage records, review receipts, artifacts, and report sections are present.
<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:END -->
