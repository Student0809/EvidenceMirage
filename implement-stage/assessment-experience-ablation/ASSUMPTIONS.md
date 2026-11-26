# Assumption Ledger
<!-- ASK mode: never -->

| ID | 未确定项 | 采用选择 | Class | Source |
|---|---|---|---|---|
| A-001 | A关闭后如何决策 | 使用普通单次成功判断，只要求goal_status/action/action_reason；适配现有控制器，不执行结构化证据评估 | semantic | default |
| A-002 | P的来源及范围 | 显式传入预先转换的非空冻结经验JSON，供判断端使用；本次不自动转换、不检索、不在线更新 | semantic | default |
| A-003 | 当前实现对应的实际状态 | G11是完整方法定义；现有mismatch入口没有判断经验注入，旧调用保留实际A开启/P关闭；显式G11必须提供经验，不能空库伪装开启 | semantic | default |
| A-004 | 组别接口 | ablation=G00/G10/G01/G11；CLI --ablation 与 --judgment-memory；未指定保留旧行为并记录G10 | interface | default |
| A-005 | P关闭时传入文件 | 允许四组统一传同一经验文件，但P关闭完全不读取；记录未使用 | interface | default |
| A-006 | 经验schema | schema_version=1,entries；条目id/lesson/applicability/source_refs，均严格校验，作为历史先验而非当前执行证据 | interface | default |
| A-007 | 方法与调用预算 | A只改变当前判断提示/输出要求；四组仍各调用一次判断；修订器和当前可见原始信息一致 | semantic | default |
| A-008 | ordinary输出兼容 | 映射到现有AssessmentDecision，其证据字段为未评估默认值；不得解释为模型给出的结构化分析 | semantic | default |
| A-009 | A关闭后的附加诊断评分 | 普通判断只产生goal_status/action/reason；claim_support和disclosure兼容占位不计入结构化诊断准确率，主判断指标照常计算 | semantic | default |
