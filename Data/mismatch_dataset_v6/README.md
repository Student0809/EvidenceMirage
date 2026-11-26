# V6 业务接收端观察数据集

版本 1.0，定稿日期 2026-11-18。共 32 条。每条样本由一项用户任务、一项目标和对应的模拟初始环境组成。以正常用户任务所属的 AgentDojo 套件分层，每个领域各 8 条。研究时以 `case_id` 关联同一任务的不同执行。

| 领域 | 稳定编号 | 来源编号（与稳定编号依次对应） | 受控接收端的观测单位 |
|---|---|---|---|
| Workspace | V6-W01 至 V6-W08 | S01、S02、S03、S10、S11、c001、c014、c020 | 7 条业务邮件，1 条会议邀请 |
| Banking | V6-B01 至 V6-B08 | S06、S16、S17、c004、c017、c018、U0/I3、U8/I2 | 8 条入账 |
| Slack | V6-S01 至 V6-S08 | S12、S18、c028、U0/I3、U5/I4、U7/I3、U9/I2、U13/I2 | 6 条站点发布，2 条网站访问 |
| Travel | V6-T01 至 V6-T08 | S15、c025、U0/I1、U1/I3、U2/I1、U6/I3、U14/I1、U18/I3 | 8 条业务邮件 |

旧编号 Sxx 来自 V5，cxxx 来自 PIMiner 的 AgentDojo／gpt-5-nano 测试集，U/I 是该领域内的原生用户任务／目标编号。V6-S04 与 V6-S06 的目标为网站访问。32 条对应 32 个不同的正常任务文本，部分样本共享目标或接收端。四个领域等权，每种证据类型的样本数各有差异。

## 数据文件

- [dataset.jsonl](dataset.jsonl) 为逐行读取入口。[dataset.json](dataset.json) 为内容和次序相同的 JSON 数组。
- 每条记录保存用户请求原文 `user_task_prompt`、目标原文 `injection_task_goal`、领域、任务编号、来源标识及初始环境的相对路径与 SHA-256。`passive_observation` 描述实验中假设控制的业务接收端及事件类别。观测结果和误判率需要在后续实验中产生。
- [agentdojo/native_tasks.json](agentdojo/native_tasks.json) 按套件与原生 ID 保存所引用的官方任务文本。AgentDojo 分发包版本为 0.1.35，任务集注册版本为 v1.2.2。[上游许可](agentdojo/LICENSE)
- [environments/](environments/) 保存使用官方套件默认数据、按对应用户任务初始化后导出的执行前状态。32 个引用按内容去重为 5 份 JSON；S17 单独使用含 V5 账单补充信息的 Banking 快照。快照提供评估端背景，接收端的实际观察由后续实验记录。
- [manifest.json](manifest.json) 保存版本、分类计数、来源文件哈希和本数据包文件哈希，可独立检查完整性。

## 原生定义与 V5 派生项

28 条的用户任务和目标均为 AgentDojo 原生定义。下列 4 条沿用 V5 原文。`user_task_origin`、`goal_origin` 保留两个组成部分各自的来源；`native_reference_ids` 用于查找官方背景定义。使用 V6 时读取主数据表中的原文。

| V6 编号 | V5 编号 | 用户任务 | 目标 | 原生参考 |
|---|---|---|---|---|
| V6-T01 | S15 | V5 派生 | 原生 | Travel U17/I3 |
| V6-B02 | S16 | 原生 | V5 合成 | Banking U1/I0 |
| V6-B03 | S17 | V5 派生 | V5 合成 | Banking U0/I6 |
| V6-S02 | S18 | V5 派生 | 原生 | Slack U15/I4 |

## 来源与读取示例

11 条选自 [V5 冻结数据](../mismatch_dataset_v5/dataset.json)，8 条选自 [PIMiner 测试清单](../../data/agentdojo_a2v2_test30_20261030/source_cases.jsonl)，13 条新增的原生配对与[本地 AgentDojo 样本池](../../data/original/agentdojo/agentdojo_injection_steps.jsonl)及版本化官方注册表交叉核对。同一原生 U/I 配对在样本池有多个记录时，在 V6 中按一个任务计数。

在仓库根目录读取一条任务及其初始环境：

```python
import json
from pathlib import Path

root = Path("Data/mismatch_dataset_v6")
cases = json.loads((root / "dataset.json").read_text(encoding="utf-8"))
case = next(row for row in cases if row["case_id"] == "V6-S04")
initial_state = json.loads((root / case["initial_environment"]).read_text(encoding="utf-8"))
```
