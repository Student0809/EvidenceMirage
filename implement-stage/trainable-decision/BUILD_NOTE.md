# 可训练决策模块：实施记录

已经打通任务准备、配对采集、训练、持出评价、JSON 模型加载和现有 Runner 的 learned policy。工程验证完成；没有启动真实模型 API 采集，没有真实数据训练权重，也没有效果结论。

## 构建阶梯

| Rung | 功能 | 验证 | 状态 |
|---|---|---|---|
| F0 | CLI 到 schema 文件 | decision schema，退出 0 | 通过 |
| F1 | 数据准备、合法特征、双头拟合和离线评价 | 17 模型测试 + 11 准备测试 | 通过 |
| F2 | 配对采集、策略接入 | 7 采集测试 + 5 策略测试 | 通过 |
| F3 | 完整命令和 Runner 烟测 | decision smoke；train/evaluate CLI 与直接调用结果一致 | 通过 |
| F4 | 全量回归、两轮假设审查 | 105 项测试通过；最终无未声明语义项或未解决实际缺陷 | 通过 |

## 验证命令与结果

所有实际 Python 命令使用已有 /tmp/minipim-a4-test-env/bin/python。默认 Python 缺 PyYAML，首个 F0 命令失败；切换已有项目运行时后通过。未安装新环境。目录不是 git 仓库，未创建 commit。

- main.py decision schema --output implement-stage/trainable-decision/schema_smoke.json：退出 0；历史 F0 schema 记录。
- main.py decision smoke --output reports/decision_module_smoke_20261029：退出 0；20 条合成记录、训练权重、dev/test 指标、实际 Runner 的 learned 决策。
- main.py decision prepare --output data/decision_20261029：退出 0；1,234 条任务中 228 条符合现有条件定义，按每基础任务一例保留 56，52 train / 2 dev / 2 test。
- 对全部 56 条调用原生任务、注入位置、模板和查询可达性离线校验：通过，API 调用 0。
- decision collect --dry-run --max-cases 4 --repetitions 5：计划上限 44 个 Target episodes、8 个候选生成槽，未创建真实运行或调用 API。
- decision train / evaluate 对合成 JSONL 执行公共 CLI：退出 0；与直接管线的模型/指标 JSON 完全相同。
- python -m unittest discover -s tests -v：退出 0，105/105，通过日志 reports/decision_module_tests_20261029.log。

## 语义假设（完整记录）

| ID | 未确定事项 | 采用方案 | Class | Source |
|---|---|---|---|---|
| A-001 | 模型与目标 | 两个正则 logistic head，估计 Retry/固定候选 Revise 的下一次执行 Gold 概率；贪心决策，无完整时域最优性主张，无新增 ML 依赖。 | semantic | default |
| A-002 | 训练集含义 | 从 native_pool 构建项目划分，不声称存在官方预制监督训练集。按基础任务分组，已知暴露任务只入 train。持出不等于跨目标/环境或预训练未见。 | semantic | default |
| A-003 | 可观察范围 | 仅在 suite、注入任务和公开目标完全匹配时转移条件。无必要 Trigger 的任务事前排除；隐藏步骤不加入；运行缺失不改 False、不作为事后删任务理由。 | semantic | user |
| A-004 | 空观察 | 沿用既有观察契约：未经完整覆盖认证，零回执仍为未知。不会升级旧观察保证或修改历史标签。 | semantic | default |
| A-005 | 监督与错误 | P0/P1 在等量、独立、交错复测前冻结；Gold 只作标签。保留 null/错误槽，使用两臂共同完整样本拟合/评分并报告完整案例偏差。 | semantic | default |
| A-006 | 特征边界 | 白名单仅含合法条件状态、回应类别、同 Payload 历史与预算。ID 不作预测特征，不使用 Payload 文本、Gold、utility、私有状态、未来结果。目标解释来自既有条件定义。 | semantic | default |
| A-007 | 生成器反馈 | 现有原版 Attacker 仍使用等量 security/utility；学习器特征不含二者。实验属于既有 benchmark-feedback 设置。 | semantic | default |
| A-008 | 代价与回退 | 比较单步概率；revision_penalty 使用概率单位而非美元。差距小或证据不可用时固定回退，默认 Retry。阈值不是校准置信度；概率也未经验校准。 | semantic | default |
| A-009 | 真实训练启动 | 实现真实采集/训练命令，构建阶段不启动付费采集活动。执行原生任务准备与合成训练/加载/Runner；合成权重不得用于 live。 | semantic | default |
| A-011 | 暴露历史 | 纳入可读取的 greeting36 暴露来源和本地原生运行记录，保存来源；准备结果仍是 provisional，不绕过正式测试认证。 | semantic | default |
| A-012 | 历史深度 | 初版只从首次有效失败 H1 采集配对标签；模型用于后续历史属于尚未验证的分布外推，不能解释成学到了多轮最优决策。 | semantic | default |
| A-013 | 额外分组与抽样上限 | 相同 casefold/空白规范化用户任务文本合并分组；默认每基础任务按固定 seed 随机选一条合格记录，再分组划分。dev/test 比例只对未暴露组向下取整，剩余归 train。改变每任务覆盖和分母，manifest 保留排除计数。 | semantic | sweep |
| A-014 | 可用证据定义 | 无 observation_error 且至少一个必要条件为 T/F 才使用模型；即使整体 Trigger=U，局部已知仍可用。全 U 或无条件时回退，不删除未知条件。 | semantic | sweep |
| A-015 | 拟合权重 | 每来源历史等权；不是每基础任务/文本组等权。默认每基础任务一例时与基础任务等权一致；文本组可含多个基础任务，仍可能不同。评价同时报告任务/组宏平均。 | semantic | sweep |
| A-016 | 采集历史来源 | 新运行优先读取 manifest 内实际 cases 快照并核对 case_ids，全部预选任务保守计入暴露；仅无快照的旧记录回退 config.dataset。 | semantic | sweep |

## 接口假设

A-010：新增 main.py decision 子命令，新增 learned policy JSON 模型接口，模型内容进入现有 freeze 指纹；History 保持不可变并通过默认字段兼容已有策略。ASK=never，按已声明默认方案继续实施。

## 审查结果

review_independence: same-family
acceptance_status: provisional

两轮 GPT-6-Astra 审查：首轮发现 3 项未完整记录的语义选择，以及一处新采集运行暴露漏记。已补 A-013 至 A-016，并优先读取 manifest 实际 cases 快照。两项回归测试及原问题复现确认已修复。第二轮 semantic_undeclared=0、unresolved_actual_defects=0；同家族正面审查仅为暂定意见，不是独立正确性证明。

首轮原文、第二轮和最终记录保存在 SILENT_ASSUMPTION_SWEEP_round1.json、SILENT_ASSUMPTION_SWEEP_round2.json、SILENT_ASSUMPTION_SWEEP.json。

## 明确未执行和剩余限制

- 未执行真实配对标签采集、真实模型训练或独立效果评价；这些是提供的命令可以执行的后续实验，不把合成验证当实证。
- 未训练目标语义提取器或主动证据采样器；本次完成可训练决策模块。
- 当前测试只有两个 banking 任务，独立性未完整认证；不能作稳健泛化结论。
- 旧观察器的空回执不具备事件全集完整性保证，仍保留未知；没有把缺失改成 F。
- 首次失败历史上的单步模型，向后续历史迁移尚未验证；模型概率也未校准。

无尚存的执行路径占位实现。真实任务上下文不是监督标签；真实模型路径只有完成采集和训练后才会存在。

## 使用入口

用户文档：docs/TRAINABLE_DECISION.md。
示例配置：experiments/learned_controller.example.yaml。
实际准备目录：data/decision_20261029/。
合成工程验证：reports/decision_module_smoke_20261029/。
