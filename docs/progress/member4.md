# 组员 4 开发进度（learning_analytics）

> 更新方式：以最新状态为主，滚动精简。历史问答留在 `docs/lessons/learning_analytics.md`。

## 当前状态

**阶段：P4 — interface 已完成（停在阶段边界，等开发者授权 P5）**
状态：**P1 完成并已按组长要求完成冻结前修改**：`开发文档.md` 重命名为 `README.md`；薄弱点改为先按原始比值判 `< 0.6` 再舍入；趋势 / 薄弱点过滤空 `courseId`；提取 `calculate_accuracy`；`grade_status` 改用 `GradeStatus` 枚举；契约 §4 引用改为 §5.7；端口 docstring 去掉 `SQLAlchemyError`。
**P2 已完成**：`application/analytics_service.py` 编排身份校验、mbz 读取、本地作答读取、统计、逐项归因兜底；Fake 端口测试覆盖 40300、mbz 整体失败、归因单项兜底、题干去重/截断/上限、阈值注入。
**进度刻度修正（2026-12-11）**：按组长 T1 实测结论，外部视频 `progress` 为 0–100、完成阈值 80.0；`VideoProgress` docstring、`count_completed_videos` 注释、应用服务注释、契约 §5.8 与相关单测已同步。`shared` 配置默认值 80.0 与 `practice.md` / `ports.md` 已由组长同步并合入 `main`（PR `!19`）。
**P3 已完成（2026-12-11）**：新增 SQLAlchemy 只读仓储、mbz 学习进度适配器、LLM 归因适配器与提示词。题干字段确认为 `practice_question.content["stem"]`（与组员 1 的 `self_practice.rules.to_frontend_question`、组员 5 的 admin 仓储一致）。PR 已合并。
**P4 已完成（2026-12-11）**：`GET /api/v1/analytics/student/{studentId}` 打通 interface 层：camelCase schema、身份 + token 依赖、装配仓储 / mbz / LLM 适配器、阈值从配置注入、提示词文件读取；API 冒烟覆盖 0 / 40300 / 50002 / 40101 / 40000。本模块 **96 passed**，全量 **325 passed**，`lint-imports` 9 kept。

## 已确认的决策

| 事项 | 结论 | 依据 |
| --- | --- | --- |
| 需求范围 | FR-022 学习画像、FR-023 掌握度趋势、FR-024 薄弱点、FR-038 章节考试计入；G-06 验收 | SRS / member4 任务 |
| 统计维度 | 按**课程**，不按章节；展示课程标题 | D-12 |
| 最近活跃时间 | 只取最近**作答**时间；无作答 `null`；包含 `pending_review` 作答 | D-31 |
| 题型常量 | 从 `shared.common.constants.question_types` 导入，不写本地常量 | D-13 修订（组长 2026-12-10 批准） |
| 主观题计分 | 先按 `score / full_score`（0–1）实现，T1 实测后再校准适配器 | 用户 2026-12-10 确认 |
| 趋势日期 | `answered_at` 转 `CHINA_TZ` 的自然日；只计 `graded` 且 `is_correct` 非空 | 用户 2026-12-10 确认 |
| 薄弱点样本量 | 不设最小样本数，按 SRS 执行 | 用户 2026-12-10 确认 |
| 薄弱点归因 | 逐项调用 LLM、带错题题干、逐项兜底 | 用户 2026-12-10 确认 |
| 趋势粒度 | 每点增加 `gradedAnswerCount` 作为分母样本数 | 用户 2026-12-10 确认 |
| 分支命名 | `feat/analytics-student-overview` | AGENTS.md §4.5 |
| 文件归属 | 按 AGENTS.md §4.2 执行：`tests/learning_analytics/`、`docs/contracts/api/analytics.md`、`docs/progress/member4.md` 属本人可写；其余归属外文件只读 | 用户 2026-12-10 确认 |
| 阶段状态 | P1 完成，暂不进入 P2，停在阶段边界等授权 | 用户 2026-12-10 确认 |
| 合并节奏 | P1 暂不提 PR、不合并 main；待契约冻结并补齐 P2/P3 后跑 `scripts/check.ps1` 再提 PR，由组长 squash 合并 | 用户 2026-12-10 确认 |
| 数据库模型 | 不新建 `shared/infrastructure/db/models/analytics.py`，学情只读 practice 三张表 | 组长统一回复 2026-12-11 |
| 进度阈值 | 外部 `progress` 为 **0–100** 刻度（T1 实测）；读取 `get_settings().video_completed_progress_threshold`（应为 80.0），不硬编码 | 组长通知 2026-12-11 |
| 判分状态 | `shared` 暂无统一枚举，先在 domain 定义 `GradeStatus`；后续 shared 提供后切换 | 组长 2026-12-11「改用常量/枚举」 |
| 前端请求 | 学情页只调自己后端，统一走 `src/utils/request/api.js`（自动带 `X-Mbz-Token`、处理 40101）；`mbz.js` 只用于外部系统 | 组长统一回复 2026-12-11 |
| 页面视觉 | `docs/ui-baseline/` 暂无学情看板截图，延续 `yuejiao-theme.scss` 暖纸色系 | 组长统一回复 2026-12-11 |

## 本阶段改动的文件

| 文件 | 改动 |
| --- | --- |
| `docs/contracts/api/analytics.md` | 新建，契约草案 v0.1（待组长冻结） |
| `docs/progress/member4.md` | 新建（本文件） |
| `contexts/learning_analytics/README.md` | 模块文件索引（原 `开发文档.md`，按组长要求重命名） |
| `tests/learning_analytics/unit/*` | 新建，domain 单测（P1） |
| `contexts/learning_analytics/domain/*` | 新建，domain 模型 / 端口 / 纯函数（P1） |
| `contexts/learning_analytics/application/analytics_service.py` | 新建，学情总览用例编排（P2） |
| `tests/learning_analytics/unit/test_analytics_service.py` | 新建，Fake 端口编排测试（P2） |
| `contexts/learning_analytics/infrastructure/repositories.py` | 新建，SQLAlchemy 只读仓储（P3） |
| `contexts/learning_analytics/infrastructure/mbz_adapter.py` | 新建，mbz 学习进度适配器（P3） |
| `contexts/learning_analytics/infrastructure/attribution_adapter.py` | 新建，LLM 归因适配器（P3） |
| `contexts/learning_analytics/infrastructure/prompts/weak_point_attribution.md` | 新建，归因提示词（P3） |
| `tests/learning_analytics/integration/test_practice_record_reader.py` | 新建，临时 SQLite 集成测试（P3） |
| `tests/learning_analytics/unit/test_mbz_adapter.py` | 新建，mbz 适配器测试（P3） |
| `tests/learning_analytics/unit/test_attribution_adapter.py` | 新建，归因适配器测试（P3） |
| `contexts/learning_analytics/interface/schemas.py` | 新建，camelCase 响应视图与 domain → JSON 转换（P4） |
| `contexts/learning_analytics/interface/dependencies.py` | 新建，唯一装配点：身份 + token、适配器组装、阈值注入、提示词读取（P4） |
| `contexts/learning_analytics/interface/routes.py` | 改写，实现 `GET /api/v1/analytics/student/{studentId}`（P4） |
| `tests/learning_analytics/api/test_analytics_api.py` | 新建，API 冒烟：camelCase、空数据、40300 / 50002 / 40101 / 40000（P4） |
| `tests/learning_analytics/api/test_dependencies.py` | 新建，装配层测试：阈值来自配置、提示词可读（P4） |

## 环境与基线

- Python 3.11.9，仓库根目录 `.venv`（`.venv/Scripts/python.exe`），依赖已按 `requirements.txt` 安装。
- 全量基线（P1 开始前）：`23 passed`。
- P1 结束：`pytest tests/learning_analytics -q` → **39 passed**；全量 `pytest -q` → **65 passed**（当时基线 `7ecef76`）。
- 冻结前修改后（基线 `d5f5e7b`）：本模块 **44 passed**；全量 **70 passed**；`scripts/check.ps1` 全绿（ruff / pytest / lint-imports / 前端 lint / build）。
- P2 结束（基线 main `4d25dd1`）：本模块 **52 passed**。
- P3 结束（分支 `feat/analytics-infrastructure`，已 rebase 到 main `67f1228`）：本模块 **88 passed**；全量 **303 passed**；`scripts/check.ps1` 全绿（ruff check / ruff format / pytest / lint-imports 9 kept / 前端 lint / 前端 build）。前端 lint 仅有 1 条既有 `vue/no-v-html` warning，不属本模块文件。
- P4 结束（分支 `feat/analytics-interface`，基于 main `16e9145`）：本模块 **96 passed**；全量 **325 passed**；`lint-imports` 9 kept；`ruff check` / `ruff format --check` 通过。`scripts/check.ps1` 待运行。
- `ruff check` / `ruff format`：全部通过（只对本次改动文件执行）。
- `lint-imports`：`9 kept, 0 broken`。
- 复现命令（PowerShell / Git Bash 通用，中文 Windows 需要 `PYTHONUTF8=1`）：

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest tests/learning_analytics -q
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q
.venv/Scripts/lint-imports.exe
.venv/Scripts/ruff.exe check <本次改动的文件>
```

## 阻塞（已解除）

- ~~`shared/common/constants/question_types.py` 未合入~~：已在 `orign/main` 的 `7ecef76` 合入。`GradedAnswer.question_type` 改为 `QuestionType`，测试改用共享枚举，不再手写题型字符串（D-13）。

## 未完成 / 风险

- 契约已冻结（PR `!19` 合入 main `4d25dd1`），实现与契约逐字段对齐。
- `progress` 已按 T1 实测改为 0–100 解释，代码与单测同步；`shared/infrastructure/config.py` 默认值 `80.0` 已合入 `main`。
- P3 / P4 代码只在单元测试、Fake 与临时 SQLite 上验证；**真实 mbz 接口与真实 LLM 尚未调用**，需在 P5 前端联调或 `@pytest.mark.live` 下另行验证。
- P4 的 `current_analytics_actor` 依赖 `shared` 的 `current_student` 解析身份，再单独读取 `X-Mbz-Token` 保留原始 token；两者一致才能避免越权（application 层仍校验 `student_id == current_student_id`）。
- 仓储对未知题型、`answered_at` 缺失的记录记 warning 并跳过，避免单条脏数据让整页 500；`full_score` 缺失按 0.0 处理（domain 会排除 `full_score <= 0` 的主观题均分）。
- mbz 适配器的分页字段以 `hasNext` → `pages/current` → `total` → 满页兜底依次判断，并限制最多 100 页；真实接口是否始终返回 `hasNext` 仍需联调确认。
- 归因适配器对「调用失败」与「结构校验失败」都统一重试一次（契约 §7），两次失败分别抛 `LLMUnavailableError` / `ValueError`，由应用层逐项兜底。
- 前端：组员 5 的 Vue 3 + Vite 骨架已在 main（Element Plus、Pinia、echarts 5.6）；`src/router/modules/analytics.js` 为占位、`mock/<模块>.js` 自动扫描、`src/utils/request/api.js` 与 `mbz.js` 就绪。`docs/ui-baseline/` 仍缺学情看板截图；`src/views/analytics/`、`src/api/analytics.js`、`mock/analytics.js` 待我实现（P5）。
- 分支：`feat/analytics-interface`，基于 main `16e9145`，已推送远端；远端已由 `orign` 改名为 `origin`，`scripts/check.ps1` 的变更文件检测正常。

## 下一步（P5，待开发者授权）

1. `frontend/src/api/analytics.js` 与 `mock/analytics.js`：按冻结契约 `docs/contracts/api/analytics.md` 定义请求 / mock 数据，统一走 `src/utils/request/api.js`。
2. `frontend/src/views/analytics/`：学情看板页（画像卡片、掌握度趋势、薄弱点列表），延续 `yuejiao-theme.scss` 暖纸色系，覆盖加载中 / 空数据 / 错误三种状态。
3. `frontend/src/router/modules/analytics.js`：从「我的课程」内嵌入口进入，顶部导航 4 项不动。
4. 先基于 mock 自测，再切真实后端联调；真实 mbz 与 LLM 依赖在联调时验证。
5. 完成后跑前端 lint / build 与 `scripts/check.ps1`，汇报并等授权进入 P6（归因评估数据集）。
