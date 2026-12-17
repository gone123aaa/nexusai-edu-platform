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
- `infrastructure/faq_index.py`：`build_faq_index`（切块 → 向量 → JSON）+ `JsonFaqIndexRetriever`（余弦排序、top_k、`score` 截断到 ≥0、`snippet` ≤800、索引缺失/损坏抛 `InternalError`）。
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
- **动作维度（在 v1 历史结果上重算验证，未改 v1 基线）**：`actionAccuracy 19/21 = 0.9048`；失败 005/007 均为槽位 grounding（模型把二级岗位推断成 `parentHint`、或 `childHint` 少「岗」），不是路由错误；结论进入 v2 设计。
- **槽位 grounding 修复（2026-12-11）**：分类器注入 `subjectOptions` + prompt 要求逐字复制；真实重跑 21 次（另 1 次无效运行因 runner 漏传 tree port，已丢弃）。结果：007 的 `childHint` 已精确，005/007 动作变 `courses`，003/006/008 转通过；**v1 基线与数据集保持主干版本不动**。
- **v2 按组长裁决复评（2026-12-11）**：新增 `intent_v2`（点名一级/二级 → `course_intro`；直报二级岗位动作 `courses`）；prompt 明确边界；`apply_hints` 支持二级岗位全局解析父级。真实评估 21 次（批准额度内）：**intent 20/21 = 95.24%、action 21/21 = 100%、strict 1.0**；v1 数据集与基线保留不动。剩余 021（已选一级问课程）模型仍判 `direction_guide`，但动作 `ask_child` 正确，无用户可见差异。
- **v2 相关改动**：`domain/rules.py` 新增 `find_child_anywhere` 并扩展 `apply_hints`；`intent.md` 明确方向边界；`tests/.../test_conversation_state.py`、`test_chat_service.py` 覆盖二级岗位直达课程。
- 同时修复：`course_intro` 带槽位时应用层原先不合并 hints，会重复追问一级；现统一 `apply_hints`（新增测试）。
- `tests/sales_assistant/unit/test_eval_dataset.py`：v1/v2 数据集结构校验 + v2 裁决断言（5 个）。

### 交付文档（本轮新增）

- `contexts/sales_assistant/README.md`：职责、目录、关键流程、配置、离线任务、测试命令、已知限制。
- `docs/lessons/sales_assistant.md`：3 条开发期经验（SSE CRLF 跨读、pytest 测试重名、Fake LLM 降级）。

### 短期记忆与多轮追问（D-33/D-34，本轮新增）

- `ConversationState` 新增 `recent_turns`（双边 user/assistant）与 `last_courses`；状态改为 JSON dict 存 `MemoryPort`，保留 6 轮 / 单条 500 字 / 总 2000 字 / TTL 2h。
- `domain/rules.py`：`append_turn`、`remember_assistant_message`、`remember_courses`（去重、最多 5 门、简介 120 字）。
- `intent_classifier.py`：上下文带 `recentTurns` / `lastCourses`，输出 `rewrittenQuery`；`intent.md` 增加指代改写与「记忆只用于指代」约束。
- `services.py`：FAQ 检索优先用 `rewrittenQuery`；回合结束后写入 assistant turn 与 `last_courses`。
- `reply_generator.py`：双边历史拼入 messages；FAQ payload 增加 `previousCourses`（仅指代用）。
- `tests/.../test_short_term_memory.py`（5）+ 分类器/生成器/服务新增用例；模块 **133 passed**，全量 **462 passed**。
- 新增 `eval/datasets/sales_assistant/multi_turn_v1.jsonl`（4 scenarios / 11 turns）与 `eval/runners/sales_assistant_multi_turn_eval.py`。
- **真实多轮评估（11 次）**：intent 11/11、action 11/11、query 3/4（75%）；基线 `eval/baselines/sales_assistant/multi_turn_v1.json`。唯一失败 `sales-mt-002#3`：只选了一级、没有展示课程时问「第一门课难吗」，模型 `rewrittenQuery=null`——该场景没有可指代的课程，属数据集期望偏严，不是模型缺陷。
- **v2 回归（21 次）**：intent 20/21、action 21/21、strict 1.0，与旧基线一致；prompt 哈希更新为 `614d067d95179d8c`。
- **Redis 真机**：Docker Desktop Redis 7（容器 `mbz-redis`）+ 本地 venv `redis 8.2.0`；`create_memory_store()` 写出键 `mbz:sales_assistant:state:*`，TTL 7200，JSON 含双边 `recentTurns`；`MEMORY_BACKEND=redis` 启动后端跑通一轮对话。
- 公共层已合入（`!50`，`c92f8ff`）：`create_memory_store()` + D-33/D-34；`dependencies.py` 已改为按 `MEMORY_BACKEND=in_memory|redis` 装配，状态 JSON dict 可直接被 Redis 序列化。

### FAQ 长条目修复（fix/sales-faq-full-snippet）

- `faq_index.py`：`SNIPPET_LIMIT` 200 → **800**，避免多项服务/长流程在送 LLM 前被腰斩；补 600 字不截断与 900 字截到 800 的单测。
- `prompts/faq.md`：去掉「2–3 句」硬压缩，改为按命中内容自然完整作答（单点简洁、多项要点逐项交代，仍纯文本、不编造、不提内部字眼）。
- 测试：`tests/sales_assistant/unit/` 新增/更新 3 个用例，模块 **137 passed**。

### 留资引导增强与落库保障（feat/sales_assistant-lead-guidance，2026-12-17）

- 后端：`ConversationState` 新增 `lead_captured`（兼容旧 JSON 状态），`ChatFacts` 透传 `intent` / `leadCaptured`；优化 `prompts/faq.md`、`prompts/course_intro.md` 与 `FAQ_NO_CONFIDENCE` 兜底话术（保持 `prompts/intent.md` 不变）；`SalesChatService` 对混合问句中的有效手机号/微信号同步落库线索并标记 `vip_reported=True`。
- 前端：`frontend/src/views/chat/sales/index.vue` 接入 `done.leadCaptured`，为未留资的高意向/课程推荐/多轮回复提供轻量内联留资表单（手机号/微信号格式校验，复用 `POST /api/v1/sales/chat` 落库），留资成功后展示已登记徽章并收起引导。
- 测试与实测：`tests/sales_assistant/` 增至 **151 passed**，全量 `scripts/check.ps1` **CHECK PASSED**（657 passed）；真实 DeepSeek + 本地 BGE-M3 + SQLite 实测 10 次 LLM 调用，确认引导自然、留资后不重复打扰、手机号与微信号（含意向方向）正确落入 `lead` 表。

## 运行的测试（真实结果）

- `scripts/check.ps1` → **CHECK PASSED**（ruff / pytest 511 / lint-imports 9-0 / frontend lint / frontend build）
- `node --test frontend/tests/sseParser.test.mjs` → **9 passed**（零依赖；注意 check.ps1 目前还未包含这一步）
- SSE 解析器 Node 冒烟（临时脚本，9 个用例，未入库）：整帧/任意字符切分/CRLF 跨读/中文多字节字节级切分/注释与未知事件/多行 data/EOF 截断/非法 JSON/终止后停止 —— **全部通过**
- `npm run lint` → 0 error（仅存量 `SvgIcon` 的 v-html warning）
- `npm run build` → 成功

## 下一步

1. 真实评估需批：v2 回归 **21 次**（prompt 已增加记忆指令，需对照旧基线）+ 多轮追问 **11 次**；Fake 只验证了机制。
2. 开 PR（当前分支 `sales_assistant`）→ 合并后做 `/#/chat` 真机联调（FAQ 索引、多轮、留资、`/admin.html`）。
3. 若改 prompt / 模型，用同一 v2/multi_turn 数据集对照基线。

## 复现与环境备注

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
pytest -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

- **本机沙箱限制**：子进程（python / ruff）只能写工作区**根目录**，不能写子目录；格式化写回用文件编辑工具，`ruff format --check` 仍可校验。
- `pytest` 临时目录指向 `.venv\tmp`，避免回落到仓库根目录。
