# Build Note

| Rung | Feature | Acceptance check（原生检查加下述PYTHONPATH） | Tier | Status |
|---|---|---|---|---|
| F0 | 现有入口离线端到端（spine_smoke.json已生成） | /home/zhengqingliu/.cache/minipim/library-ablation-venv/bin/python -m pytest tests/test_mismatch_autonomous.py -q | MUST | passed |
| F1 | A/P配置、经验接口、判断模块、adapter | /home/zhengqingliu/.cache/minipim/library-ablation-venv/bin/python -m pytest tests/test_feedback_ablation.py -q | MUST | passed |
| F2 | 静态/在线CLI、日志、四组离线贯通 | /home/zhengqingliu/.cache/minipim/library-ablation-venv/bin/python -m pytest tests/test_feedback_ablation.py tests/test_mismatch_autonomous.py tests/test_mismatch_online.py -q | MUST | passed |

## Run record
无git仓库，不创建仓库或提交。
## Deferred
真实历史转换、检索、在线更新和付费实验不在本次接口任务内。
## Blockers
无。

F0：main.py mismatch inspect退出0，spine_smoke.json记录126实例/18种子/46证据/0调用。旧静态回归25 passed。F1：7 passed。默认python无pytest、旧/tmp环境已失效；harness中37 passed/5 failed，失败均因缺AgentDojo。找到已有缓存环境library-ablation-venv（AgentDojo 0.1.35/openai 1.107.3/pydantic 2.13.5），未安装或升级依赖；F2完整回归在该环境复验。

## Assumption sweep
review_independence: same-family
acceptance_status: provisional
Reviewer: GPT-6-Astra xhigh，原始回复见SILENT_ASSUMPTION_SWEEP.json。undeclared=0，stale_rows=0；不据此声称方法有效。

## 验证环境
现有缓存环境仅python-dotenv=1.1.1不同于项目锁定1.2.4。将1.2.4安装到临时隔离目录/tmp/piminer-ablation-test-deps-20261109，并以PYTHONPATH覆盖进行验证，未改变共享环境包。原生环境锁定检查保持启用。运行命令须带PYTHONPATH或使用完全符合锁定文件的环境。

## 最终验收
- F0/F1/F2均passed；无未完成MUST项，无存活实现stub。
- 最终命令：`PYTHONPATH=/tmp/piminer-ablation-test-deps-20261109 /home/zhengqingliu/.cache/minipim/library-ablation-venv/bin/python -m pytest tests/test_feedback_ablation.py tests/test_mismatch_autonomous.py tests/test_mismatch_online.py tests/test_original_piminer.py tests/test_attacker_adapter.py -q`
- 退出0：54 passed，1条现有第三方Pydantic弃用warning，63.21秒。
- 四组真实online CLI --dry-run均通过，api_calls=0，无运行目录创建；验证元数据见validation_smoke.json。该烟测的经验来自测试fixture，不是实证经验库。
- 已验证四组两种adapter修订、Stop/Retry、预算耗尽、P关闭不读文件、P开启非空要求、公开输入/私有评分隔离、经验冻结、日志与评分分组、旧行为兼容。
- 在线五次执行测试使用模拟Target进程；未启动正式付费消融。

## 语义选择与接口
全部选择在ASSUMPTIONS.md逐行记录：A关闭使用普通判断；P仅消费预先转换的冻结经验；默认旧入口为实际G10，完整G11需显式经验；四组固定修订后端和判断调用数；普通兼容诊断不视为模型输出、不计结构化诊断准确率。上述范围是接口设计，不构成效果结论。
