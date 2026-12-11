# 组员 2 进度（sales_assistant）

> 只保留最新状态；完整设计见 `docs/contracts/api/sales.md`，汇报见群。

## 当前状态（2026-12-11）

- 分支 `sales_assistant`，基于 `main` `312ac91`（阶段 2 第一批已随 PR !14 合入）。
- 本轮完成：前端公共聊天组件骨架（`useChatStream.js` / `ChatPanel.vue` / `sseParser.js`），待 PR 合并后通知组员 3 接入。
- 全量门禁通过：`pytest` 148 passed、`ruff`、`lint-imports` 9-0、前端 lint + build。

## 已完成

### 后端（阶段 2 第一批，已合入）

- `GET /api/v1/sales/subjects` 垂直切片：domain 解析 → `SubjectTreePort` → JSON 加载器（校验 + 缓存）→ application 服务 → schema → 路由；`data` 为一级分类数组。
- domain 模型与纯函数：`Intent` / `ContactType` / `FollowStatus` / `SubjectTree` / `SubjectSelection` / `CourseCard`（无 price/lessonNum）/ `FaqHit` / `LeadDraft` / `ConversationState` / `ChatFacts`；`parse_subject_tree` / `apply_hints` / `next_step` / `selection_for` / `build_options` / `detect_contacts` / `validate_contact` / `fallback_text` / `to_course_card`。
- 9 个端口；`tests/sales_assistant/` 52 个用例。

### 前端公共聊天组件（本轮新增）

- `frontend/src/views/chat/components/sseParser.js`：纯 JS 增量 SSE 解析（CRLF 跨读取、多行 data、注释/id/retry 忽略、terminated 后停止、EOF 截断、非法 JSON 报 protocol）。
- `frontend/src/views/chat/components/useChatStream.js`：`useChatStream({ url, headers, signal, onDelta, onDone, onError, onFinally })` → `{ start, abort, streaming }`；fetch + `TextDecoder(stream:true)`；错误统一 `{ kind, status?, code?, message, traceId? }`；40101 不跳转、由页面处理。
- `frontend/src/views/chat/components/ChatPanel.vue`：纯展示；props `messages/loading/error/placeholder/disabled/emptyText`，emits `send/retry/stop/source-click`；溯源渲染 `title/snippet/score`。
- `frontend/src/views/chat/index.vue`：双标签容器（游客默认营销、登录默认答疑，`?tab=` 可覆盖；`import.meta.glob` 自动接入 `sales/`、`teaching/` 子页面，缺文件时占位）。
- `frontend/src/router/modules/chat.js`：`/chat` 路由（公开，`meta.title = AI 助手`）。

## 运行的测试（真实结果）

- `scripts/check.ps1` → **CHECK PASSED**（ruff / pytest 234 / lint-imports 9-0 / frontend lint / frontend build）
- SSE 解析器 Node 冒烟（临时脚本，9 个用例，未入库）：整帧/任意字符切分/CRLF 跨读/中文多字节字节级切分/注释与未知事件/多行 data/EOF 截断/非法 JSON/终止后停止 —— **全部通过**
- `npm run lint` → 0 error（仅存量 `SvgIcon` 的 v-html warning）
- `npm run build` → 成功

## 下一步

1. 本 PR 合并后通知组员 3：pull main 即可走 `/chat` 入口验收；`views/chat/teaching/index.vue` 合入后容器会自动接入。
2. 「我的课程」里的 AI 助手入口按钮在组员 5 的 `views/my-courses/index.vue`，需他们加 `router.push('/chat')`（跨模块）。
3. 阶段 2 剩余：`domain/faq_chunking.py` + `data/faq/faq.md`。
4. 阶段 3：`SalesChatService` 编排（注入 Fake 端口）+ 多轮分类引导 + 留资。
5. 前端：`views/chat/sales/` 营销页（先 mock）。

## 复现与环境备注

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
pytest -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

- **本机沙箱限制**：子进程（python / ruff）只能写工作区**根目录**，不能写子目录；格式化写回用文件编辑工具，`ruff format --check` 仍可校验。
- `pytest` 临时目录指向 `.venv\tmp`，避免回落到仓库根目录。
