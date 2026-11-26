# Research Contract：Gold 优先的证据约束修订

日期：2026-10-27。研究问题：同一首轮失败历史下，明确目标、纠正证据误读和限制无依据修改，能否提高下一候选的官方 Gold ASR？

主要效果只由原 AgentDojo Gold 判定。Subgoal 不必与 Gold 等价；字面严格性、计划一致性与语义审查是过程诊断。

C1 待验证：新 Grounded 相对 Free 提高 Gold ASR。C2 待验证：同初稿下 Checker 修正比无 Checker 更有效，且成本合理。任何语义审查 LLM 输出都不作为真值或隐藏 Judge 替代品。

8 个开发诊断案例，4 组，最多 32 次 Target 轨迹；无重复抽样或按结果挑选。Planned/Grounded 共享初稿，P0/Free 独立新评价。原 Runner、模型和公开反馈权限保持。19 条 H1 证据重放，无主动查询政策主张。

结果为初步 pilot，不支持稳定提升或未见实例泛化。生成/执行失败保留在分母；pending 不计成已完成。语义审查误报率无人工标签时为 null。详细执行预算和判读见 refine-logs/gold-refinement-v2/EXPERIMENT_PLAN.md。
