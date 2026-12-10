# 组员 5 任务清单：前端 Vue 3 工程骨架与门户迁移 + 后台管理端

> 本文件只描述**你**的任务边界，防止编程 Agent 误做其他人的模块或改到别人的文件。
> 通用规则以 `AGENTS.md` 和 `docs/decisions.md` 为准。

## 1. 你的负责范围

- **前端工程骨架（全员前置依赖，最高优先级）**：`frontend/` 根目录配置（`package.json`、`vite.config.*`、`index.html`、`admin.html`）、`src/main.*`、`src/App.vue`、`src/router/index.*`、`src/layout/`、`src/components/`、`src/styles/`、`src/assets/`、`src/icons/`、`src/utils/`（含 `request/mbz.js` 与 `request/api.js`）、公共 `src/stores/user.*`
- **门户页面迁移（Vue 2 → Vue 3）**：`src/views/portal/`、`courses/`、`my-courses/`、`ucenter/`、`login/`、`404`
- **后台管理端（选做，分期推进）**：后端 `contexts/admin_console/`（四层）+ 前端 `frontend/src/admin/`、`frontend/mock/admin.*`
- **测试**：`tests/admin_console/`、前端构建与 lint
- **个人文档**：`docs/progress/member5.md`、`docs/lessons/admin_console.md`、`contexts/admin_console/README.md`、`frontend/README.md`

**不要修改**：`api/`、`shared/`（需要改 `models/admin.py` 或错误码请提变更申请）、其他组员的 `contexts/` 和 `frontend/src/views/{practice,exam,chat,analytics}/`。

## 2. 你的需求与决策依据

- **功能需求**：后台第一期 `FR-025 ~ FR-029`（登录鉴权 + 课程/题目/线索管理 + 会话查看）；第二期 `FR-030 ~ FR-032`（知识库运维，选做）；第三期不做（D-14）。
- **必须遵守的裁决**（见 `docs/decisions.md`）：
  - **D-01 / D-02**：技术栈为 **Vite + Vue 3 + Element Plus + Pinia + Vue Router 4 + Axios + ECharts**。先将当前 `frontend/`（旧 Vue 2 工程）移到 `frontend-legacy/` 只读参考，在 `frontend/` 新建 Vite 工程。原样复用 `src/assets/`、`src/styles/`（`yuejiao-theme.scss` 等）、`src/icons/`；**必须对照 `docs/ui-baseline/` 中的截图（组长已截好）做视觉验收**，保证门户界面外观一致。
  - **D-07 / D-26 / D-27**：前端封装两个独立 axios 实例：`src/utils/request/mbz.js`（外部系统，20000/success，请求头带 `token`）和 `src/utils/request/api.js`（本项目 `/api` 代理到 `localhost:8008`，`code == 0` 成功，请求头带 `X-Mbz-Token`，`40101` 跳登录）。外部 id 一律按字符串处理；`user` store 不存 `password`、`openid`。
  - **D-14**：后台管理做成独立 SPA 入口（`admin.html` + `src/admin/`），使用本项目自己的 JWT 鉴权（角色 `admin` / `teacher` / `sales`，未授权 40300）；线索手机号展示用 `mask_phone` 脱敏；课程管理只读展示外部课程列表。
  - **防冲突要点**：`src/router/index.js` Day 1 预先导入各模块的 `src/router/modules/{chat,practice,analytics}.js`（先放空路由数组），以后组员只改各自的模块文件。

## 3. 你的接口与已就绪资源

- **已预注册路由**：`contexts/admin_console/interface/routes.py`（前缀 `/api/v1/admin`）。
- **已建好的数据表**（运行 `scripts/init_db.py`）：`admin_user`、`admin_task`；可只读/管理 `practice_question`、`lead`、`conversation_message`。
- **视觉基准截图**：`docs/ui-baseline/`（已就绪，9 张截图）。
- **可直接复用的 `shared/`**：`MbzClient`、`mask_phone`、`ok()`、`AppException`、`pyjwt`、`bcrypt`。

## 4. 分阶段开发清单

1. **Day 1（前端骨架优先，避免阻塞全员）**：把旧前端移至 `frontend-legacy/`，新建 Vue 3 + Vite 多入口骨架，配置 `/api`（8008）与 `/educenter`/`/eduservice` 代理，封装 `mbz.js` / `api.js`，预注册所有模块路由占位文件并提 PR 合并；同时起草 `docs/contracts/api/admin.md`。
2. **Day 2–3（门户迁移 + 视觉核对）**：迁移登录、首页、所有课程、我的课程、个人中心、404 页面，用浏览器截图对照 `docs/ui-baseline/` 验收。
3. **Day 4–5（后台第一期后端）**：TDD 实现管理员 JWT 鉴权、课程只读列表、题目上下架、线索筛选与跟进（脱敏）、会话列表与详情。
4. **Day 6–7（后台前端与联调）**：完成 `admin.html` 后台界面并接入真实 API；验证 `scripts/check.ps1`（含前端 lint 和 `npm run build`）全绿。
