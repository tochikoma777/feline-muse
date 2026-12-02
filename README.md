# Feline Muse（福尔喵斯）

> **文件名**：README.md（固定，不带版本号）
> **当前版本**：v0.6 · **对应 tag**：`v0.1.0` · **生成日期**：2026-12-02
> **维护方**：Agent · **上游文档**：设计方案 · 执行手册
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：人怎么安装、怎么跑、怎么贡献

灵感来自福尔摩斯的开源观察推理工具：上传静态图片，从结构化侦探方法库选择方法，经多模态 API 产出带依据与置信度的可核对推理链，帮助使用者练习福尔摩斯式观察推理。

> 当前状态：阶段 1 已收尾（tag `v0.1.0`）；阶段 2 未开始。L0–L3 + CLI 已完成，真实 DeepSeek 图片调用已通过（请求 `deepseek-chat` → 响应 `deepseek-flash`）；评测指标待固定图片集。见 `docs/状态.md`。

## 亮点

- 结构化侦探方法库：每条方法可枚举、可选、可调用，含来源、适用线索、步骤、输出模板。
- 可核对推理链：每条推理带依据与置信度，不包装成事实定论。
- 只追加观测记录：内容寻址、失败留痕、血缘齐全，可复现。
- 本地优先：本地 Web 应用，用户主动提供的图片才处理。
- 可扩展：一个方法文件 + 一份 recipe + 一组冒烟测试即可贡献新方法。

## 五分钟上手

当前可跑（L0–L3 离线闭环；真实 API 需凭据）：

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
cp .env.example .env

# 文档校验 / 冒烟（零依赖）
python tests/check_docs.py

# 全部测试
python -m pytest tests/ -q
```

环境要求：Python `>=3.11,<4`（CI 使用 3.11）；运行时只用标准库，测试用 pytest；不需要 GPU（API 在云端推理）。本地硬件为 RTX5060 8G（负责人提供，未实测；见《决策台账》）。Web 技术选型见 `docs/设计方案.md` §8。

## 跑真实实验

CLI 已实现并完成 3 次最小真实调用：请求 `model=deepseek-chat`，响应 `model=deepseek-flash`；负责人确认保留请求别名，`deepseek-flash` 仅作实际响应记录。图片输入支持；API 单价、固定图片集与评测指标未获得。口径见 `docs/设计方案.md` §5，真实返回结构见 `docs/记录/数据源手册.md`。

```bash
cp .env.example .env
# 编辑 .env：填 DEEPSEEK_API_KEY；DEEPSEEK_BASE_URL 默认 https://api.deepseek.com
feline-muse list-methods
feline-muse analyze --image <图片路径> --method <method_id> --recipe recipes/deepseek-default.json
```

`.env` 已被 `.gitignore` 忽略；已存在的环境变量优先于 `.env`。`DEEPSEEK_BASE_URL` 覆盖 recipe 的 `base_url` 时会参与 `config_hash`。未安装包时可用 `PYTHONPATH=src python -m feline_muse ...` 等价运行。产物写入 `runs/observations/<observation_id>.json`；失败也写记录。`runs/` 不入库。

## 实测结果

| 方法 | 指标 | 边界 |
|---|---|---|
| 系统化细节清点 | 最小真实调用通过：3 次，每次 5 条 claims；置信度 0.7–0.95 | 单张 64×64 合成图；非固定图片集，不构成评测指标 |
| — | 固定图片集指标：未获得（待固定图片集） | — |

> 未获得写「未获得 + 原因」，不填估算；实测后回填并划掉未获得项。最小真实调用只证明链路，不替代 §5 指标；本地 HTTP stub 不计入。

## 面板 / 可视化

未实现（阶段 2 起）。规划的四类图与对应问句见 `docs/设计方案.md` §6：

| 图 | 回答的问句 |
|---|---|
| 推理链图 | 这张图得出了哪些推理、各自依据与置信度？ |
| 方法覆盖图 | 用了哪些方法、各产出多少线索？ |
| 置信度分布图 | 哪些结论更可信？ |
| 核对结果图 | 人工核对命中多少？ |

## 加一个方法 / 扩展

阶段 1 已落地：方法文件在 `methods/*.json`，调用配置在 `recipes/*.json`，冒烟在 `tests/test_method_corpus.py`。新增方法时复制一个 JSON 并改字段；`method_id` 必须等于 8 个契约字段的 canonical JSON SHA-256，加载时会重算，错误信息会给出计算值。用 `feline-muse list-methods` 查看已登记方法。契约字段见 `docs/设计方案.md` §3.1。

## 命令速查

| 目的 | 命令 |
|---|---|
| 安装（本地） | `python -m venv .venv && . .venv/bin/activate && python -m pip install -e '.[test]'` |
| 本地配置 | `cp .env.example .env`（填 `DEEPSEEK_API_KEY`；`.env` 不入库） |
| 恢复状态并开工 | `/start` |
| 阶段收尾 | `/end` |
| 列出方法 | `feline-muse list-methods` |
| 分析图片 | `feline-muse analyze --image <图片路径> --method <method_id> --recipe recipes/deepseek-default.json` |
| 文档校验 / 冒烟（零依赖） | `python tests/check_docs.py` |
| 全部 pytest 测试 | `python -m pytest tests/ -q` |
| 单个测试 | `python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q` |

当前没有独立构建或 lint 步骤；安装用 `pip install -e '.[test]'`。

## 边界与不做项

首版不做：① 视频 / 实时 AI 眼镜 ② 模型微调与本地部署 ③ 把推理包装成已核实事实（刑侦方法库完整保留、照常调用）④ 多用户 / 在线服务 ⑤ 未经授权的自动数据采集（用户主动提供的图片可观察推理）。

口径分列与推翻判据见 `docs/决策台账.md`。

## 文档

| 想回答的问题 | 去哪 |
|---|---|
| 我要什么、哪些已拍板 | `docs/参考/原始需求.md` |
| 为什么这么定、代价、推翻判据 | `docs/决策台账.md` |
| 系统长什么样、为什么 | `docs/设计方案.md` |
| 怎么干活、红线、DoD、验收 | `docs/执行手册.md` |
| 文档版本 ↔ tag | `docs/文档维护日志.md` |
| 现在到哪、下一步 | `docs/状态.md` |
| 在仓库里干活守什么 | `CODEBUDDY.md` |
| 人怎么参与、提交规范 | `CONTRIBUTING.md` |
