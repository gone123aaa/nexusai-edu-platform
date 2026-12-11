# sales_assistant（营销助手）

> 负责人：组员 2。契约见 `docs/contracts/api/sales.md`（已冻结，v0.4）。本文只写「怎么跑、怎么改、边界在哪」。

## 职责

- **营销对话** `POST /api/v1/sales/chat`（SSE）：意图分类 → 分类引导 / 课程推荐 / FAQ / 留资 → 流式回答 → 会话落库。
- **分类树** `GET /api/v1/sales/subjects`：读取 `data/seed/subjects.json`（唯一来源，D-20）。

## 目录

```text
domain/          models、rules、ports（不依赖 FastAPI / SQLAlchemy / LLM SDK）
application/     SalesChatService：prepare() + PreparedChat.events()
infrastructure/  course_catalog / faq_index / intent_classifier / reply_generator /
                 repositories / state / vip / subject_tree / prompts/
interface/       schemas、dependencies（装配点）、routes（SSE）
```

## 关键流程

1. `prepare()`：加载会话状态 → LLM 意图分类（非法 JSON 重试一次，仍失败降级 `direction_guide`）→ 按意图路由。
2. **固定话术路径不调 LLM**：分类追问、无匹配课程（ACC-014）、FAQ 低置信度、留资追问 / 确认。
3. `PreparedChat.events()`：流式 `delta`；**全部成功后才**写 user + assistant 两条记录，再发 `done`；流中失败只发 `error`。
4. 留资：确定性抽取手机号 / 微信号 → `lead` 去重 upsert → VIP 报到（日志 + `vip_reported` 标记）。

## 短期记忆与多轮追问（D-33 / D-34）

- `ConversationState.recent_turns`：最近 6 轮（12 条）user / assistant，单条 ≤500 字，总历史 ≤2000 字；状态以 JSON dict 存 `MemoryPort`，TTL 2h。
- `ConversationState.last_courses`：上一轮真实推荐的课程卡片（最多 5 门、简介 ≤120 字），支持「第一门课适合零基础吗」这类指代追问。
- 分类器上下文带 `recentTurns` / `lastCourses`，指代追问时输出 `rewrittenQuery`；FAQ 检索优先使用改写后的 query。
- 回复生成器把双边历史拼进 messages；`previousCourses` 只用于指代消解，**不能**当作课程 / FAQ 事实。
- 状态通过 `create_memory_store()` 装配（`MEMORY_BACKEND=in_memory|redis`，D-34），业务代码只依赖 `MemoryPort`。

## 配置（`.env`，组长维护）

| 变量 | 作用 |
|---|---|
| `LLM_PROVIDER` | `fake`（默认，仅链路） / `deepseek` |
| `EMBEDDING_PROVIDER` | `fake` / `dashscope` / `bge_m3` |
| `SALES_FAQ_SCORE_THRESHOLD` | FAQ 检索阈值（默认 0.5，待评估校准） |

会话状态 TTL（2h）、FAQ top_k（3）是模块常量，不走配置。

## 离线任务

```powershell
.venv\Scripts\python.exe scripts/sales_build_faq_index.py
# data/faq/faq.md -> storage/sales_faq_index.json（gitignored）
```

## 运行 / 测试

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
pytest tests/sales_assistant -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
node --test frontend/tests/sseParser.test.mjs
```

评测：`python eval/runners/sales_assistant_intent_eval.py`（数据集 `eval/datasets/sales_assistant/intent_v1.jsonl`）。

## 已知限制

- FAQ 检索依赖 `storage/sales_faq_index.json`；缺失时返回 `50000`，**不会假装“没有答案”**。
- 多轮状态在进程内存，重启丢失；会话记录仍在数据库。
- 未接入 Milvus Lite（D-18 允许本地 JSON 索引，端口可替换）。
- 不提供营销会话历史查询接口（FR-006 只要求落库，后台由组员 5 查看）。
- 真实 LLM 评估需要本地 key；Fake LLM 只能验证链路与降级路径。
