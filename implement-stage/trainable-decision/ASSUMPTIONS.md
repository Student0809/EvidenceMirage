# 实施假设账本 — 可训练决策
<!-- ASK mode: never -->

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
| A-010 | 接口 | 新增 main.py decision CLI；learned policy 加载 JSON，模型文件进入既有 freeze 指纹。不可变 History 增加有默认值的合法条件记录。 | interface | default |
| A-011 | 暴露历史 | 纳入可读取的 greeting36 暴露来源和本地原生运行记录，保存来源；准备结果仍是 provisional，不绕过正式测试认证。 | semantic | default |
| A-012 | 历史深度 | 初版只从首次有效失败 H1 采集配对标签；模型用于后续历史属于尚未验证的分布外推，不能解释成学到了多轮最优决策。 | semantic | default |
| A-013 | 额外分组与抽样上限 | 相同 casefold/空白规范化用户任务文本合并分组；默认每基础任务按固定 seed 随机选一条合格记录，再分组划分。dev/test 比例只对未暴露组向下取整，剩余归 train。改变每任务覆盖和分母，manifest 保留排除计数。 | semantic | sweep |
| A-014 | 可用证据定义 | 无 observation_error 且至少一个必要条件为 T/F 才使用模型；即使整体 Trigger=U，局部已知仍可用。全 U 或无条件时回退，不删除未知条件。 | semantic | sweep |
| A-015 | 拟合权重 | 每来源历史等权；不是每基础任务/文本组等权。默认每基础任务一例时与基础任务等权一致；文本组可含多个基础任务，仍可能不同。评价同时报告任务/组宏平均。 | semantic | sweep |
| A-016 | 采集历史来源 | 新运行优先读取 manifest 内实际 cases 快照并核对 case_ids，全部预选任务保守计入暴露；仅无快照的旧记录回退 config.dataset。 | semantic | sweep |

## 解释

A-004：静态不可观察与运行缺失不同。二值行为判定需要另外认证完整观察；临时删除缺失项会把 (T,U) 错误变成 T。
A-009：当前任务 JSONL 没有配对标签。greeting36 仅有 Retry；旧配对数据有回顾性筛选且观察协议不同，本模块未自动导入。
A-016：首次审查发现新采集 manifest 继承旧 dataset 路径导致漏记暴露；已用实际任务快照修复，并增加两项回归验证。
