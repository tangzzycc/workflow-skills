# vllm — L3a vLLM 通用学习与开发（硬件无关）

本层面向 vLLM 本体源码学习、原理教程沉淀与通用社区贡献，不绑定特定 GPU 后端。

> 注意：上游 `vllm/.agents/skills/` 已自带官方开发技能，在 vLLM 仓库内会被自动发现，不重复维护到本层。

## 已收录

| 技能 | 用途 | 挂载范围 |
| --- | --- | --- |
| [vllm-feature-tutorial](vllm-feature-tutorial/SKILL.md) | 为 vLLM 整体、特性或子系统写中文源码教程：跟着一个真实请求走完执行链路，含特性开关对比与实测要求 | 全局（`profiles/default.toml`） |
| [vllm-model-tutorial](vllm-model-tutorial/SKILL.md) | 聚焦模型结构、层排布与张量数据流，结合本地 vLLM 源码与 `model-architecture-diagram` / `sketch-svg` 撰写适合阅读的中文教程（禁用 Mermaid） | 全局（`profiles/default.toml`） |
| [vllm-pr-desc-generator](vllm-pr-desc-generator/SKILL.md) | 根据本地 Git diff 或 GitHub PR，按 vLLM 最新模板生成精简、终态结论式的英文 PR 标题与描述 | 全局（`profiles/default.toml`） |
