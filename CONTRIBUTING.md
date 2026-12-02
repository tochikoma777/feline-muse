# 贡献指南

> **文件名**：CONTRIBUTING.md（固定，不带版本号）
> **当前版本**：v0.2 · **对应 tag**：`—` · **生成日期**：2026-12-02
> **维护方**：Agent · **上游文档**：执行手册
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：人怎么参与、提交规范是什么
> Agent 规约见 CODEBUDDY；本文只写人参与的路径。

---

## 环境

本项目仅负责人与 Agent 两方协作开发。环境要求：Python `>=3.11,<4`（CI 使用 3.11）；无需 GPU（API 云端推理）；本地硬件为 RTX5060 8G（负责人提供，未实测；见《决策台账》）。DeepSeek API 凭据由负责人提供，当前未获得（阶段 1 尚未提供）。

## 运行与测试

```bash
# 文档校验 / 冒烟（当前可用，零依赖）
python tests/check_docs.py

# 全部 pytest 测试（需 pytest）
python -m pytest tests/ -q

# 单个测试（需 pytest）
python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q

# 真实实验：阶段 1 起实现，当前不运行
```

当前未配置构建或 lint 命令。

## 门禁

- 测试全绿 + 真实运行证据非空（不是单测冒充）+ 失败保留 + 口径分列。
- 部分 / 未达必须写原因与再评估信号；未做到与做到了分开写。
- 外部参考不作为验收门槛；实测后回填并划掉未获得项。
- 待确认项 ≤1。

## 提交规范

- 一类一提交；按路径显式 `git add`，不用 `git add -A`。
- 禁止 `git clean -fd`；删除先列清单等确认。
- tag 只由代码里程碑触发，由负责人拍板；纯文档刷新不打 tag；tag 指向代码提交。
- 代码 / 配置 / CLI 输出 / 字段名用英文；说明文档用中文；README 为权威，翻译版不产生新结论。
- CHANGELOG 只记录 tag 交付；无 tag 的文档刷新不记条目。

## 贡献一个方法 / 功能

扩展路径：一个方法文件 + 一份 recipe + 一组冒烟测试。

- 方法文件使用 UTF-8 JSON；字段（MethodEntry）：`method_id`、`name`、`source_type`（`literature` / `book` / `paper` / `case`）、`source_ref`、`applicable_clues[]`、`steps[]`、`output_template`、`confidence_scale`、`schema_version`。
- 内容寻址与 `canonical_json` 定义见 `docs/设计方案.md` §3；相同 ID 且完整 payload 相同则幂等返回，相同 ID 不同 payload 报冲突，不覆盖。
- 冒烟：新增方法必须附带至少一组冒烟测试，验证字段齐全、枚举合法、JSON 可解析与 ID 可重算。
- 完整契约见 `docs/设计方案.md` §3.1。

## 文档分工

| 想回答的问题 | 去哪 |
|---|---|
| 在仓库里干活守什么 | `CODEBUDDY.md` |
| 怎么干活、红线、DoD、验收 | `docs/执行手册.md` |
| 系统结构、契约、口径 | `docs/设计方案.md` |
| 为什么这么定、推翻判据 | `docs/决策台账.md` |
| 文档版本 ↔ tag | `docs/文档维护日志.md` |
| 现在到哪、下一步 | `docs/状态.md` |
