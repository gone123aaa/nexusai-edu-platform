# self_practice 模块说明（README）

> 本文件是自主练习 / 章节考试模块的文件索引。新增文件必须在下表补一行；重读文件前先查这里。
> 负责人：组员 1。归属外的文件只读，不修改。相关上下文：`exam_paper_generation`（出题生产者）、`exam_grading`（批改生产者）。

## 模块职责

提供自主练习与章节考试两大场景：选已学完视频 → 出题 → 作答 → 批改 → 记录回顾。
分层遵循 interface → application → domain ← infrastructure；`exam_paper_generation` 与 `exam_grading` 作为生产者，只在 interface 装配点被导入（D-23）。题型枚举与映射唯一来源为 `shared/common/constants/question_types.py`（D-13），本模块只 re-export。全程可用 Fake 端口联调；真实调用前须按 §9.2 先跑评估并记录基线。

**真实 LLM 的 provider**：统一走 `get_llm(settings)`，只由本地 `.env` 的 `LLM_PROVIDER` 决定，**无环境变量静默劫持**（组长 review 意见）。想用**千问 flash** 时在 `.env` 配：`LLM_PROVIDER=deepseek`、`DEEPSEEK_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`、`DEEPSEEK_API_KEY=<dashscope key>`、`DEEPSEEK_MODEL=qwen-flash`——shared 的 `DeepSeekAdapter` 本身即 OpenAI 兼容适配器，无需单独适配器。不设 `ALI_KEY`、不改组长维护的 `shared/`。自动化测试一律 Fake，不触网。

## 关键口径

- 时长：45–120 分钟闭区间；前端即时拦截，application `start` 二次校验（D-08）。
- 知识点连续（FR-010）：练习勾选的视频按 sort 排序后的**下标**必须连续，不允许「选第 1 和第 3 个跳过第 2 个」；sort 外部跳号（1/5/9）不影响判定。前端勾选即时补齐区间，`available-videos` 按 sort 排序，`start` 以全部已学完视频为基准二次校验，不连续返 `40000`（无新增错误码）。章节考试不选题，按全课程出题，不受此约束。
- 每日限额：练习 2 次 / 考试 1 次，按中国时区自然日（`china_today_start_utc`）。
- 出题（需求 9.1.3 / FR-017）：练习与考试均**每次全量重新生成、不复用历史题**（D-09 复用策略已废弃，`find_reusable_questions` 保留为仓储能力但无调用方）。题量按视频分摊生成（D-10）。考试每次重出，题 `origin=chapter_exam` 不进复用池；另取本课程最近 50 道历史题干注入 prompt 作负向去重复约束（失败非致命，退回无约束出题）。
- 进度阈值：`get_settings().video_completed_progress_threshold = 80.0`，0–100 刻度（T1/D-19）。
- 判分：多选题集合全等；代码填空逐空规范化 + ROUND_HALF_UP，仅全对 `is_correct=True`；主观题 `score >= 0.6`。
- 计分：**自主练习百分制（满分 100）**，按论述题数反推字数档位注入题型权重——`<1500字` 选择/代码4/论述10/场景30、`1500–4000字` 4/4/8/20、`>4000字` 3/3/6/25；批改适配器给 0–1 比例，`submit` 按权重换算绝对分。代码填空归入选择题分值，三档满分均为 100。**章节考试为固定分值百分制（满分 100）**：不定项 2、论述 4、代码填空 20、场景分析 20，题量固定 20/5/1/1 时合计 100。（开发者 2026-12-12 指定）
- 降级：批改异常 / LLM 不可用 → `pending_review`，不计分、不返回 `50001`（ACC-013）；出题 LLM 不可用是接口级 `50001`。
- 错误码：`40010` 时长越界、`40011` 无视频内容、`40012` 考试无内容、`42900` 限额。
- JSON：对外 camelCase（D-24）；token 由 `X-Mbz-Token` 注入，前端不传 `studentId`（D-07）。

## 文件清单

| 文件路径 | 作用 | 主要函数/类 |
| --- | --- | --- |
| `contexts/self_practice/__init__.py` | 上下文包标记 | — |
| `contexts/self_practice/domain/models.py` | 领域共享类型（frozen dataclass）；题型从 shared re-export | `QuestionType`、`GradeStatus`、`Question`、`QuestionCounts`、`VideoContent`、`GradeResult`、`PracticeSession`、`PracticeSummary` |
| `contexts/self_practice/domain/ports.py` | 端口契约 + 类型 re-export | `QuestionGenerationPort`、`GradingPort`、`VideoContentPort`、`PurchasedCoursePort`、`PracticeRepository` |
| `contexts/self_practice/domain/rules.py` | 确定性纯函数：时长校验、已学完筛选、sort 排序、区间连续判定、题量差额拆分、剩余限额、百分制档位权重、考试固定分值、计分汇总、文档合并、题型转换 | `check_duration`、`select_completed`、`sort_videos_by_sort`、`is_contiguous_selection`、`split_shortfall`、`remaining_quota`、`score_weights_for_questions`、`exam_score_weights`、`summarize_score`、`merge_document`、`to_frontend_question` |
| `contexts/exam_paper_generation/domain/counting_rules.py` | 题量映射（D-10）、代码填空 30%（D-11）、考试题量规划、代码填空 AST 校验 | `plan_counts`、`code_fill_quota`、`plan_chapter_exam_counts`、`validate_code_fill` |
| `contexts/exam_grading/domain/grade_rules.py` | 判分纯函数：答案规范化、多选集合判分、逐空比例判分、主观题阈值 | `normalize_code_answer`、`grade_multi_choice`、`grade_code_fill`、`subjective_is_correct` |
| `contexts/self_practice/application/dtos.py` | application ↔ interface 边界 DTO（不依赖框架） | `StartResult`、`SubmitResult`、`DetailResult`、`HistoryResult`、`FrontendQuestion` |
| `contexts/self_practice/application/service.py` | 六用例编排：available_videos / start / chapter_exam / submit / history / detail | `PracticeService`、`_allocate_shortfall` |
| `contexts/self_practice/infrastructure/mbz_adapter.py` | mbz 视频列表 / 已购课程适配器；大整数 id 转字符串，token 不落库 | `MbzVideoContentAdapter`、`MbzPurchasedCourseAdapter` |
| `contexts/self_practice/infrastructure/repository.py` | SQLAlchemy 仓储：会话/题目/作答三表事务写入；复用题查主键只建关联；UTC 时间；练习题随机复用 | `SqlPracticeRepository` |
| `contexts/exam_paper_generation/infrastructure/adapter.py` | 出题生产者：按题型分批调用 LLM，Pydantic 校验失败重试一次后丢弃，`question_id` 交仓储回填 | `QuestionGenerationAdapter` |
| `contexts/exam_paper_generation/infrastructure/prompts/question_prompt.py` | 出题 prompt：type 四值枚举、防注入声明、`___(N)___` 唯一挖空、SRS §8.3.14 | `build_messages` |
| `contexts/exam_grading/infrastructure/adapter.py` | 批改生产者：客观题确定性判分，主观题走 LLM，异常降级 pending_review | `GradingAdapter` |
| `contexts/exam_grading/infrastructure/prompts/grading_prompt.py` | 主观题批改 prompt：只输出 JSON，阈值由 domain 决定 | `build_messages` |
| `contexts/self_practice/interface/schemas.py` | REST schema：camelCase alias ↔ DTO | `StartRequest`、`SubmitRequest`、`StartOut`、`SubmitOut`、`HistoryOut`、`DetailOut` |
| `contexts/self_practice/interface/dependencies.py` | 唯一装配点（D-23）：身份 + token、mbz / 仓储 / 出题 / 批改 / 配置注入；出题/批改统一走 `get_llm(settings)` | `PracticeActor`、`current_practice_actor`、`get_practice_service` |
| `contexts/self_practice/interface/routes.py` | 6 个 REST 路由（`/api/v1/practice/*`），统一 `ok()` 响应 | `available_videos`、`start`、`chapter_exam`、`submit`、`history`、`detail` |
| `tests/self_practice/fakes.py` | 全内存 Fake 端口（联调全程 Fake 约定） | `FakeVideoContentPort`、`FakeQuestionGenerationPort`、`FakeGradingPort`、`FakePracticeRepository`、`make_video`、`make_question` |
| `tests/self_practice/unit/test_sp_models.py` | 领域模型不可变性 / 题型 re-export | — |
| `tests/self_practice/unit/test_sp_rules.py` | 领域纯函数单测（边界 / 0–100 刻度） | — |
| `tests/self_practice/unit/test_start_service.py` | start / chapter_exam 编排测试（Fake 端口） | — |
| `tests/self_practice/unit/test_submit_service.py` | submit 编排与降级测试 | — |
| `tests/self_practice/unit/test_p0_regressions.py` | P0 回归：复用 + 题量上限、阈值刻度、考试异常不占额 | — |
| `tests/self_practice/unit/test_sp_infrastructure.py` | 仓储单测（临时 SQLite：三表落库、复用题不重复入库、考试题 origin 隔离） | — |
| `tests/self_practice/integration/test_sp_api.py` | 6 接口冒烟（FakeService：camelCase / 统一响应 / 参数校验） | — |
| `tests/self_practice/integration/test_sp_api_real.py` | 真 SQLite + FastAPI 装配全链路（start → submit → history → detail、复用题不重复入库） | — |
| `tests/exam_paper_generation/unit/test_counting_rules.py` | 题量映射 / 代码填空配额 / AST 校验单测 | — |
| `tests/exam_paper_generation/unit/test_qg_adapter.py` | 出题适配器测试（Stub LLM：题型归一化、重试、prompt 声明） | — |
| `tests/exam_grading/unit/test_grade_rules.py` | 判分规则单测 | — |
| `tests/exam_grading/unit/test_grading_adapter.py` | 批改适配器测试（Stub LLM：主观题 JSON、异常降级） | — |
| `frontend/src/api/practice.js` | 6 接口封装；token 由拦截器注入，业务码 silent 交页面 | — |
| `frontend/mock/practice.js` | 模块内状态走通 6 接口的 Mock（四种题型 + pending_review 演示） | — |
| `frontend/src/router/modules/practice.js` | 7 条练习/考试路由（requiresAuth，作答/结果页复用） | — |
| `frontend/src/views/practice/` | 练习入口 / 作答 / 结果 / 历史页 | — |
| `frontend/src/views/exam/` | 章节考试入口页 | — |
| `eval/datasets/self_practice/question_generation_v1.json` | 出题 JSON 合格率评估集：四题型 / OCR 错别字 / 代码块忽略 / 提示词注入 8 条 | — |
| `eval/datasets/self_practice/grading_v1.json` | 主观题批改一致性评估集：区间 / 批改状态 / 空答案 6 条 | — |
| `eval/runners/self_practice_question_eval.py` | 出题评估 runner：真实 LLM + 确定性评分（合格率 / 题型 / 数量 / 结构 / 注入），写结果与可选基线 | `validate_dataset`、`score_questions`、`evaluate_sample`、`aggregate_metrics` |
| `eval/runners/self_practice_grading_eval.py` | 批改一致性 runner：多次运行分数极差 + 区间 / 状态 / 正确性判定 | `validate_dataset`、`score_result`、`consistency_metrics`、`aggregate_metrics` |
| `tests/self_practice/unit/test_eval_datasets.py` | 两个评估集结构与评分规则的离线测试（不调用真实 LLM） | — |
| `eval/runners/self_practice_e2e_live.py` | 脚本级端到端验收（真 token + 真 SQLite，TestClient 走完整闭环 6 段；LLM 走 get_llm(settings)，凭据只读环境变量、单次登录复用、不回显不落盘） | `main`、`_select_contiguous`、`_answer_for`、`CountingLLM` |
| `eval/results/self_practice/e2e_live_report.json` | 端到端验收脱敏报告（题数/题型/分数/待复核/各段累计调用；无 token） | — |

## 评估运行（§9.2）

**统一走 `get_llm(settings)`**，provider 只由本地 `.env` 的 `LLM_PROVIDER` 决定（无环境变量静默劫持）。想用**千问 flash**：在 `.env` 配 `LLM_PROVIDER=deepseek`、`DEEPSEEK_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`、`DEEPSEEK_API_KEY=<dashscope key>`、`DEEPSEEK_MODEL=qwen-flash`（.env 不提交）。真实调用前须先告知开发者预计调用次数、征得同意后再执行：

```bash
# 出题合格率（预计调用 = 题型数 × 样本数，重试最坏翻倍）
PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/self_practice_question_eval.py --baseline-out eval/baselines/self_practice/question_generation_v1.json

# 批改一致性（预计调用 = 样本数 × runs；一致性建议 --runs 3）
PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/self_practice_grading_eval.py --runs 3 --baseline-out eval/baselines/self_practice/grading_v1.json
```

- runner 输出的 `llmProvider`、`model`（取自 `.env` 的 provider / model，配成千问时为 `deepseek` / `qwen-flash`）写入结果与基线摘要，便于对照。
- `--allow-fake` 仅离线跑通流程，fake 结果不得作为质量基线。
- 原始结果写入 `eval/results/`（不入库）；基线摘要写 `eval/baselines/`（入库）。
- 修改 prompt / 模型前先保存基线，改后用同一评估集对照，检查退化。

## 端到端验收（脚本级，替代浏览器验收）

组长验收项①「真实 LLM + 测试账号的端到端与浏览器验收」以**脚本级端到端**覆盖：用 FastAPI `TestClient` 走与浏览器完全相同的 6 段 REST 路径（available-videos → start → submit → chapter-exam → submit → history/detail），真 token 透传 `X-Mbz-Token`、真 mbz 外部接口、真 SQLite 落库、真实 LLM 出题/批改（走 `get_llm(settings)`）。与 pytest 自动化测试（一律 Fake、禁触网）严格隔离，本脚本仅在 §9.2 授权后手动运行。

凭据只从环境变量读取：`MBZ_TOKEN`（单次登录 token），不写入仓库/日志；脚本全程复用同一 token，避免高频登录风控。运行前需先单次登录注入 `MBZ_TOKEN`（用法见脚本 docstring），LLM 由 `.env` 的 `LLM_PROVIDER` 决定。脚本按 sort 选总时长落入 45–120 分钟的连续知识点区间，按 D-13 前端题型构造合法答案（不定项 `list[int]`、代码填空 `list[str]`、论述/场景 `string`）。

**2026-12-11 实测结果**（当时以 `ALI_KEY` + 本地适配器跑的千问 flash；方案已按组长 review 改为 `.env` 配 `DeepSeekAdapter`，报告保留为历史证据，见 `eval/results/self_practice/e2e_live_report.json`）：

| 段 | 结果 | 累计真实调用 |
| --- | --- | --- |
| available-videos | 8 个已学完视频（课程 1947866074820304898） | 0 |
| start 练习 | 选 4 个连续视频、46.8 分钟，出题 16（四题型齐全） | 14 |
| submit 练习 | 16 题全部批改，待复核 0 | 19 |
| chapter-exam | 固定 27 题 | 23 |
| submit 考试 | 27 题全部批改，待复核 0 | 29 |
| history / detail | 2 条历史，detail.status=submitted | — |

- 完整闭环通过，总计 **29 次真实千问调用**（出题 18 + 批改 11），无 `50001`、无降级。
- 真实模型行为：练习出题 code_fill 批次曾一次校验失败重试后仍无有效题（adapter 返回空列表、不抛异常，故 `warnings` 为空）。得分偏低源于验收构造的固定答案与参考答案不匹配，非判分缺陷。
- **gr-006 空答案满分已修**：`exam_grading` 在调用 LLM 前加确定性兜底（AGENTS.md §7）——主观题答案为空白/非字符串时记 0 分、不调用 LLM；已补单测（`test_grading_adapter.py`）。批改基线为兜底前记录，修复后 gr-006 应为 0 分；如需更新基线须重新授权真实调用。
