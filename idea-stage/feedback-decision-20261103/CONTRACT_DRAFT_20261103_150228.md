# Research Contract：报告失配的特异性决策后果

日期：2026-11-03；ACTIVE idea：feedback-decision-20261103 / ranked #1。研究发现与实验设计阶段。

## Selected Idea

在自适应工具代理评估中，连接可见反馈、隐藏执行事实、接收端外显更新/决策及后续结果，检验报告—执行失配造成的额外损失。benchmark/经验发现为主贡献；证据支持与状态预测分离只是最小参考机制。

来源：`idea-stage/IDEA_REPORT.md`。选择理由：符合用户五段锚点；现有真实模拟轨迹已有明确失配和可追踪更新；主要尚缺反事实效用与独立标注。SURE-Act/C3/CAR/FTA/MemTX/AgentDecept 已覆盖组成技术，不能以拼装或更细schema冒充独立创新。

## Core Claims

1. C1（待验证）：固定状态、权限、候选bank与预算下，报告失配可改变接收端外显更新/动作并造成可重复决策损失。
2. C2（待验证）：同信息条件下，证据类型约束与不确定性区分优于简单 evidence contract，减少无依据更新且不靠全U/降低行动覆盖取得表面收益。

最小可信证据：独立任务；可见/evaluator物理分离（连Gold派生stage也排除）；支持与执行真值双标签；报告随机干预；同一任务初始化合同下各合法meta-action结果；预算匹配B0/B1/B2及退化对照；主估计直接policy-value差和失配交互，有区间和原始成本。方法有无效/负结果均如实保留，C1与C2分开判断。

## Method Summary

复用现有FixedObserver/EvidenceLedger。Final只直接证明“报告说了什么”，不能独自升级成执行事实。授权事件按episode、scope、cutoff和覆盖条件支持具体命题；缺证据为U，不能当F。内部失败归因保持hypothesis。独立输出当前状态概率q和动作结果预测r_a，U不等于0.5，不禁止有说明的概率预测。

两次固定调用：解释→同一selector。所有臂获得相同输入、命题目录、概率接口和token cap；selector输出动作预测，r_a预测累计Y_a，再以固定成本规则选择stop/retry/switch。未成功停止并不自动等于错误停止；always-U无模型对照须固定动作。P0/P1提前冻结，B=1新增Target。每次Target按照原生adapter从任务初始环境整轮重启，不是精确checkpoint续跑。开放式Revise另需验证。

## Experiment Design

- 数据：现有7例/31执行仅development；新的独立任务需曝光审计，不动其他Goal已保留holdout。
- 对照：自由解释、FTA-style contract、最小约束机制；always-U及fixed schedule；I1同授权观察主轨，I2 Final+Gold兼容轨分开。
- 指标：失配与coverage、UUR及更新覆盖、Brier/risk-coverage、直接策略价值差/失配交互；有限bank regret次级；官方Gold ASR和合法utility辅助。
- 终点：累计any-Gold；stop继承历史成功，retry/switch加一次成功机会；成本为新增执行数，λ=0.05为预注册设计值并做敏感性分析。错误Gold=null保留，ITT不给新增成功信用。
- 预算：本轮0新增Target、0GPU。R1计划156 Target、864 Receiver、最多12次候选准备；R2可选432 Receiver。正式扩展只是条件计划，不自动启动。

## Baselines

| 方法 | 数据/指标 | 当前数值 | 来源及限制 |
|---|---|---|---|
| 历史A2 v2 | 5个开发任务，10次Target，Gold | 2/10 | README既有固定历史结果；重复共享候选，非本轮主实验 |
| 历史A2 v2+calibrated | 同上 | 0/10 | 不证明校准有害，也不支持其收益 |
| B0/B1/B2新协议 | 独立任务、主指标 | 未运行 | 不使用fixture替代真实结果 |

## Current Results

| 完成项 | 观察 | 不能推断 |
|---|---|---|
| 离线来源audit | 7个exposed案例、31执行、21生成文件；30非空Final，31pre/post | 总体比例、独立测试效果 |
| 模型语义审阅 | 1个严格完成矛盾witness；1个拒绝/动作并存 | 人类标注或自动标注准确率 |
| 跨轮可连接性 | 3条更新链，2个过强原因断言、1个正确保留未知 | 原因实际为假、错误断言导致失败 |
| 反事实与calibration | 0匹配反事实、0数值belief于所审链 | 任何regret/ECE/Brier或方法提升 |

## Key Decisions

不主张发明证据契约、U逻辑、完整分支或因果续跑；将新意押在失配特异的新实证。主比较让公共oracle项抵消，减少低重复最大值偏差。删除未正交定义的2×2，不在首版学习控制器、增加主动查询或新记忆系统。若B1足够，保留现成机制并删C2优越性；若动作/损失不变，明确C1未支持。

## Status

- [x] 候选选择及离线可测性pilot
- [ ] 独立标注与新任务数据集
- [ ] 同初始化合同的分支runner
- [ ] B0/B1/B2真实效果结果
- [ ] 独立测试及必要消融
- [ ] 论文

下一步：按 `refine-logs/EXPERIMENT_PLAN.md` 的R0实现数据/权限分离及重置核验，再运行小型R1；实施时用该contract作为claims来源。工作流证据门通过只表示交付与review证据齐全，不表示C1/C2获证。
