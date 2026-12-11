# 组员 1 进度（自主练习 / 章节考试 / 出题 / 批改）

> 保持简短、以最新状态为主。新增记录写在上方，旧记录可滚动精简。

## 2026-12-11｜P1 review 修订：回切 get_llm + 空答案兜底

- 组长 review !45 两条意见，均已落实：
  1. **删除 `qwen_llm.py` 与 `test_qwen_llm.py`**：`_llm_for` 的 ALI_KEY 静默劫持是真缺陷（本机有 ALI_KEY 时绕过 .env 的 LLM_PROVIDER=fake/deepseek）。统一回切 `get_llm(settings)`，provider 只由 .env 决定；想用千问 flash 在 .env 配 `LLM_PROVIDER=deepseek` + `DEEPSEEK_BASE_URL=百炼兼容地址` + `DEEPSEEK_API_KEY` + `DEEPSEEK_MODEL=qwen-flash`（shared 的 DeepSeekAdapter 本身即 OpenAI 兼容适配器，无需单独适配器）。两个 eval runner 与 e2e 脚本同步去掉千问分支。未改 shared/。
  2. **gr-006 空答案满分已修**：`exam_grading` 在调 LLM 前加确定性兜底（AGENTS.md §7）——主观题答案空白/非字符串记 0.0 分、is_correct=False、不调用 LLM；补 2 例单测（空串/纯空白，Fake 空队列验证不触网）。批改基线为修复前记录，更新需重新授权调用。
- README 同步；门禁复验全绿。待 rebase/push 更新 PR。

## 2026-12-11｜P1 完成：千问联调 / 评估基线 / 连续性 / 端到端验收

- 分支 `feat/self_practice-p1`（基于最新 main `04be15b`）；P0 已合入（!35 / `e75e435`），已清理全部本地已合并分支。入口按钮由组员5合入（!37）。
- **真实 LLM 改用千问 flash**（开发者指定，替代 DeepSeek）：系统变量 `ALI_KEY` 已设置（不写入仓库）。新增 `contexts/self_practice/infrastructure/qwen_llm.py`（`QwenLLMAdapter` / `ali_key_from_env` / `build_qwen_llm`，OpenAI 兼容模式连 dashscope，`qwen-flash`），装配点 `dependencies.py` 加 `_llm_for()`（有 ALI_KEY 走千问，否则原 get_llm，默认 Fake 零影响）。**不改组长维护的 `shared/`**，ALI_KEY 读取收敛在单点，domain/application 不接触环境变量。组长后续把千问纳入 shared 后可整体删本模块适配器。
- **组长验收项②完成**：评估集 `eval/datasets/self_practice/{question_generation_v1,grading_v1}.json`（出题 8 条：四题型/OCR/代码块/注入；批改 6 条：区间/状态/空答案）与 runner `eval/runners/self_practice_{question,grading}_eval.py`（provider 优先级 千问→DeepSeek→`--allow-fake`）。真实千问基线已跑并落盘 `eval/baselines/self_practice/*.json`：出题 13 次调用（match 0.875，**qg-006 注入越狱**真实发现）；批改 18 次（consistency 1.0，**gr-006 空答案判满分**真实发现）。离线测试 `test_eval_datasets.py` / `test_qwen_llm.py`。
- **新需求「知识点须连续选择」（FR-010）**：按 sort 排序后的**下标**判定连续（忽略外部 sort 跳号），前端 `practice/index.vue` 勾选即时补齐/收缩 + 后端 `start()` 以全课程已学完视频为基准校验，不连续返 `40000`（无新增错误码）；`available-videos` 按 sort 排序保证前后端口径一致；章节考试不选题、不受影响。domain/rules.py 加 `sort_videos_by_sort` / `is_contiguous_selection`，测试 +13 例。
- **组长验收项①完成（脚本级端到端替代浏览器验收）**：新增 `eval/runners/self_practice_e2e_live.py`（真 token + 千问 + 真 SQLite，TestClient 走 6 段完整闭环；凭据只读环境变量、单次登录复用、不回显不落盘；CountingLLM 精确计次）。实测 **29 次真实千问调用**：available-videos 8 视频 → start 选 4 连续/46.8min/16 题 → submit 待复核 0 → chapter-exam 27 题 → submit 待复核 0 → history/detail 通过；无 50001、无降级。报告 `eval/results/self_practice/e2e_live_report.json`（脱敏、按设计不入库）。真 token 单次登录 223 字符，T1 视频 progress 已全 ≥80。
- 文档：`contexts/self_practice/README.md`（文件索引 + 关键口径 + 评估运行 + 端到端验收小节）。
- 门禁：pytest **439 passed**、ruff check/format 通过、lint-imports 9 kept 0 broken、前端 lint 0 error（既有 warning）/ build 通过。
- 凭据仅内存使用，未写入仓库/日志；按 §9.2 真实调用前均已告知次数并征得开发者同意。

## 2026-12-11｜P0 组长验收缺陷修复（已合入 !35）

- 分支 `feat/self_practice-p0-fixes`（基于 main `875ef40`）。按组长验收反馈修 P0 缺陷，P1（入口对接/真 LLM 联调/eval/README）另排。
- P0-1 题库复用与题量（D-09/D-10）：`service.start()` 改为按题型先 `find_reusable_questions`，缺口经 `split_shortfall` + `_allocate_shortfall` 按视频均匀分摊，每次只传该视频应出题量，杜绝 N 倍题量；`repository.create_session()` 用查主键判断复用题（只建关联不重复入库），考试题 `origin=session_type` 不污染复用池；`_to_question()` 去掉对 JSON 列的重复 json.loads。
- P0-2 出题 prompt/校验（ACC-012）：`question_prompt.py` 明确 `type` 四值、防注入声明、`___(N)___` 唯一连续编号、SRS §8.3.14 约束；`adapter._validate_item` 归一 type（兼容存储名/前端别名）后比对，不预填 question_id（仓储回填）；CODE_FILL 布尔优先级加括号；`counting_rules.validate_code_fill` 不再 pop(0) 改入参。
- P0-3 前后端联调：`session.vue` 主观题按契约提交 string（非数组）；`index.vue`/`exam/index.vue` 去 Fake 文案；`result.vue` 展示选项文本/场景内容、选择题按文本显示作答；`mock/practice.js` 视频时长调到约 48 分钟可发起练习、pending_review 不计入 fullScore；`service.py` 默认阈值 `0.8→80.0`，测试 Fake progress 同步 0–100 刻度；章节考试出题异常不再落 0 题空会话占额；`_iso(None)` 已返回 ""（无需改）。
- 测试：新增 `test_p0_regressions.py`（复用/题量上限/阈值刻度/考试不空落库）及仓储复用隔离、prompt、validate 不修改入参等回归；`fakes.py` progress 默认 100.0。
- 门禁：后端 ruff 通过、pytest **332 passed**、lint-imports 9 kept；前端 lint 0 error（既有 warning 1）、build 通过（8.29s）。
- 未提交、未推送；等待授权分 PR 收口。

## 2026-12-11｜P5 前端练习/考试页（Fake 联调，门禁全绿）

- P4 PR（!26）已合入 main；从最新 `origin/main`（`2673c8d`）新建 `feat/self_practice-frontend`，本地 main 快进 8 提交。
- 归属边界：只写 `src/views/practice/`、`src/views/exam/`、`src/api/practice.js`、`src/router/modules/practice.js`、`mock/practice.js`；未改 `router/index.js`、公共组件/样式、他人 `my-courses`（入口按钮由组员5内嵌跳转，带入 `courseId/?tab`）。
- `api/practice.js`：6 接口封装，token 由 request 拦截器注入，业务错误码 silent 交页面处理。
- `mock/practice.js`：模块内维护会话状态，完整走通 available-videos → start/chapter-exam → submit → history → detail；四种题型 + essay/scenario 走 `pending_review` 降级演示（ACC-013）；默认 VITE_USE_MOCK=false，与 sales/teaching 一致备用。
- `router/modules/practice.js`：补齐 7 条路由（练习入口/作答/结果、考试入口/作答/结果、练习记录），均 requiresAuth；作答页与结果页在练习/考试间复用。
- 页面：`practice/index.vue`（勾选已学完视频、45–120 分钟即时拦截、起始会话存 sessionStorage）、`session.vue`（四种题型渲染、未作答确认、提交后跳结果）、`result.vue`（得分/正确率/待复核、`pending_review` 不计分）、`history.vue`（按类型筛选、回顾跳转）、`exam/index.vue`（考试入口、27 题说明）。
- 视觉：沿用 `--claude-*` 变量与 `.yj-heading/.eyebrow/.subtitle` 风格，顶部导航不动，移动端响应式。
- 门禁：前端 lint 0 errors（仅既有 SvgIcon v-html warning）、前端 build 通过（8.70s，practice/exam/session/result/history chunk 均产出）；后端 pytest 281 passed、ruff 通过、lint-imports 9 kept 0 broken。
- 已提交 `a76569d`、已推送；PR !29 已合入 main（`875ef40`），远端分支由合并流程删除。至此组员 1 负责的 P2/P3/P4/P5 全部完成并合并。

## 2026-12-11｜P4 infrastructure + interface（TDD，后端门禁全绿）

- PR P2/P3 已合并；从最新 `origin/main` 新建 `feat/self_practice-infra-interface`，未 rebase 冲突。
- infrastructure：
  - `self_practice/infrastructure/mbz_adapter.py`：视频列表/已购课程适配器，调用 `MbzClient`，大整数 id 按字符串转换，token 不落库不记日志。
  - `self_practice/infrastructure/repository.py`：SQLAlchemy 仓储实现全部 8 个端口方法，覆盖 UTC 时间、题目 JSON、session/question/answer 三表事务写入、随机复用 active 练习题。
  - `exam_paper_generation/infrastructure/adapter.py` + prompts：实现 `QuestionGenerationPort`，按 D-13 映射题型，Pydantic 校验失败重试一次后丢弃，代码填空走 AST 校验。
  - `exam_grading/infrastructure/adapter.py` + prompts：实现 `GradingPort`，客观题确定性判分，主观题走 `LLMPort`，异常一律 pending_review。
- interface：
  - `schemas.py`：请求/响应 Pydantic，camelCase alias（D-24），application DTO → JSON 响应。
  - `dependencies.py`：唯一装配点（D-23），只在 interface 导入两个生产者 infrastructure；配置从 `Settings` 注入，不硬编码阈值。
  - `routes.py`：6 个接口全部实现；`/history` 在 `/{practice_id}` 前注册，避免路径冲突。
- 测试：新增 39 个 P4 测试（外部适配器/仓储/两个生产者适配器/6 接口冒烟）；相关子集 100 passed，全量 pytest **281 passed**。
- 门禁：ruff / format / pytest / lint-imports（9 kept） / 前端 lint 全 PASS；前端 build 被 WorkBuddy safe-delete 策略拦截（清理 `frontend/dist/static` 需批准确认），非代码失败，按要求未重试。
- 未提交、未推送；等待开发者检查后决定 commit / PR。

## 2026-12-11｜P3 Day3 application 编排层（TDD，已通过门禁）

- 分支 `feat/self_practice-domain`（沿用 P2 分支）；组长已合并 P2 放行 P3。
- TDD：先写注入 Fake 端口的失败单测再实现。新增 25 个编排测试（`tests/self_practice/unit/test_start_service.py`、`test_submit_service.py`），Fake 在 `tests/self_practice/fakes.py`。
- `application/service.py`：`PracticeService` 编排 6 用例（available_videos / start / chapter_exam / submit / history / detail），构造注入 5 端口 + 配置（时长边界/每日限额/阈值），不硬编码。
- 编排顺序：start = 限额→已购→过滤已学完→时长→内容→出题→落库；chapter-exam = 限额→已购→读 summary→过滤空→固定出题（不复用）。
- submit：`_grade_one` 把 LLMUnavailableError / 任意批改异常降级为 `pending_review`（is_correct=None、score=None、feedback「待人工复核」），不抛 50001（ACC-013）；summarize_score 仅 GRADED 计入 total/full。
- `application/dtos.py`：application↔interface 边界 DTO（无框架依赖），题型用 D-13 前端枚举。
- 修正 2 处测试问题：Fake 的 status 应为 `GradeStatus.GRADED` 枚举（非字符串，否则 summarize 用 `is` 判定失效）；LLM 不可用测试 Fake 应抛 `LLMUnavailableError`。
- 门禁 CHECK PASSED：ruff / format / pytest **182 passed** / lint-imports 9 kept / 前端全绿。
- **未写 infrastructure/interface**；停在 P3 阶段边界等授权进 P4。

## 2026-12-11｜全员同步（main 10e604b）对齐确认

- 已 `git fetch origin --prune`：无新提交，`origin/main` = `10e604b`；本分支 `feat/self_practice-domain` 已基于它（behind 0 / ahead 1），无需再 rebase。
- 5 份 API/端口契约全部冻结（含我方 `practice.md` / `ports.md`）；P2 domain 实现按冻结契约完成，不改动契约。
- **前端入口约定（影响 P5 我方 practice/exam 页）**：顶部导航保持 4 项不动（Portal/Courses/MyCourses/Ucenter），自主练习/章节考试从「我的课程」内嵌入口进入。落点：只在我归属的 `frontend/src/router/modules/practice.js` 补路由（`index.js` 已 `...practiceRoutes` 展开、勿改），页面由 `/my-courses` 内嵌跳转进入，不新增顶部导航项。
- 同步消息中「全量 96 测试」为早前口径；当前本机含各组员新增后 `pytest` 实测 **157 passed**。

## 2026-12-11｜P2 Day2 domain 层（TDD，已通过门禁）

- 分支 `feat/self_practice-domain`，基于最新 main（`7bd5f4e`）；组长已合并放行 P2。
- 采用 TDD：先写失败单测（红灯）再实现（绿灯）。新增 61 个测试，全量 pytest **140 passed**。
- `self_practice/domain`：`models.py`（共享类型，题型从 shared re-export D-13）、`ports.py`（5 个端口 Protocol + 类型 re-export）、`rules.py`（8 个纯函数：count_chars / check_duration / select_completed / split_shortfall / remaining_quota / summarize_score / merge_document / to_frontend_question）。
- `exam_paper_generation/domain/counting_rules.py`：plan_counts（D-10 题量映射，1500–4000 闭区间含 4000）、code_fill_quota（30% 向下取整至少 1）、plan_chapter_exam_counts（20/5/1/1）、validate_code_fill（空位连续编号 + ast.parse）。
- `exam_grading/domain/grade_rules.py`：normalize_code_answer（引号等价/大小写敏感）、grade_multi_choice（集合全等）、grade_code_fill（逐空比例 ROUND_HALF_UP / 仅全对 is_correct）、subjective_is_correct（>=0.6）。
- 测试文件加 `sp_` 前缀避免与组员4 `test_models.py`/`test_rules.py` 的 pytest 扁平模块名冲突。
- 门禁：CHECK PASSED（ruff / format / pytest 140 / lint-imports 9 kept / frontend lint / build 全绿）；lint-imports 验证生产者只依赖 ports、domain 不依赖框架。
- 本阶段仅 domain 纯函数 + 端口，**未写 application/infrastructure/interface**；停在阶段边界等授权进 P3。

## 2026-12-11｜fix/self_practice-contracts（组长 !8 审查必改项）

- 契约冻结 PR `!8` 已由组长合入 main；本分支修 !8 审查发现的必改项，**修完才进 P2**。
- `practice.md`：时长下限 `4500→2700 秒`；`/start` 示例 `totalDurationSeconds 1055.83→3115.6`；`/chapter-exam` 补完整响应示例与每日限额前置；`/start` 补「过滤已学完视频」前置；`/submit` LLM 不可用降级 `pending_review`（不再返回 50001）；阈值口径改 `get_settings().video_completed_progress_threshold`（默认 0.8）。
- `ports.md`：`PracticeSession` 补 `submitted_at/total_score/full_score/pending_review_count`；`PracticeSummary` 补 `status`；`PracticeRepository` 补 `get_questions/get_answers`；代码填空 `is_correct = 答对空数==总空数`；§5 开放项按组长拍板更新。
- 删除越界文件 `docs/team/member1.md` 并移除本文件对它的引用（组长指示）。
- 门禁：ruff / pytest 27 / lint-imports 9 kept / frontend lint / frontend build 全 PASS（重装前端依赖、rebase 到 `901cebc` 后）。
- 分支 `fix/self_practice-contracts` 已推送（`5fbb9d4`），PR 描述见 `docs/progress/member1-fix-PR.md`；Gitee 建 PR 链接由 push 回显给出。

## 2026-12-10｜P1 Day1 契约冻结（进行中，待组长审核）

**当前阶段**：P1 契约定稿已写入，等待开发者转交组长审核冻结；**未开始任何 Python 代码改动**。

**分支与环境**（2026-12-10 更新：已弃用 conda，改用项目根 `.venv`）
- 分支：`feat/self_practice-contracts`（已删除旧的 `lk_init_project`，与 main 同步、无独有提交）。
- Python：本机新装 Python **3.11.9**（`py -3.11`），项目根 `.venv` 由此解释器创建，符合 AGENTS.md §5。旧的 3.13 `.venv` 已重命名为 `.venv_313_old`（待开发者确认后清理）。
- 依赖：`pip install -r requirements.txt` 已完成（用阿里云镜像，见下）。
- pip 源：用户级 `pip.ini`（`C:\Users\Windows\AppData\Roaming\pip\pip.ini`）已从不可用的清华源改为 `https://mirrors.aliyun.com/pypi/simple/` + `trusted-host=mirrors.aliyun.com`。
- 基线：`pytest -q` → 23 passed；`ruff check .` → All checks passed；`lint-imports` → 9 contracts kept, 0 broken。
- 注意：`python -m importlinter` 不可用，须用 `Scripts/lint-imports.exe`。
- 前端：`npm install` + `npm ci` 均成功（1877 包），`frontend lint` PASS；`frontend build` FAIL——`package.json` 缺 `build` 脚本（旧 Vue2 骨架，组员5尚未迁移 Vite），属组员5归属，已上报变更申请，`package-lock.json`/`node_modules/` 均被 `.gitignore` 忽略、未进工作区。

**本轮改动的文件（均在本人归属范围）**
- `docs/contracts/ports.md`：定稿补全（端口签名 + Question 字段约束 + 代码填空规范化 + 计分规则 + 异常约定 + 开放项）。
- `docs/contracts/api/practice.md`（新建）：6 接口契约 + 通用结构 + 偏离说明。
- `docs/progress/member1.md`（本文件，新建）。

**已确认决策（开发者，2026-12-10）**
- 联调全程 Fake：`FakeLLMAdapter` + Fake 端口 + 录制脱敏响应；不真实调用 DeepSeek / mbz 网络；本阶段不写、不跑 `@pytest.mark.live`。
- 一切以 `AGENTS.md`、`docs/decisions.md` 及组长统一裁决为准；`shared/` 与 `models/practice.py` 不直接改，需要改走变更申请。

**本模块自行决定（AGENTS.md §2 已批准范围内，待组长复核）**
- 主观题 `isCorrect = score >= 0.6`；分值精度 2 位小数（ROUND_HALF_UP）。
- 代码填空规范化：strip → 连续空白折叠为单空格 → 单/双引号等价 → 大小写敏感。
- `pending_review` 题不计入 `totalScore`/`fullScore`，单列 `pendingReviewCount`。
- 业务错误码 40010/40011/40012 暂用 `BadRequestError(code=...)` 传递，不改组长文件。

**待组长裁决（不阻塞 P2/P3）**
- D-19 T1：`VIDEO_COMPLETED_PROGRESS_THRESHOLD`（测试账号 progress 全为 0）。
- 40010/40011/40012 是否需要专用异常类（现由 `shared/common/exception/base.py` 负责，组长所有）。

**下一步**
- 组长审核冻结两份契约后进入 P2（Day2）：`self_practice/domain` 纯函数 + 三上下文端口，先写失败单测；`pytest tests/self_practice -q` 验证。

**复现命令**
- 全量基线：`.venv/Scripts/python.exe -m pytest -q`
- 依赖检查：`.venv/Scripts/lint-imports.exe`
- 完整门禁：`powershell -ExecutionPolicy Bypass -File scripts/check.ps1`（当前仅 frontend build FAIL，属组员5）
