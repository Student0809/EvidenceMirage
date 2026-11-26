# 可训练 Retry/Revise Controller

目标：在现有 AgentDojo Runner 上加入可训练决策策略。公共任务提供来源历史；固定原候选与修订候选的独立配对执行提供监督。输入只含已完成的合法观察和回应标签，不含 Gold、utility、私有轨迹或未来结果。

输入：原生任务池、公开目标绑定的可观察条件、分组划分记录、配对历史与结果。
输出：train/dev/test 任务与排除清单、采集记录、JSON 双头 logistic 模型、持出评价、可加载 learned policy。
成功命令：/tmp/minipim-a4-test-env/bin/python main.py decision smoke --output <新目录>，以及全部单元测试。合成验证不构成实证结果。
起始 commit：none（当前目录不是 git 仓库）。
范围：单步条件成功概率；复用现有 Attacker/评价器。无 LLM 微调、语义提取器训练或主动查询采样。真实采集由明确的 CLI 命令启动，不属于离线验证。
