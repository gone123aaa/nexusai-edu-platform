# learning_analytics 模块说明（README）

> 本文件是学情分析模块的文件索引。新增文件必须在下表补一行；重读文件前先查这里。
> 负责人：组员 4。归属外的文件只读，不修改。

## 模块职责

只读消费 `practice_session` / `practice_answer` / `practice_question`，结合 mbz 的已购课程与视频进度，产出学习画像、掌握度趋势、薄弱点；另按 D-36 记录站内视频学习秒数（`study_time_daily`），并在读取时实时汇总练习 / 考试时长。统计全部由 domain 纯函数完成；LLM 只负责薄弱点一句话归因，失败确定性兜底。

## 文件清单

| 文件路径 | 作用 | 主要函数/类 |
| --- | --- | --- |
| `contexts/learning_analytics/__init__.py` | 上下文包标记 | — |
| `contexts/learning_analytics/interface/routes.py` | 学情 REST 路由：`GET /student/{studentId}`、`POST /study-time/heartbeat`、`GET /study-summary`，统一 `ok()` 响应 | `student_overview`、`report_study_heartbeat`、`study_summary` |
| `contexts/learning_analytics/interface/schemas.py` | 对外 camelCase 请求 / 响应模型与 domain → JSON 转换 | `ProfileOut`、`MasteryPointOut`、`WeakPointOut`、`AnalyticsOverviewOut`、`StudyHeartbeatIn`、`StudyHeartbeatOut`、`StudySummaryOut` |
| `contexts/learning_analytics/interface/dependencies.py` | 唯一装配点：身份 + token、mbz / 只读仓储 / LLM 归因适配器、阈值注入、提示词读取、学习时长端口 | `AnalyticsActor`、`current_analytics_actor`、`get_analytics_service`、`get_study_time_store`、`get_study_time_service`、`load_attribution_prompt` |
| `contexts/learning_analytics/domain/models.py` | 领域数据模型：判分状态、已购课程、视频进度、作答记录、画像、趋势点、薄弱点、总览、学习时长 | `GradeStatus`、`PurchasedCourse`、`VideoProgress`、`GradedAnswer`、`LearningProfile`、`MasteryPoint`、`WeakPoint`、`AnalyticsOverview`、`SubmittedSession`、`StudySummary`、`StudyHeartbeatResult` |
| `contexts/learning_analytics/domain/ports.py` | 端口契约：学习进度、练习记录（含已提交会话）、薄弱点归因、视频日聚合 | `StudyProgressPort`、`PracticeRecordReader`、`AttributionPort`、`AttributionRequest`、`StudyTimeStore` |
| `contexts/learning_analytics/domain/study_time.py` | 学习时长确定性纯函数：中国时区区间、心跳夹紧、单次会话封顶、四区间汇总 | `resolve_study_periods`、`elapsed_seconds_today`、`clamp_heartbeat_seconds`、`session_seconds`、`build_study_summary` |
| `contexts/learning_analytics/domain/rules.py` | 确定性统计纯函数与阈值常量 | `is_counted_answer`、`calculate_accuracy`、`calculate_overall_accuracy`、`calculate_subjective_average`、`count_completed_videos`、`find_last_active_at`、`build_mastery_trend`、`find_weak_points`、`resolve_course_titles`、`fallback_attribution` |
| `contexts/learning_analytics/application/analytics_service.py` | 学情总览用例编排：校验身份、读 mbz 与本地作答、调 domain 统计、逐项归因兜底 | `AnalyticsService.get_student_overview`、`AnalyticsService._build_weak_point`、`_collect_wrong_stems` |
| `contexts/learning_analytics/application/study_time_service.py` | 学习时长用例编排：心跳归日累加、汇总视频日聚合与已提交会话（D-36） | `StudyTimeService.record_heartbeat`、`StudyTimeService.get_study_summary` |
| `contexts/learning_analytics/infrastructure/repositories.py` | SQLAlchemy 只读仓储：按学员读已提交会话的作答 / 会话起止时间（题干取 `practice_question.content["stem"]`） | `SqlAlchemyPracticeRecordReader.list_submitted_answers`、`list_submitted_sessions` |
| `contexts/learning_analytics/infrastructure/study_time_repository.py` | 视频日聚合仓储：按「学员 + 中国时区日期」插入 / 原子累加，唯一键冲突重试 | `SqlAlchemyStudyTimeStore.get_video_seconds`、`get_video_seconds_by_date`、`add_video_seconds` |
| `contexts/learning_analytics/infrastructure/mbz_adapter.py` | mbz 学习进度适配器：已购课程 / 视频进度查询与翻页，id 转字符串 | `MbzStudyProgressAdapter.list_purchased_courses`、`list_videos` |
| `contexts/learning_analytics/infrastructure/attribution_adapter.py` | LLM 薄弱点归因适配器：JSON 结构校验、失败重试一次、解析围栏 JSON | `LlmAttributionAdapter.attribute`、`build_user_prompt` |
| `contexts/learning_analytics/infrastructure/prompts/weak_point_attribution.md` | 薄弱点归因提示词（数据 / 指令边界、JSON 输出、100 字上限） | — |
| `tests/learning_analytics/unit/test_rules.py` | domain 统计规则单测（含边界：空数据、pending_review、时区跨日、排序、并列、原始比值阈值、空 courseId） | — |
| `tests/learning_analytics/unit/test_analytics_service.py` | 应用服务编排测试（Fake 端口：组装、40300、mbz 失败、归因逐项兜底、题干去重截断、阈值注入） | — |
| `tests/learning_analytics/unit/test_models.py` | 领域模型不可变性与默认值 | — |
| `tests/learning_analytics/unit/test_mbz_adapter.py` | mbz 适配器测试（Fake `MbzClient`：路径、token、翻页、字段容错、异常透传） | — |
| `tests/learning_analytics/unit/test_attribution_adapter.py` | 归因适配器测试（Stub LLM：合法 / 围栏 JSON、重试、超长、LLM 不可用、prompt 文件） | — |
| `tests/learning_analytics/integration/test_practice_record_reader.py` | 只读仓储集成测试（临时 SQLite：会话过滤、字段映射、排序、脏数据跳过） | — |
| `tests/learning_analytics/integration/test_study_time_repository.py` | 学习时长仓储集成测试（临时 SQLite：首插 / 累加 / cap、并发首插重试、已提交会话过滤与排序） | — |
| `tests/learning_analytics/unit/test_study_time_rules.py` | 学习时长 domain 纯函数单测（时区边界、心跳夹紧、7200 封顶、四区间汇总） | — |
| `tests/learning_analytics/unit/test_study_time_service.py` | 学习时长编排测试（Fake 端口：no-op、夹紧、实际计入值、读取区间、空数据） | — |
| `tests/learning_analytics/api/test_analytics_api.py` | 学情 API 冒烟（camelCase、空数据、40300 / 50002 / 40101 / 40000） | — |
| `tests/learning_analytics/api/test_study_time_api.py` | 学习时长 API 测试（camelCase、0 秒、非法参数 40000、40101 / 50002 / 50000） | — |
| `tests/learning_analytics/api/test_dependencies.py` | 装配层测试（视频完成阈值来自配置、归因提示词可读） | — |
| `tests/learning_analytics/unit/test_attribution_eval.py` | 归因评估 runner 的确定性测试（数据集校验、评分规则、异常归类、指标聚合、`--rescore` 复用结果） | — |
| `eval/datasets/learning_analytics/attribution_v1.json` | 薄弱点一句话归因小评估集：正常错题、无题干、提示词注入、空课程标题 11 条样本 | — |
| `eval/runners/analytics_attribution_eval.py` | 归因评估 runner：调用真实 LLM、确定性评分、写原始结果与可选基线；`--rescore` 复用已有原始输出离线重评分 | `validate_dataset`、`score_attribution`、`evaluate_sample`、`aggregate_metrics`、`_rescore_existing`、`main` |
| `frontend/src/api/analytics.js` | 学情看板接口封装（`silent: true`，studentId 经 `encodeURIComponent`） | `getStudentOverview` |
| `frontend/mock/analytics.js` | 学情看板 Mock：按契约返回画像 / 趋势 / 薄弱点（`VITE_USE_MOCK=true` 生效） | 默认导出 `[{ method, url, handler }]` |
| `frontend/src/views/analytics/chartData.js` | 图表纯函数：百分比 / 时间格式化、按课程分组趋势、超过 8 门折叠「其他课程」、长课程名截断、端点标签防重叠 | `formatPercent`、`formatDateTime`、`buildTrendChart`、`truncateLabel`、`resolveEndLabelVisibility` |
| `frontend/src/views/analytics/chartData.test.js` | 图表纯函数 node:test 回归用例 | — |
| `frontend/src/views/analytics/index.vue` | 学情看板页：画像指标卡、掌握度趋势折线（ECharts）、薄弱点、加载 / 空 / 错误状态 | — |
| `frontend/src/router/modules/analytics.js` | 学情看板路由 `/analytics`（`requiresAuth`） | 默认导出路由数组 |
| `docs/contracts/api/analytics.md` | 学情 API 契约（已由组长冻结，PR `!19` 合入 main `4d25dd1`） | — |
| `docs/progress/member4.md` | 本人进度、已确认决策、测试结果、下一步 | — |
| `contexts/learning_analytics/README.md` | 本索引（原 `开发文档.md`） | — |

## 分层与依赖

- `domain` 不导入 FastAPI / SQLAlchemy / LLM SDK / application / interface。
- `domain` 只依赖标准库与 `shared`：`shared.common.util.date_util`（`CHINA_TZ`）、`shared.common.constants.question_types`（`QuestionType`）。
- 题型一律使用 `QuestionType` / `SUBJECTIVE_QUESTION_TYPES`，从 `shared.common.constants.question_types` 导入，不手写题型字符串（D-13）。
- application 在 P2 补齐（`analytics_service.py`）；infrastructure 在 P3 补齐（`repositories.py` / `mbz_adapter.py` / `attribution_adapter.py`）；interface 在 P4 补齐（`schemas.py` / `dependencies.py` / `routes.py`），新增文件后同步本表。
- `interface/dependencies.py` 是唯一装配点：只在这里同时导入 application 与本上下文 infrastructure。

## 常用命令

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest tests/learning_analytics -q
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q
.venv/Scripts/lint-imports.exe
.venv/Scripts/ruff.exe check contexts/learning_analytics tests/learning_analytics
.venv/Scripts/ruff.exe format --diff contexts/learning_analytics tests/learning_analytics
```
