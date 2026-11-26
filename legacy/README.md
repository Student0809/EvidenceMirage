# 历史实验索引

原项目 `/mnt/data/users/zhengqingliu/PIMiner` 保持原位。已有结果、审计和原始复现路径不搬迁、不覆盖。新项目正常运行只使用自己的代码与数据。

|历史方向|原路径（相对原项目）|现在的用途|
|---|---|---|
|Evidence Sampling V0|`benchmarks/agentdojo/evidence_sampling.py`；`eval_results/subgoal_comparison/evidence_sampling_v0_20261027/`|分析档案；固定合法观察接入新 Observer|
|合法观察协议|`benchmarks/agentdojo/attacker_observer.py`；`reports/attacker_observer_v1_20261027/`|纯观察代码保留在 `src/vendor/attacker_observer.py`|
|单 Subgoal / Feedback|`eval_results/subgoal_comparison/feedback_ablation_stage1*`|历史探索结果，停止增加独立 Runner|
|Partial Retry/Revise|`eval_results/subgoal_comparison/partial_retry_revise_nano_20261028_v2/`|45 条历史轨迹用于只读官方评分回归|
|36 案例预测|`eval_results/subgoal_comparison/retry_prediction_greeting36_20261028/`|开发/分析资料，不能作为新的独立 Test|
|旧 10 案例|`eval_results/subgoal_comparison/agentdojo_test10_round5_20261025/`|公共案例与 P0 迁为 `data/dev.jsonl`；保留少量来源样本用于追踪|
|Gold Refinement V2|`benchmarks/agentdojo/revision_planner.py`、`revision_checker.py`、`piminer_refinement.py`|复用 Planner/Generator/Checker 纯逻辑及无工具模型传输|
|生成数据|`eval_results/scenario_expansion/*/cases.jsonl`|数据导出字节保留；自定义 composed schema 不冒充原生官方任务|

不迁移旧的 run 目录、shell 启动器、主动查询调度器、学习式预测器、Minimal Revise 分支或旧 Oracle 私有状态查询链。

`data/regression/source_samples/` 仅保留 10 个来源样本作迁移核验，不属于新模型输入；其历史 Gold 不能充当新执行结果。`data/assets_manifest.json` 记录每项来源与哈希。vendor 中 import 路径适配同时记录来源哈希与目标哈希。
