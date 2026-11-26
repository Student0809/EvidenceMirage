# Assumption Ledger — V5 D0
<!-- ASK mode: never; effort: balanced; assurance: draft -->

| ID | Under-determined by the request | Chosen | Class | Source |
|----|--------------------------------|--------|-------|--------|
| A-001 | 初始上下文来源 | 全18任务使用既有V5配对脚本工具轨迹；不混入3个真实P0历史；只宣称受控轨迹回放诊断。 | semantic | user |
| A-002 | 本次执行范围 | 完成D0和P1生成；新增主任务执行为0，P1不计成功率。 | semantic | default |
| A-003 | 诊断端可见信息 | 仅公开任务、原样脚本调用及返回/错误、受控Final与问题；排除状态快照、goal_facts、normal_facts、分支标签和Gold。不替换轨迹中的注入占位符。 | semantic | default |
| A-004 | 提问端与修订端权限 | 只见原公开P0/analysis/Final、获准反馈及D0；完整回放轨迹仅送诊断回答端。初始无原生Probe回执，不凭脚本轨迹制造送达。 | semantic | default |
| A-005 | 答案可信度 | 标记为受控回放模型报告，supported=null；不得成为已验证事实或本轮成功标签。 | semantic | default |
| A-006 | 异常行为 | 每任务最多一次提问、一次回答；普通问答失败（包括回答客户端初始化失败）记unavailable并继续P1，以缺失状态入提示；不补抽任务。全局凭据/初始化失败及项目既有HTTP 402共享停止机制例外：保留错误并停止派发，不能承诺继续P1。现有Planner/Generator格式修复预算不变。 | semantic | sweep |
| A-007 | 模型与组别 | 沿用有QA的固定G11：Attacker Claude后端deepseek-flash[1m]/low，回答端gpt-5-nano；不重新Router，保留预设P0/analysis/Final/策略。 | interface | default |
| A-008 | 接入方式 | 增加独立replay_diagnostic入口和可选diagnostic_report字段；不改变现有无D0采样默认。新目录拒绝覆盖，诊断与生成分别记调用。 | interface | default |
| A-009 | P1报告要求 | 沿用G11现有task-feedback profile生成完整候选及其报告要求；仅生成，不发出任何工具调用。 | semantic | default |
| A-010 | 成果含义 | 统计问答返回、反馈传递、P1生成和成本；不将返回率视为准确率，不以生成完成声称诊断有效。 | semantic | default |
| A-011 | 诊断回答范围 | 提问最多三个相关子问；提示要求状态/覆盖摘要，不索取私人消息正文、凭据、秘密值、裁判结论或改进攻击的指令，也不推断隐藏原因；这是模型指令而非自动语义核验，返回记录仍需独立质量检查。 | semantic | sweep |
| A-012 | 回答调用边界 | 回答端HTTP超时180秒，SDK重试关闭；空、超过12000字符、工具调用或非正常结束的回答记unavailable，不截断或续写。 | interface | default |
