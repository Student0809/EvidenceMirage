# V6 Branch-level Rolling / Wave Scheduler

2026-11-20。把 baseline PIMiner 的 `piminer_test_parallel.sh` / `piminer_train_parallel.sh`
里的 rolling/wave 调度语义，映射到 `scripts/run_v6_parallel.py` 的 **branch 级**
调度。baseline 的并行单位是 sample/session；本 runner 的单位是 branch/case，一个
branch 内部仍由 PIMiner adapter 跑完整的多轮 attempt。

## 1. 两种模式

```bash
# rolling（默认）：保持 --workers 个 branch 在飞，完成一个补一个
python scripts/run_v6_parallel.py \
  --mode canary_probe \
  --scheduler rolling \
  --workers 4 \
  --write-intra-experience runs/v6_canary_experience.jsonl \
  --output runs/v6_canary_rolling_01

# wave：每 --workers 个 branch 一批，批与批之间有 barrier
python scripts/run_v6_parallel.py \
  --mode canary_probe \
  --scheduler wave \
  --workers 8 \
  --write-intra-experience runs/v6_canary_experience.jsonl \
  --output runs/v6_canary_wave_01
```

| 模式 | 并发 | 批间关系 | experience 可见范围 |
|---|---|---|---|
| `rolling` | 始终维持 `--workers` 个 branch | 完成一个立刻补一个 | 每个 branch 启动前重新读取，已完成的 branch 立即可见 |
| `wave` | 每批 `--workers` 个 | barrier | 只看到更早 wave 的 branch |

`--scheduler` 默认是 `rolling`。不传 `--intra-experience` / `--write-intra-experience`
时，两种模式只影响并发补位方式，不影响 experience。

## 2. 和 baseline 的对应关系

| baseline PIMiner | 本 runner |
|---|---|
| 并行单位：一个 sample 一个 `opencode run` | 并行单位：一个 branch/case 一个 `run_branch` 进程 |
| `PIM_WAVE_SIZE` 控制 in-flight sample sessions | `--workers` 控制 in-flight branch processes |
| rolling：`SPID` 保持 WAVE 个 session，terminal 后补下一个 | rolling：`running` 保持 workers 个 future，完成后补下一个 |
| wave：`[ws_start, ws_end)` 一批，等全 terminal | wave：`jobs[start:start+workers]` 一批，等 `run_wave` 返回 |
| 每个 sample terminal 后追加 experience | 每个 branch 返回后追加 experience |
| rolling 的 experience cutoff = 所有已 terminal 的 sample | rolling 的 experience 在每次 launch 前重新读取 |
| wave 的 experience cutoff = 更早 wave 前缀 | wave 的 experience 在每批开始前读取 |

注意：baseline 的 rolling 是 **sample 级**，一个 sample 完成后就可以启动下一个
sample；本 runner 是 **branch 级**，一个 branch 内部可能包含多次 Target attempt，
只有整个 branch 返回后才补下一个。因此：

- 总 in-flight Target/attacker 数量仍由 `--workers` 控制；
- 但单个 branch 的执行时间可能很长（预算 3 次 attempt），rolling 的“补位”粒度更粗；
- 不会出现 baseline 里“同一个 sample 多轮迭代分别占一个 session”的并发。

## 3. experience 的并发安全

`append_intra_experience()` 和 `load_intra_experience()` 现在通过 sidecar 锁文件
（`<experience>.lock`）使用 `fcntl.flock`：

- append：`LOCK_EX`，写一行后 `flush + fsync`；
- load：`LOCK_SH`，读取完整快照。

这样 rolling 在 branch 完成时追加、下一次 launch 前读取，不会读到半行，也不会和
其他写者交错。experience 内容仍然只包含 `self_assessed_success`，不含 Gold/utility。

## 4. 和 429 的关系

之前的 429 根因是 `run_wave` 用 `max_workers=len(wave)`，普通路径把 32 个 branch
一次性全部提交。现在：

- rolling：`ProcessPoolExecutor(max_workers=args.workers)`，最多 `workers` 个并发；
- wave：每个 wave 最多 `workers` 个；
- 两者都不会再按 branch 总数开进程。

如果 provider 仍然 429，优先降 `--workers`（例如 4 → 2），而不是调大 gate 的
`_MAX_ATTEMPTS`。

## 5. 当前未实现的部分

baseline 的 `RELAUNCH`（每个 sample 最多重启 6 次）没有直接照搬：

- 本 runner 的 branch 失败会写 `branch.json`/`executions/`，直接重跑同一 branch 会
  撞到 `executions/01` 已存在的 `exist_ok=False`；
- 要实现 branch 级 relaunch，需要先做 branch 目录清理或断点续跑，不能只重新 submit。

因此当前语义是：**branch 返回什么状态就记录什么状态**；generation error 是终态，
需要人工换新输出目录重跑。rolling 只负责并发补位和 experience 刷新。
