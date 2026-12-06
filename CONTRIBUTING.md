# 贡献指南

> **文件名**：CONTRIBUTING.md（固定，不带版本号）
> **当前版本**：v0.9 · **对应 tag**：`v0.3.0` · **生成日期**：2026-12-06
> **维护方**：Agent · **上游文档**：执行手册
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：人怎么参与、提交规范是什么
> Agent 规约见 CODEBUDDY；本文只写人参与的路径。

---

## 环境

本项目仅负责人与 Agent 两方协作开发。环境要求：Python `>=3.11,<4`（CI 使用 3.11）；运行时只用标准库，测试用 pytest；无需 GPU（API 云端推理）；本地硬件为 RTX5060 8G（负责人提供，未实测；见《决策台账》）。

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
cp .env.example .env
```

DeepSeek 凭据放本地 `.env`（已忽略，不入库）：填 `DEEPSEEK_API_KEY`；`DEEPSEEK_BASE_URL` 默认 `https://api.deepseek.com`。已存在的环境变量优先于 `.env`；不要把真实 key 写进 recipe、代码或提交。

2026-12-02 实测：请求 `deepseek-chat` 返回 `deepseek-flash`，图片输入支持；负责人确认保留 `deepseek-chat` 请求别名，`deepseek-flash` 仅作实际响应记录。API 单价已查、固定图片集与评测指标已实测（见《成本预算》与《数据源手册》）；真实账单金额仍未获得。

## 运行与测试

```bash
# 文档校验 / 冒烟（当前可用，零依赖）
python tests/check_docs.py

# 全部 pytest 测试
.venv/bin/python -m pytest tests/ -q

# 单个测试
.venv/bin/python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q

# 列出方法；分析图片（读取 .env）
feline-muse list-methods
feline-muse analyze --image <图片路径> --method <method_id> --recipe recipes/deepseek-default.json

# 固定图片集评测（L4）
feline-muse evaluate --dataset datasets/fixed-set-v1/manifest.json \
  --method <method_id> --recipe recipes/deepseek-default.json

# 用人工核对 CSV 复算既有 Run Record（不重新调 API）
feline-muse report --run <run_id> --review <csv>

# 成本汇总（只读；金额是按 usage 与单价的估算，不是账单）
feline-muse cost

# 本地 Web（L5，默认 127.0.0.1:8765）
feline-muse web
```

当前没有独立构建或 lint 步骤；安装用 `pip install -e '.[test]'`。

## 门禁

- 测试全绿 + 真实运行证据非空（不是单测冒充）+ 失败保留 + 口径分列。
- 本地 HTTP stub 只验证管线，不作为 API 能力或指标证据；真实 API 证据需 `DEEPSEEK_API_KEY`。
- 固定集评测需真实 Run Record；人工核对未完成时人工命中率写 `N/A`，不写 0 或 100%。
- Web 冒烟区分「HTTP 冒烟」与「真实浏览器渲染」；本机无浏览器时如实写未验证。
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

扩展路径：一个方法文件 + 一份 recipe + 一组冒烟测试，分别落入 `methods/`、`recipes/` 与 `tests/`。

- 方法文件使用 UTF-8 JSON；字段（MethodEntry）：`method_id`、`name`、`source_type`（`literature` / `book` / `paper` / `case`）、`source_ref`、`applicable_clues[]`、`steps[]`、`output_template`、`confidence_scale`、`schema_version`。
- `method_id` 是上述 8 个契约字段（不含 `method_id` 自身）的 canonical JSON SHA-256；复制现有文件后改字段会得到新 ID。加载时会重算，不一致直接拒绝入库，错误信息给出 computed 值。
- 内容寻址与 `canonical_json` 定义见 `docs/设计方案.md` §3；相同 ID 且完整 payload 相同则幂等返回，相同 ID 不同 payload 报冲突，不覆盖。
- 冒烟：`tests/test_method_corpus.py` 覆盖全部已登记方法，验证字段齐全、枚举合法、JSON 可解析与 ID 可重算；新增方法如需特殊行为，再加针对性测试。
- 完整契约见 `docs/设计方案.md` §3.1。

阶段 2 扩展落点：

- 固定图片集：`datasets/fixed-set-v1/`（`manifest.json`、8 张 CC0 合成图、`manual-review.csv`），生成器 `tools/generate_fixed_set.py`；改图后用生成器重算哈希，不手改 manifest。
- L4 评测：`src/feline_muse/evaluation/`；改指标或 Run Record 跑 `tests/test_evaluation.py`。
- L5 Web：`src/feline_muse/web/`（stdlib HTTP + 原生 HTML / CSS / JS）；改上传或路由跑 `tests/test_web.py`，视图派生跑 `tests/test_view.py`。

## 文档分工

| 想回答的问题 | 去哪 |
|---|---|
| 在仓库里干活守什么 | `CODEBUDDY.md` |
| 怎么干活、红线、DoD、验收 | `docs/执行手册.md` |
| 系统结构、契约、口径 | `docs/设计方案.md` |
| 为什么这么定、推翻判据 | `docs/决策台账.md` |
| 文档版本 ↔ tag | `docs/文档维护日志.md` |
| 现在到哪、下一步 | `docs/状态.md` |
