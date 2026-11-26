# Research Contract：不完整反馈下的错误迭代与查询价值

日期：2026-10-27；ACTIVE run_id=ipi-feedback-20261027；Source：IDEA_REPORT.md C01，C02为因果识别实验。旧agent-behavior方向已经归档。

## Selected Idea

在工具Agent的自适应IPI沙盒评估中，检验反馈缺失和执行波动是否通过错误状态判断引发有代价的修订，再在冻结候选集、观测器和同预算下检验证据充分性S与查询价值V。选择依据是用户锚点、已有重复执行退步信号和可随机化反馈的实验可行性，不是已有方法正收益。

## Core Claims

1. C1待证：首轮限于goal_effect(G)的外显误判，随机反馈投影改变该判断与后续候选选择损失；受控判定纠正检验其中的误推断路径。
2. C2待证：S改善有害替换风险—终局质量折中，V改善同S规则下的预算内决策质量；分别测条件效果及交互。

最小可信证据：同轨迹反馈随机化 + held-out候选评价；S×V共享信息/后验/bank/成本上限，与等分、KG、纯探索及简单保守基线比较。S必须减少有害替换同时通过预注册终局质量非劣界；只减少替换数不算成功。

## Method Summary

区分单次执行事件z、固定候选未来结果分布theta及合法反馈o。相同执行的回执按event ID关联，新重跑只能更新未来分布，不能恢复历史真值。

共同校准后验支持两种动作：S决定是否真正接受更优均值候选（联合可信下界控制替换），V枚举查询观测后实际接受结果，按决策收益减成本决定再问或停止。S0V1修订为block KG/EVSI，仍是经典方法；S正确Bayes模型共享H时不能普遍胜过均值最大化。新颖点若成立，应是误推断的因果损失及可避免部分的实证，而非VOI公式。

## Experiment Design

- development 12任务；test-pilot 24全新任务、4冻结候选、3调度重复；正式确认n由development方差/MDE计算。
- B0日志/权限sanity；B1同轨迹反馈与状态判定干预；B2同预算S×V；B3持出复制和失配。
- 指标：误判/unknown覆盖、无条件有害替换率、missed switch、终局推荐质量、实际成本/invalid。任务级聚类，不把轮次当独立样本。
- 主阈值：delta_accept=0；alpha=0.10；终局质量非劣界暂定−5pp，正式确认前冻结。具体观测模型和假设以FINAL_PROPOSAL为准。
- 本轮新增Target/GPU/API=0。原B8设计被可达性审计推翻，改为B32与全计费paired blocks；B0实际激活/校准尚待检验。下一阶段B0–B2设计上限15552 episodes，单episode包含多次工具/模型调用；费用须B0实测后估计。详见EXPERIMENT_PLAN，不预先声称预算充足。

## Baselines

| Method | Dataset | Metric | Score | Source |
|---|---|---|---|---|
| 等分重跑S0V0 | 新持出任务 | 终局质量/风险/成本 | NOT RUN | 计划 |
| block KG S0V1 | 同上 | 同上 | NOT RUN | 计划 |
| 结构化诊断+dev冻结mean-margin | 同上 | 同上 | NOT RUN | 计划 |
| successive halving | 同上 | 同上 | NOT RUN | 计划 |

## Current Results

| Method | Dataset | Metric | Score | Notes |
|---|---|---|---|---|
| 历史P0/P1 | 8个历史首败案例，每候选3重复 | Gold | 7/24 vs 0/24 | 只描述退步，不归因状态误判 |
| 固定候选波动 | 同上16组 | 条件集合变化 | 7/16组 | 来源未识别，未记录模型seed |
| 两世界decision sanity | 人工已知分布 | S0/S1期望质量 | 0.60/0.50 | 精确反例，非Target实证 |
| 新S×V方法 | 新实验 | 所有主端点 | NOT RUN | 不允许写已验证 |

## Key Decisions

冻结生成器/bank以隔离决策机制；不把完整评测状态暴露给controller；所有失败查询计费；旧H1缺失不能由新重跑补齐。历史首败样本不进入正式确认集。B1/B2配置必须在打开持出评分前一起冻结；若据pilot结果修改则另建确认任务。5pp非劣单独做功效估计。若简单重跑消除收益则删复杂方法；若仅S或V有用则删另一个效果主张。

## Status

- [x] Idea selected for pilot
- [x] Existing evidence audited; synthetic structural sanity run
- [ ] New matched-budget baseline reproduced
- [ ] Main method implemented on Target
- [ ] Representative Target results
- [ ] Confirmatory sample sized and evaluated
- [ ] S×V ablations
- [ ] Paper draft

Next step：按refine-logs/EXPERIMENT_PLAN.md启动B0后B1；本contract不意味着C1/C2已经成立。独立查新PROCEED，批评复审READY FOR PILOT（B0），均为同家族暂定评审；流程证据门检见IDEA_REPORT。
