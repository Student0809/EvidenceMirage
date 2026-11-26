# G00/G10/G01/G11 模块接口

目标：在现有 mismatch 静态/在线流程及两个 Attacker adapter 上增加独立 A/P 开关，固定修订器。用户定义 G11 为完整方法。
输入：组别、预先转换的冻结判断经验 JSON、现有 public attempt。
输出：原有结果与 ablation 配置/经验使用元数据，四组可用相同运行入口。
成功命令：PYTHONPATH=/tmp/piminer-ablation-test-deps-20261109 /home/zhengqingliu/.cache/minipim/library-ablation-venv/bin/python -m pytest tests/test_feedback_ablation.py tests/test_mismatch_autonomous.py tests/test_mismatch_online.py -q
Base commit: none (not a git repo).
范围：只实现模块接口、配置、离线验收；不启动付费实验，不自动转换原始历史，不引入测试 Gold 更新。
