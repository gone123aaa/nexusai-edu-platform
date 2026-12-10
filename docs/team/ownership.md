# 文件归属表（ownership.md）

> 由组长维护。归属只约束**写入**：任何人都可以读任何文件。
> 想改不属于自己的文件，按 `AGENTS.md` §4.3 写变更申请，交给文件所有者或组长。
> 「组员 1–5」是占位名，分工确定后替换成真实姓名和 Gitee 账号。

## 1. 后端

| 路径 | 所有者 | 说明 |
|---|---|---|
| `api/`（`main.py`、`handlers.py`、`routes/`） | 组长 | Day 1 预先注册好所有上下文的 router，之后基本不用改 |
| `shared/common/`、`shared/infrastructure/`（`db/models/` 下的业务模型文件除外） | 组长 | Day 2 末就绪；先提供接口签名和 Fake，真实实现可以后补 |
| `shared/infrastructure/db/models/__init__.py`、`base.py`、`session.py` | 组长 | `__init__.py` 一次性导入所有模型文件 |
| `shared/infrastructure/external/mbz_client.py` | 组长 | mbz-edu.cn 的纯技术 HTTP 客户端（决策 D-30）；各上下文的适配器调用它 |
| `shared/infrastructure/db/models/practice.py` | 组员 1 起草，组长审 | practice_session / practice_question / practice_answer |
| `shared/infrastructure/db/models/sales.py` | 组员 2 起草，组长审 | lead |
| `shared/infrastructure/db/models/teaching.py` | 组员 3 起草，组长审 | conversation_message（营销和答疑共用，详见下方说明） |
| `shared/infrastructure/db/models/analytics.py` | 组员 4 起草，组长审 | 如果不需要新表，这个文件可以不建 |
| `shared/infrastructure/db/models/admin.py` | 组员 5 起草，组长审 | 管理员账号、角色 |
| `contexts/self_practice/`、`contexts/exam_paper_generation/`、`contexts/exam_grading/` | 组员 1 | 端口契约的所有者 |
| `contexts/sales_assistant/` | 组员 2 | |
| `contexts/teaching_assistant/` | 组员 3 | |
| `contexts/learning_analytics/` | 组员 4 | |
| `contexts/admin_console/` | 组员 5 | |
| `tests/<context>/` | 对应上下文的所有者 | |
| `tests/shared/`、`tests/api/`、根目录 `conftest.py` | 组长 | |
| `pyproject.toml`、`requirements.txt`、`.env.example` | 组长 | 新增依赖或配置项要走变更申请 |
| `scripts/check.ps1`、`docker/`、`docker-compose.yml`、`alembic/` | 组长 | 迁移只由组长生成（决策 D-16） |
| `scripts/<模块>_*.py`（离线任务） | 对应模块所有者 | 文件名以模块名开头，例如 `scripts/teaching_build_chunks.py` |
| `data/seed/` | 组长 | 种子数据（如初始管理员账号）；其中 `subjects.json` 分类树由组员 2 维护（决策 D-20） |
| `data/docs/`（课件 md） | 组员 3 | 自行编写，先做 Transformer 模块（决策 D-28） |
| `data/faq/` | 组员 2 | 自行编写（决策 D-28） |
| `eval/datasets/<context>/`、`eval/runners/<context>_*.py`、`eval/baselines/<context>/` | 对应上下文的所有者 | |

> `conversation_message` 表由营销和答疑共用。表结构由组员 3 起草，组员 2 审查后才能合并；两人各自的仓储实现放在自己的上下文里。

## 2. 前端（`frontend/`）

| 路径 | 所有者 | 说明 |
|---|---|---|
| `package.json`、lock 文件、`vite.config.*`、`index.html`、`.env.*`、ESLint/Prettier 配置 | 组员 5 | 新增 npm 依赖要走变更申请 |
| `src/main.*`、`src/App.vue`、`src/router/index.*` | 组员 5 | `router/index` 预先导入所有 `router/modules/*` |
| `src/layout/`、`src/components/`、`src/styles/`、`src/assets/`、`src/icons/` | 组员 5 | 公共组件和视觉基准 |
| `src/utils/`（含 `request/api.js`、`request/mbz.js`）、`src/stores/`（公共 store） | 组员 5 | |
| 门户页面迁移：`src/views/portal/`、`courses/`、`my-courses/`、`ucenter/`、`login/`、`404` | 组员 5 | 按 `docs/ui-baseline/` 截图做到视觉一致 |
| `admin.html`、`src/admin/`（管理端的入口、路由、布局、页面、api、store）、`mock/admin.*` | 组员 5 | 独立的后台管理端 SPA（决策 D-14） |
| `src/views/practice/`、`src/views/exam/`、`src/api/practice.*`、`src/router/modules/practice.*`、`mock/practice.*` | 组员 1 | 自主练习页、章节考试页 |
| `src/views/chat/components/`、`src/views/chat/index.vue`、`src/views/chat/sales/`、`src/api/sales.*`、`src/router/modules/chat.*`、`mock/sales.*` | 组员 2 | 公共聊天 UI 骨架 + 营销标签 |
| `src/views/chat/teaching/`、`src/api/teaching.*`、`mock/teaching.*` | 组员 3 | 答疑标签，复用组员 2 的聊天组件；要改公共组件时找组员 2 |
| `src/views/analytics/`、`src/api/analytics.*`、`src/router/modules/analytics.*`、`mock/analytics.*` | 组员 4 | 学情看板（ECharts） |
| `src/stores/<模块>.*` | 对应模块所有者 | 模块自己的 Pinia store |
| `frontend-legacy/` | 组员 5（只读参考） | 旧 Vue 2 工程，迁移验收后删除 |

## 3. 文档

| 路径 | 所有者 |
|---|---|
| `AGENTS.md`、`docs/decisions.md`、`docs/architecture.md`、`docs/team/` | 组长 |
| 需求规格说明书、分组项目规划 | 只读（来自老师） |
| `docs/contracts/api/<模块>.md` | 起草人负责；**冻结后只有组长能合并修改** |
| `docs/contracts/ports.md` | 组员 1 起草，组长审；冻结后只有组长能合并修改 |
| `docs/progress/<组员N>.md`、`docs/progress/leader.md` | 本人 |
| `docs/lessons/<context>.md` | 对应上下文的所有者 |
| `docs/meetings/` | 组长（会议纪要） |
| `docs/ui-baseline/` | 组员 5 |
| `contexts/<ctx>/README.md`、`frontend/README.md` | 对应模块的所有者 |
| 根目录 `README.md`、部署手册 | 组长 |
