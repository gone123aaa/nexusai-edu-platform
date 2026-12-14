# 组员 5 跨窗口交接文档（member5）

> 更新时间：2026-12-10
> 对应角色：组员 5（前端 Vue 3 工程骨架 + 门户迁移 + 后台管理端 `admin_console` & `admin.html`）

---

## 1. 当前仓库与分支状态
- **仓库路径**：`c:\Users\Windows\Desktop\码帮智项目\mbz_agents`
- **当前分支**：`feat/frontend-skeleton`（基于 `main` 提交 `6d9d965` 切出）
- **当前状态**：阶段 1+2 已本地提交（`75ce5f1`，129 文件，均在组员 5 归属范围内）；**尚未 `push` / 提 PR**。`scripts/check.ps1` 前端 lint/build 均 PASS，backend 门禁因 `.venv` 未创建 FAIL（非代码问题，本次无 `.py` 改动）。
- **后台运行服务**：`frontend/` 下 `npm.cmd run dev -- --port 5173 --strictPort` 当前处于运行中（供开发者预览门户效果）。

---

## 2. 已完成工作

### 阶段 1：前端 Vue 3 多入口骨架 + 后台 API 契约草案
- **旧工程备份**：原 Vue 2 工程已完整移至 `frontend-legacy/`（只读参考，D-02 要求迁移验收后删除）。
- **新工程骨架（`frontend/`）**：
  - 构建与规范：`package.json`、`vite.config.js`（双入口 `index.html` + `admin.html`，端口 `5173`，代理 `/api` → `http://localhost:8008`、`/educenter` & `/eduservice` → `https://www.mbz-edu.cn`）、`eslint.config.js`、`.env.development`、`.env.production`。
  - 双 Axios 实例：`src/utils/request/mbz.js`（外部系统 `20000`/`success`，`token` 头，`20081` 清 token）与 `src/utils/request/api.js`（本项目 `code === 0`，`X-Mbz-Token` 头，`40101` 跳登录）。
  - 零依赖 Mock（方案 A）：`VITE_USE_MOCK=true` 时由 `api.js` 请求拦截器匹配 `frontend/mock/*.js`（`mock/index.js`、`mock/admin.js`）。
  - 公共状态与资源：`src/stores/user.js`（过滤 `password`/`openid`，D-27）、`src/icons/index.js` + `src/components/SvgIcon/index.vue`（Vite 原生 `?raw` 加载 SVG）、复用 `assets/`/`styles/`（含 `yuejiao-theme.scss`）/`icons/svg/`。
  - 防冲突路由：`src/router/index.js` 预先聚合 `src/router/modules/{chat,practice,analytics}.js`（当前为空数组占位）。
  - 管理端入口占位：`admin.html`、`src/admin/{main.js,App.vue,router/index.js,views/Login.vue,views/Dashboard.vue}`。
- **后台契约草案**：`docs/contracts/api/admin.md`（覆盖第一期 `FR-025 ~ FR-029`，待组长审核冻结）。

### 阶段 2：门户页面迁移（Vue 2 → Vue 3）
- 迁移公共层与组件：`src/constants/subjects.js`、`src/api/mbz.js`、`src/utils/index.js`、`src/components/SiteHeader.vue`、`src/components/CourseDetailDrawer.vue`。
- 迁移 6 个门户页面：`src/views/{portal,courses,my-courses,ucenter,login}/index.vue`、`src/views/404.vue`。

---

## 3. 已执行的验证与真实结果
- `npm.cmd run lint`：**通过**（0 errors，1 warning：`SvgIcon/index.vue` 中本地静态 SVG 的 `v-html`）。
- `npm.cmd run build`：**通过**（7.42s，产物包含 `dist/index.html` 与 `dist/admin.html`）。
- 浏览器视觉核对（`http://localhost:5173`，1440×900 与 390×844）：
  - 首页（`/#/`、`#directions`）、所有课程（`/#/courses`，成功拉取外部 `共 38 门课程`）、登录页（`/#/login`）均 0 控制台报错，移动端无横向溢出。
  - 已修复问题：对照 `docs/ui-baseline/` 修复了首页方向卡片底部 `.service-card span` 换行问题。
  - 外部资源现象：`/courses` 页第三方封面 `gjblog.oss-cn-shenzhen.aliyuncs.com` 返回 403 / `ERR_BLOCKED_BY_ORB`，已由 `<el-image>` `#error` 图标兜底。
- **未验证项**：
  - `/#/my-courses` 与 `/#/ucenter` 尚未用真实学员账号登录后在浏览器实测截图。
  - `scripts/check.ps1` 全量门禁未运行（后端 Python 3.11 `.venv` 尚未创建；Windows PowerShell 默认策略限制 `npm.ps1`，需用 `npm.cmd` 或放行执行策略）。

---

## 4. 环境与待办事项
- **Node/npm**：Node `v24.22.3`，npm `11.19.1`（命令行使用 `npm.cmd`）。
- **Python 3.11 `.venv`**：尚未创建；已确认后续通过本机 `anaconda3` 创建 Python 3.11 环境并配置 `.venv`。
- **待开发者确认后推进**：
  1. 开发者确认门户预览效果后：决定是否删除 `frontend-legacy/`（D-02），并将阶段 1–2 改动 `git commit` + `push` 提 PR 合并到 `main`（解除其他组员前端阻塞）。
  2. 待向组长确认冻结：`docs/contracts/api/admin.md`（尤其是 FR-029 销售/教师角色对 `source=sales|teaching` 的隔离边界）。
  3. **阶段 3**：用 `anaconda3` 建好 Python 3.11 `.venv`、安装 `requirements.txt`，TDD 实现 `contexts/admin_console/` 四层（FR-025 ~ FR-029）及 `tests/admin_console/`。
  4. **阶段 4**：实现 `frontend/src/admin/` 后台管理端界面并接入真实 API，运行 `scripts/check.ps1` 全绿。

---

## 5. 接手续做记录（2026-12-10 21:00，新会话接手前一位 agent 工作）

- **已执行**：核对上下文 + 工作区 + git 状态，确认阶段 1+2 代码真实存在但未提交；`scripts/check.ps1` 真实执行；`git add -A` 后确认暂存文件无 `.env`/`node_modules`/`dist`/`.db`/`.venv`；本地提交阶段 1+2。
- **提交号**：`75ce5f1 feat(frontend): Vue 3 多入口骨架与门户页面迁移`（129 文件，+9115 / -914）。
- **门禁真实结果**：`frontend lint` PASS（0 errors，1 warning：`SvgIcon/index.vue` 的 `v-html`）；`frontend build` PASS（10.61s，双入口 `dist/index.html` + `dist/admin.html`）；`backend` **FAIL —— `.venv` 未创建**。因本次改动无任何 `.py` 文件，backend FAIL 属环境缺失而非代码问题。
- **未执行 / 受阻**：未 `push`、未建 PR（`AGENTS.md §4.5` 要求 check.ps1 全绿后才提 PR，backend 未通过）；未跑后端 pytest / ruff / lint-imports（`.venv` 缺失）。
- **开发者决策**：本次只提交阶段 1+2；Python 版本选 **3.11**（阶段 3 用它建 `.venv`）。
- **下一步**：待开发者决定——(a) 建好 Python 3.11 `.venv` 后跑全量门禁通过后 push + 提 PR；(b) 或先 `push` 分支但暂不提 PR，等门禁全绿再提。之后进入阶段 3 后台后端。

## 6. 全量门禁通过 + push（2026-12-10 21:15）

- **Python 3.11 环境**：conda 创建 `mbz-py311`（Python 3.11.18）→ 生成项目 `.venv`；`pip install -r requirements.txt` 成功（含 ruff/pytest/import-linter）。未新增或升级依赖。
- **全量门禁 `scripts/check.ps1`：CHECK PASSED** —— `ruff check` PASS；`pytest` 23 passed；`lint-imports` 9 kept / 0 broken；`frontend lint` PASS（1 warning: SvgIcon v-html）；`frontend build` PASS（双入口）。`ruff format --check` 因无变更 .py 文件 SKIP。
- **push**：`git push -u origin feat/frontend-skeleton` 成功，新分支已推送；本地未落后 origin/main。
- **PR**：本机无 Gitee CLI / access_token，未能命令行建 PR。Gitee 返回创建链接：`https://gitee.com/Jvench/mbz_agents/pull/new/Jvench:feat/frontend-skeleton...Jvench:main`；PR 描述已备于 `.workbuddy/pr-body.md`（待开发者点击创建）。
- **下一步**：开发者在 Gitee 网页创建 PR（贴 check.ps1 输出）→ 组长合并 → 阶段 3 后台后端 TDD（FR-025~029）。

## 7. 组长裁决同步 + admin.md 冻结 + D-20 分类树收敛（2026-12-10 21:30）

- **git 同步**：`git fetch origin` 后 `git rebase origin/main`（main 已合并 `7ecef76` 组员2/3契约 + 公共代码，含 `shared/common/constants/question_types.py` D-13）。无冲突。当前 `feat/frontend-skeleton` 基于 `7ecef76`。
- **admin.md 契约冻结**（commit `5ae081e`）：按组长审核意见改三处——① 状态 `草案` → `已冻结（2026-12-10）`；② §2.3 `price` 由字符串 `"0.00"` → 数字 `0.0` 并补类型约定；③ §2.10 sources 示例按全项目统一格式补齐（公共 `title`/`snippet`/`score` + 答疑扩展 `docName`/`headingPath`/`chunkId`/`videoId`），并补 sources 结构约定说明（后端原样透传 `conversation_message.sources`）。
- **D-20 分类树收敛**：新增 `src/api/sales.js`（`getSubjectTree()` → `GET /api/v1/sales/subjects`）；`src/constants/subjects.js` 移除前端硬编码 `SUBJECT_TREE`，改为 `subjectTree` shallowRef + `loadSubjectTree()`（App.vue 顶层加载一次、全应用共享），`findSubjectMeta` 读 ref；分类树数据移至 `mock/sales.js`（接口未就绪前 mock 顶上，关闭 `VITE_USE_MOCK` 即切真实接口）；`courses`/`portal` 页面改用 `subjectTree` ref。`findSubjectMeta`/`formatDurationMinutes`/`stripHtml` 签名不变，`my-courses`/`CourseDetailDrawer` 无需改。courses 的 `applyRouteFilters` 加 await 防止异步树未就绪导致筛选丢失。
- **D-13 题型常量**：`QuestionType` 已由组长合并进 `shared/common/constants/question_types.py`；阶段 3 写后台题目接口校验 `questionType` 时从此处导入，本轮无后端代码，无需改动。
- **D-29 聊天 SSE**：`api.js` 已保持常规 JSON 封装（`code==0`、`X-Mbz-Token`、`40101` 跳登录），SSE 流式由组员2在公共聊天组件用 fetch 实现；本模块无需改动。
- **验证**：`npm.cmd run lint` PASS（0 errors，1 warning: SvgIcon v-html）；`npm.cmd run build` PASS（9.70s，双入口 + sales mock 打包）。
- **待办**：D-20 改动与 admin.md 冻结尚在 `feat/frontend-skeleton` 分支工作区/已 commit 状态，待统一 push；PR 仍需开发者在 Gitee 网页创建。前端骨架 PR 合并是最高优先级（`AGENTS.md`/组长）：解除其他 4 人前端阻塞。`frontend-legacy/` 按 D-02 迁移验收后再删（`/my-courses`、`/ucenter` 仍未真实账号截图核对）。

## 8. 阶段 3 后台管理端四层 TDD 实现（2026-12-11 10:00）

- **分支**：`feat/admin-console-backend`（基于最新 `origin/main`，已 rebase 对齐组员 4 学情模块与组长种子/lint 修复；ahead 1 / behind 0）。前端骨架分支已由组长 squash 合入 main（`b4bf472`），前台阻塞已解除。
- **四层落地**（`contexts/admin_console/`，全在组员 5 归属范围）：
  - `domain/`：`models.py`（dataclass + AdminRole/ConversationSource/FollowStatus/QuestionStatus 枚举）、`rules.py`（角色菜单 + 会话 source 隔离纯函数）、`ports.py`（6 个 Protocol 端口）。不导入任何框架/SDK。
  - `application/services.py`：5 个用例服务（Auth/Course/Question/Lead/Conversation），只依赖 domain 端口；题型校验复用 `QuestionType`（D-13）、role 来源隔离、手机号脱敏、错误码严格取自 `codes.py`。
  - `infrastructure/`：`auth_adapter.py`（bcrypt + HS256 JWT）、`course_adapter.py`（`MbzClient` 只读调 `getFrontCourseList`，price 保持数字）、`repositories.py`（SQLAlchemy 查 4 张表，手机号 `mask_phone` 脱敏、sources JSON 原样透传、id 转字符串、时间 ISO 化）。
  - `interface/`：`schemas.py`（camelCase Pydantic）、`dependencies.py`（组合根 + `require_roles` 角色守卫）、`routes.py`（FR-025~029 共 10 个接口，前缀 `/api/v1/admin`）。
- **JWT secret**：`dependencies.py` 用 `settings.admin_jwt_secret`，空值给开发兜底常量（保证端到端可跑）；生产必须配置 `ADMIN_JWT_SECRET`。组长种子 `data/seed/admin_users.json`（admin/teacher/sales + bcrypt）已合入 main，本次不改（组长归属）。
- **测试**：`tests/admin_console/` 17 个新测试（domain 规则 / 仓储脱敏与来源隔离 / 用例编排 / API 端到端含三角色登录 + 越权矩阵 + 10 接口）；用 conftest 临时 SQLite 注入种子账号（明文密码 Admin@123456 / Teacher@123456 / Sales@123456 由开发者提供，运行时 bcrypt 哈希）。
- **门禁**：`scripts/check.ps1` **CHECK PASSED** —— ruff / format / pytest **96 passed**（含全组测试）/ lint-imports **9 kept / 0 broken**（组长修复的 `api 只依赖 interface` 契约已生效）/ 前端 lint（1 既有 warning）+ build 全绿。全程未改 `pyproject.toml`、`data/seed/` 等组长归属文件。
- **下一步**：push 分支 + 给 PR 链接；阶段 4 `admin.html` 接真实 API（待排期）。导航入口问题已回复组长：学情看板/练习/AI 助手放「我的课程」内嵌入口，顶部导航保持 4 项不动（避免破坏视觉基准）。

## 8. 门户迁移视觉验收完成 + frontend-legacy 删除（2026-12-11）

- **验收方式**：D-01 要求"新旧页面截图逐一对比，必须用浏览器截图核对"。启动新旧两套工程（新 Vite `127.0.0.1:5173`、旧 Vue2 `127.0.0.1:8081`，旧工程用 `NODE_OPTIONS=--openssl-legacy-provider` 兼容 Node 22），用 Edge headless + CDP 注入 `gj_token` cookie 实现登录态截图（学员账号 17696761346 / 基准学员「0923-季星成」，开发者提供）。
- **桌面 1440×900**：6 页全部逐一对比——首页、登录、所有课程、我的课程、个人中心、404，布局/颜色/字号/间距与基准一致 ✅。课程封面显示兜底图标是外部图床在 headless 环境加载不到（新旧源码 `el-image`+error 兜底逐行相同），非代码问题。
- **移动端 390×844**：旧工程原本无移动基准，本次补截 6 页存入 `docs/ui-baseline/mobile-*-390x844.png`（共 15 张基准：9 桌面 + 6 移动）。新旧 6 页逐一对比一致 ✅。两处分类标签差异（课程页分类数、我的课程子分类 pill）均在开启 `VITE_USE_MOCK=true` 后恢复一致——根因是 D-20 接口空窗期（`GET /api/v1/sales/subjects` 未合并 + mock 默认关），非迁移缺陷，接口就绪后关 mock 即可。
- **结论**：迁移验收通过（D-01）；按 D-02 删除 `frontend-legacy/`（含旧 node_modules 未入库）。验收截图/脚本存 `.workbuddy/verify/`（git 本地忽略），未污染仓库。

## 9. 阶段 4 后台管理端前端接入真实 API（2026-12-11）

- **分支**：`feat/admin-console-frontend`（基于最新 `origin/main` `dd3714e`，AI 入口提交 `c6ff81b` 已随其 PR 合入 main；阶段 4 提交 `67a8015` 落在 main 顶端，ahead 1 / behind 0）。
- **鉴权隔离**：`src/admin/utils/auth.js` 用独立 cookie key `admin_token`（前台学员为 `gj_token`，互不覆盖）；`src/admin/api/request.js` 为独立 axios 实例（`/api/v1/admin`、`Authorization: Bearer`、`code===0`、`40100` 清 token 跳登录、`40300` 无权限提示）。
- **状态与路由**：`stores/admin.js`（FR-025 角色矩阵 admin 全模块 / teacher 课程+题目+会话 / sales 线索+会话，后端 `require_roles` 兜底）；`router/index.js` 加鉴权守卫（先 fetchMe 再放行、按 module 拦截越权）；`Login.vue` 调登录 + `Dashboard.vue` 侧边栏角色菜单/顶栏/退出 + `Profile.vue` 账号信息。
- **业务页**：`Courses.vue`（FR-026 只读，price 数字）、`Questions.vue`（FR-027 列表/详情/上下架）、`Leads.vue`（FR-028 列表筛选/跟进状态，手机号后端已脱敏）、`Conversations.vue`（FR-029 列表/详情，sources 按公共字段 title/snippet/score 渲染）。
- **题型常量**：新增 `src/constants/questionTypes.js`，与后端 D-13 `QuestionType` 四值严格对齐。
- **门禁**（最新 main 基线上复跑）：`scripts/check.ps1` **CHECK PASSED** —— ruff PASS、pytest **267 passed**、lint-imports **9 kept / 0 broken**、frontend lint PASS（1 既有 warning：SvgIcon v-html）、frontend build PASS（双入口 + 全部 admin 模块产物）。
- **下一步**：开发者在 Gitee 建 PR 合入 main；后台界面端到端联调需 8008 后端 + 种子账号（admin/teacher/sales）就绪。

## 10. 后台管理端端到端浏览器实测（2026-12-11 14:45）

- **状态**：阶段 4「下一步」挂起的端到端联调已完成，组员 5 名下全部任务收口。
- **环境**：最新 main `04be15b`（阶段 4 已通过 `!39` 合入）；`.env` 由模板复制、init_db 建 8 表；种子账号用 `data/seed/admin_users.json` 导入运行库（原库 `admin_user` 为空、仓库无正式导入脚本）。后端 uvicorn 8008 + 前端 Vite 5173（`localhost`，IPv6）运行中。
- **实测脚本**：`.workbuddy/verify/e2e_admin.py`（git 忽略），Edge headless + CDP，真实登录拿 JWT → 注入 `admin_token` cookie → reload 让 pinia 重读 → 逐角色逐页抓取 DOM + 截图 + 采集控制台错误。报告与截图存 `.workbuddy/verify/`。
- **三角色结果**（全部符合 FR-025）：
  - `admin`：菜单=课程/题目/线索/会话（+账号信息）；4 页全可达；课程页真实拉到 38 门课、price 显示 `¥0`（数字）。
  - `teacher`：菜单=课程/题目/会话；越权访问 `leads` 被路由守卫拦回 `#/dashboard/profile` ✅。
  - `sales`：菜单=线索/会话；越权访问 `questions` 被拦回 `#/dashboard/profile` ✅。
  - `/auth/me` 下发 menus 与侧边栏渲染一致；三角色控制台错误均为 **0**。
- **视觉抽查**：`admin-admin-courses-1440.png` 侧边栏/顶栏角色标签/课程表格/封面兜底渲染正常。
- **结论**：后台前端接入真实 API 端到端通过，无回归、无控制台错误，权限边界正确。

## 11. 第三期 FR-033 学情与练习看板（2026-12-12）

- **范围**：SRS 8.6.3 第三期第一阶段 FR-033「教师/管理人员视角学情与练习数据查看」，只读。三块规划（FR-033 看板 / FR-034 配置中心 / FR-035 监控）分批推进，本期先交付 FR-033。
- **关键约束**：admin 侧无学员外部 token，学情只能基于本地 `practice_session/practice_answer/practice_question` 表统计；按「叶子上下文互相独立」契约，`admin_console` 不 import `learning_analytics`，统计纯函数在 `domain/analytics_rules.py` 自建（口径与 analytics 一致：已判分计入、4 位小数、无数据显示 null），可复用的 SQLAlchemy 模型属 shared 层正常使用。
- **后端四层**：
  - domain：`analytics_models.py`（StudentSummary/PracticeSessionItem/AnswerDetail）、`analytics_rules.py`（is_counted/overall_accuracy/scored_average）；`ports.py` 加 `AnalyticsReadRepository`。
  - infrastructure：`analytics_repository.py` 只读仓储（学员对比聚合、会话列表分页、作答明细）。
  - application：`services.py` 加 `AdminAnalyticsService` 4 方法，camelCase 转换。
  - interface：`schemas.py` 加 `PracticeSessionListQuery`；`routes.py` 加 4 个 GET 接口；`dependencies.py` 加装配与 `AnalyticsReader`（admin/teacher）；`rules.py` 菜单 `analytics` 加给 admin/teacher（sales 无权限）。
- **4 个接口**（`GET /api/v1/admin/analytics/...`）：`students` 多学员对比、`students/{studentId}` 单学员、`practice-sessions` 练习记录（分页/筛选）、`practice-sessions/{practiceId}/answers` 作答明细。
- **前端**：`api/index.js` 加 4 封装；`stores/admin.js` MODULES 加 analytics；`router/index.js` 加子路由（meta.module=analytics）；`Dashboard.vue` 侧栏底部改 `FR-025~035`；新增 `views/Analytics.vue`（学员对比表 → 详情弹窗含练习记录 → 作答明细弹窗）。
- **测试**：新增 `tests/admin_console/test_analytics.py`（4 测试：统计口径纯函数、学员对比与详情、会话/作答明细、sales 越权 40300）；更新 3 处旧菜单断言（rules/api/services 测试）以纳入 analytics。
- **门禁**：`scripts/check.ps1` **CHECK PASSED** —— pytest **489 passed**、lint-imports **9 kept**、ruff/format PASS、frontend lint PASS（1 既有 warning）、build PASS（产物含 `Analytics-*.js`）。
- **端到端**：Edge headless + CDP 三角色实测，admin/teacher 侧栏含「学情看板」且看板页正常渲染真实统计（正确率 50%/得分率 75%），sales 无该菜单且接口 40300；截图 `admin-admin-analytics-1440.png`。实测期间造的临时练习数据已清理（清理后 questions 接口恢复 200）。
- **契约补充**：冻结契约 `admin.md` 的 FR-033 §2.11~2.14 补充文本写在 `.workbuddy/admin-contract-fr033-append.md`（本地排除、不入库），交组长合并（冻结契约只有组长能改）；`decisions.md` 新决策号同样交组长。
- **下一步**：第三期第二阶段 FR-034 系统配置中心、第三阶段 FR-035 系统监控，待用户确认后按序推进。

## 12. 第三期 FR-034 系统配置中心 + FR-035 系统监控（2026-12-14）

- **范围**：SRS 8.6.3 第三期剩余两块，均在组员5归属 admin_console 内独立交付；跨组事项（LLM token 落库、冻结契约）整理成变更清单转交组长。
- **FR-034 关键设计**：`.env` 为配置单一来源，admin 原子写回（临时文件 + os.replace）+ `get_settings.cache_clear()` 使下次请求重新装配即生效——**不改 shared/config.py、不改各 context 装配点**（get_settings 有 lru_cache，清缓存即可，无需组员1/4配合）。审计复用 `admin_task` 表（task_type=config_change，detail 存变更前后值），不新建 shared 表（避开组长归属）。
- **白名单**：13 项非敏感参数（LLM_PROVIDER / EMBEDDING_PROVIDER / 检索 3 项 / 练习考试 6 项 / PDF 分块 2 项）；**API_KEY/SECRET 等敏感配置不在 UI**，保持 .env 手工管理（FR-034 加密存储另案）。范围/类型/枚举校验 + 练习时长上下限跨字段校验。
- **后端四层**：domain `config_models.py` + `config_rules.py`（纯校验）+ ports 加 ConfigStore；infrastructure `config_repository.py`（EnvConfigStore 原子写 + 审计）；application `services.py` 加 AdminConfigService；interface 加 ConfigUpdateRequest schema + 2 接口（GET/PUT `/config`）+ ConfigAdmin（仅 admin）守卫。
- **FR-035**：application `monitor_service.py`（AdminMonitorService：健康探测 DB/索引文件/目录、token 用量探测 llm_usage 表是否存在、任务合并 job.json + admin_task、任务日志）；interface 4 接口（`/monitor/health`、`/monitor/token-usage`、`/monitor/tasks`、`/monitor/tasks/{id}/logs`）+ Query schemas；均仅 admin。token 表未接通时返回 `connected:false` + 提示，待组长接通 LLM 出口落库后自动出数据。
- **前端**：`views/Settings.vue`（分组配置表格 + 行内编辑 + 批量保存 + 变更审计）、`views/Monitor.vue`（健康卡片 + token 提示/表格 + 任务表格 + 日志抽屉）；api 加 6 封装；store MODULES 加 settings/monitor（仅 admin）；router 加两子路由；后端 rules.py ALL_MENUS 加 settings/monitor（admin only，teacher/sales 无）。
- **测试**：新增 `test_config.py`（4：校验规则、EnvConfigStore 写+审计、admin 读写+越权校验错误、角色守卫）、`test_monitor.py`（2：4 接口+审计种子、角色守卫）；更新 3 处旧菜单断言。
- **门禁**：全量 pytest **584 passed**、ruff PASS、format PASS、import-linter **9 kept**；前端 lint 0 error（1 既有 warning）、build PASS（产物含 `Settings-*.js`/`Monitor-*.js`）。
- **端到端**：Edge headless 三角色实测，admin 侧栏含「系统配置/系统监控」且两页正常渲染（配置 13 项、健康探测正确显示索引缺失、token 未接通提示、审计任务可见），teacher/sales 无菜单且接口 403；三角色所有页面 0 控制台错误；截图 `admin-admin-settings-1440.png`、`admin-admin-monitor-1440.png`。配置写回实测：PUT 改 TEACHING_TOP_K 5→9 验证 .env 变更+审计+缓存清除，随后恢复 .env。
- **转交组长**：① `shared/infrastructure/llm/` 出口落库 token 到 `llm_usage` 表（FR-035 数据源）；② 冻结契约 `admin.md` FR-034/035 §2.15~2.16 + `decisions.md` 两条决策号，补充文本在 `.workbuddy/admin-contract-fr034-fr035-append.md`（本地排除）。组员1/4 无需改装配点（采用 .env 写回 + cache_clear 方案）。

## 13. 组长对齐后两处微调（2026-12-14）

- **背景**：组长回复第三期材料，确认口径并提两点微调；契约 §2.11~2.16 + D-37/38/39 由组长合入 `admin.md` / `decisions.md`，`llm_usage` 建表+Alembic 迁移+LLM 出口落库由组长负责——均非我方改动。
- **微调 1（FR-035 日期窗口）**：`monitor_service.py` 的 token_usage SQL 增加 `WHERE date >= :since`（since = UTC today - (days-1)），保留 `ORDER BY date DESC LIMIT days*10`；新增 `test_monitor.py::test_token_usage_filters_to_recent_days`，造当天+30 天前两行，断言旧数据被过滤、近 N 天数据保留。此前无日期过滤、隐含"每天≤10 模型"假设，按组长建议补严谨。
- **微调 2（FR-034 口径统一）**：代码层 `get_runtime_config_path()` 默认即 `storage/runtime_config.env`、`EnvConfigStore` 读写均只针对覆写文件——本地与生产已统一，无需改代码；仅把契约 §2.15 决策记录、PR 正文、本文档残留的"本地写 .env"旧措辞统一为"本地与生产统一只读写覆写文件"。组长同步在 `shared/infrastructure/config.py` 启动时按白名单加载覆写文件到 os.environ。
- **门禁**：`scripts/check.ps1` CHECK PASSED（pytest 586 passed、9 kept、前端全绿）。改动追加 commit 推送到 `feat/fr034-fr035-config-monitor`。
