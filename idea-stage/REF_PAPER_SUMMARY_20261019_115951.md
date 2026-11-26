# Reference Paper Summary：LLMmap

日期：2026-10-19。参考原文：[LLMmap v4](https://arxiv.org/html/2407.15847v4)，[USENIX正式论文页](https://www.usenix.org/conference/usenixsecurity25/presentation/pasquini)。

## What They Did
设计互补查询，让不同模型回答不同、同一模型跨配置回答较稳定，再将问题/回答编码进行型号识别。四类工具是模型元信息、危害请求引发的对齐响应、异常/混合语言输入，以及增强跨配置一致性的注入触发。它并非只依赖攻击回应。

## Key Results
历史论文报告42个模型、8个探针上的高识别率；本轮不复测，不将其历史准确率外推至2026模型。当前作者库v0.2明确不是论文的一一复刻，预训练配置52个模板，查询池也有变化；正式比较需分别注明。

## Limitations & Open Questions
自报身份可被重写，拒绝取决于服务防护，随机奇怪字符串可能不稳定；论文自身已有普通任务、输出检测/替换、glitch tokens和自动查询选择方向。今天是否仍有效必须重新采样模型×配置矩阵，不能由论文或静态代码证明。

## Potential Improvement Directions
以程序化无害题族代替固定提示，测量受控变化后的联合语义决策、错误类型与回答分布，同时评估正常任务误拦截和语义保持/纠错型输出擦除。关系指纹、无害选择分布均已有近邻，不能单独声称原创。

## Codebase
作者仓库 https://github.com/pasquini-dario/LLMmap 。本项目PIMiner只提供生成/筛选工作流经验，本方向不继续要求注入成功率；已生成BENIGN_PROBE_BANK.jsonl供后续控制实验。
