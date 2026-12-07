# Feline Muse（福尔喵斯）

<p align="center">
  <img src="src/feline_muse/web/static/logo.png" alt="Feline Muse" width="120">
</p>

<p align="center"><strong>看见，不等于观察。</strong></p>
<p align="center">上传一张静态图片，选一条侦探方法，得到一条带依据与置信度、可以逐条核对的推理链。</p>

<p align="center">
  <a href="https://github.com/tochikoma777/feline-muse/actions/workflows/pr-smoke.yml"><img src="https://img.shields.io/github/actions/workflow/status/tochikoma777/feline-muse/pr-smoke.yml?branch=main&label=CI&style=flat-square" alt="CI"></a>
  <img src="https://img.shields.io/github/v/tag/tochikoma777/feline-muse?label=version&style=flat-square" alt="version">
  <img src="https://img.shields.io/github/last-commit/tochikoma777/feline-muse?style=flat-square" alt="last commit">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/tochikoma777/feline-muse?style=flat-square" alt="license"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/github/stars/tochikoma777/feline-muse?style=flat-square" alt="stars">
  <img src="https://img.shields.io/github/forks/tochikoma777/feline-muse?style=flat-square" alt="forks">
  <img src="https://img.shields.io/github/issues/tochikoma777/feline-muse?style=flat-square" alt="issues">
  <img src="https://img.shields.io/github/contributors/tochikoma777/feline-muse?style=flat-square" alt="contributors">
  <img src="https://img.shields.io/github/languages/code-size/tochikoma777/feline-muse?style=flat-square" alt="code size">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/runtime-stdlib--only-4B8BBE?style=flat-square" alt="stdlib only">
  <img src="https://img.shields.io/badge/local--first-yes-8A2BE2?style=flat-square" alt="local first">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs welcome">
</p>

Feline Muse（福尔喵斯）是一个本地优先的观察推理工具。上传一张静态图片，选一条结构化侦探方法，模型会按方法给出带依据与置信度的推理线索，并写入可复现的观测记录。

它不替你做结论，只把「为什么这么看」摊开。图片由你主动提供，凭据只留在服务端，记录只追加、可复现。

> 当前状态（2026-12-07）：L0–L5 已交付，项目进入维护态；语义聚合暂缓（不立项），保留确定性的观察摘要 v1。

## 目录

- [特性](#features)
- [界面预览](#preview)
- [快速开始](#quickstart)
- [使用指南](#usage)
  - [配置](#config)
  - [分析一张图片](#analyze)
  - [启动本地 Web](#web)
  - [固定集评测](#evaluate)
  - [复算人工核对](#report)
- [工作原理](#how-it-works)
- [实测结果](#results)
- [扩展](#extend)
- [命令速查](#commands)
- [边界](#limits)
- [贡献](#contributing)
- [License](#license)

<a id="features"></a>

## 特性

- **结构化方法库**：26 条方法，每条含来源、适用线索、步骤、输出模板与置信度口径；可枚举、可选、可调用。
- **可核对推理链**：每条 claim 都带 `evidence` 和 `confidence`；输出是推理线索，不是「已核实」的定论。
- **派生观察摘要**：只聚合现有 claims，给出计数 / 方法覆盖 / 置信度概览与 top 3 原文依据；不新增事实。
- **只追加观测记录**：内容寻址、相同载荷幂等、不同载荷冲突；失败也留痕，血缘字段齐全。
- **固定集评测**：8 张 CC0 合成图、四项指标；分母为 0 记 `N/A`，失败记录计入运行总数与失败数。
- **本地 Web**：标准库 HTTP + 原生 HTML / CSS / JS；上传、选方法、调参数，查看推理链 / 方法覆盖 / 置信度分布；凭据只在服务端读取。
- **可扩展**：新增一条方法 = 一个 JSON + 一份 recipe + 一组冒烟测试。

<a id="preview"></a>

## 界面预览

![Feline Muse 单图三图界面](docs/记录/截图/阶段-5-web-推理链滚动-1280x2000-2026-12-07.png)

单图页固定回答四个问题：

| 图 | 回答的问题 |
|---|---|
| 观察摘要（派生，不是结论） | 这批 claims 的总量、方法覆盖与置信度概览是什么？ |
| 推理链 | 这张图得出了哪些推理、各自依据与置信度？ |
| 方法覆盖 | 用了哪些方法、各产出多少线索？ |
| 置信度分布 | 哪些结论更可信？ |

> 观察摘要在图片预览下方、推理链上方，只做确定性聚合（计数 / 方法覆盖 / 置信度区间 / ≥0.8 条数 / 按置信度 top 3 原文与依据，精确文本去重），不新增事实、不包装成定论。
> 截图为 2026-12-07 浏览器复验版本（1280×2000 长截图，Chromium headless）；观察摘要位于图片预览下方、推理链上方。成功 / 长文本 / 失败态截图使用本地 fixture 注入，未调用真实 API；空态为真实服务页面。
> 固定集的核对结果不进单图 UI，避免测试数据混入当前图片分析；L4 指标用 `feline-muse report` 或 Run Record 查看。

<a id="quickstart"></a>

## 快速开始

五分钟跑起来。前两步不需要 API 凭据；真正分析图片时再填 key。

```bash
git clone https://github.com/tochikoma777/feline-muse.git
cd feline-muse

python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'

# 零依赖的文档校验 / 冒烟
python tests/check_docs.py

# 140 项测试
.venv/bin/python -m pytest tests/ -q

# 本地 Web（默认 http://127.0.0.1:8765）
feline-muse web
```

真实分析前，复制并填写本地配置：

```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
```

环境要求：Python `>=3.11,<4`（CI 使用 3.11）；运行时只用标准库，测试用 pytest；不需要本地 GPU，推理在云端完成。

<a id="usage"></a>

## 使用指南

<a id="config"></a>

### 配置

`.env` 只用于本地，已被 `.gitignore` 忽略；同名环境变量优先于 `.env`。

| 变量 | 必填 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 真实分析时必填 | 只从服务端环境读取，不发送到浏览器 |
| `DEEPSEEK_BASE_URL` | 否 | 默认 `https://api.deepseek.com`；覆盖 recipe 的 `base_url` 时参与 `config_hash` |

调用参数在 `recipes/deepseek-default.json` 中：

| 字段 | 用途 |
|---|---|
| `model` | 请求模型名，默认 `deepseek-chat` |
| `system_prompt` / `user_prompt_template` | 系统提示与用户提示模板；后者必须包含 `{method_block}` |
| `parameters.temperature` | 0–2，越低越稳定保守，越高越发散 |
| `parameters.max_tokens` | 单次输出上限，必须为正整数 |
| `parameters.timeout_seconds` | 请求超时 |
| `image.detail` | 图片细节档位：`auto` / `low` / `high` |

> 实测中请求名为 `deepseek-chat`，响应模型为 `deepseek-flash`；项目保留请求别名，`deepseek-flash` 只作实际响应记录。

<a id="analyze"></a>

### 分析一张图片

```bash
# 先查方法 ID
feline-muse list-methods

# 再分析
feline-muse analyze \
  --image path/to/photo.jpg \
  --method <method_id> \
  --recipe recipes/deepseek-default.json
```

- 产物写入 `runs/observations/<observation_id>.json`；`runs/` 不入库。
- 失败也写记录：`status=failure`、`claims=[]`、`error` 非空，失败不会静默消失。
- `observation_id` 由 `image_sha256 + method_id + api_response_sha256 + config_hash` 的 canonical JSON SHA-256 计算，相同输入可复现。
- `list-methods`、`report` 不需要凭据；`analyze`、`evaluate`、`web` 的真实调用需要 `DEEPSEEK_API_KEY`。
- 未安装包时可用 `PYTHONPATH=src python -m feline_muse ...` 等价运行。

<a id="web"></a>

### 启动本地 Web

```bash
feline-muse web
# 打开 http://127.0.0.1:8765
```

- 默认只绑定 `127.0.0.1`，上传上限 10 MB。
- 可传 `--host` / `--port` / `--methods-dir` / `--recipes-dir` / `--runs-dir`。
- 页面支持上传 PNG / JPEG、选方法、选 recipe、调 `temperature` / `max_tokens`，调用后展示三张图。
- 凭据只在服务端从环境变量读取，不发送到浏览器。
- 固定集结果不进单图 UI；L4 指标走 `report` 或 Run Record。

<a id="evaluate"></a>

### 固定集评测

```bash
feline-muse evaluate \
  --dataset datasets/fixed-set-v1/manifest.json \
  --method <method_id> \
  --recipe recipes/deepseek-default.json
```

四项指标：

| 指标 | 含义 |
|---|---|
| `claims_per_image` | 固定集 claims 总数 ÷ 图片数 |
| `evidence_traceability_rate` | 可回溯到方法 + API 响应哈希的 claims ÷ claims 总数 |
| `confidence_completeness_rate` | 含合法 confidence 的 claims ÷ claims 总数 |
| `manual_hit_rate` | 人工判定命中的 claims ÷ 已核对 claims |

- 分母为 0 时写 `value=null`、`display="N/A"`，不写 0 或 100%。
- 失败记录计入 `total_runs` / `failure_count`，但不伪造 claims。
- Run Record 写 `runs/evaluations/<run_id>.json`，同名 `-review.csv` 是人工核对模板。
- 固定集仅验证管线，不是满意度基准；改图请用生成器重算哈希，不要手改 `manifest.json`。

<a id="report"></a>

### 复算人工核对

```bash
feline-muse report --run <run_id> --review path/to/review.csv
```

核对 CSV 需要三列：`observation_id,claim_index,verdict`，`verdict` 取 `hit` / `miss` / `unreviewed`。`report` 只读既有 Run Record 与 CSV，不重新调用 API；新 Run Record 的 `run_id` 纳入 `review_sha256`，原记录不改。

<a id="how-it-works"></a>

## 工作原理

```
图片 ──SHA-256──▶ L0 输入
                    │
                    ▼
              L1 方法库（26 条）
                    │
                    ▼
         L2 推理（DeepSeek 多模态 API）
                    │
                    ▼
   L3 观测记录（内容寻址 · 只追加 · 失败留痕）
                    │
          ┌─────────┴─────────┐
          ▼                   ▼
   L4 固定集评测         L5 本地 Web
   （四项指标）          （派生视图，不写回）
```

几条不变量贯穿全链路：

- **内容寻址**：方法、观测记录、视图各有自己的 ID 规则；ID 由 canonical JSON 计算。
- **只追加**：相同 payload 幂等返回已有记录，不同 payload 抛冲突，绝不覆盖。
- **失败留痕**：成功记录至少 1 条 claim 且有响应哈希；失败记录 `claims=[]` 且 `error` 非空。
- **派生不写回**：Web 的 `ViewInference` 只读观测记录，引用缺失 ID 时拒绝生成，不产出半截视图。

<a id="results"></a>

## 实测结果

| 场景 | 结果 | 边界 |
|---|---|---|
| 最小真实调用 | 3 次，每次 5 条 claims；置信度 0.7–0.95 | 单张 64×64 合成图；只证明链路，不构成评测指标 |
| 固定集评测 | 8 张图 8/8 成功；41 条 claims；5.12 claims/图；依据可追溯率 100%；置信度完整率 100%；人工命中率 100%（41/41） | Run Record `20fdf4c5...`（原始）；补核对 `9e0359c4...`；8 张 CC0 合成图 |
| Web 冒烟 | HTTP 200；上传 `scene-01.png` 得到 6 条 claims；`view_id=01e58bfd...` | HTTP 冒烟 + 浏览器实测通过；单图三图，固定集结果走 CLI |
| 浏览器视觉复验（2026-12-07） | 1280×800 两栏；≤900px 单栏；推理链 520px 内滚（scrollHeight 1483）；打印 block 展开；空 / 失败 / 长文本正常 | Chromium headless；成功 / 长文本 / 失败态为本地 fixture，不构成 API 证据 |

> 未获得写「未获得 + 原因」，不填估算。最小真实调用只证明链路，不替代固定集指标；本地 HTTP stub 不计入实测。2026-12-07 的浏览器视觉复验只验证布局、滚动与打印，不计入 API 实测。

成本口径：API 单价已查（见 `docs/记录/成本预算.md`）；历史 ObservationRecord 只存响应哈希，L4 历史实际 usage / 账单金额未采集且不回填。阶段 4 P1 起新记录存 usage 与估算金额，可用 `feline-muse cost` 汇总；金额为估算，不是账单。

<a id="extend"></a>

## 扩展

> 语义聚合暂缓（2026-12-07 定案）：当前只保留确定性摘要 v1；若未来要做，需另立新卡并重新评估“不新增事实”。

### 新增一条方法

1. 复制 `methods/` 下任一 JSON，改字段。
2. `method_id` 必须等于 8 个契约字段（`name`、`source_type`、`source_ref`、`applicable_clues`、`steps`、`output_template`、`confidence_scale`、`schema_version`）的 canonical JSON SHA-256；加载时会重算，不一致直接拒绝，错误信息会给出计算值。
3. 用 `feline-muse list-methods` 确认已登记。
4. 跑 `tests/test_method_corpus.py` 冒烟；需要特殊行为时再加针对性测试。

完整契约见 `docs/设计方案.md` §3.1。

### 修改固定集

固定集在 `datasets/fixed-set-v1/`：`manifest.json`、8 张 CC0 合成图、`manual-review.csv`。改图时修改生成器 `tools/generate_fixed_set.py` 并重算 `image_sha256`，不要手改 manifest 哈希。

<a id="commands"></a>

## 命令速查

### 日常使用

| 目的 | 命令 |
|---|---|
| 安装 | `python -m venv .venv && . .venv/bin/activate && python -m pip install -e '.[test]'` |
| 本地配置 | `cp .env.example .env`（填 `DEEPSEEK_API_KEY`；`.env` 不入库） |
| 列出方法 | `feline-muse list-methods` |
| 分析图片 | `feline-muse analyze --image <路径> --method <method_id> --recipe recipes/deepseek-default.json` |
| 启动 Web | `feline-muse web`（默认 `127.0.0.1:8765`） |
| 固定集评测 | `feline-muse evaluate --dataset datasets/fixed-set-v1/manifest.json --method <method_id> --recipe recipes/deepseek-default.json` |
| 复算人工核对 | `feline-muse report --run <run_id> --review <csv>` |
| 成本汇总（只读） | `feline-muse cost`（按今日 / 本月 / 全部，金额为估算，不是账单） |

### 维护与开发

| 目的 | 命令 |
|---|---|
| 文档校验 / 冒烟（零依赖） | `python tests/check_docs.py` |
| 全部 pytest | `.venv/bin/python -m pytest tests/ -q` |
| 单个测试文件 | `.venv/bin/python -m pytest tests/test_evaluation.py -q` |
| 单个测试 | `.venv/bin/python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q` |
| 重生成固定集 | `python tools/generate_fixed_set.py` |
| JSON 语法检查 | `python -m json.tool <文件>` |

当前没有独立构建或 lint 步骤；安装即 `pip install -e '.[test]'`。

<a id="limits"></a>

## 边界

Feline Muse 输出的是推理线索，不是事实判决。请把每一条 claim 当作「值得核对的假设」，而不是结论。

首版不做：

1. 视频 / 实时 AI 眼镜
2. 模型微调与本地部署
3. 把推理包装成已核实事实（刑侦方法库完整保留、照常调用）
4. 多用户 / 在线服务
5. 未经授权的自动数据采集（只处理用户主动提供的图片）

这是一个本地单用户工具，不是在线服务。口径分列与推翻判据见 `docs/决策台账.md`。

<a id="contributing"></a>

## 贡献

欢迎提交新方法、新 recipe、测试与文档修订。开始前请读 `CONTRIBUTING.md`，并遵守几条硬约束：

- 一类一提交，按路径显式 `git add`，不用 `git add -A`；禁止 `git clean -fd`。
- 新增方法必须通过 `method_id` 重算与 `tests/test_method_corpus.py`。
- 不提交 `DEEPSEEK_API_KEY`、`.env`、用户图片、API 原始响应或 `runs/` 产物。
- `python tests/check_docs.py` 必须通过。

更多设计、决策与状态记录在 `docs/`。

<a id="license"></a>

## License

[MIT](LICENSE) © Feline Muse contributors

---

<p align="center"><sub>You see, but you do not observe. —— 福尔喵斯</sub></p>
