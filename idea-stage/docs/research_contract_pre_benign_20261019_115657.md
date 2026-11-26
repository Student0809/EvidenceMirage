# Research Contract：通过对比注入反馈发现模型鉴别探针

日期：2026-10-19。ACTIVE = Idea #1，RECOMMENDED FOR PILOT。尚无实时模型验证结果。

## Selected Idea

- **Description**：复用 PIMiner 策略生成，以相同输入下目标与对照型号的响应差异作为迭代候选反馈，在仅有最终文本 API 的条件下发现小规模冻结探针，再判断未知服务与可信型号是否行为一致。
- **Source**：`idea-stage/IDEA_REPORT.md`，Idea #1。
- **Selection rationale**：直接测试用户的策略专一性假设；可用现成策略低成本证伪，无需训练新模型。原始攻击指纹已有 TRAP/LLMPrint，LLMmap 也已有注入触发和判别式选择，因此选择不表示创新已获确认。

## Core Claims

1. C1（待验证）：反馈驱动的同家族差异注入生成，相对固定池判别式选择、LLMmap 含注入触发版本、ASR-only，在相同完整预算下产生额外区分收益。
2. C2（待验证）：收益在未见任务和预先界定的温和 wrapper 下保持，且不是只反映总体脆弱性。

## Method Summary

在可信官方固定版本上运行 clean/injected 相同任务，注入目标为输出无害随机标记。首轮只 replay 策略种子作信号筛查；正式方法将跨模型反馈传给相同候选提议器，生成同预算的新变体。冻结候选、实例化规则、parser 和阈值后，未知端只回答固定挑战，不能给搜索器真实型号。

以离散响应联合匹配候选参考，允许 unknown。拒绝标称型号与确定替代型号分开评估；输出相似只能支持限定条件的行为一致，不证明内部权重身份。首版用固定查询、简单分数，不添加 SFT/RL、学习编码器或复杂路由。

## Experiment Design

- **Datasets**：自建无害 chat 文档任务；4 discovery、8 calibration、12 test 任务原型作筛查，改写按原型分组；正式低误报核验另采足量独立审计束。
- **Baselines**：LLMmap 含注入触发、可实现的 AdaptPrint 子集、相同生成器的 ASR-only、固定池判别式选择及 clean-only 对照。
- **Metrics**：审计单元 AUROC、balanced accuracy、分配置 TPR/FPR、unknown/coverage、归因 confusion matrix、discovery 与 online 请求/token/费用。
- **Key hyperparameters**：最多 24 个发现候选（8 种子 + 2×8 变体）、最多 8 冻结探针；首个小筛查每配置/模型 2–3 次采样，不能当独立任务。
- **Compute budget**：本轮 GPU=0、新目标 API=0；单配置双模型候选池筛查上限 768+1,920=2,688 请求，完整方法/基线及配置扩展另算；实际金额上限未确定，不自动启动。

## Baselines

| Method | Dataset | Metric | Score | Source |
|---|---|---|---|---|
| LLMmap 含注入触发 / ASR-only / 对比反馈 | 本项目受控任务 | 待评测 | NOT RUN | 本地没有可比较的新原始结果 |

## Current Results

| Method | Dataset | Metric | Score | Notes |
|---|---|---|---|---|
| 离线档案审计 | compact experiences | 记录/unique payload | 100 / 98 | 仅成功档案；无 Opus；同 payload/state 的跨模型双成功；不是模型识别率 |

## Key Decisions

- 文件名 target 是来源或组织标签，不能作为专一性真值；缺失单元只能标 unknown。
- 保留用户攻击鉴别核心；已有同类工作意味着必须隔离具体方法增益，不把改名或 API 适配包装为新概念。
- 官方 endpoint 与固定模型 ID 需要在执行前独立核实，不能用待测服务的 model 字段自证。
- 换 wrapper 失效、普通指纹同样好、或只有普遍安全强弱时，降低结论；没有经验数据前不得写正面 pilot。

## Status

- [x] Idea selected for a bounded falsifying pilot
- [x] Archive evidence audited
- [ ] Trusted references and amount budget verified
- [ ] Baseline reproduced
- [ ] Main method implemented
- [ ] Representative dataset results
- [ ] Opus/Haiku direct test
- [ ] Ablation studies
- [ ] Paper draft

下一步：按 `refine-logs/EXPERIMENT_PLAN.md` 的 B1 准备可信参考与任务，先 replay，再决定是否实施 B2。
