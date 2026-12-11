# 组员 4 开发进度（learning_analytics）

> 更新方式：以最新状态为主，滚动精简。历史问答留在 `docs/lessons/learning_analytics.md`。

## 当前状态

**阶段：P2 — application 编排（P1 冻结前修改已完成）**
状态：**P1 完成并已按组长要求完成冻结前修改**：`开发文档.md` 重命名为 `README.md`；薄弱点改为先按原始比值判 `< 0.6` 再舍入；趋势 / 薄弱点过滤空 `courseId`；提取 `calculate_accuracy`；`grade_status` 改用 `GradeStatus` 枚举；契约 §4 引用改为 §5.7；端口 docstring 去掉 `SQLAlchemyError`。
**P2 已完成**：`application/analytics_service.py` 编排身份校验、mbz 读取、本地作答读取、统计、逐项归因兜底；Fake 端口测试覆盖 40300、mbz 整体失败、归因单项兜底、题干去重/截断/上限、阈值注入。本模块单测 **52 passed**。
**进度刻度修正（2026-12-11）**：按组长 T1 实测结论，外部视频 `progress` 为 0–100、完成阈值 80.0；`VideoProgress` docstring、`count_completed_videos` 注释、应用服务注释、契约 §5.8 与相关单测已同步。`shared` 配置默认值 80.0 与 `practice.md` / `ports.md` 已由组长同步并合入 `main`。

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

## 环境与基线

- Python 3.11.9，仓库根目录 `.venv`（`.venv/Scripts/python.exe`），依赖已按 `requirements.txt` 安装。
- 全量基线（P1 开始前）：`23 passed`。
- P1 结束：`pytest tests/learning_analytics -q` → **39 passed**；全量 `pytest -q` → **65 passed**（当时基线 `7ecef76`）。
- 冻结前修改后（基线 `d5f5e7b`）：本模块 **44 passed**；全量 **70 passed**；`scripts/check.ps1` 全绿（ruff / pytest / lint-imports / 前端 lint / build）。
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

- 契约待冻结：冻结前修改已完成并推送、提 PR，等待组长合并后正式冻结。
- `progress` 已按 T1 实测改为 0–100 解释，代码与单测同步；`shared/infrastructure/config.py` 默认值 `80.0` 已合入 `main`。
- 前端：组员 5 的 Vue 3 + Vite 骨架已在 main（Element Plus、Pinia、echarts 5.6）；`src/router/modules/analytics.js` 为占位、`mock/<模块>.js` 自动扫描、`src/utils/request/api.js` 与 `mbz.js` 就绪。`docs/ui-baseline/` 仍缺学情看板截图；`src/views/analytics/`、`src/api/analytics.js`、`mock/analytics.js` 待我实现（P5）。
- 分支：已 rebase 到 main `d5f5e7b`；远端名为 `orign`（不是 `origin`）。`scripts/check.ps1` 内部固定用 `origin`，本机 fetch/变更文件检测会静默跳过，已在本轮说明。

## 下一步（P3，待开发者授权）

1. `infrastructure/`：SQLite 只读仓储（`practice_session` / `practice_answer` / `practice_question`）、mbz 适配器（`shared` 的 `MbzClient`）、LLM 归因适配器 + prompt。
2. 装配层读取 `get_settings().video_completed_progress_threshold`（默认 80.0，已合入 main），由 P4 的 `interface/dependencies.py` 传入 `AnalyticsService`。
3. 主观题题型集合已由 domain 直接引用 `shared.common.constants.question_types.SUBJECTIVE_QUESTION_TYPES`（D-13），装配层无需再传入。
4. P2 测试中的进度阈值由构造参数注入，未读配置；配置读取在 P4 接线时验证。
