# 组员 3 任务清单：答疑助教（teaching_assistant）+ 课件 RAG

> 本文件只描述**你**的任务边界，防止编程 Agent 误做其他人的模块或改到别人的文件。
> 通用规则以 `AGENTS.md` 和 `docs/decisions.md` 为准。

## 1. 你的负责范围

- **后端**：`contexts/teaching_assistant/`（四层）
- **课件与离线脚本**：`data/docs/`（初稿 `data/docs/transformer.md` 已整理好，后续由你维护）、`scripts/teaching_build_chunks.py`、`scripts/teaching_build_index.py`
- **前端**：答疑标签页（`frontend/src/views/chat/teaching/`、`frontend/src/api/teaching.*`、`frontend/mock/teaching.*`），复用组员 2 的公共聊天组件
- **测试与评估**：`tests/teaching_assistant/`、`eval/datasets/teaching_assistant/`（答疑检索召回与溯源准确性、低置信拒答）
- **个人文档**：`docs/progress/member3.md`、`docs/lessons/teaching_assistant.md`、`contexts/teaching_assistant/README.md`

**不要修改**：`api/`、`shared/`、组员 2 的 `views/chat/components/`（需要改公共聊天组件请向组员 2 提变更申请），以及其他组员的文件。

## 2. 你的需求与决策依据

- **功能需求**：`FR-008`（课件 RAG 答疑与溯源）、`FR-009`（会话记录管理：会话列表 / 消息列表 / 删除）
- **验收标准**：`ACC-004`、`ACC-005`（能基于课件回答并溯源定位到课件位置）
- **必须遵守的裁决**（见 `docs/decisions.md`）：
  - **D-28**：答疑知识库为 `data/docs/transformer.md`（已整理，每节标明来源视频与 `videoId`），按「标题层级 → 800 字 → 50 字重叠」切块，保留 `docName`、`headingPath`、`chunkId`。
  - **不编造（AGENTS.md §7）**：检索得分低于 `TEACHING_SCORE_THRESHOLD` 时**不调用 LLM**，直接返回固定的「无法回答」提示；`sources` 只能来自真实检索结果。
  - **D-29**：`POST /api/v1/teaching/ask` 最终必须 **SSE 流式输出**，与组员 2 共用 `docs/architecture.md` §8.2 的事件格式，`done` 事件附带 `sources`；每轮结束后写入 user 和 assistant 两条记录（`source="teaching"`，assistant 记录带 `sources`）。
  - **D-07**：所有答疑与会话接口通过 `current_student` 解析学员身份（`X-Mbz-Token`），严格按 `student_id` 隔离，不能查看或删除他人会话；删除接口返回统一 `ok()` 结构（不用 HTTP 204）。
  - **D-18**：测试默认用 `FakeEmbeddings` 和 Fake 检索器；Windows 下 Milvus Lite 若无法安装，Day 3 前报告组长。

## 3. 你的接口与已就绪资源

- **已预注册路由**：`contexts/teaching_assistant/interface/routes.py`（前缀 `/api/v1/teaching`），需实现 4 个接口：
  1. `POST /api/v1/teaching/ask`（SSE）
  2. `GET /api/v1/teaching/conversations`
  3. `GET /api/v1/teaching/conversations/{conversationId}/messages`
  4. `DELETE /api/v1/teaching/conversations/{conversationId}`
- **已建好的数据表**（运行 `scripts/init_db.py`）：`conversation_message`（与组员 2 共用）。
- **可直接复用的 `shared/`**：`LLMPort` / `FakeLLMAdapter`、`EmbeddingsPort`、`current_student`、`sse_event`、`ok()`、`AppException`。

## 4. 分阶段开发清单（TDD）

1. **Day 1（契约冻结）**：与组员 2 对齐 SSE 格式，起草 `docs/contracts/api/teaching.md` 并冻结。
2. **Day 2（domain）**：实现三层 Markdown 切块纯函数、阈值过滤与溯源组装逻辑、端口定义及单测。
3. **Day 3（application）**：实现答疑 RAG 编排（低置信拒答 + 命中后流式生成 + 落库）和会话 CRUD 用例及单测。
4. **Day 4–5（infrastructure + interface）**：实现离线切块与向量建库脚本、检索适配器、会话仓储、SSE 路由与跨字节切分测试。
5. **Day 5–7（前端与联调）**：复用组员 2 的聊天组件完成答疑标签页（含溯源展示与会话侧栏），Day 6 起对接真实 API。
