# 组员 2 任务清单：营销助手（sales_assistant）+ 公共聊天 UI

> 本文件只描述**你**的任务边界，防止编程 Agent 误做其他人的模块或改到别人的文件。
> 通用规则以 `AGENTS.md` 和 `docs/decisions.md` 为准。

## 1. 你的负责范围

- **后端**：`contexts/sales_assistant/`（四层）
- **数据与离线脚本**：`data/seed/subjects.json`（分类树，前后端共用）、`data/faq/faq.md`（营销 FAQ）、`scripts/sales_build_faq_index.py`
- **前端**：公共聊天 UI 骨架与 SSE 解析（`frontend/src/views/chat/index.vue`、`frontend/src/views/chat/components/`、`frontend/src/router/modules/chat.*`）+ 营销标签页（`frontend/src/views/chat/sales/`、`frontend/src/api/sales.*`、`frontend/mock/sales.*`）
- **测试与评估**：`tests/sales_assistant/`、`eval/datasets/sales_assistant/`（意图识别与多轮分类引导）
- **个人文档**：`docs/progress/member2.md`、`docs/lessons/sales_assistant.md`、`contexts/sales_assistant/README.md`

**不要修改**：`api/`、`shared/`、组员 3 的 `teaching_assistant/` 与 `views/chat/teaching/`，以及其他组员的文件。

## 2. 你的需求与决策依据

- **功能需求**：`FR-001 ~ FR-006`（课程分类引导、课程介绍、报名/就业 FAQ、学习 FAQ、线索留资与跟进、会话记录）
- **验收标准**：`ACC-001 ~ ACC-004`、`ACC-014`（无匹配课程时如实告知并引导留资）
- **必须遵守的裁决**（见 `docs/decisions.md`）：
  - **D-20**：分类树无外部接口，按 mbz-edu.cn 展示的 4 个一级分类、11 个二级分类维护在 `data/seed/subjects.json`；课程列表调用 `MbzClient` 查 `getFrontCourseList`（免登录），`description` 用 `strip_html` 去标签，**`lessonNum` 和 `price` 不进入 LLM 上下文**；VIP 报到先做「写日志 + 线索表打标记」适配器；5 门无有效二级分类的课程不参与分类引导推荐。
  - **D-28**：`data/faq/faq.md` 自行编写，Day 3 前完成，**严禁写真实价格和就业承诺**。
  - **D-29**：`POST /api/v1/sales/chat` 最终必须 **SSE 流式输出**，与组员 3 共用 `docs/architecture.md` §8.2 的事件格式（`delta` / `done` / `error`）；前端用 `fetch` 读流并覆盖 CRLF 跨读取、中文多字节切分、截断、错误事件测试。
  - **D-07**：营销面向游客，不需要 `X-Mbz-Token`；每轮写入 `conversation_message` 的 user 和 assistant 两条记录（`source="sales"`，`conversationId` 由前端生成）。
  - **D-18**：测试默认用 `FakeEmbeddings` 和内存/Fake 检索，不依赖真实向量库或网络；Windows 下 Milvus Lite 若无法安装，Day 3 前报告组长。

## 3. 你的接口与已就绪资源

- **已预注册路由**：`contexts/sales_assistant/interface/routes.py`（前缀 `/api/v1/sales`），核心接口：`POST /api/v1/sales/chat`（SSE）。
- **已建好的数据表**（运行 `scripts/init_db.py`）：`lead`、`conversation_message`（与组员 3 共用，仓储实现写在各自上下文内）。
- **可直接复用的 `shared/`**：`LLMPort` / `FakeLLMAdapter`、`MemoryPort` / `InMemoryStore`（存多轮已选分类状态）、`EmbeddingsPort`、`MbzClient`、`sse_event`、`strip_html`、`ok()`、`AppException`。

## 4. 分阶段开发清单（TDD）

1. **Day 1（契约冻结）**：与组员 3 对齐 SSE 事件格式，起草 `docs/contracts/api/sales.md` 并冻结；整理 `data/seed/subjects.json`。
2. **Day 2（domain）**：定义意图枚举（5 类）、分类树匹配规则、留资校验、端口协议及单测。
3. **Day 3（application + FAQ 数据）**：完成多轮意图路由与流式编排（注入 Fake 端口），编写 `data/faq/faq.md`。
4. **Day 4–5（infrastructure + interface）**：实现 `lead` 与会话仓储、外部课程适配器、FAQ 向量检索与建库脚本、SSE 路由与边界测试。
5. **Day 5–7（前端与联调）**：等组员 5 前端骨架就绪后，先搭好公共聊天组件和 SSE 解析器供组员 3 复用，再完成营销标签页与真实联调。
