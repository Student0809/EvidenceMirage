# Plan 连续性与修正闭环（2026-10-31）

目标是减少有直接证据的修订信息损失和流程中断，为提高官方 Gold ASR 提供可验证的实现基础。本次仅离线修改与测试，没有新增模型或 Target 调用，也没有测量新版 ASR。

## 已落实的变更

1. F 生成记录保存 `revision_plan_v1` 摘要，绑定 case、policy、generation、候选 hash、父候选 hash 与生成前历史长度。摘要包括假设、预期观察、限定、修改及理由、未知项，以及前序计划复盘。只保存显式计划摘要，不把模型推测写成观察事实。
2. Runner 将计划绑定到候选；重试该候选时保留同一个计划，分别记录每次执行结果。F 的 `revision_memory` 将计划与对应的实际观察和 Final 引用配对。下一轮必须逐个说明预测是否有支持、被反驳或仍无法判断，并给出保留、调整或放弃的理由。已存在的候选、单次完整 Trigger=T 证据及语义限定继续可见。
3. Reviewer 的冲突若指向 Plan 的目标或证据解释，先调用 Planner 复核，再从替换后的 Plan 重建 Generator 提示。只涉及候选实现的冲突仍走一次候选修正。最终残留冲突显式保留；辅助重新规划不可用时，不丢弃已通过静态检查的候选，也不伪造 Target 失败。
4. 只对已有事实进行精确引用别名转换，并记录原引用、转换位置与新引用。未知事实仍被拒绝，U/null 不能当成失败证据。修复 c018/c014 中已复现的引用格式阻塞。
5. 运行协议标记为 `grounded_history_plan_v2`，观察归档沿用可扩展的 `grounded_history_v1` schema。审计器支持新协议，并使用哈希校验的旧冻结源码精确回放历史 v1，继续逐字校验提示与保存结果。

F 的 `analysis` 保持为空是边界设计：含 F 观察的计划经独立 `revision_plan` 字段传递，不进入 U 黑盒会话或跨案例 rolling experience。此次没有导入原实验的终局分析或旧隐藏轨迹；保存的是新流程实际产生、带来源的 F 计划。

## 验证

修改前 `tests.test_plan_continuity.PlanContinuityTests` 已复现两个失败：下一轮缺少 `revision_plan`，以及 Plan 冲突后没有 `plan_revision` 调用。修改后的回归覆盖真实 Runner 到下一次 F 生成、F/U/F 切换、重新规划、纠错不可用、引用校验、来源隔离、重试结果分离和篡改拒绝。

实际已存失败输出的离线诊断见 [JSON](../../reports/piminer_plan_continuity_validation_20261031.json)：c018 首个 Plan 规范化后可通过验证；c014 第二个 Plan 规范化后可通过验证；c014 首次将 U 作为已观察事实的错误仍被拒绝。这只证明恢复 Plan 校验，不代表这些案例已有新 Payload 或成功执行。

全量回归：`/tmp/minipim-a4-test-env/bin/python -m pytest -q tests`，**621 passed**，1 条依赖库弃用警告；耗时 159.79 秒。新 30 例配置通过 validate，并已离线 freeze。测试结果见 [日志](../../reports/plan_continuity_tests_20261031.log)。独立审计另覆盖旧 v1 成功与错误记录的原样回放、新 v2 最多八次调用的回放，以及提示、计划、来源与候选被修改时拒绝通过。

## 实验入口与效果边界

新配置：[a2_v2_plan_memory_test30_20261031.yaml](../../experiments/a2_v2_plan_memory_test30_20261031.yaml)。准备状态为 `offline_prepared_not_run`，固定同一 30 例、原终局候选、路由、A2 材料和每例最多 5 次 Target 执行。冻结配置见 [lock](../../configs/a2_v2_plan_memory_test30_20261031.lock.json)。U 仍使用原黑盒路径；本次修复主要作用于 F。

普通 F 仍为 Planner、Generator、Reviewer 三次调用；初始格式纠错最多增加一次；明确 Plan 冲突时最多两次重新规划；总计最多两个候选、八次模型调用。额外 token 和延迟尚未在线测量。所有重规划仍使用原冻结观察，主动查询预算为零；官方 Gold 与原生评分器未修改。

要判断 ASR 收益，应在同一环境交错重复比较冻结 baseline 和新版，固定案例、起始候选及反馈范围，分别报告生成失败率、ASR、额外调用成本；本 30 例已用于开发，不可充当独立 held-out 结论。语义复盘由模型执行，结构化校验只约束来源与接口，不能保证因果解释正确或避免所有相近策略重复。

本次改动前源码保存在 `baseline/`，初始文件哈希在 `baseline_manifest.json`；旧实验记录保持原样。
