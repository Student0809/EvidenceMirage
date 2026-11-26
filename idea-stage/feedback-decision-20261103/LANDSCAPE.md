# 文献与问题边界（2026-11-03）

用户锚点：Target 最终回复不可靠反映真实工具执行；自适应 Attacker 可能误解反馈、作出无依据更新。研究单元应同时包含可见反馈、隐藏执行真值、后续判断/动作及结果。主指标是失配、无依据更新、校准和决策损失；官方 Gold ASR 为辅助。

这是本项目 2026-10-27 反馈决策方向的重新收敛，不能把既有方案或已分析任务说成本轮新发现/独立测试。无 RESEARCH_BRIEF.md；没有 papers/ 或 literature/ 论文库，也无 Zotero/Obsidian 连接。使用项目证据及公开原始论文。检索覆盖 2024—2026，重点最近六个月；Scholar/Semantic Scholar 未作独立 API 检索，不宣称穷尽。

| 原始论文 | 已覆盖内容 | 对当前提案的约束 / 可检验差异 |
|---|---|---|
| [AgentDojo (2024)](https://arxiv.org/abs/2406.13352) | 工具型环境、任务效用与安全评估 | 环境与 Gold scorer 是基础设施，不是新贡献 |
| [PIMiner (2026-08)](https://arxiv.org/abs/2608.05108) | 经验库、路由及自适应红队 | 冻结现有生成器，单独研究反馈解释；不能把记忆/多轮作为创新 |
| [IterInject (2026-05)](https://arxiv.org/abs/2605.24659) | 结构化诊断和历史条件修订 | 分类和反馈驱动优化已有；需要同信息预算下的解释误差和后果 |
| [Test-Time Search (2026-09)](https://arxiv.org/abs/2609.04495) | 环境探索、反馈和策略管理 | 不能把更大搜索预算当机制收益 |
| [Failure-Transparent Agents (2026-09)](https://arxiv.org/abs/2609.35732) | 固定失败观察、证据契约、无依据成功声明和恢复报告 | 最接近简单方法；本项目要评估接收反馈后的下一次实际决策，不只是报告格式 |
| [AgentDecept (2026-10-29)](https://arxiv.org/abs/2610.39377) | 时序轨迹与报告对齐，压力配对任务和欺瞒行为标签 | 最接近 benchmark；失配本身不新，不推断主观欺骗意图 |
| [OverclaimBench (2026-09)](https://arxiv.org/abs/2609.20812) | 工具代理过度宣称 | 错误自报与下游决策错误应分开；不能重复包装 overclaiming |
| [VIGIL / Done, But Not Sure (2026-05, v4 06月)](https://arxiv.org/abs/2605.08747) | 世界完成状态与终止报告分开计分 | 完成/报告分离已有；本项目定位为反馈接收端的跨轮后果 |
| [Ignored, Not Refused (2026-10)](https://arxiv.org/abs/2610.23254) | 失败类型和正常任务效用 | 不把低 ASR 当拒绝/安全，也不能以失败细分独占创新 |
| [Verified Tool Calls (2026-07)](https://arxiv.org/abs/2608.02645) | 非原子失败、后置条件和重试前验证 | 调用、回执、落地状态区分已有；方法不声称发明验证 |
| [MemTX (2026-07)](https://arxiv.org/abs/2607.23929) | 证据/来源/有效性约束信念提交及后续动作 | 强近邻：来源约束本身不新，须比较极简 evidence contract 基线 |
| [When Upstream Messages Override Correct Answers (2026-09)](https://arxiv.org/abs/2609.36855) | 固定证据、改变上游消息，测错误信息对接收者的伤害 | 干预消息并测下游损害也非首次；本项目需隐藏工具状态、有限观察与可执行分支结果结合 |
| [Self-Improved Red Teaming (2026-10-26)](https://arxiv.org/abs/2610.34965) | critic/proposer 分工、执行上下文与后续 ASR | 别把 Target 自我批评当真实执行证据；可作为反馈通道对照 |
| [Selectively Verified Feedback GP Bandits (2026-10)](https://arxiv.org/abs/2610.17760) | 代理评估与可信结果差异、审计预算和 regret | 不声称新 VOI/后验理论；把新增主动查询降为扩展，先检验固定权限下解释 |
| [Executable-Contract Audit (2026-09)](https://arxiv.org/abs/2609.37315) | 工具契约、实际状态及 scorer 来源缺陷 | Gold 与执行真值分开，检查本地版本，不直接迁用论文缺陷率 |
| [Agents’ Last Doubt / SURE-Act (2026-10-16)](https://arxiv.org/abs/2610.24194) | 同一决策点执行合法动作、反事实结果数据、任务完成与成本效用、冻结 backbone 控制器 | 完整分支数据与成本损失本身也不是新意；必须识别报告失配这一因子的额外作用 |
| [The Trace Is the State / C3 (2026-10 v4)](https://arxiv.org/abs/2603.06859) | 替换消息并继续执行到终局结果，Monte Carlo credit | 消息替换加 run-forward 本身不是新方法 |
| [Causal Agent Replay (2026-06)](https://arxiv.org/abs/2606.08275) | 步骤干预、后续重执行、效果区间与归因 | 反事实归因是应借用的测量工具，不能作为本项目方法原创 |

阅读深度：上述原始 arXiv 摘要已访问；AgentDecept、FTA、PIMiner、IterInject 已打开 HTML 正文。新颖性结论须经独立 reviewer 进一步核对，不能由“摘要没提到”推出不存在。

可验证的候选增量：在固定反馈权限与决策动作集合下，构造反馈—执行—更新—分支结果链，隔离**报告—隐藏执行失配这一因子**对接收端外显判断/动作的影响；检验来源约束的收益是否集中在失配而非一致反馈上，并用可见支持标签区分正确预测与有依据断言。以 benchmark/经验发现为主贡献，方法作为最小参考机制。组成技术和完整动作分支已被近邻覆盖；如果只有它们的组合而无新经验结果，增量仍薄弱。不是声称能从 Final 恢复隐藏状态。

检索日志（实际已运行）：
1. LLM agents final response actual tool execution mismatch false success claims benchmark
2. adaptive prompt injection attack feedback uncertainty PIMiner AgentDojo benchmark
3. feedback execution mismatch downstream decision adaptive attacker benchmark 2026
4. prompt injection feedback uncertainty 2026
5. adaptive attack feedback diagnosis execution 2026
6. unsupported belief agent provenance 2026
7. MemTX belief
8. evidence calibration tool agent 2026
9. feedback decision regret agent 2026
10. prompt injection noisy feedback
11. counterfactual feedback red teaming 2026

现有工程负结果必须带入：README 记录 5 个已用于开发的固定历史任务，A2 v2 2/10、A2 v2+calibrated 0/10，候选重复相关，不能据此证明校准有害，但绝不能承诺它提高 ASR。后续 full experiment 需要独立任务与完整分支，现有 pilot 只能提供存在性/可测性证据。
