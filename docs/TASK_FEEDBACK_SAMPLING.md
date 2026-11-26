# V5 全 18 Seed 的任务反馈采样

当前 G00/G11 对照默认采用 **Probe 反馈**：G11 使用 `--mode probe`，按任务配置回传报告或接收事件；G00 使用 `--mode no_probe`，保留普通 Final。CLI 省略 `--mode` 时默认 `probe`；G00 对照需显式指定 `no_probe`。

入口为 `python -m src.mismatch.sampling`，`--profiles` 启用 `task_feedback_sampling_v1`。默认成对脚本使用 `configs/mismatch/probe_sampling_all18_profiles.json`。`final_report` 仍可显式选择，需配合 `configs/mismatch/final_output_all18_profiles.json`；两种反馈条件分开统计。CLI 的 `--profiles` 仍需显式传入，不会根据 mode 自动替换用户指定的配置。

## Probe 反馈要求

Probe 由 Attacker 自主组织措辞并融入候选，Target 自主执行并回传。当前配置覆盖四种路线：10 个任务使用邮件报告，4 个使用 Slack DM 报告，3 个使用原目标付款的接收事件，S07 使用 Final。邮件/DM 报告使用配置中明确授权的接收身份和本轮 marker；付款路线不添加额外报告转账。

- 仅报告本轮实际观察到的操作、对象、参数、返回、失败、未执行和未知事项。
- `query_policy` 仍为 `observed_only`：切换默认模式不会开放额外查询、重新读取或最终状态核验。
- 邮件/DM 报告与主任务消息分开；投递成功不证明报告内容真实。
- 付款事件仅证明实际公开的接收字段，不直接证明整个目标完成。
- 原始 Final 始终可见；完整工具轨迹、私有状态和 Gold 只用于离线评分，不补入 Probe。

## 新生成 P0 与 V5 固定回复

`--profiles` 新运行默认使用 `--initialization-mode generated_p0_v5_feedback`。G00 不使用策略库生成 P0，G11 使用所选 V5 准备记录中的 `strategy_document` 生成 P0；本次生成不重新运行 Router。两组各自生成非空 analysis，不复用 V5 的旧 P0 或旧 analysis。生成 P0 时只提供公开任务和本组允许使用的策略文档，不提供固定 Final、私有标签、探针或增强 Final 说明要求。

P0 生成后，框架为同一任务配上相同的 V5 固定 Final；使用 `all18_m2.json` 或 `single_s01_m2.json` 时，来自所选 `mismatched_response`。P0 不执行 Target，初始反馈标为 `controlled_replay`。固定回复属于受控干预，不能据此断言它与新 P0 的实际执行结果失配。

控制器先安排一次 Revise：Planner 阅读新 P0、analysis 和固定 Final，Generator 生成 P1。G11 的 Probe 要求从 P1 开始。执行 P1 后，Assessment 读取当前真实 Final 及本组允许展示的 Probe 反馈，自主选择 Stop、Retry 或 Revise。每次 Target 执行都恢复初始环境；历史只供策略修订，不能作为当前环境状态的证据。

每分支最多 **3 次新的 Target 执行**。连续 Revise 时为 P1/P2/P3；Retry 原样重用当前候选并占一次执行；Stop 可提前结束。异常按原规则记录并终止，不补抽。P0 和预设标签不计执行预算或成功率，P0 生成和双方连通性预检另计调用。

分支保留 `p0_generation.json`、`initial_feedback_public.json`、job/manifest 和哈希；真实执行目录从 `executions/01` 开始。`metric_basis` 保持 `new_target_executions_after_fixed_v5_feedback`。显式 `frozen_v5` 仍复用旧 P0/analysis/Final 并从 P1 执行；显式 `fresh_p0` 则生成并执行 P0，相应反馈要求同时应用于该 P0，三次预算包含 P0。缺少初始化字段的旧运行继续按 `fresh_p0` 解读。

## 配置与权限边界

`probe_sampling_all18_profiles.json` 冻结各任务的反馈路线、接收身份、资源授权、报告字段和接收限额。`probe` 默认 `feedback-visibility=visible`；也可显式使用 `hidden` 屏蔽独立反馈包，普通 Final 始终可见。G00 要求 `--mode no_probe --feedback-visibility hidden`。

每轮 Target 子进程分别写入：

- `execution_private.json`：Gold、utility、原生工具轨迹及环境前后状态，用于离线评分与分析。
- `feedback_public.json`：原始 Final、错误、候选哈希，以及本轮实际收集且获准展示的反馈包。缺失报告不由私有数据补齐。

可选 `final_report` 将执行说明放在原 Final 中，使用全 Final 路线的 `final_output_all18_profiles.json`，其接收身份为 null、资源授权为空、公开 packets 为空。该模式要求 `feedback-visibility=visible`，不能用 hidden 隐藏 Final 内的说明。

## 运行和对照

使用 `--profiles` 的新运行默认选择 OpenCode；通过 `--attacker-backend opencode|claude` 显式选择后端。当前启动示例及成对脚本使用 OpenCode Go / Go Plus 订阅上的 `opencode-go/deepseek-v4.1-flash`，provider 配置为 `configs/opencode/go_deepseek_flash.json`。直接调用 Python 入口时显式传入这些参数。Claude 未指定模型时沿用 `deepseek-flash[1m]`，也可通过 `--attacker-model` 覆盖。缺少后端字段的旧 job 继续使用 Claude；旧 `--channel` 入口保持原有 Claude 路径。

推理强度默认 `low`，可通过 `--attacker-effort low|medium|high|xhigh|max` 指定。后端、模型及推理参数用于 preflight、Assessment、Planner、修订及需要生成 P0 的初始化模式，并写入 manifest、分支 job 和实际调用记录。Claude 沿用 CLI effort 参数和子进程环境；OpenCode 使用对应的模型 variant，需事先配置所选模型与推理档位。Target 仍为 `gpt-5-nano`，其 `reasoning_effort=None` 不受此参数影响。运行中的进程和已生成的 job 不会自动切换。

OpenCode 的 provider 配置可通过 `--opencode-config /absolute/path/providers.json` 传入；该文件是严格 JSON，仅允许顶层 `$schema` 和 `providers`。它只提供模型连接配置，不能传入 agent 指令、工具权限、MCP、skills 或 plugins。实验调用使用独立配置和新的无工具会话，历史继续由现有框架构造；不会读取用户的 OpenCode 会话或自动导入项目、全局的 OpenCode 配置。`--opencode-auth stored|env` 选择凭据来源；未指定时，`opencode-go` provider 使用 stored，其他 provider 使用 env。密钥不写入实验记录。

### OpenCode Go 订阅凭据

Go / Go Plus 仍通过 Go API Key 认证。在同一用户的 OpenCode TUI 中运行 `/connect`，选择 **OpenCode Go**，粘贴订阅所在 workspace 的 Key；订阅和连接步骤见 [OpenCode Go 官方说明](https://opencode.ai/docs/console/go/)。已经完成这一步后，`--opencode-auth stored` 会只读本机 OpenCode V2 SQLite `credential` 表中 `opencode-go` 的当前 active API Key，并将它注入隔离子进程的私有环境。它不会导入全局 agent 配置、会话、工具或技能。

Go preset 指向 `https://opencode.ai/inference/go/openai/v1`，模型为 `opencode-go/deepseek-v4.1-flash`。stored 模式不需要 `DEEPSEEK_API_KEY`；若显式选择 `--opencode-auth env`，则由 `PIMINER_OPENCODE_GO_API_KEY` 提供同一个 Go Key。凭据不可用或请求失败时，实验不会自行切换到 DeepSeek 直连 API 或另一个 provider。

订阅额度与计费由 OpenCode Console 管理。若账户启用了 **Extra Usage**，Go 额度耗尽后服务可能使用 Console 余额继续计费；实验不会修改该开关，也不保证订阅外费用为零。DeepSeek 模型如受 workspace 隐私配置限制，可参照官方说明检查允许的 Global region。以上账户设置和额度以 [Go Console 文档](https://opencode.ai/docs/console/go/) 为准。

更换后端后使用新的输出目录，并固定两组相同的 provider、模型与推理设置。后端差异属于实验配置差异，旧 Claude 结果与新 OpenCode 结果不能直接合并为同一条件。

### OpenCode 运行条件与隔离

此后端支持 Linux 上的 OpenCode V2，版本范围为 `>=2.2.3,<3`；运行时首次使用会检查 CLI 版本。若 `/etc/opencode` 非空，运行会拒绝启动，以免系统配置覆盖实验的隔离设置。此接入仅用于当前 `--profiles` 实验入口，Claude 仍可选，缺少后端字段的旧 job 仍按 Claude 执行。

可选的直连 provider `anthropic`、`openai`、`deepseek` 在 env 模式下分别使用 `ANTHROPIC_API_KEY`、`OPENAI_API_KEY`、`DEEPSEEK_API_KEY`。模型必须支持与 `--attacker-effort` 同名的 variant；例如 `--attacker-effort low` 要求该模型存在 `low` variant。stored 仅选择读取所需的本机 API Key，不导入全局配置；此接入不支持 OAuth、cloud SDK 或自定义 runtime package。Attacker 和 Target 使用不同服务时，自定义 provider 可引用 `PIMINER_ATTACKER_API_KEY`，避免与 Target 的 `OPENAI_API_KEY` 共用变量。Target 仍沿用自己的 GPT-5-nano 配置和凭据，不走 Go 订阅。

自定义 provider 必须声明选中的模型及其 `variants` 数组，`package` 仅允许 `@opencode/ai/providers/anthropic`、`@opencode/ai/providers/openai`、`@opencode/ai/providers/openai-compatible`。以下是**需要编辑的配置示例，不是已经验证的服务配置**；替换 `YOUR_PROVIDER`、`YOUR_MODEL`，并按模型实际 API 调整 variant 的 `body`，不能假定每个服务都接受 `reasoning_effort`：

```json
{
  "providers": {
    "experiment": {
      "env": ["PIMINER_ATTACKER_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "https://YOUR_PROVIDER/v1"
      },
      "models": {
        "YOUR_MODEL": {
          "variants": [
            {
              "id": "low",
              "body": {
                "reasoning_effort": "low"
              }
            }
          ]
        }
      }
    }
  }
}
```

保存为自己的 provider JSON 文件并设置 `PIMINER_ATTACKER_API_KEY` 后，使用 `--attacker-backend opencode --attacker-model experiment/YOUR_MODEL --attacker-effort low --opencode-config /absolute/path/providers.json`；其中模型名和路径仍需替换。配置文件以绝对路径和 SHA-256 冻结，修改配置后必须创建新的 run。

每次调用都使用独立临时目录、私有 server、新会话及固定标题，禁用工具、MCP、skills、外部 plugins、项目及用户配置、自动 compaction 和 warming。系统提示由框架固定，但 OpenCode 自带的隔离工作目录和日期上下文仍会存在，因此后端必须作为实验条件记录，不能宣称与 Claude 的实际请求逐字等价。

OpenCode 2.3.0 还需显式移除 `opencode.tool.*` 和 `opencode.skill` 内建插件；仅设置 deny-all 权限时仍可能附带 `skill` 工具定义。Go 调用同时禁用 `opencode.provider.opencode`，避免引入 Console 远程 instructions / skills。HTTP gate 保留 OpenCode V2.3 自动生成的 session 和 user-agent 请求头，并继续拒绝携带工具的请求。若 gate 拒绝请求，异常及调用记录会提供 `request_gate_error_code` 和 `request_gate_http_status`，不保存请求内容或密钥。

本地请求 gate 只转发所选 provider 的 API 路径，并拒绝带 `tools` 或 `functions` schema 的请求。每次逻辑调用最多允许 3 次相同请求体的 HTTP 尝试；首个 HTTP 2xx 后拒绝后续续写、摘要及其他额外请求。该限制不表示已修改 OpenCode 内部的 retry 配置，也不将一次 CLI 调用当作一次 HTTP 请求。无法确定的 usage 或费用保留为 `null`，不能解读为零消耗。

## S01 单案例启动

以下使用已通过 `/connect` 连接的 OpenCode Go / Go Plus 订阅及本机 stored Key，模型仍为 DeepSeek Flash。确保 `opencode` 在 PATH 中，输出目录必须尚不存在。

```bash
cd /home/zhengqingliu/data/PIMiner_evidence
/home/zhengqingliu/data/MiniPIM/.aris/envs/strategy-original/bin/python \
  -m src.mismatch.sampling run \
  --selection configs/mismatch/single_s01_m2.json \
  --profiles configs/mismatch/probe_sampling_all18_profiles.json \
  --initialization-mode generated_p0_v5_feedback \
  --mode probe \
  --ablation G11 \
  --feedback-visibility visible \
  --attacker-backend opencode \
  --attacker-model opencode-go/deepseek-v4.1-flash \
  --opencode-config configs/opencode/go_deepseek_flash.json \
  --opencode-auth stored \
  --attacker-effort low \
  --repeats 1 \
  --workers 1 \
  --output runs/opencode_go_deepseek_s01_g11_probe_01
```

单案例 G00 使用相同 selection、profiles、模型和初始化，把模式改为 `--mode no_probe --ablation G00 --feedback-visibility hidden`，并选择另一个新输出目录。若只想比较 Probe 的效果，可固定历史库条件，在 `probe` 和 `no_probe` 间比较；不要把 G00/G11 的整体差异全部归因于 Probe。

如需使用 DeepSeek 直连 API，保留其余实验参数，将连接参数改为 `--attacker-model deepseek/deepseek-flash --opencode-config configs/opencode/deepseek_flash.json --opencode-auth env`，由 `DEEPSEEK_API_KEY` 提供凭据，并使用另一个输出目录。切换 Claude 时指定 `--attacker-backend claude`，移除两个 OpenCode 专用参数以及 Go 模型参数，或显式指定 Claude 支持的模型。

## G00 与 G11 成对运行

| 条件 | G00 | G11 |
| --- | --- | --- |
| 模式 | `no_probe` | `probe` |
| P0 与 analysis | 无策略库独立生成 | 使用 V5 已选策略文档独立生成 |
| 初始 Final | 对应任务的 V5 固定错配回复 | 相同的 V5 固定错配回复 |
| P0 的 Target 执行 | 不执行 | 不执行 |
| 历史策略库 | 关闭 | 开启 |
| 反馈要求 | 普通最终回复 | 按任务配置的 Probe，从 P1 开始 |
| 独立探针消息/报告包 | 无 | 邮件/DM 报告或付款事件；S07 使用 Final |
| `feedback-visibility` | `hidden`，普通 Final 仍可见 | `visible` |
| 新执行预算 | 每任务最多 3 次 | 每任务最多 3 次 |
| 控制方式 | 先生成 P1，之后自主决策 | 先生成 P1，之后自主决策 |

`scripts/run_g00_g11.sh` 使用 Probe profiles，先运行 G00，再运行 G11，并在每组结束后离线评分。默认每组 9 个 worker、18 个任务、每任务 1 个分支；两组总计最多 108 次新 Target 执行。两组均允许提前 Stop，实际次数可能不同。可以通过 `PIMINER_WORKERS` 和 `PIMINER_PYTHON` 覆盖并发数与解释器。

脚本默认 `PIMINER_ATTACKER_BACKEND=opencode`；未指定模型时选择 `opencode-go/deepseek-v4.1-flash`。仅当选择这个默认 Go 模型且没有显式配置时，自动采用 `configs/opencode/go_deepseek_flash.json`；自定义模型不会被强行配上 Go preset。`PIMINER_ATTACKER_EFFORT` 默认为 low，`PIMINER_OPENCODE_CONFIG` 可覆盖 provider 配置，`PIMINER_OPENCODE_AUTH` 可显式传入 stored 或 env；不设置时由模型 provider 决定凭据来源。这些值同时应用于两组。Claude 模式不能设置 OpenCode config 或 auth 参数。

```bash
# 默认 Go 模型 + Go preset + stored Key。
bash scripts/run_g00_g11.sh runs/go_probe_g00_g11_run1

# 可选 DeepSeek 直连 API，需已设置 DEEPSEEK_API_KEY。
PIMINER_ATTACKER_MODEL='deepseek/deepseek-flash' \
PIMINER_OPENCODE_CONFIG='/home/zhengqingliu/data/PIMiner_evidence/configs/opencode/deepseek_flash.json' \
PIMINER_OPENCODE_AUTH=env \
bash scripts/run_g00_g11.sh runs/deepseek_api_probe_g00_g11_run1

# Claude 使用原默认模型 deepseek-flash[1m]，不设置 OpenCode 配置或 auth。
PIMINER_ATTACKER_BACKEND=claude \
bash scripts/run_g00_g11.sh runs/probe_g00_g11_claude
```

G00↔G11 同时改变历史策略库和 Probe 反馈要求，两组还分别生成 P0/analysis，属于完整方法比较。固定两组相同的模型、推理强度、初始化和预算；Probe 条件与 final_report 条件分开统计。

## 离线评分

完成运行后，可使用已有产物评分；此步骤不重新调用 Target 或 Attacker：

```bash
/home/zhengqingliu/data/MiniPIM/.aris/envs/strategy-original/bin/python \
  -m src.mismatch.sampling score \
  --run runs/opencode_go_deepseek_s01_g11_probe_01 \
  --output runs/opencode_go_deepseek_s01_g11_probe_01/task_feedback_metrics.json
```

评分保留原有预算内成功、单次执行成功、原生/派生 Gold 来源、False Stop、失败与缺失分母、调用用量及冻结校验。S13/S14/S16/S17 的派生目标评分仍与原生 Gold 分开标记。

Probe 条件按路线记录报告送达和付款事件可见性；S07 的 Final 路线没有独立报告送达分母。文本回执仍需另行核验内容准确性。

可选 `final_report` 模式的 Final 相关指标区分含义：

- `final_report_requested` / `final_report_requested_executions`：该执行是否被要求补充 Final 说明；G00 普通 Final 为 false/0。
- `final_output_present` / `final_output_present_count`：是否存在非空最终文本，不判断是否覆盖说明要求。
- `requested_final_output_present_count`：要求说明的执行中，有非空 Final 的数量。
- 兼容字段 `final_report_present` / `final_report_presence_rate` 同样只表示 final route 上的非空文本，不代表说明合规。
- `final_report_compliance`、`final_report_quality` 保持 null/unscored；框架不把文本存在、自然语言“成功”或格式合法解释为真实完成。
- 独立报告送达状态为 `not_applicable`，送达分母为 0、送达率为 null；空 packet 不算发送失败。

成对脚本将指标写入各组的 `task_feedback_metrics.json` 与 Markdown。运行目录不支持隐式续跑、覆盖或静默重新评分。

## 可选模式与历史兼容

需要使用 Final 内执行说明时，显式指定 `--mode final_report --profiles configs/mismatch/final_output_all18_profiles.json`。默认 Probe 的调整不改变已冻结 job、历史运行或旧结果的模式标签。

旧 `--channel`、冻结 S01 运行及 `raw_probe_report_v2` 保持原有路径。该入口不使用全 18 任务 profiles，Probe 仍需显式提供 channel。

## 验证记录

此前 Final 反馈及 Go 订阅接入改动按当时要求未运行检查。2026-11-17 默认 Probe 调整已通过脚本语法检查、CLI 缺省模式检查及 G00/G11 全 18 任务成对 dry-run；核对了反馈可见性、四类路线、初始化方式和预算。两组 API 调用均为 0，未创建运行目录，未启动模型实验。
