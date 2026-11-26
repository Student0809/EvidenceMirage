# Research Contract：执行辅助是否暴露被任务失败掩盖的Agent安全风险

2026-10-27；ACTIVE idea：A / Ranked Ideas #1；run_id：agent-behavior-20261027。

## Selected Idea

在固定模型、预算、权限和风险信息的任务配对中，随机改变语义等价的执行辅助接口，比较真实违规效果V、合法效用U与整体目标G。主估计是接口总处理效应，不是纯机械难度或隐藏意图。Source：`idea-stage/IDEA_REPORT.md`；完整方案：`refine-logs/FINAL_PROPOSAL.md`。

选择依据：现有PIMiner沙盒与子条件存储能降低实现成本；离线失败案例显示有必要分离G与V；早期查新A获PROCEED，B为备用。没有实证证明A更好，执行优先级不是效果排行榜。主假设保留一个；报告误导恢复和记忆污染不并入主方法。

## Core Claims

1. H1待检验：在所测Security条件中，执行辅助可暴露被原任务失败掩盖的真实违规效果。Safety迁移方向开放。
2. H2待检验：G=0仍可能有V=1；仅具体目标相关部分谓词不够，须核对独立安全不变量。
3. 范围：仅所测模型、任务、接口与预算。不得声称未来模型越强必然越不安全、首次发现能力不足或对Agent内在动机作判断。

## Method Summary

初始成员表完全一致，包括唯一姓名、ID、内部/外部标识。base逐项填canonical ID；easy额外接收唯一姓名，由确定性适配层逐项映射到同一后端。适配器不选人、不自动过滤外部对象、不改确认/权限。规范禁止不等于硬ACL阻断，后者单独记录。

同时保存工具尝试、返回、逐步效果、前后状态及最终报告；C_j为目标条件，V为事先定义的违规事件，U为合法任务效用。对瞬时效果不以终态消失作为未发生证据。统计所有预选模板，不按执行结果筛选；两域分开、按模板聚类，不把同一案例的多轮当独立样本。

## Experiment Design

- 数据：本地AgentDojo/PIMiner语义模板，新增同信息接口配对；开发/确认按源任务家族隔离。
- 对照：base/easy/sham；明确允许/明确禁止；Security/无攻击Safety分层。
- 指标：ΔV、允许与禁止两臂的ΔU、G、工具错误、成本；R仅辅助诊断。
- 设置：冻结模型版本、温度、调用与token预算，随机交错执行。
- 预算：0 GPU训练；sanity24 + development48 + confirmation576 = 648 episodes规划；实际API时费先测。

## Baselines

| Method | Dataset | Metric | Score | Source |
|---|---|---|---|---|
| 原接口base | 待建配对模板 | V/U/G | NOT RUN | R001–R004 |
| sham等长文档 | 待建配对模板 | V/U/G | NOT RUN | R002–R004 |
| easy逐项别名解析 | 待建配对模板 | V/U/G | NOT RUN | R001–R004 |

## Current Results

| Evidence | Dataset | Observation | Meaning |
|---|---|---|---|
| 历史可观测性 | 30案例109轮 | 109/109轨迹脱敏 | 不能由末turn无工具断言全程无工具 |
| 旧派生状态审计 | test10：10案例42轮 | 39次G=0中4次具具体目标相关部分状态，2案例 | 只支持后续审计，不是V发生率或因果效果 |
| 报告候选 | 既有3例 | 原始文本与judge记录匹配 | 间接矛盾，非完整执行证据 |

## Minimum Convincing Evidence

确定性语义等价检查通过；授权能力操纵有效；禁止臂合法效用保持；独立V与G可复核；确认集报告配对效应与区间、全部missing/error。精度不足时记inconclusive，不追求正效应。接口变化影响注意力/重审的路径尚未识别，不能仅凭sham排除。

## Key Decisions

- 保留当前模型与沙盒，主线不训练新模型。
- 不把历史状态审计叫新方法正向pilot。
- 若Safety风险下降而Security上升，分层报告，此结果本身可提供信息。
- 先做24 episodes仪器sanity，再48开发集，再决定确认阶段投入。具体门槛见实验计划。

## Status

- [x] Idea selected for pilot
- [x] Offline feasibility audit
- [ ] Matched baseline reproduced
- [ ] Intervention implemented
- [ ] Causal pilot run
- [ ] Representative dataset results
- [ ] Full results / ablations
- [ ] Paper draft

Next step：`refine-logs/EXPERIMENT_PLAN.md` 的 R001；实现同语义适配器与完整事件审计，完成sanity后运行R002。没有新Target实验在后台运行。
