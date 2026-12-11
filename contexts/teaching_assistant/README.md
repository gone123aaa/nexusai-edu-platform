# 答疑助教

## 职责

基于 `data/docs/*.md` 课件进行 RAG 答疑，支持流式回答、真实课件溯源、低置信拒答和学员会话管理。

关联需求：FR-008、FR-009、ACC-004、ACC-005。

## 核心链路

```text
Markdown 切块
→ BGE-M3 向量化
→ 本地 JSON 索引 + 余弦相似度
→ 阈值过滤
→ 低置信固定拒答 / DeepSeek 流式回答
→ user + assistant 同事务落库
→ done.sources
```

低置信时不会调用 LLM。`sources` 只能由真实检索结果生成，包含：

```text
title, snippet, score, docName, headingPath, chunkId, videoId
```

## 目录

```text
contexts/teaching_assistant/
├── domain/          # 切块、阈值过滤、端口、领域模型
├── application/     # RAG 流式编排、会话用例
├── infrastructure/  # JSON 索引、SQLAlchemy 仓储、prompt
└── interface/       # Pydantic schema、依赖装配、四个 API
```

## 接口

所有接口前缀为 `/api/v1/teaching`，需要 `X-Mbz-Token`：

- `POST /ask`：SSE 流式答疑。
- `GET /conversations`：会话列表。
- `GET /conversations/{conversationId}/messages`：消息列表。
- `DELETE /conversations/{conversationId}`：删除本人 teaching 会话。

详细字段见 `docs/contracts/api/teaching.md`。

## 离线预处理

```powershell
.venv\Scripts\python.exe scripts/teaching_build_chunks.py
.venv\Scripts\python.exe scripts/teaching_build_index.py
```

默认产物：

- `storage/teaching/chunks.jsonl`
- `storage/teaching/vector_index.json`

本地 BGE-M3 可选依赖和模型权重不入库。设置：

```text
EMBEDDING_PROVIDER=bge_m3
BGE_M3_MODEL_PATH=./models/bge-m3
```

## 评估

```powershell
.venv\Scripts\python.exe eval/runners/teaching_retrieval_eval.py --rebuild-index
```

正式基线见 `eval/baselines/teaching_assistant/retrieval_v1.json`：

- 18 条样本：12 正例、6 负例。
- Hit@1：91.67%。
- Hit@3：100%。
- MRR@5：0.9583。
- 推荐并已采用的阈值：0.55。

真实 DeepSeek 只用于本地手动验收；自动化测试必须使用 `FakeLLMAdapter`。

## 验证

```powershell
.venv\Scripts\python.exe -m pytest tests/teaching_assistant -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

## 已知边界

- 当前知识库只包含 Transformer 模块。
- 开发环境使用本地 JSON 索引；Milvus 仅保留为可选实现方向。
- 真实检索阈值基于 18 条样本，后续扩充数据后需要重新建立基线。
- `conversation_message` 与营销共用，所有 teaching 查询必须过滤 `source="teaching"`。
