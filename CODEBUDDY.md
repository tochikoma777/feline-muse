# CODEBUDDY.md

This file provides guidance to CodeBuddy Code when working with code in this repository.

> **文件名**：CODEBUDDY.md（固定，不带版本号）
> **当前版本**：v1.10 · **对应 tag**：`v0.3.0` · **生成日期**：2026-12-07
> **维护方**：Agent · **上游文档**：执行手册 · 设计方案
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：在这个仓库里干活要守什么

---

## 0. 常用命令

| 目的 | 命令 |
|---|---|
| 安装（本地） | `python -m venv .venv && . .venv/bin/activate && python -m pip install -e '.[test]'` |
| 本地配置 | `cp .env.example .env`（填 `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL`；`.env` 不入库） |
| 恢复状态并开工 | `/start` |
| 阶段收尾 | `/end` |
| 环境自检 | `python --version`（要求 `>=3.11,<4`） |
| 列出方法 | `feline-muse list-methods` |
| 分析图片（读取 `.env`） | `feline-muse analyze --image <路径> --method <method_id> --recipe recipes/deepseek-default.json` |
| 固定图片集评测（L4） | `feline-muse evaluate --dataset datasets/fixed-set-v1/manifest.json --method <method_id> --recipe recipes/deepseek-default.json` |
| 复算人工核对（L4） | `feline-muse report --run <run_id> --review <csv>` |
| 成本汇总（只读） | `feline-muse cost`（`--runs-dir runs`；金额为估算，不是账单） |
| 启动本地 Web（L5） | `feline-muse web`（默认 `127.0.0.1:8765`） |
| 重生成固定集 | `python tools/generate_fixed_set.py` |
| 文档校验 / 冒烟（零依赖） | `python tests/check_docs.py` |
| 跑全部 pytest 测试 | `.venv/bin/python -m pytest tests/ -q` |
| 跑单个测试文件 | `.venv/bin/python -m pytest tests/test_evaluation.py -q` |
| 跑单个测试 | `.venv/bin/python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q` |
| 方法 / recipe JSON 语法检查 | `python -m json.tool <文件>` |

> `python tests/check_docs.py` 只用标准库，系统 Python 可直接跑；pytest 需要项目 venv——未激活时用 `.venv/bin/python`，否则可能命中未安装 pytest 的系统解释器。真实 `analyze` 从 `os.environ` 读取 `DEEPSEEK_API_KEY`；CLI 会把当前目录的 `.env` 注入环境变量，已存在的环境变量优先；`list-methods` 与 `report` 在加载 `.env` 前返回，不需要凭据。`DEEPSEEK_BASE_URL` 覆盖 recipe 的 `base_url` 时参与 `config_hash`。当前 `.env` 已配置（不入库）。未安装包时用 `PYTHONPATH=src python -m feline_muse ...` 等价运行。`analyze` / `evaluate` 都支持 `--methods-dir` / `--runs-dir`，`evaluate` 另有 `--dataset` / `--review`；`report` 用既有 Run Record + 人工核对 CSV 复算，不调 API，支持 `--runs-dir`；`web` 支持 `--host` / `--port` / `--methods-dir` / `--recipes-dir` / `--runs-dir`。L4 Run Record 写 `runs/evaluations/<run_id>.json`，核对模板为同名 `-review.csv`；Web 默认只绑 `127.0.0.1`，凭据只在服务端读取。`tests/test_docs.py` 只是以子进程复跑 `check_docs.py`；L0–L5 的覆盖在 `test_input/test_methods/test_inference/test_records/test_cli/test_evaluation/test_view/test_web`，env 注入在 `test_dotenv`，共享夹具在 `tests/helpers.py`。没有独立构建或 lint 步骤。`/start`、`/end` 的边界不得删。

> 开工唯一入口是 `/start`（`.codebuddy/commands/start.md`）：读 `docs/状态.md` → 解析 `docs/任务卡/` 中阶段编号最大且未完成的卡；无卡或挂起则停下上报，不自行设计下一阶段。项目已于 2026-12-07 结项，`docs/任务卡/` 无当前卡；语义聚合定案为暂缓（不立项），维护态。历史卡归档在 `tmp/任务卡-*.md`。

## 1. 这个仓库是什么

本地 Web 工具：上传静态图片 → 从结构化侦探方法库选方法 → 调多模态 API（默认 DeepSeek，图片能力已实测）→ 产出带依据与置信度的可核对推理链。

当前实现：L0–L5 已落地；阶段 1 完成 3 次真实调用（响应 `deepseek-flash`），阶段 2 已完成 8 张固定集评测（8/8 成功、41 claims、人工 100%）与 Web HTTP 冒烟 + 浏览器实测；阶段 2 已收尾（tag `v0.2.0`），阶段 3 结项与维护已收尾（2026-12-03，纯文档 / 维护，不打 tag）；阶段 4 已收尾（2026-12-06，tag `v0.3.0`）：usage / 估算金额入记录、超限提醒、`cost` 命令、后端派生观察摘要；P3 浏览器视觉复验未验证（无浏览器）。阶段 5 已收尾（2026-12-07，纯文档 / 视觉复验，不打 tag）：浏览器视觉复验通过（Chromium headless；成功 / 长文本 / 失败态为本地 fixture，未调 API）；P2 摘要边界已登记。阶段 6 已结项（2026-12-07）：语义聚合暂缓（不立项），项目进入维护态，无进行中阶段。L6 扩展文档仍为设计。

架构骨架：L0 输入 → L1 方法库 → L2 推理 → L3 记录（只追加）→ L4 评测 → L5 视图 → L6 扩展。

数据流：图片 → `image_sha256` → 选 `MethodEntry` → 调 API → 写 `ObservationRecord`（失败也写）→ L4 固定集评测与 `EvaluationRun`（可跳过）→ L5 派生 `ViewInference` → Web（可跳过）。L0–L3 必过。

当前真实目录：`src/feline_muse/`（input / methods / inference / records / evaluation / web / analyze / CLI，根级 canonical / dotenv / errors）、`methods/`（26 条）、`recipes/`、`datasets/fixed-set-v1/`（8 张）、`tools/`、`tests/`、`docs/` 与工作流命令；`runs/` 运行时生成且不入库，`tmp/` 是本地归档且被忽略。

三契约 + L4 产物：`MethodEntry`（内容寻址、可选可调用）· `ObservationRecord`（唯一真值、只追加、失败留痕）· `ViewInference`（派生、不写回）· `EvaluationRun`（L4 只追加、指标可复算、带可比性矩阵）。

代码级不变量：产物内容寻址；记录只追加、相同 payload 幂等、不同 payload 冲突；血缘齐全（图片哈希、方法 ID、模型、API 响应哈希、配置哈希）；失败也写记录。

### 1.1 请求路径（代码级）

> 行号以 2026-12-07 的 `master` 为准；代码移动后行号会漂移，定位时以函数 / 类名为准。

`cli.main`（`src/feline_muse/cli.py:219`）→ `analyze_image`（`src/feline_muse/analyze.py:108`）
→ `load_image`（`src/feline_muse/input/image.py:34`，魔数校验 PNG/JPEG 并算 SHA-256）
→ `MethodLibrary.from_directory`（`src/feline_muse/methods/library.py:50`，只读顶层 `*.json`）
→ `load_recipe`（`src/feline_muse/inference/recipe.py:153`，`DEEPSEEK_BASE_URL` 覆盖 `base_url` 并进入 `config_hash`）
→ `analyze_asset`（`src/feline_muse/analyze.py:89`，Web 与 L4 复用同一 L2–L3 入口）
→ `build_user_prompt`（`src/feline_muse/analyze.py:48`，`_method_block` 在 :35 把方法字段填入 `{method_block}`）
→ `DeepSeekClient.analyze`（`src/feline_muse/inference/client.py:127`，`_parse_success` 在 :91，失败经 `_failure` 返回 `InferenceOutcome`）
→ `build_observation_record`（`src/feline_muse/analyze.py:54`，成功/失败都构造记录）
→ `ObservationStore.append`（`src/feline_muse/records/store.py:58`，写 `runs/observations/<observation_id>.json`）。

### 1.2 不变量落点

- `observation_id` = `image_sha256` + `method_id` + `api_response_sha256` + `config_hash` 的 canonical JSON SHA-256（`src/feline_muse/canonical.py:39`）。
- 幂等/冲突比较忽略 `created_at`；同 ID 同 payload 返回已有记录，不同 payload 抛 `RecordConflictError`（`src/feline_muse/records/store.py:26,68-72`）。
- 落盘先写临时文件再 `os.link`，避免半写文件（`src/feline_muse/records/store.py:76-100`）。
- 成功记录至少 1 条 claim 且必须有 `api_response_sha256`；失败记录 `claims=[]` 且 `error` 非空（`src/feline_muse/records/model.py:107-112`）。失败记录不得带 `usage` / `estimated_cost_cny`（同文件 81-82）。
- L4：`run_id` = `dataset_sha256` + `method_id` + `config_hash` + 排序后的 `observation_ids` + `review_sha256` 的 canonical SHA-256；分母为 0 的指标写 `value=null` + `display="N/A"`；失败记录计入 `total_runs` / `failure_count`，不伪造 claims（`src/feline_muse/evaluation/run.py`、`metrics.py`）。`EvaluationStore.append` 的幂等比较忽略 `generated_at`（`src/feline_muse/evaluation/store.py:26,79`）。
- L5：`view_id` = 去重排序后的 `observation_ids` + `view_schema_version` 的 canonical SHA-256；只派生、不写回；引用缺失记录抛 `ViewNotFoundError`（`src/feline_muse/web/view.py`）。

### 1.3 L4 / L5 模块分工

| 文件 | 职责 |
|---|---|
| `evaluation/dataset.py` | 校验 `manifest.json`：schema、图片 `sha256`、文件名必须是 manifest 目录内的纯文件名 |
| `evaluation/metrics.py` | 四项指标、分母为 0 的 `N/A` 规则、claim-level 核对 CSV 读取 |
| `evaluation/model.py` | `EvaluationRun` 契约校验 |
| `evaluation/run.py` | 跑固定集、组装 Run Record、`report` 用既有记录复算 |
| `evaluation/store.py` | `runs/evaluations/` 只追加存储与核对模板路径 |
| `web/server.py` | stdlib HTTP；GET `/api/health`、`/api/methods`、`/api/recipes`、`/api/observations/<id>`，POST `/api/analyze`；上传上限 10 MB |
| `web/view.py` | 由 observation ID 读取记录并派生、校验 `ViewInference`；`summary`（`_build_summary`，view.py:79）只做确定性聚合：claim 计数、方法覆盖（按 claims 降序）、置信度 min/max、`≥0.8` 条数、按置信度 top 3（原文精确去重），不新增事实；`view_id` 不含 `generated_at` |
| `web/static/` | 原生 HTML / CSS / JS 单页，无前端构建步骤 |

`run_evaluation` 与 `web` 的 `/api/analyze` 都调用 `analyze_asset`，因此两者共享同一 L2–L3 写记录路径；`analyze_image` 只是路径形式的 L0–L3 包装。

`cost.py` 是 L3 之后的只读聚合，不参与分析路径：`iter_records` 读取 `runs/observations/*.json`，`summarize_costs` 按北京时间今日 / 本月 / 全部汇总 `estimated_cost_cny`，只统计带该字段的记录；该字段仅在成功且拿到 usage 时写入，失败记录按契约不带 usage / 金额，历史记录不回填；金额是估算，不是账单。

## 2. 权威顺序与冲突

- 对 Agent：`任务卡 > CODEBUDDY.md > 执行手册 > 设计方案 > 决策台账 > 其他文档`。
- 对决策：`负责人当场拍板 > 决策台账已定条目 > 设计方案 > Agent 推演`。
- 权威顺序只决定「听谁的」，不决定「谁对」；高优先级文档也可能与代码或自身矛盾，仍按冲突处理。
- 冲突即停：引双方原文 + 倾向，等负责人裁决后回写文档与任务卡，不自行取舍。
- 高优先级没说、低优先级有规定 → 按低优先级执行，报告注明来源。

## 3. 红线

- 不自行裁决冲突、不开始下一阶段、不替负责人拍板。
- 不把推理包装成已核实事实；输出只给推理线索 + 依据 + 置信度。
- 不做未经授权的自动数据采集；用户主动提供的图片可观察推理。
- 失败 / 中断留痕，不伪造产物；估算与实测分列，未获得写「未获得 + 原因」。
- 不提交 API key、`.env`、用户图片、API 原始响应或 `runs/` 产物；本地 `.env` 可注入环境变量，`.env.example` 可入库，凭据只从环境变量读取。
- 一类一提交；显式 `git add`；禁止 `git clean -fd`；删除先列清单等确认。
- tag 只由代码里程碑触发，指向代码提交；纯文档刷新不打 tag。
- 代码 / 配置 / CLI 输出 / 字段名用英文；说明文档用中文。
- 首版不做视频 / 实时 AI 眼镜、不做微调与本地部署、不做多用户 / 在线服务；刑侦方法库完整保留。

## 4. 模块地图与「改哪跑什么」

| 改动模块 | 必须覆盖的测试范围 |
|---|---|
| `docs/` | `python tests/check_docs.py` |
| `src/feline_muse/input/` | `tests/test_input.py` |
| `src/feline_muse/methods/` | `tests/test_methods.py` |
| `methods/` | `tests/test_method_corpus.py` |
| `recipes/` | `tests/test_inference.py` |
| `src/feline_muse/inference/` | `tests/test_inference.py`（真实 API 能力仍需凭据实测） |
| `src/feline_muse/records/` | `tests/test_records.py` |
| `src/feline_muse/cli.py` / `analyze.py` | `tests/test_cli.py` |
| `src/feline_muse/dotenv.py` | `tests/test_dotenv.py` |
| `src/feline_muse/cost.py` | `tests/test_cost.py` |
| `src/feline_muse/evaluation/` | `tests/test_evaluation.py` |
| `src/feline_muse/web/` | `tests/test_view.py`、`tests/test_web.py` |
| `datasets/fixed-set-v1/` / `tools/generate_fixed_set.py` | `tests/test_evaluation.py`（哈希、规模、N/A） |

> L0–L5、`methods/`、`recipes/`、`datasets/` 已落地；L6 仍为设计意图。未实现的测试范围不写作已覆盖。

L4/L5 的硬约束：

- `datasets/fixed-set-v1/manifest.json` 的 `sha256` 必须与图片内容一致；改图用 `tools/generate_fixed_set.py` 重算，不手改哈希。
- L4 四个指标固定为 `claims_per_image`、`evidence_traceability_rate`、`confidence_completeness_rate`、`manual_hit_rate`；分母为 0 记 `N/A`，失败记录计入运行总数与失败数。
- 人工核对通过 `feline-muse report --run <run_id> --review <csv>` 复算；新 Run Record 的 `run_id` 纳入 `review_sha256`，原记录不改；`--review` 只用于已有记录的复算，不重复调 API。
- `EvaluationRun` 只追加；相同 `run_id` 同 payload 幂等，不同 payload 冲突；Run Record 写 `runs/evaluations/<run_id>.json`，核对模板写同名 `-review.csv`。
- L5 的 ViewInference 只读记录；`view_id` 不受 `generated_at` 影响；引用不存在的 observation ID 拒绝生成，不产出半截视图。
- Web 默认只绑 `127.0.0.1`；上传上限 10 MB；recipe 只接受 `recipes/` 下的纯文件名；凭据只在服务端从环境变量读取。

方法库与 recipe 的硬约束：

- `methods/` 只加载顶层 `*.json`，不递归（`src/feline_muse/methods/library.py:59`）。
- `method_id` 必须等于 8 个契约字段的 canonical JSON SHA-256；加载时重算，不一致直接拒绝（`src/feline_muse/methods/model.py:16,63,126`）。
- recipe 的 `user_prompt_template` 必须含 `{method_block}`，`provider` 当前只支持 `deepseek`（`src/feline_muse/inference/recipe.py:135,124`）。
- 模型输出解析容错：直接 JSON、Markdown 代码围栏、或从文本中截取 `{...}` / `[...]`（`src/feline_muse/inference/parse.py:28`）。

`tests/check_docs.py` 维护三份清单与一组文档头标记：`REQUIRED_PATHS`（必须存在）、`LOCAL_INPUT_PATHS`（只读输入件，CI 跳过）、`HEADER_DOCS`（必须有八要素文档头）、`HEADER_MARKERS`（八要素关键词）。新增、移动或归档文档时同步改清单；任务卡归档到 `tmp/` 后要从必需路径中移除，否则校验失败（见 `docs/记录/开发日志.md` 阶段 0 坑 3）。

## 5. 每阶段收尾

`/end`：前置校验 → 最后一遍实测 → 刷新文档 → 写下一阶段任务卡 → 收尾自检 → 提交与输出八段验收报告 → 停下。负责人再 `/clear` → `/init` → `/start`；Agent 不自行执行。

## 6. 文档体系与 CI

位置与内容见 `docs/文档维护日志.md` 登记表。一个结论一处权威，其余引用；数字真值放 `docs/记录/数据源手册.md` 与 Run Record；验收报告是过程快照，不是真值。

`tests/check_docs.py` 校验必需路径与登记文档的文档头八要素：文件名、当前版本、对应 tag、生成日期、维护方、上游文档、标注约定、唯一回答的问题。编辑已登记文档时保留这些字段。

仓库根的两个输入件 `从0到1开发流程与规范.md`、`原始功能需求.md` 被 `.gitignore` 忽略、未入库：本地校验要求它们存在，CI 模式（`CI` 环境变量）跳过，避免全新 clone 失败。`原始功能需求.md` 是负责人只读原件，不要编辑、移动或提交；`从0到1开发流程与规范.md` 由负责人 + Agent 维护，负责人 2026-12-04 明确授权 Agent 受控更新（升小版本、同步正文，不写具体项目历史数字），但仍不入库。

CI 配置在 `.github/workflows/pr-smoke.yml`：PR 与 push 到 `main` 均运行文档校验和 pytest，不调外部 API；本地 `master` 已跟踪 `origin/main`（远端 `https://github.com/tochikoma777/feline-muse.git`），push 到 `main` 会触发 CI，PR 同样触发。2026-12-04 首次 push 的 CI run `47353191597` 成功；2026-12-06 阶段 4 push（含 tag `v0.3.0`）触发 CI run `47667068297` 成功；2026-12-07 阶段 5 收尾提交 `9b679d1` push 触发 CI run `47842272876` 成功；2026-12-07 项目结项提交 `f2e25cf` push 触发 CI run `47849772603` 成功。本地 `master` 的上游是远端 `main`，push 需用 `git push origin HEAD:main`（`git push` 不带参数会因分支名不匹配失败）。CI 以最低支持版本 Python 3.11 运行；项目支持范围见 `docs/设计方案.md` §8。

工程配置：`pyproject.toml` 用 src 布局（`[tool.setuptools.packages.find] where = ["src"]`），pytest 设 `pythonpath = ["src"]`，控制台入口为 `feline-muse = feline_muse.cli:main`，Web 静态文件通过 `[tool.setuptools.package-data]` 打包。`CODEBUDDY.md` 本身在 `tests/check_docs.py` 的 `HEADER_DOCS` 中，编辑时必须保留八要素文档头；`/init` 可能重新生成本文件（见 `.codebuddy/commands/start.md` 第 2 步），重新生成后须按 §1.2、§3、§4 补回不变量、红线与模块地图；固定集、evaluation、web、tools、新增测试与阶段 2/3 的两份 Web 截图已登记在 `REQUIRED_PATHS`；`tmp/` 是被忽略的本地归档，不得列入必需路径（2026-12-04 已移除，避免全新 clone 的 CI 门禁失败）。`README.md` 是用户向交付件，不在 `HEADER_DOCS` 中，版本与 tag 由 `docs/文档维护日志.md` 跟踪。

## 7. 空态登记

- `—`：L6 扩展仍为设计；语义聚合暂缓（不立项，2026-12-07）；项目维护态，无进行中阶段 / 任务卡
- 已结项（2026-12-07）：语义聚合暂缓（不立项）；项目结项收尾，代码 tag 仍 `v0.3.0`，无新增 tag
- 已实测：DeepSeek 图片输入；请求 `deepseek-chat` → 响应 `deepseek-flash`；阶段 1 3 次；阶段 2 固定集 8/8 成功、41 claims、5.12 claims/图、可追溯/置信度 100%、人工 100%；Web HTTP 冒烟 6 claims；浏览器实测通过；401 留痕；`.env` 已配置且不入库；tag `v0.2.0` 指向 `12f80f4`
- 已实测：人工核对 41/41 hit（100%），补核对 Run Record `9e0359c4...`；浏览器实测通过；固定集结果不进入单图 UI
- ⚠️ 未获得：L4 历史实际 usage / 账单金额；API 单价已查（见 `docs/记录/成本预算.md`）；阶段 4 P1 起新记录存 usage 与估算金额，`feline-muse cost` 汇总（估算不是账单）
- 已确认：保留 `deepseek-chat` 请求别名；`deepseek-flash` 仅作实际响应记录；固定集为 8 张 CC0 合成图，仅验证管线，不是满意度基准
- 已获得（2026-12-04）：当前单图三图 UI 浏览器截图 `docs/记录/截图/阶段-3-web-三图-2026-12-04.jpeg`；「三图 UI 未重截图」遗留项闭合；本地 `check_docs` 84 路径 / 15 文档头，CI 模式 82 路径（README 为用户向交付件，已移出 `HEADER_DOCS`；阶段 4 P1 新增 `cost.py` 与 `test_cost.py` 已登记）
- 已修复（2026-12-04）：`tests/check_docs.py` 不再要求被忽略的 `tmp/`，全新 clone 的 CI 文档门禁可通过；本轮为纯文档 / 测试级刷新，不打 tag
- 已复核（2026-12-07）：pytest 140 passed；`python tests/check_docs.py` 84 路径 / 15 文档头；README 测试数已从 118 同步为 140
- 已获得（2026-12-07）：阶段 5 浏览器视觉复验通过——1280×800 两栏、≤900px 单栏、推理链 520px 内滚（1483 px 内容）、长文本 / 空态 / 失败态、打印 block 展开；截图与打印 PDF 归档 `docs/记录/截图/阶段-5-web-*`；成功 / 长文本 / 失败态为本地 fixture，未调真实 API
- 已推送（2026-12-07）：阶段 5 收尾文档提交 `9b679d1` 已 push 到 `origin/main`；pr-smoke CI run `47842272876` 成功；无新增 tag
- 已推送（2026-12-07）：项目结项文档提交 `f2e25cf` 已 push 到 `origin/main`；pr-smoke CI run `47849772603` 成功；无新增 tag
