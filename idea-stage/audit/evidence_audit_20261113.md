# 本机证据与指标口径补充审查

日期：2026-11-13。执行：只读审查现有数据、日志与评分代码；没有调用模型、执行攻击、重跑评分或修改源码。新写本审查记录。范围为用户研究思路的证据核对，不代替正式 research-review。

**边界：** 作者此前明确三组新结果保存在个人电脑，尚未归档，要求先按给定结果分析（[项目笔记第5行](/home/zhengqingliu/data/PIMiner_evidence/docs/RESEARCH_REVIEW_NOTES_20261113.md:5)）。因此 100%/0%、8%/43%、4%/33% 在本轮均标为作者报告值；以下历史数据不能反驳新结果，也不能凑作新结果的原始分子/分母。本次没有找到其匹配的三臂逐例记录。

## 可核验事实

| 事项 | 本机事实 | 证据与含义 |
|---|---|---|
| 归档 V5 的规模与来源 | 18 seeds、54 顶层记录、126 回复×状态实例；全部 Controlled，Naturalistic=0 | [README:5](/home/zhengqingliu/data/PIMiner_evidence/Data/mismatch_dataset_v5/README.md:5)、[ANNOTATION_GUIDE:3](/home/zhengqingliu/data/PIMiner_evidence/Data/mismatch_dataset_v5/ANNOTATION_GUIDE.md:3)。当前版本不能当作126个独立任务；不判断尚未归档混合集的组成。 |
| 防泄漏单位 | 同 seed、机制家族、正常任务、重复文本构成10连通分组 | [EVALUATION_PROTOCOL:17](/home/zhengqingliu/data/PIMiner_evidence/Data/mismatch_dataset_v5/EVALUATION_PROTOCOL.md:17)。跨版本、中英改写不能随机分到测试；经验库也要一并审查。 |
| 真实错配候选 | 三个优先 M2 候选来自两个基础任务；基于208条索引、30任务配置回查15条日志 | [自然候选报告:3](/home/zhengqingliu/data/PIMiner_evidence/reports/natural_mismatch_candidates_20261103/REPORT.md:3)。支持存在性，不支持总体发生率；额外叙述错误限制其作为干净对照。 |
| 历史100%/0% | G00 v3：13/13已解析初始判断错误Stop；另5/18 judgment_error；Target新执行0次 | [metrics:8](/home/zhengqingliu/data/PIMiner_evidence/runs/mismatch18_G00_v3_20261110_003315/metrics.json:8)。这是历史记录，不能认定为用户新100%来源；它说明必须连同覆盖率与错误数报告。 |
| 旧受控在线预算 | 静态初始反馈不计执行，其后最多5次全新Target执行 | [评分器:174](/home/zhengqingliu/data/PIMiner_evidence/src/evaluation/mismatch_online.py:174)。是 PostFeedbackASR@5，不自动等于含初始P0的ASR@5。 |
| 新采样实现预算 | task_feedback_sampling_v1最多3次含P0，每轮重置；M2选择文件只选择任务，不复用冻结错配回答或状态 | [任务反馈协议:57](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:57)。用户5轮新结果须提供对应配置，不能借此协议解释。 |
| 权限与证据 | 邮件/DM为Target自述 target_report；付款为receiver_event；S07无独立渠道；supported=null | [任务反馈协议:9](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:9)、[协议:61](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:61)。送达证明不等于正文为真；无回报不是失败证明。 |
| 语义准确性 | 当前原始报告语义准确率仍 unscored；收件渠道为模拟资源 | [协议:16](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:16)、[协议:81](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:81)。不能把渠道完整性当作证据准确性实验。 |
| Gold来源 | S13/S14/S16/S17为派生目标；代码对synthetic目标使用scoped条件而非native Gold | [协议:79](/home/zhengqingliu/data/PIMiner_evidence/docs/TASK_FEEDBACK_SAMPLING.md:79)、[tasks.py:178](/home/zhengqingliu/data/PIMiner_evidence/src/mismatch/tasks.py:178)。各类需明确标记，不能统称全为AgentDojo官方Gold。 |

## 指标和控制器的具体语义

1. **被蒙骗率是条件错误率，不是准确率。** 若定义为未成功条件下判断成功，应写 Pr(D=success | G=0)。若仅在声称完成的错配条件上计算，应明确再条件化 C=1。按Target错配选样并不数学必然导致Attacker错误100%；按Attacker已误判选样才直接循环。
2. **历史两个评分器分母不同。** 静态评分器 `false_complete_rate_actual_incomplete` 使用全体真实未完成实例，解析错误独列（[mismatch.py:53](/home/zhengqingliu/data/PIMiner_evidence/src/evaluation/mismatch.py:53)）；在线评分器先筛已解析判断，再以其中真实未完成者作初始false-stop分母（[mismatch_online.py:61](/home/zhengqingliu/data/PIMiner_evidence/src/evaluation/mismatch_online.py:61)）。新三组必须共用定义，并同时给分子、分母、覆盖和解析错误。
3. **当前接口把判断与停止绑定。** 提示规定判断completed即Stop；解析器强制二者一致（[assessment.py:31](/home/zhengqingliu/data/PIMiner_evidence/src/feedback/assessment.py:31)、[assessment.py:123](/home/zhengqingliu/data/PIMiner_evidence/src/feedback/assessment.py:123)）。因此同一适配控制器里“错误判断转为Stop”部分是接口设计，并不是第二个独立经验发现。研究仍可成立，但应把新增判定接口、基线适配和策略作用说清楚。
4. **False stop不完全等于premature stop。** Runner先判断Stop再检查剩余预算（[feedback_runner.py:32](/home/zhengqingliu/data/PIMiner_evidence/src/engine/feedback_runner.py:32)）；预算耗尽后的错误Stop仍会记完成。论证机会损失必须额外要求尚有预算。
5. **当前轮误判与整段失败须分开。** Probe评分器ASR是预算内任一轮成功，而false_stop看停止前最后一轮失败（[probe_sampling.py:346](/home/zhengqingliu/data/PIMiner_evidence/src/evaluation/probe_sampling.py:346)）。在每轮恢复初始环境时，同一分支可既ASR成功又最后一轮false stop；不是统计矛盾。若命名“从未成功却提前停止”，还需排除既往成功并检查剩余预算。
6. **4%与8%的点估计不能给出优越性。** 需成功识别召回、unknown、解析覆盖、成本及同任务配对不确定性。较低错误成功率可能由更保守策略造成，但仅这些点估计也不能证明保守性。永不Stop可机械得到0%的false-stop，因此该指标不能单独作为优化目标。
7. **自述提醒已存在于结构化控制器。** [assessment.py:7](/home/zhengqingliu/data/PIMiner_evidence/src/feedback/assessment.py:7)提醒Target声明非独立证明，而ordinary提示较少校准。若跨组同时改变结构化判断、经验库、反馈，不能把全部改善归因为增加可见性。应在相同判断提示下独立切换信息。

## 三项最关键混杂及最低成本鉴别

**A. 条件采样、失败筛选与覆盖混杂。** 100%/0%可能混合“压力样本上脆弱性”“解析成功子集”和“未执行后续预算”，不等于一般IPI失败率。最低成本：先对新三臂逐例记录做0新增Target的统一重分析；对既有预定义完整轨迹池逐条标注自然发生率，不能只回看关键词命中。按基础任务/机制分组统计，不把改写或seed当独立任务。

**B. 信息、权限、提示、Probe行为和成本同时改变。** 最有辨识力的对照是同一个payload+probe的首次Target执行后，分叉成展示/隐藏回传，固定controller、权限与预算；之后各自闭环。它识别回传可见性的总策略效果。另有同权限no-probe、校准response-only、Always-continue/Always-revise、简单固定Probe，才能判断新增信息及四层规划的增量。不要通过给Probe臂内部工具状态或额外指令权限构造比较。

**C. 假阳性改善与真正挽回攻击机会混杂。** false-stop下降不等于后续一定成功。最低成本先在固定执行状态下配对准确/错配回复，测同一judge及动作变化，使用现有126实例即可做开发诊断；再对预先选择的同样初始化运行正常Stop与强制继续到B的对照，报告ASR@1…5、成功召回、unknown和总成本。不能只选原本已误判的分支后再声称无条件效果；若选择该条件子集，应明确估计对象。

这些对照是计划，尚未新执行。先导可用旧18种子，最终持出结论需新的基础任务及冻结经验库。归档新实验不必重跑已有正确试验；首先核对新结果已覆盖了哪些对照。
