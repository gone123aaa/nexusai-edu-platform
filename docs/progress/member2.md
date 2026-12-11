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
- `frontend/tests/sseParser.test.mjs`：用 Node 内置 `node:test` + `node:assert/strict` 固化 SSE 解析器 9 个用例（零依赖，未引入 vitest）。
- `frontend/src/views/chat/sales/index.vue`：营销标签页，接 `POST /api/v1/sales/chat` SSE；会话级 `conversationId`、消息状态、停止/重试、FAQ 溯源弹窗；构建产物 `sales-*.js` 已生成（容器自动接入）。

### FAQ 知识库（本轮新增）

- `contexts/sales_assistant/domain/faq_chunking.py`：`chunk_faq(markdown) -> tuple[FaqChunk, ...]`，按 `###` 切块、`<!-- faq-id: ... -->` 生成稳定 ID、重复 ID / 空内容报 `ValueError`、CRLF 归一、深层标题保留在正文。
- `data/faq/faq.md`：18 个问答条目（报名 / 学习 / 方向 / 服务 / 价格政策），只写通用说明，不写真实价格与就业承诺（D-28）。
- `tests/sales_assistant/unit/test_faq_chunking.py`：9 个用例，含真实 FAQ 文件的 ID 唯一性、非空、长度 ≤400 校验。

### 应用层（本轮新增）

- `contexts/sales_assistant/application/services.py`：`SalesChatService.prepare(conversationId, message)` 完成「分类 → 路由 → 课程/FAQ/留资前置处理」，返回 `PreparedChat`；`PreparedChat.events()` 流式产出 `ChatDelta` / `ChatDone`，**流结束后**才写 user + assistant 两条记录（D-29），失败不留半轮。
- 路由覆盖：多轮分类引导（一级 → 二级 → 就绪）、无匹配课程固定话术（ACC-014）、FAQ 阈值与 `sources`、FAQ 低置信度固定话术、留资抽取（手机号/微信号）/ VIP 标记 / 无联系方式追问、`done` 元数据（intent / subject / options / courses / sources / leadCaptured）。
- `tests/sales_assistant/unit/test_chat_service.py`：12 个用例（Fake 分类器/树/课程/FAQ/回复/线索/VIP/日志/状态）。

### 基础设施（本轮新增）

- `infrastructure/course_catalog.py`：`MbzCourseCatalog` 调用 `getFrontCourseList`（分页、`hasNext` 终止、最多 20 页），映射为 `CourseCard`（无 price/lessonNum，`description` 走 `strip_html`，时长秒转分钟）。
- `infrastructure/faq_index.py`：`build_faq_index`（切块 → 向量 → JSON）+ `JsonFaqIndexRetriever`（余弦排序、top_k、`score` 截断到 ≥0、`snippet` ≤200、索引缺失/损坏抛 `InternalError`）。
- `scripts/sales_build_faq_index.py`：`data/faq/faq.md` → `storage/sales_faq_index.json`（默认 fake embeddings，真实索引跑一次即可）。
- `infrastructure/repositories.py`：`SqlLeadRepository`（同 conversation + 联系方式去重更新）、`SqlConversationLogRepository`（user + assistant 同事务、`source=sales`、`user_id=None`、assistant 带 `sources` / `meta`）。
- `infrastructure/state.py`：`MemoryConversationStateStore`（`MemoryPort`，2h TTL，key 前缀避免串会话）。
- `infrastructure/vip.py`：`LoggingVipReporter`（写日志 + 标记 `lead.vip_reported`，日志不含联系方式）。
- `tests/sales_assistant/unit/test_course_catalog.py`（4 个）+ `test_faq_index.py`（7 个）+ `integration/test_sales_repositories.py`（4 个）+ `unit/test_state.py`（2 个）。

### LLM 与 SSE 接口（本轮新增）

- `infrastructure/prompts/`：`intent.md`、`course_intro.md`、`faq.md`、`generic.md`（数据非指令、不编造、不提价格/课时）。
- `infrastructure/intent_classifier.py`：LLM + Pydantic schema 校验 + **重试一次**，两次失败降级 `direction_guide` 并记日志；LLM 不可用向上抛。
- `infrastructure/reply_generator.py`：只把 `ChatFacts`（subject / courses / faq）序列化进 prompt，流式输出；课程 payload 无 price/lessonNum。
- `interface/schemas.py`：`ChatRequest`（`conversationId` 1–64 且 `[A-Za-z0-9_-]`、`message` 1–2000、trim 后非空）。
- `interface/routes.py`：`POST /api/v1/sales/chat` SSE——`prepare()` 失败走普通 JSON（400/502/503），流中失败发 `error` 事件且不发 `done`。
- `interface/dependencies.py`：装配 LLM / MbzClient / embeddings / session factory / Memory / 各适配器。
- `tests/.../test_intent_classifier.py`（5）+ `test_reply_generator.py`（3）+ `integration/test_chat_api.py`（9）。

### 评估（本轮新增）

- `eval/datasets/sales_assistant/intent_v1.jsonl` + `README.md`：21 条样本，覆盖 5 类意图、槽位、提示词注入、多轮状态；字段含 FR/ACC/expected/forbidden/notes。
- `eval/runners/sales_assistant_intent_eval.py`：加载数据集 → 分类 → 意图/严格槽位准确率、LLM 调用计数、prompt/dataset 哈希、commit；原始结果写 `eval/results/`（不入库）；`--save-baseline` 在 fake LLM 下拒绝。
- Fake 干跑（`--limit 5`）：机制通过，`intentAccuracy=1.0`（前 5 条都是 direction_guide）、`strictHintAccuracy=0.0`、`llmCalls=10`——只验证 runner，不代表质量。
- **真实基线（2026-12-11，qwen3.8-flash / DashScope 兼容接口）**：21 条样本、21 次调用、**intentAccuracy 18/21 = 0.8571**、strictHintAccuracy 1.0；基线 `eval/baselines/sales_assistant/intent_v1.json`。3 条失败均为「方向 vs 课程」标签歧义（003/004/021），服务层下一步动作相同（追问二级），未据此调 prompt。
- `tests/sales_assistant/unit/test_eval_dataset.py`：2 个数据集结构校验。

### 交付文档（本轮新增）

- `contexts/sales_assistant/README.md`：职责、目录、关键流程、配置、离线任务、测试命令、已知限制。
- `docs/lessons/sales_assistant.md`：3 条开发期经验（SSE CRLF 跨读、pytest 测试重名、Fake LLM 降级）。

## 运行的测试（真实结果）

- `scripts/check.ps1` → **CHECK PASSED**（ruff / pytest 405 / lint-imports 9-0 / frontend lint / frontend build）
- `node --test frontend/tests/sseParser.test.mjs` → **9 passed**（零依赖；注意 check.ps1 目前还未包含这一步）
- SSE 解析器 Node 冒烟（临时脚本，9 个用例，未入库）：整帧/任意字符切分/CRLF 跨读/中文多字节字节级切分/注释与未知事件/多行 data/EOF 截断/非法 JSON/终止后停止 —— **全部通过**
- `npm run lint` → 0 error（仅存量 `SvgIcon` 的 v-html warning）
- `npm run build` → 成功

## 下一步

1. 评估维度补充：增加「期望下一步动作」（ask_parent / ask_child / courses / faq / lead）指标，避免等价意图标签误判。
2. 若后续改 prompt / 模型，用同一数据集对照 `eval/baselines/sales_assistant/intent_v1.json`，检查退化。
3. 按 PR / 联调反馈修复。

## 复现与环境备注

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
pytest -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

- **本机沙箱限制**：子进程（python / ruff）只能写工作区**根目录**，不能写子目录；格式化写回用文件编辑工具，`ruff format --check` 仍可校验。
- `pytest` 临时目录指向 `.venv\tmp`，避免回落到仓库根目录。
