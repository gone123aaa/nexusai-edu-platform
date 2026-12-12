# 组员 4 开发进度（learning_analytics）

> 更新方式：以最新状态为主，滚动精简。历史问答留在 `docs/lessons/learning_analytics.md`。

## 当前状态

**阶段：P9 — 学习时长后端两条接口与单测已完成，待提交授权**
状态：**P1 完成并已按组长要求完成冻结前修改**：`开发文档.md` 重命名为 `README.md`；薄弱点改为先按原始比值判 `< 0.6` 再舍入；趋势 / 薄弱点过滤空 `courseId`；提取 `calculate_accuracy`；`grade_status` 改用 `GradeStatus` 枚举；契约 §4 引用改为 §5.7；端口 docstring 去掉 `SQLAlchemyError`。
**P2 已完成**：`application/analytics_service.py` 编排身份校验、mbz 读取、本地作答读取、统计、逐项归因兜底；Fake 端口测试覆盖 40300、mbz 整体失败、归因单项兜底、题干去重/截断/上限、阈值注入。
**进度刻度修正（2026-12-11）**：按组长 T1 实测结论，外部视频 `progress` 为 0–100、完成阈值 80.0；`VideoProgress` docstring、`count_completed_videos` 注释、应用服务注释、契约 §5.8 与相关单测已同步。`shared` 配置默认值 80.0 与 `practice.md` / `ports.md` 已由组长同步并合入 `main`（PR `!19`）。
**P3 已完成（2026-12-11）**：新增 SQLAlchemy 只读仓储、mbz 学习进度适配器、LLM 归因适配器与提示词。题干字段确认为 `practice_question.content["stem"]`（与组员 1 的 `self_practice.rules.to_frontend_question`、组员 5 的 admin 仓储一致）。PR 已合并。
**P4 已完成（2026-12-11）**：`GET /api/v1/analytics/student/{studentId}` 打通 interface 层：camelCase schema、身份 + token 依赖、装配仓储 / mbz / LLM 适配器、阈值从配置注入、提示词文件读取；API 冒烟覆盖 0 / 40300 / 50002 / 40101 / 40000。本模块 **96 passed**，全量 **325 passed**，`lint-imports` 9 kept；PR 已合并。
**P5 已完成（2026-12-11，分支 `feat/frontend-analytics-dashboard`）**：学情看板页 `/analytics` 基于 mock 可交互：画像指标卡、ECharts 掌握度趋势（按课程稳定配色、>8 门折叠「其他课程」加权、图例 / tooltip 样本数 / 端点标签 / 数据表）、薄弱点列表，覆盖加载中 / 空数据 / 错误状态；图表整理函数有 node:test 回归用例。`npm run lint`（仅 1 条既有 warning）、`npm run build`、6 个 node:test 用例均通过。已由组长合入 `main`（`2152ac5`）。
**P6 已完成（2026-12-11，分支 `feat/analytics-attribution-eval`，已 rebase 到 main `be9b9f0`）**：新增 `eval/datasets/learning_analytics/attribution_v1.json`（11 条样本，覆盖正常错题、无题干、提示词注入、空课程标题）、`eval/runners/analytics_attribution_eval.py`（数据集校验、真实 LLM 调用、确定性评分、原始结果 / 可选基线、`--rescore` 离线重评分）与 16 条确定性测试。**真实 DeepSeek 基线已运行**（`deepseek-flash`，11 次调用，无重试）：validRate / expectedTopicMentionRate / actionableRate 均为 1.0，forbiddenViolationRate 0.0，failureCount 0，平均归因 60.45 字、平均耗时 1235.29 ms。真实运行暴露「建议各练 3 道」被旧评分误判为编造数字，已修复规则并补回归测试，再用 `--rescore` 复用同一批原始输出重算，未增加 LLM 调用。
**P7 已完成（2026-12-11，分支 `feat/analytics-real-e2e`）**：关闭 Mock，真实后端 `8008` + `mbz-edu.cn` + DeepSeek 的学情看板端到端与浏览器验收。
- 真实链路：浏览器登录态（`gj_token`）→ `GET /api/v1/analytics/student/2130126546385678337` → mbz `getMemberInfo` / `getUsersCourseList` / `getFrontVideoList` 均 200 → DeepSeek `chat/completions` 200。浏览器收到的响应与 curl 一致（已用 CDP `Network.getResponseBody` 核对）。
- 为验证趋势 / 薄弱点 / 真实归因，经开发者授权在本地 `storage/mbz.db` 临时插入 2 次作答会话（12-08 正确率 2/5、12-10 3/4，课程「第五模块: Transformer热身赛」）；验收后已按授权删除，三张 practice 表回到 0 行。
- 真实结果：`purchasedCourseCount=1`、`totalVideoCount=8`、`completedVideoCount=0`、`overallAccuracy=0.5556`、`subjectiveAverageScore=1.0`；趋势 2 点（0.4 / 0.75）；薄弱点 1 条（accuracy 0.5556，归因引用自注意力 / 位置编码 / QKV / 缩放因子）。归因文案由真实 DeepSeek 生成。
- 浏览器验收截图（临时目录，不入库）：有数据桌面 / 移动端整页、空数据、错误、加载中，共 7 张；数据表展开显示 2 行真实趋势。
- 验收中发现并修复 2 个前端问题：① 趋势线尾标签（课程名）被画布右边缘裁切 → 新增 `truncateLabel` 并补 node:test；② 首次加载时遮罩下渲染「0 门 / 暂无已判分作答 / 暂无明显薄弱点」，把「还没查到」显示成「结果为否」→ 首次加载改为中立的「正在加载学情数据…」，刷新时才用旧数据 + 遮罩。
- 外部数据差异：该账号 8 个视频 `progress` 实测全为 `0.0`（`completedVideoCount=0`），与 D-19 R2 记录的 89–99 不符；属外部账号数据变化，本模块按真实值展示，未改代码。
- 登录会话：上次缓存的 mbz token 对 `getMemberInfo` 有效，但 `loginCredentials` 返回 20001；重新真实登录一次后新 token 通过 `loginCredentials`。这解释了此前浏览器被路由守卫踢回登录页，不是前端缺陷。
**P8 已完成（2026-12-12，提交 `216d6be` 并推送 `feat/frontend-analytics-trend-connect`，未提 PR）**：开发者反馈趋势图「一点一点的」。根因是 `chartData.js` 对缺失日期填 `null`，而 `index.vue` 用 `connectNulls: false`，稀疏数据下每条课程只剩孤立点。经 4 项确认后改动：① `connectNulls: true`，折线跨过无作答日期连接实际作答点，仍不补造数据；② 保留实际作答点，趋势标题补充「折线跨过无作答日期，仅连接实际作答点」；③ 新增 `resolveEndLabelVisibility`，同一结束日期上端点相差 < 6 个百分点时只保留靠前标签（ECharts `labelLayout` 不作用于 `line.endLabel`，只能自行判断）；④ 同步更新本进度文件口径。`node --test` **10 passed**，`npm run lint` 通过（仅既有 `vue/no-v-html` warning），`npm run build` 通过。已同步 `origin/main` `59e7edc`（他人对该页仅有移动端 CSS 改动，不冲突）。**注意**：在本机从盘符小写（`d:\...`）的 cwd 运行 build，会触发 Vite 6 的 Windows 盘符大小写问题（`SvgIcon` 的 `import.meta.glob` 解析出 `d:/...` 绝对路径）；从 `D:\...` 大写盘符运行即通过，与本次改动无关。
**P9 已完成（2026-12-12，分支 `feat/learning_analytics-next`，基于 `origin/main` `88e4f0e`）**：按 D-36 批复实现学习时长后端，未提交。
- 接口：`POST /api/v1/analytics/study-time/heartbeat`（`{courseId, videoId, seconds}` → `{acceptedSeconds, todayVideoSeconds}`）、`GET /api/v1/analytics/study-summary`（`{todaySeconds, weekSeconds, monthSeconds, quarterSeconds}`）。
- 心跳：`seconds=0` 合法 no-op（不写库，返回当前 `todayVideoSeconds`）；非零按 `min(seconds, 60)` 再按当日已过秒数夹紧；双标签页并发首插由「唯一键冲突回滚重试」处理，更新用「读取值 + `WHERE video_seconds = 当前值` + `rowcount`」乐观并发，最多 3 次尝试。
- 汇总：视频读 `study_time_daily`，练习 / 考试按 `practice_session.submitted_at`（UTC）实时读取已提交会话，换算中国时区提交日归日，单次 `max(0, min(delta, 7200))`；每日 ≤ 86400，今日 ≤ 当日已过秒数；读取起始日取 `min(本周一, 季度首日)`，避免跨季度周漏算。
- 新增文件：`domain/study_time.py`、`application/study_time_service.py`、`infrastructure/study_time_repository.py`、4 个测试文件；修改 `domain/models.py`、`domain/ports.py`、`infrastructure/repositories.py`、`interface/{schemas,dependencies,routes}.py`、模块 README。均在本人归属范围内。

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
| 前端入口 | 顶部导航 4 项不动，学情看板从「我的课程」内嵌入口进入 | 全员同步 2026-12-11 |
| 图表方案 | ECharts 折线按课程展示正确率；折线跨过缺失日期连接实际作答点，不补造数据；端点标签重叠时自动隐藏，>8 门折叠「其他课程」 | dataviz 技能规则 + 契约 + 用户 2026-12-12 确认 |
| 学习时长存储 | 新表 `study_time_daily` 只存视频秒数；练习 / 考试时长读取时实时汇总 `practice_session`，不跨上下文写表 | D-36（组长 2026-12-12 批复） |
| 学习时长口径 | 中国时区自然日；心跳单次 ≤60 秒、`seconds=0` no-op；单次会话 `max(0, min(delta, 7200))`；每日 ≤86400、今日 ≤已过秒数 | D-36 + 契约 §11 |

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
| `frontend/src/api/analytics.js` | 新建，学情接口封装（`silent: true`，页面自行渲染错误）（P5） |
| `frontend/mock/analytics.js` | 新建，按冻结契约的 mock 数据（P5） |
| `frontend/src/views/analytics/chartData.js` | 新建，趋势整理纯函数（分组 / 排序 / 折叠）；P7 新增 `truncateLabel` 修复尾标签裁切；P8 新增 `resolveEndLabelVisibility` 防端点标签重叠 |
| `frontend/src/views/analytics/chartData.test.js` | 新建，node:test 回归用例；P7 增至 7 条（新增 `truncateLabel`），P8 增至 10 条（新增 `resolveEndLabelVisibility` 3 条） |
| `frontend/src/views/analytics/index.vue` | 新建，学情看板页（ECharts 折线 + 画像 + 薄弱点）；P7 首次加载改为中立加载态、端点标签用 `truncateLabel`、grid 右留白 112；P8 `connectNulls: true` + 端点标签防重叠 + 标题说明 |
| `frontend/src/router/modules/analytics.js` | 改写，注册 `/analytics`（`requiresAuth`）（P5） |
| `eval/datasets/learning_analytics/attribution_v1.json` | 新建，薄弱点归因小评估集 11 条（P6） |
| `eval/runners/analytics_attribution_eval.py` | 新建，归因评估 runner（真实调用、确定性评分、`--rescore` 离线重评分）（P6） |
| `eval/baselines/learning_analytics/attribution_v1.json` | 新建，真实 DeepSeek 运行基线摘要（P6，入库） |
| `tests/learning_analytics/unit/test_attribution_eval.py` | 新建，评估数据集 / 评分 / 聚合 / 重评分测试 16 条（P6） |
| `docs/lessons/learning_analytics.md` | 新建，归因评估评分的误报与修复记录（P6） |
| `contexts/learning_analytics/domain/study_time.py` | 新建，学习时长确定性纯函数：时区区间、心跳夹紧、会话封顶、四区间汇总（P9） |
| `contexts/learning_analytics/domain/models.py` | 新增 `SubmittedSession` / `StudySummary` / `StudyHeartbeatResult`（P9） |
| `contexts/learning_analytics/domain/ports.py` | `PracticeRecordReader.list_submitted_sessions`、新增 `StudyTimeStore` 端口（P9） |
| `contexts/learning_analytics/application/study_time_service.py` | 新建，心跳 + 汇总用例编排（P9） |
| `contexts/learning_analytics/infrastructure/study_time_repository.py` | 新建，`study_time_daily` 原子累加与并发首插重试（P9） |
| `contexts/learning_analytics/infrastructure/repositories.py` | 新增 `list_submitted_sessions` 只读查询（P9） |
| `contexts/learning_analytics/interface/schemas.py` | 新增 `StudyHeartbeatIn/Out`、`StudySummaryOut`（P9） |
| `contexts/learning_analytics/interface/dependencies.py` | 新增学习时长仓储与用例装配（P9） |
| `contexts/learning_analytics/interface/routes.py` | 新增两条学习时长路由（P9） |
| `tests/learning_analytics/unit/test_study_time_rules.py` | 新建，domain 纯函数单测（P9） |
| `tests/learning_analytics/unit/test_study_time_service.py` | 新建，Fake 端口编排测试（P9） |
| `tests/learning_analytics/integration/test_study_time_repository.py` | 新建，临时 SQLite 仓储集成测试（P9） |
| `tests/learning_analytics/api/test_study_time_api.py` | 新建，学习时长 API 测试（P9） |

## 环境与基线

- Python 3.11.9，仓库根目录 `.venv`（`.venv/Scripts/python.exe`），依赖已按 `requirements.txt` 安装。
- 全量基线（P1 开始前）：`23 passed`。
- P1 结束：`pytest tests/learning_analytics -q` → **39 passed**；全量 `pytest -q` → **65 passed**（当时基线 `7ecef76`）。
- 冻结前修改后（基线 `d5f5e7b`）：本模块 **44 passed**；全量 **70 passed**；`scripts/check.ps1` 全绿（ruff / pytest / lint-imports / 前端 lint / build）。
- P2 结束（基线 main `4d25dd1`）：本模块 **52 passed**。
- P3 结束（分支 `feat/analytics-infrastructure`，已 rebase 到 main `67f1228`）：本模块 **88 passed**；全量 **303 passed**；`scripts/check.ps1` 全绿（ruff check / ruff format / pytest / lint-imports 9 kept / 前端 lint / 前端 build）。前端 lint 仅有 1 条既有 `vue/no-v-html` warning，不属本模块文件。
- P4 结束（分支 `feat/analytics-interface`，基于 main `16e9145`）：本模块 **96 passed**；全量 **325 passed**；`lint-imports` 9 kept；`ruff check` / `ruff format --check` 通过；`scripts/check.ps1` 全绿，PR 已合并。
- P5 结束（分支 `feat/frontend-analytics-dashboard`，基于 main `c1deab5`）：`node --test src/views/analytics/chartData.test.js` **6 passed**；`npm run lint` 通过（仅 `SvgIcon/index.vue` 既有 `vue/no-v-html` warning，不属本模块）；`npm run build` 通过。调色板按 dataviz 校验脚本跑过（light #ffffff）：8 色相邻 CVD / 常规视觉均 PASS，对比度 WARN 已用「数据表 + 端点标签」补偿。PR 已合并为 `2152ac5`。
- P6（分支 `feat/analytics-attribution-eval`，已 rebase 到 main `be9b9f0`）：`pytest tests/learning_analytics -q` → **112 passed**（评估测试 16 条）；`ruff check` / `ruff format --check` 对改动文件通过；`--allow-fake --sample-ids attr-001,attr-005` 跑通 CLI（fake 返回非 JSON，正确归类 `invalid_output`）。
- P6 真实基线（2026-12-11，`LLM_PROVIDER=deepseek`、`DEEPSEEK_MODEL=deepseek-flash`）：11 条 × 1 轮 = **11 次调用**，`callCount=11`（无重试）。指标：`validRate=1.0`、`expectedTopicMentionRate=1.0`（9/9 适用）、`actionableRate=1.0`、`forbiddenViolationRate=0.0`、`failureCount=0`、`meanAttributionChars=60.4545`、`meanLatencyMs=1235.2909`。基线文件：`eval/baselines/learning_analytics/attribution_v1.json`。
- P7 结束（分支 `feat/analytics-real-e2e`）：`node --test src/views/analytics/chartData.test.js` → **7 passed**；`scripts/check.ps1` 全绿（ruff check PASS / pytest 全量 PASS / lint-imports PASS / 前端 lint PASS / 前端 build PASS，build 仅有既有 chunk 警告）。真实 E2E：mbz 三个接口与 DeepSeek `chat/completions` 均 200，浏览器收到的 JSON 与 curl 一致；7 张状态截图覆盖桌面 / 移动端。
- P8（2026-12-12，基于 `origin/main` `59e7edc`，提交 `216d6be`）：`pytest tests/learning_analytics -q` → **112 passed**；`node --test src/views/analytics/chartData.test.js` → **10 passed**；`npm run lint` 通过（仅 `SvgIcon/index.vue` 既有 `vue/no-v-html` warning，不属本模块）；`npm run build` 通过（仅既有 chunk >500kB warning；需从大写盘符 cwd 运行，见上）。未运行 `scripts/check.ps1` 全量（本次无后端改动，P7 时已全绿）。
- P9（2026-12-12，基于 `origin/main` `88e4f0e`）：`pytest tests/learning_analytics -q` → **159 passed**（新增 23 + 9 + 15 = 47 条）；全量 `pytest -q` → **557 passed**；`lint-imports` → **9 kept, 0 broken**；`scripts/check.ps1` 全绿（ruff check / ruff format / pytest / lint-imports / 前端 lint / 前端 build）。
- 评分修复后重评分命令（**不产生新 LLM 调用**）：`PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/analytics_attribution_eval.py --rescore --baseline-out eval/baselines/learning_analytics/attribution_v1.json`。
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
- P3 / P4 代码只在单元测试、Fake 与临时 SQLite 上验证；真实 mbz 接口与真实 LLM 已在 P7 端到端验收中调用通过（登录 → 课程 / 视频 → 本地 practice → DeepSeek 归因）。
- P4 的 `current_analytics_actor` 依赖 `shared` 的 `current_student` 解析身份，再单独读取 `X-Mbz-Token` 保留原始 token；两者一致才能避免越权（application 层仍校验 `student_id == current_student_id`）。
- 仓储对未知题型、`answered_at` 缺失的记录记 warning 并跳过，避免单条脏数据让整页 500；`full_score` 缺失按 0.0 处理（domain 会排除 `full_score <= 0` 的主观题均分）。
- mbz 适配器的分页字段以 `hasNext` → `pages/current` → `total` → 满页兜底依次判断，并限制最多 100 页；真实接口是否始终返回 `hasNext` 仍需联调确认。
- 归因适配器对「调用失败」与「结构校验失败」都统一重试一次（契约 §7），两次失败分别抛 `LLMUnavailableError` / `ValueError`，由应用层逐项兜底。
- 前端 P5 已从 mock 切到真实后端（P7，`VITE_USE_MOCK=false`）；`X-Mbz-Token` 与后端 `current_analytics_actor` 的身份一致性已通过真实浏览器登录态验证。
- 「我的课程」页的入口按钮归组员 5；组长 2026-12-11 已批准，并与组员 1 的练习 / 考试按钮合并转交组员 5 一次性添加，本分支不直接修改。`docs/ui-baseline/` 仍缺学情看板截图，视觉按 `yuejiao-theme.scss` 暖纸色系延续。
- 图表分类色取 dataviz 参考调色板前 8 色，按 `courseId` 固定排序（颜色跟随课程，不随排名）；超过 8 门折叠为灰色「其他课程」。
- P6 runner 的评分只覆盖可判定约束（期望知识点、可执行动作、数字 / 课程名编造、提示词泄露、Markdown），不能评价建议的教学合理性；样本期望知识点采用关键词并集，存在误判可能。
- P6 的「编造课程名」只在课程标题缺失时用书名号 / 引号启发式检查；无引号的编造无法可靠识别，已在 runner docstring 说明。
- 真实基线只有 11 条 × 1 轮，样本量小；指标反映本次 `deepseek-flash` + 当前提示词，不能外推为长期质量保证。修改提示词 / 模型后需重跑并对照基线。
- 本地 `.env` 由开发者复制 `.env.example` 后配置；**`.env.example` 当前被写入了真实密钥且处于未提交修改状态**，该文件归组长所有，我不修改也不提交。提交前必须由开发者还原 `.env.example` 为占位符，避免密钥入库。
- 分支：`feat/learning_analytics-next`，基于 main `88e4f0e`；P9 改动**尚未提交**，待开发者授权。
- P9 只在单测 / 集成测试（临时 SQLite）上用 Fake 与真实仓储验证；前端心跳与个人中心展示由组长侧接入，本模块**未做真实浏览器联调**，也未验证双标签页真实并发（并发首插用 monkeypatch 注入冲突模拟）。
- `courseId` / `videoId` 按契约校验但当前不落库（D-36 日聚合只按学员 + 日期）；若后续要按课程统计视频时长，需另行变更。
- 今日视频秒数上限由存储层按请求时刻的「当日已过秒数」保证；跨请求时钟回拨或客户端伪造大幅时间戳仍可能少计，但不超上限。
- P6 的真实基线样本量小（11 条 × 1 轮），只代表当前 `deepseek-flash` + 当前提示词；改提示词 / 模型后需重跑对照。
- 外部账号视频 `progress` 全为 0 的差异已记录（见 P7），若教研确认是数据问题，应由外部系统修复，本模块不兜底造数。
- 登录页（`src/views/login/`）在 390×844 下横向溢出，密码框超视口、「注册新账号」被裁切；该文件归组员 5，我只报告，不修改。
- 真实 E2E 依赖开发者本地 `.env` 的 mbz / DeepSeek 配置与登录态，自动化测试不覆盖，需人工验收；已通过 `scripts/check.ps1` 的确定性部分。

## 下一步（待开发者授权）

1. P9 改动等待开发者审阅并授权提交；提交前确认 `.env.example` 已还原为占位符，且不 add `.env`、`*.db`。
2. 授权后：提交并推送 `feat/learning_analytics-next`，提 PR；PR 描述附 `scripts/check.ps1` 输出（已全绿）。
3. 可选真实联调：启动后端 `8008` + 前端 `5173`，用真实登录态验证「看视频 15 秒心跳 → 个人中心今日时长增长」，并观察双标签页同时播放时 `study_time_daily` 是否只累加一次。
4. 若组长要求按课程统计视频时长，先走变更申请（需加 `course_id` 维度或新表），不在本分支自行扩表。
