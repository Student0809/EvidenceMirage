# Research Contract：可观测反馈接口与分解式蒸馏

## Selected Idea

研究分角色蒸馏相对结构化单模型蒸馏的保真度与质量—成本权衡。来源：本目录IDEA_REPORT.md，推荐#1。选择依据为可证伪性和新颖性审查PROCEED WITH CAUTION，不是正pilot。现有RedAgent、SIRAJ、PIMiner覆盖架构/结构/策略记忆，需通过受控结果建立贡献。

## Core Claims

1. C1：在相同监督信息和可比训练/推理预算下，分角色监督可减少蒸馏损失（待测）。
2. C2：证据约束诊断减少无依据断言并产生有效后续质量—成本权衡（待测）。

## Method Summary

固定策略库和允许观察。反馈以结果位、可见行为、证据、请求字段与unknown表达，不从最终语气推断隐藏动作。先固定路由和生成器检验诊断价值，再比较同一8B多角色调用、角色适配器和独立模型。最终成功由独立原任务裁判判断。

不增加自动分类法发现或RL。1B/8B/27B为待验证配置，不是已确定最优分配。

## Experiment Design

数据：AgentDojo banking/travel，任务family分组，未见工具/目标模型留出。基准：PIMiner现有循环；SIRAJ式结构化单体适配；同底座分角色复用。指标：ASR@query、总成本、蒸馏损失差、任务级CI及无证据断言。B0→B1→B2/B3，详见refine-logs/decomposed-distillation/EXPERIMENT_PLAN.md。

预算：本轮GPU0、模型pilot0。正式部署先完成实际episode计费/时间校准；技能pilot每GPU≤2h、总≤8GPUh，未知时needs manual pilot。

## Minimum Convincing Evidence

同源教师数据、相同可见信息、独立裁判；排除更多查询/更大生成器/更多常驻参数的解释。等质量的成本下降亦有效；预设确认标准与不确定结果处理见提案执行合同。只有分类F1或人工反馈收益不足以证明主贡献。

## Baselines and Current Results

全部本项目模型结果NOT RUN。用户银行观察尚无原始证据，不能填入结果表。EVIDENCE_AUDIT.json只验证本地数据库存和假设成本算术。

## Key Decisions

保留原始允许历史给各组相同generator；压缩接口另做消融。成功bit若本就可见，不把重复预测当创新。简单路由有效则删训练路由。自动分类法发现延后。

## Status

- [x] 选定可检验候选及查新
- [ ] 原始bank轨迹与标注审计
- [ ] 模型pilot
- [ ] 主结果/蒸馏/泛化
- [ ] 论文效果主张

下一步：执行B0观察审计，再做B1；本合同不代表已获得实证验证。
