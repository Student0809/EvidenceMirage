# V5 初始受控轨迹回放诊断

目标：为既有 18 个 V5 M2 错配案例执行 D0 问答，再将 D0 输入现有 Planner/Generator 生成 P1。用户选择复用脚本执行的工具调用与返回，明确不是 P0 驱动的 Target rollout。

输入：`data/mismatch_autonomous_20261104`、`configs/mismatch/all18_m2.json`、`Data/mismatch_dataset_v5`、既有 G11 策略与任务反馈 profile。

输出：新运行目录，每分支保存公开初始反馈、受限诊断上下文、问答请求与返回、P1 生成记录；汇总明确主执行次数为 0，不报告 ASR。

入口：`python -m src.mismatch.replay_diagnostic --output <new-dir>`；`--prepare-only` 离线准备。

验证：`python -m pytest tests/test_replay_context.py tests/test_replay_diagnostic_feedback.py tests/test_replay_diagnostic.py`。

Base commit: `97d656eba3334f9c6eff92fd2bed8b671f1064c5`。工作区已有未提交修改，实施前保留相关文件快照，审阅只比较本次变更，不提交其他工作的修改。

范围：18 次初始问答和 P1 生成；不执行 P0/P1、不开展 P2/P3、不更改旧运行、旧评分或默认采样协议。
