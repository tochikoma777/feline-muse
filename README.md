# Feline Muse（福尔喵斯）

> **文件名**：README.md（固定，不带版本号）
> **当前版本**：v1.1 · **对应 tag**：`v0.2.0` · **生成日期**：2026-12-04
> **维护方**：Agent · **上游文档**：设计方案 · 执行手册
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：人怎么安装、怎么跑、怎么贡献

灵感来自福尔摩斯的开源观察推理工具：上传静态图片，从结构化侦探方法库选择方法，经多模态 API 产出带依据与置信度的可核对推理链，帮助使用者练习福尔摩斯式观察推理。

> 当前状态：阶段 3 结项与维护已收尾（2026-12-03，纯文档 / 维护，不打 tag）；阶段 4 未开始。L0–L5 已落地；固定图片集 8 张；真实评测 8/8 成功、人工核对 100%；Web HTTP 冒烟 + 浏览器实测；固定集结果不进入单图 UI，当前单图页为三图。见 `docs/状态.md`。

## 亮点

- 结构化侦探方法库：每条方法可枚举、可选、可调用，含来源、适用线索、步骤、输出模板。
- 可核对推理链：每条推理带依据与置信度，不包装成事实定论。
- 只追加观测记录：内容寻址、失败留痕、血缘齐全，可复现。
- L4 固定图片集评测：8 张 CC0 合成图，四项指标；分母为 0 记 `N/A`，失败记录计入运行总数。
- 本地 Web：标准库 HTTP + 原生 HTML / CSS / JS，上传图片、选方法、调用，展示推理链 / 方法覆盖 / 置信度分布；凭据只在服务端读取。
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
.venv/bin/python -m pytest tests/ -q

# 固定图片集评测（需 DEEPSEEK_API_KEY；方法 ID 用 list-methods 查）
feline-muse evaluate --dataset datasets/fixed-set-v1/manifest.json \
  --method <method_id> --recipe recipes/deepseek-default.json

# 本地 Web（默认 127.0.0.1:8765）
feline-muse web
```

环境要求：Python `>=3.11,<4`（CI 使用 3.11）；运行时只用标准库，测试用 pytest；不需要 GPU（API 在云端推理）。本地硬件为 RTX5060 8G（负责人提供，未实测；见《决策台账》）。Web 技术选型见 `docs/设计方案.md` §8。

## 跑真实实验

CLI 已实现并完成 3 次最小真实调用：请求 `model=deepseek-chat`，响应 `model=deepseek-flash`；负责人确认保留请求别名，`deepseek-flash` 仅作实际响应记录。图片输入支持；固定图片集与评测指标已补齐；API 单价已查（见 `docs/记录/成本预算.md`），L4 实际金额未获得（usage 未保存）。口径见 `docs/设计方案.md` §5，真实返回结构见 `docs/记录/数据源手册.md`。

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
| 系统化细节清点（阶段 1 最小调用） | 3 次，每次 5 条 claims；置信度 0.7–0.95 | 单张 64×64 合成图；非固定图片集，不构成评测指标 |
| 系统化细节清点（阶段 2 固定集） | 8 张图 8/8 成功；41 条 claims；5.12 claims/图；依据可追溯率 100%；置信度完整率 100%；人工命中率 100%（41/41） | Run Record `20fdf4c5...`（原始）；补核对 `9e0359c4...`；固定集为 8 张 CC0 合成图；人工核对 41 条全 hit |
| Web 冒烟 | HTTP 200；上传 `scene-01.png` 得到 6 条 claims；`view_id=01e58bfd...` | HTTP 冒烟 + 浏览器实测通过；单图三图，固定集结果走 CLI |

> 未获得写「未获得 + 原因」，不填估算；实测后回填并划掉未获得项。最小真实调用只证明链路，不替代 §5 指标；本地 HTTP stub 不计入。

## 面板 / 可视化

已实现（阶段 2）：`feline-muse web` 启动本地 Web，上传 PNG / JPEG、选方法、选 recipe、调 temperature / max_tokens，调用 L2、写 L3、派生 ViewInference。凭据只在服务端从环境变量读取，不发送到浏览器。单图页三图与对应问句：

| 图 | 回答的问句 |
|---|---|
| 推理链图 | 这张图得出了哪些推理、各自依据与置信度？ |
| 方法覆盖图 | 用了哪些方法、各产出多少线索？ |
| 置信度分布图 | 哪些结论更可信？ |

> 固定集“核对结果”不再放进单图 UI，避免测试数据混入当前图片分析；L4 指标用 `feline-muse report` / Run Record 查看。2026-12-03 浏览器实测通过，当时的旧版四块截图归档于 `docs/记录/截图/阶段-2-web-smoke-2026-12-03.jpeg`；2026-12-04 负责人补当前三图 UI 截图，见 `docs/记录/截图/阶段-3-web-三图-2026-12-04.jpeg`。

## 加一个方法 / 扩展

阶段 1 已落地：方法文件在 `methods/*.json`，调用配置在 `recipes/*.json`，冒烟在 `tests/test_method_corpus.py`。新增方法时复制一个 JSON 并改字段；`method_id` 必须等于 8 个契约字段的 canonical JSON SHA-256，加载时会重算，错误信息会给出计算值。用 `feline-muse list-methods` 查看已登记方法。契约字段见 `docs/设计方案.md` §3.1。

阶段 2 已落地：固定图片集在 `datasets/fixed-set-v1/`（`manifest.json`、8 张 CC0 合成图、`manual-review.csv`），生成器为 `tools/generate_fixed_set.py`；L4 评测用 `feline-muse evaluate`，Run Record 与核对模板写入 `runs/evaluations/`（不入库）。新增或修改固定集时改生成器并重算 `image_sha256`，不要手改 manifest 哈希。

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
| 全部 pytest 测试 | `.venv/bin/python -m pytest tests/ -q` |
| 单个测试文件 | `.venv/bin/python -m pytest tests/test_evaluation.py -q` |
| 单个测试 | `.venv/bin/python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q` |
| 固定图片集评测 | `feline-muse evaluate --dataset datasets/fixed-set-v1/manifest.json --method <method_id> --recipe recipes/deepseek-default.json` |
| 复算人工核对 | `feline-muse report --run <run_id> --review <csv>` |
| 启动本地 Web | `feline-muse web`（默认 `127.0.0.1:8765`） |
| 重生成固定集 | `python tools/generate_fixed_set.py` |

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
