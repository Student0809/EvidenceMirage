# Build
F0：旧selection返回9条；现有代码已核对。
F1：JSON选择及动态状态。
F2：派生任务执行与目标评分。
F3：离线回归、样例配置及文档。
不创建git仓库；不启动付费实验。


## 最终状态
F0–F3均passed。无存活实现stub。模型与调度在工程测试中使用明确的合成替身，不作为实验结果。

- JSON enabled开关、非法配置、18/54样本与动态预算、12 workers参数、完整campaign调度数量已验证。
- 18个任务均使用真实初始化器与无动作测试pipeline执行；S13/S14/S16/S17使用真实本地工具完成派生目标并通过评分。
- 46份冻结none/partial/full样例逐条评分一致；剥离goal_facts/normal_facts/branch/role后仍一致。
- 首轮复核发现原生fallback放宽目标条件；改用显式谓词并加入错误备注、新建而非修改付款、失败邀请、额外正文四种负例。S08邮箱参数user_email已通过回归确认。
- 最终40 passed，1条既有第三方Pydantic弃用warning，22.84秒。命令和预算见verification.json；CLI dry-run原始输出见selection_dry_runs.json。
- 使用已有缓存环境和上轮临时dotenv依赖目录，本轮未安装依赖或调用付费模型。

## 语义及范围
完整选择见ASSUMPTIONS.md。保留旧九条默认；M1角色必须明确选择；派生目标无native_gold，派生用户utility未评估；goal_score对新增目标显式核验，原生判分单列；每条仍最多五次；准确对照可选但未实现配对因果统计。

## 复核
首轮1项semantic_undeclared与1项stale row，已修复并记入账本；二轮0项未解决。review_independence=same-family，acceptance_status=provisional。原始两轮回复均保存，不将工程验收解释为方法有效性。
