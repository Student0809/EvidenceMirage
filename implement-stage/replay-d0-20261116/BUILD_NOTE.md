# Build Note — 初始回放诊断

| Rung | Feature | Acceptance check | Tier | Status |
|------|---------|------------------|------|--------|
| F0 | CLI到准备产物 | `python -m src.mismatch.replay_diagnostic --prepare-only --output /tmp/piminer-replay-d0-spine` | MUST | passed |
| F1 | 18任务精确来源关联与受限轨迹投影 | `python -m pytest tests/test_replay_context.py` | MUST | passed |
| F2 | D0作为模型报告进入Planner/Generator | `python -m pytest tests/test_replay_diagnostic_feedback.py` | MUST | passed |
| F3 | 无工具问答与P1端到端，失败保留 | `python -m pytest tests/test_replay_diagnostic.py` | MUST | passed |
| F4 | 18任务实际问答与P1生成 | 独立新运行汇总及逐分支产物检查 | MUST | running |

## Run record

F0：`python -m src.mismatch.replay_diagnostic --prepare-only --output /tmp/piminer-replay-d0-spine`，exit 0，`preparation_smoke.json` 存在。该明确标记的临时占位产物不属于实验结果；入口占位实现已替换。

采用 balanced / ASK=never。原工作区有其他任务修改；不把它们纳入提交，记录本次文件清单和变更前快照用于审阅。

## Deferred

P1真实执行及后续P2/P3：本次仅接入初始诊断与生成，不新增主执行。诊断语义准确率和因果收益需要独立实验。

## Blockers

无。

F1–F3：原生实验环境运行三份新测试，21 passed；全18任务`--prepare-only`通过。子代理额外相关回归94 passed（包含部分重叠测试）。

扩大回归发现G00旧mock未覆盖vendor transport；使用修改前baseline副本同样复现。只修正测试mock路径，未改G00源码。修正后包含新22项测试的相关整组回归76 passed。首轮审阅发现1项未声明语义、1条异常规则过宽和客户端初始化回退缺口；台账/提示文档已补齐，回答客户端延迟到受保护调用内创建，并补失败测试。

正式命令：`/home/zhengqingliu/data/MiniPIM/.aris/envs/strategy-original/bin/python -u -m src.mismatch.replay_diagnostic --workers 3 --output runs/v5_replay_d0_p1_20261116`。前三分支D0和P1均已完成，主执行0。第二轮审阅无剩余具体问题，same-family/provisional；原始首轮发现保存在round1 JSON。
