# 组长 · 2026-12-13 前端细节和多屏适配

- 本轮经组长授权，分支 `feat/frontend-polish` 统一调整组员 1–5 涉及的前端。保留总体设计、主按钮顺序、业务逻辑与接口。未提交、未推送。
- 关联页面涵盖 FR-001～006、008～010、020～029、033、036、038～039，涉及 ACC-001、002、004、005、007、009、010、015、016 的界面部分。未重新验收出题、判分和对话模型效果。
- `frontend/src/components` 与 `views/chat` 改进选课助手入口、输入、引导、回复排版与对话尺寸。复用现有 markdown-it，禁用原始 HTML、外链与图片。示例只填草稿。
- `frontend/src/App.vue`、`styles`、`views/{portal,login,courses,my-courses,learn,practice,exam,analytics,ucenter}` 调整首屏留白、卡片、触控和可视区域。`frontend/admin.html` 与 `frontend/src/admin` 调整后台登录及表格，窄屏菜单改为横向滚动，复用原权限过滤。
- 在 `frontend` 运行 `node --test tests/*.test.mjs src/views/analytics/chartData.test.js`，22 项通过。PowerShell 中以 `$env:VITE_USE_MOCK='true'` 启动 `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort`，无登录态访问 `/tests/layout.html`，59 项通过。详见 `docs/lessons/frontend.md`。
- 仓库根目录执行 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 通过。pytest 578 项通过，ruff、lint-imports、前端 lint 与 build 通过，无 Python 改动故跳过格式检查。前端有两条 `vue/no-v-html` 警告，分别位于原 SvgIcon 与新增 AssistantReply，新增渲染边界有 `frontend/tests/assistantText.test.mjs` 覆盖。
- 下一步用 iPhone Safari 和已登录测试账号复测键盘收放、视频横竖屏、长章节、学情图表和管理端菜单。未调用真实 LLM。
