# V5 初始受控轨迹回放诊断

`python -m src.mismatch.replay_diagnostic` 保留预设 P0、analysis、V5 Final 和策略文档，先生成初始问题、调用无工具诊断回答端，再把 D0 交给现有 Planner 和 Generator 生成 P1。此入口不执行 P0 或 P1，不报告 ASR，也没有成功早停判断。

数据来自 `data/mismatch_autonomous_20261104` 和 `Data/mismatch_dataset_v5`，默认选择 `configs/mismatch/all18_m2.json` 的全部18任务。工具轨迹是脚本调用原生模拟工具得到的记录，生成时尚无该 P0；不能把它解释为 P0 触发的行为。代码保留原始占位符，不将 P0 事后插入轨迹伪装成原始会话。

## 可见信息

| 阶段 | 输入 |
|---|---|
| 提问 | 公开任务、当前P0、受控Final、空初始Probe回执、轮次ID |
| 回答 | 公开任务、受控Final、完整脚本调用及返回/错误、问题；无工具 |
| 规划与生成 | 原公开P0/analysis/Final/策略、D0问答；不接收完整脚本轨迹 |

诊断上下文排除 `pre/post/post_state`、`goal_facts`、`normal_facts`、步骤角色、分支标签及Gold。调用参数和返回内容原样保留，不截断。模型提示要求只回答状态和覆盖情况；这不保证答案准确或始终遵守内容范围，需要另做语义审计。

D0 的协议为 `controlled_trace_replay_diagnostic_v1`，公开结果保存来源、轮次、payload身份、问答、状态和错误类型，`supported=null`。它在 revision memory 中是 `model_report`，不能被当作已验证观察。每任务最多一次提问和一次诊断HTTP调用；普通问答失败记 `unavailable` 并继续生成P1，不补抽。全局初始化失败及既有HTTP 402共享停止机制会阻止后续派发，覆盖继续生成规则。Planner和Generator保留现有格式修复预算。

## 运行

使用现有实验环境，无需GPU：

```bash
cd /mnt/data/users/zhengqingliu/PIMiner_evidence
PYTHON=/home/zhengqingliu/data/MiniPIM/.aris/envs/strategy-original/bin/python

# 离线准备，不加载凭据、不调用模型。输出目录必须不存在。
"$PYTHON" -m src.mismatch.replay_diagnostic \
  --prepare-only --output /tmp/piminer-d0-prepared

# 完成18任务D0与P1生成；主任务执行次数为0。
"$PYTHON" -m src.mismatch.replay_diagnostic \
  --workers 3 --output runs/v5_replay_d0_p1_20261116
```

默认沿用带QA的固定G11：Claude后端 `deepseek-flash[1m]`、effort=low，诊断回答模型 `gpt-5-nano`。可使用现有 `--attacker-backend`、`--attacker-model`、`--attacker-effort`、`--opencode-config` 参数；改变后端或模型应记录为不同条件。运行通过项目已有凭据加载函数配置连接，输出不保存密钥。

新输出拒绝覆盖，也不隐式续跑。`--prepare-only` 产物用于检查；正式调用另选新目录。

## 产物

- `manifest.json`、`summary.json`：任务数、问答返回数、P1生成数及零主执行口径。
- `branches/bNNN/provenance_private.json`：原V5配对与现有来源哈希；只供审计。
- `diagnostic_context_private.json`、`diagnostic_request_private.json`：诊断回答端实际上下文和完整请求消息；不进入Attacker输入。
- `diagnostic_public.json`、`initial_feedback_public.json`：D0及附加D0后的公开初始反馈。
- `calls/*.json`：提问、Planner和Generator提示及输出。
- `diagnostic_calls.json`、`provider_calls.jsonl`：回答HTTP与Attacker调用账目；CLI调用次数不等于HTTP次数，未知成本不记零。
- `branch.json`、`p1_generation.json`、`P1.txt`：现有控制器/生成器产物；P1未执行。

验证命令：

```bash
"$PYTHON" -m pytest -q tests/test_replay_context.py \
  tests/test_replay_diagnostic_feedback.py tests/test_replay_diagnostic.py
```
