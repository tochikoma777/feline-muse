# CODEBUDDY.md

This file provides guidance to CodeBuddy Code when working with code in this repository.

> **文件名**：CODEBUDDY.md（固定，不带版本号）
> **当前版本**：v0.2 · **对应 tag**：`—` · **生成日期**：2026-12-02
> **维护方**：Agent · **上游文档**：执行手册 · 设计方案
> **标注约定**：已定 · 待实测 · 已否决 · `—` 空态
> **本文档唯一回答的问题**：在这个仓库里干活要守什么

---

## 0. 常用命令

| 目的 | 命令 |
|---|---|
| 恢复状态并开工 | `/start` |
| 阶段收尾 | `/end` |
| 文档校验 / 冒烟（零依赖） | `python tests/check_docs.py` |
| 跑全部 pytest 测试（需 pytest） | `python -m pytest tests/ -q` |
| 跑单个测试（需 pytest） | `python -m pytest tests/test_docs.py::test_bootstrap_docs_complete -q` |
| 真实实验 | 未实现（阶段 1 起；见 `docs/设计方案.md` §5） |

> 当前未配置构建或 lint 命令。命令随实现补全；`/start`、`/end` 的边界不得删。

## 1. 这个仓库是什么

本地 Web 工具：上传静态图片 → 从结构化侦探方法库选方法 → 调多模态 API（默认 DeepSeek，图片能力待实测）→ 产出带依据与置信度的可核对推理链。

当前实现仅含文档、文档校验、工作流命令与 CI；下述 L0–L6 为设计架构，`src/feline_muse/` 与 `methods/` 尚未创建，阶段 0 不建空壳。

架构骨架：L0 输入 → L1 方法库 → L2 推理 → L3 记录（只追加）→ L4 评测 → L5 视图 → L6 扩展。

三契约：`MethodEntry`（内容寻址、可选可调用）· `ObservationRecord`（唯一真值、只追加、失败留痕）· `ViewInference`（派生、不写回）。

代码级不变量：产物内容寻址；记录只追加、相同 payload 幂等、不同 payload 冲突；血缘齐全（图片哈希、方法 ID、模型、API 响应哈希、配置哈希）；失败也写记录。

## 2. 权威顺序与冲突

- 对 Agent：`任务卡 > CODEBUDDY.md > 执行手册 > 设计方案 > 决策台账 > 其他文档`。
- 对决策：`负责人当场拍板 > 决策台账已定条目 > 设计方案 > Agent 推演`。
- 冲突即停：引双方原文 + 倾向，等负责人裁决后回写文档与任务卡，不自行取舍。
- 高优先级没说、低优先级有规定 → 按低优先级执行，报告注明来源。

## 3. 红线

- 不自行裁决冲突、不开始下一阶段、不替负责人拍板。
- 不把推理包装成已核实事实；输出只给推理线索 + 依据 + 置信度。
- 不做未经授权的自动数据采集；用户主动提供的图片可观察推理。
- 失败 / 中断留痕，不伪造产物；估算与实测分列，未获得写「未获得 + 原因」。
- 一类一提交；显式 `git add`；禁止 `git clean -fd`；删除先列清单等确认。
- tag 只由代码里程碑触发，指向代码提交；纯文档刷新不打 tag。
- 代码 / 配置 / CLI 输出 / 字段名用英文；说明文档用中文。
- 首版不做视频 / 实时 AI 眼镜、不做微调与本地部署、不做多用户 / 在线服务；刑侦方法库完整保留。

## 4. 模块地图与「改哪跑什么」

| 改动模块 | 必须覆盖的测试范围 |
|---|---|
| `docs/` | `python tests/check_docs.py`（当前可用） |
| `src/feline_muse/input/` | 对应测试随阶段 1 实现落地 |
| `src/feline_muse/methods/` | `tests/test_methods.py`（阶段 1 实现） |
| `methods/` | 随方法条目实现补充冒烟测试（阶段 1） |
| `recipes/` | 随调用配置实现补充 JSON / 契约测试（阶段 1） |
| `src/feline_muse/inference/` | `tests/test_inference.py`（阶段 1，需 API 能力实测） |
| `src/feline_muse/records/` | `tests/test_records.py`（阶段 1 实现） |
| `src/feline_muse/evaluation/` | 对应测试随阶段 2 实现落地 |
| `src/feline_muse/web/` | `tests/test_web.py`（阶段 2 实现） |

> 上述代码与方法目录均为设计意图，阶段 0 不建空壳；未实现的测试范围不写作已覆盖。

## 5. 每阶段收尾

`/end`：前置校验 → 最后一遍实测 → 刷新文档 → 写下一阶段任务卡 → 收尾自检 → 提交与输出八段验收报告 → 停下。负责人再 `/clear` → `/init` → `/start`；Agent 不自行执行。

## 6. 文档体系与 CI

位置与内容见 `docs/文档维护日志.md` 登记表。一个结论一处权威，其余引用；数字真值放 `docs/记录/数据源手册.md` 与 Run Record；验收报告是过程快照，不是真值。

`tests/check_docs.py` 校验必需路径与登记文档的文档头八要素：文件名、当前版本、对应 tag、生成日期、维护方、上游文档、标注约定、唯一回答的问题。编辑已登记文档时保留这些字段。

CI 配置在 `.github/workflows/pr-smoke.yml`：push 到 `main` 与 PR 均运行文档校验和 pytest，不调外部 API。CI 以最低支持版本 Python 3.11 运行；项目支持范围见 `docs/设计方案.md` §8。

## 7. 空态登记

- `—`：代码 tag · 下一阶段（阶段 1，待 `/start`）· 测试覆盖 · 本项目实测数据 · 阶段 1 验收报告原文
- ⚠️ 待实测：DeepSeek API 图片输入能力与价格
