# 营销助手 API 契约（sales.md）

> 状态：**草案 v0.4（2026-12-10）**，待组长冻结。冻结后实现必须逐字段一致；修改走变更申请（`AGENTS.md` §4.3）。
> 依据：`docs/architecture.md` §5.4 / §8.1 / §8.2、`docs/decisions.md` D-05、D-07、D-18、D-20、D-24、D-26、D-28、D-29；
> 2026-12-10 修订：D-29（`sources` / `subjectOptions` 与溯源结构）、D-18（FAQ 检索实现）、D-20（分类树唯一来源 + 新增分类树接口）；
> SRS FR-001～FR-006、ACC-001～ACC-004、ACC-014。

## 1. 通用约定

| 项 | 约定 |
|---|---|
| 路径前缀 | `/api/v1/sales` |
| 身份 | 游客。所有接口都不需要 `X-Mbz-Token`；本模块不解析学员身份，不读写外部 token |
| 字段命名 | JSON camelCase（D-24）；外部 id 一律字符串（D-26） |
| 成功响应 | `{code, message, data, traceId}`（D-05），由 `ok()` 统一输出 |
| SSE | 只有 `POST /sales/chat` 使用 `delta` / `done` / `error` 事件格式（D-29），不使用上述包装 |
| 错误码 | 只使用 `docs/architecture.md` §9 已分配的 `40000` / `50000` / `50001` / `50002`；本模块不新增错误码 |
| 时间 | 带 `+00:00` 偏移的 UTC ISO 8601（与 `shared` 的 `to_iso_utc()` 一致） |

### 1.1 溯源结构（`sources`）

`sources` 始终为数组；无溯源时返回 `[]`，不返回 `null`。入库约定：user 消息、无溯源的 assistant 消息都存 `[]`，读取时把 `null` 兜底为 `[]`。

公共字段（与答疑一致，D-29）：

| 字段 | 类型 | 说明 |
|---|---|---|
| title | string | 展示用来源标题，必填、非空、≤60 字符；营销取 FAQ 小节标题 |
| snippet | string | 从真实 FAQ 文本截取并压平空白，≤200 个 Unicode 字符；不得由 LLM 生成 |
| score | number | 相关度，v1 统一在 `[0, 1]`；原始余弦小于 0 时按 0 处理 |

营销扩展字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| faqId | string | FAQ 切块稳定 ID，例如 `faq-enroll-01` |

```json
{
  "faqId": "faq-enroll-01",
  "title": "怎么报名？",
  "snippet": "报名一般分为咨询、选课、开通账号三个步骤……",
  "score": 0.86
}
```

> 答疑侧在同一公共字段上扩展 `docName` / `headingPath` / `chunkId` / `videoId`，结构由 D-29 统一，双方不再各写一套。

## 2. 分类树（免登录）

### 2.1 请求

```http
GET /api/v1/sales/subjects
```

- 无需任何请求头，无需 token（D-20）。
- 数据来源：`data/seed/subjects.json`，全项目唯一分类树来源（D-20）；服务进程内缓存，import 时不读文件。
- 无分页、无查询参数。

### 2.2 成功响应

```json
{
  "code": 0,
  "message": "success",
  "data": [
    {
      "id": "1934275035996008450",
      "title": "人工智能",
      "description": "聚焦大模型应用、算法研发与算力架构，构建 AI 工程实战能力。",
      "icon": "Cpu",
      "children": [
        { "id": "2114657204919508994", "title": "大模型应用开发岗" },
        { "id": "2114657205011783682", "title": "大模型算法开发岗" },
        { "id": "2114657479080189954", "title": "大模型公共知识" }
      ]
    }
  ],
  "traceId": "trace-abc-123"
}
```

字段约束：

- `data` 是**一级分类数组本身**，不是 `{subjects: [...]}` 包装；与已合并的 `frontend/src/constants/subjects.js` 中 `res.data` 的读取方式一致。
- 数组固定 4 个一级分类；每个一级分类的 `children` 为二级分类数组，全量合计 11 个。
- 所有 `id` 为字符串（D-26）；`title` 非空；`description` 供展示，可为空字符串。
- `icon` 取 Element Plus 图标组件名：`Cpu` / `Monitor` / `Connection` / `Coin`（前端 `iconMap` 使用），未知值前端回退 `Cpu`。
- 数组顺序即展示顺序，前端不得重排。
- 本接口**不返回课程数量**：某个二级分类可能暂无上架课程（如「大模型公共知识」），课程有无以 `/sales/chat` 的 `courses` 为准。
- `data/seed/subjects.json` 文件内另有 `version` / `updatedAt`，仅供维护使用，不通过本接口返回。
- v1 不设置特殊缓存头；前端在应用启动时加载一次并全局共享。

### 2.3 错误

- `50000`：分类树文件缺失或解析失败（不应发生；响应不暴露文件路径）。

## 3. 营销对话（SSE）

### 3.1 请求

```http
POST /api/v1/sales/chat
Content-Type: application/json
Accept: text/event-stream
```

```json
{
  "conversationId": "c8f1e6d2-3b4a-4f5e-9a10-2f7c9d1e4b60",
  "message": "我想学编程，但不知道选哪个方向"
}
```

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| conversationId | string | 是 | trim 后长度 1–64，且只允许 `[A-Za-z0-9_-]`（它同时作为会话记录的关联键，避免非法字符破坏查询与日志） |
| message | string | 是 | trim 后非空，最多 2000 个 Unicode 字符；入库为 trim 后的内容 |

### 3.2 响应头与帧格式

```text
HTTP/1.1 200 OK
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
```

- 只使用 `delta`、`done`、`error` 三个事件；每个事件 = `event:` 行 + `data:` 行 + **空行**。
- 服务端统一用 LF 换行；`data` 是单行 JSON（UTF-8，中文不转义）。
- 不使用 `id:` / `retry:`，不做断点续传。
- 收到 `done` 或 `error` 后流结束；`done` 与 `error` 不并存。

### 3.3 事件 `delta`

```text
event: delta
data: {"text":"你好！我可以帮你了解课程方向。"}
```

`text` 为增量文本；空串不发送。

### 3.4 事件 `done`

```text
event: done
data: {"...":"..."}
```

| 字段 | 类型 | 出现 | 说明 |
|---|---|---|---|
| messageId | string | 必有 | 本轮 assistant 消息 id（两条记录提交成功后生成） |
| intent | string | 必有 | `direction_guide` / `course_intro` / `enrollment_faq` / `study_faq` / `lead_capture` |
| subject | object\|null | 必有 | 已确定的分类：`{parentId, parentTitle, childId, childTitle}`；未确定时为 `null` |
| subjectOptions | array | 可选* | 候选项：`[{id, title, level}]`，`level` 取 `parent` / `child`；非分类引导时为 `[]` |
| courses | array | 必有 | `[{courseId, title, durationMinutes, description, cover}]`；无匹配时 `[]`（ACC-014） |
| leadCaptured | boolean | 必有 | 本轮是否写入线索 |
| sources | array | 可选* | FAQ 溯源；无溯源时 `[]`（D-29） |

- `durationMinutes` 是课程总时长（外部 `duration` 秒换算），**响应中不出现价格与课时数**（D-20）。
- `cover` 可为 `null`。
- `*` `sources` 与 `subjectOptions` 在 `architecture.md` §8.2 / D-29 中是**可选字段**；本模块实现**始终返回**，未命中时为 `[]`，前端解析器按可选处理。

#### 示例 A：首轮方向引导

```text
event: delta
data: {"text":"你好！我可以帮你了解课程方向。你想学哪一块：人工智能、前端开发、后端开发，还是数据库开发？"}

event: done
data: {"messageId":"0f6b7c1e-5a2d-4c8e-9b31-7d4f2a6c8e10","intent":"direction_guide","subject":null,"subjectOptions":[{"id":"1934275035996008450","title":"人工智能","level":"parent"},{"id":"1934275036142809090","title":"前端开发","level":"parent"},{"id":"1934275036251860994","title":"后端开发","level":"parent"},{"id":"1934275036495130625","title":"数据库开发","level":"parent"}],"courses":[],"leadCaptured":false,"sources":[]}
```

> 已选一级分类后，`subjectOptions` 返回该一级下的二级选项，`level` 为 `child`。

#### 示例 B：课程推荐（示例数据仅示意字段）

```text
event: delta
data: {"text":"「大模型应用开发岗」方向下目前可以看这两门课，建议先……"}

event: done
data: {"messageId":"7a2d9f10-3c44-4b8e-8f27-1e5b6c9d0a11","intent":"course_intro","subject":{"parentId":"1934275035996008450","parentTitle":"人工智能","childId":"2114657204919508994","childTitle":"大模型应用开发岗"},"subjectOptions":[],"courses":[{"courseId":"1900000000000000001","title":"大模型应用开发实战（示例）","durationMinutes":132,"description":"从 Prompt 工程到 Agent 编排，覆盖真实项目链路。","cover":null}],"leadCaptured":false,"sources":[]}
```

#### 示例 C：报名 FAQ（带溯源）

```text
event: delta
data: {"text":"报名一般是「咨询 → 选课 → 开通账号」三步，具体以老师答复为准。"}

event: done
data: {"messageId":"b3c1d2e4-6f70-4a12-9d34-5e6f70819203","intent":"enrollment_faq","subject":null,"subjectOptions":[],"courses":[],"leadCaptured":false,"sources":[{"faqId":"faq-enroll-01","title":"怎么报名？","snippet":"报名一般分为咨询、选课、开通账号三个步骤……","score":0.86}]}
```

#### 示例 D：留资成功

```text
event: delta
data: {"text":"已经记下你的联系方式，老师会尽快联系你。"}

event: done
data: {"messageId":"c4d5e6f7-8091-4b23-8e45-6f708192a304","intent":"lead_capture","subject":{"parentId":"1934275036251860994","parentTitle":"后端开发","childId":"1934275036285415426","childTitle":"Java基础"},"subjectOptions":[],"courses":[],"leadCaptured":true,"sources":[]}
```

#### 示例 E：无匹配课程（ACC-014，固定话术，不调用 LLM）

```text
event: delta
data: {"text":"「人工智能 · 大模型公共知识」下目前还没有上架的课程。为了不给你错误信息，我不会推荐别的课程。可以留个手机号或微信，让老师帮你确认最合适的方向。"}

event: done
data: {"messageId":"d5e6f708-9123-4c34-9f56-708192a3b405","intent":"course_intro","subject":{"parentId":"1934275035996008450","parentTitle":"人工智能","childId":"2114657479080189954","childTitle":"大模型公共知识"},"subjectOptions":[],"courses":[],"leadCaptured":false,"sources":[]}
```

### 3.5 会话记录、线索与 VIP 报到

- 每轮对话在发送 `done` 之前，用**同一事务**写入 user 与 assistant 两条记录（D-29 #3）；`messageId` 取 assistant 行的 `message_id`。
- 两条记录同一个 `conversation_id`（请求中的值）、`user_id = null`（游客）、`source = "sales"`。
- user 行：`message` = trim 后的问题；`sources = []`；`meta = null`。
- assistant 行：`message` = 完整回答；`sources` = FAQ 命中（无则 `[]`）；`meta = {"intent": "...", "subject": {...} | null}`。
- 参数校验失败、流前外部服务失败、流中失败、客户端中断（提交前）**都不写入**；提交成功后中断（未收到 `done`）保留完整一轮，不回滚。
- 线索（`lead`）与 VIP 报到标记是用户提供的业务事实，**独立于回答成败**，在抽取成功后立即提交；同一 `conversationId` + 同一联系方式重复出现时更新现有线索，不新增（去重口径）。

### 3.6 事件 `error`

流开始**之后**的故障：

```text
event: delta
data: {"text":"「大模型应用开发岗」下目前有"}

event: error
data: {"code":50001,"message":"大模型服务暂时不可用，请稍后重试","traceId":"a1b2c3d4e5f6"}
```

- 收到 `error` 后立即结束，不再发送 `done`；客户端保留已收到的 `delta`。
- LLM 不可用 → `50001`；外部课程系统在流中不可用 → `50002`；数据库或未知内部错误 → `50000`。
- 不把 LLM 异常伪装成「没有匹配课程」或固定话术。

### 3.7 流开始前的错误（普通 JSON）

参数校验失败（HTTP 400）：

```json
{"code":40000,"message":"请求参数校验失败","data":{"errors":[{"loc":["body","message"],"msg":"String should have at most 2000 characters","type":"string_too_long"}]},"traceId":"a1b2c3d4e5f6"}
```

意图识别阶段 LLM 不可用（HTTP 503）：

```json
{"code":50001,"message":"大模型服务暂时不可用，请稍后重试","data":null,"traceId":"a1b2c3d4e5f6"}
```

课程查询阶段外部系统不可用（HTTP 502；**不能伪装成「没有课程」**）：

```json
{"code":50002,"message":"外部课程服务暂时不可用，请稍后重试","data":null,"traceId":"a1b2c3d4e5f6"}
```

### 3.8 降级策略

- **LLM 不可用**（连接失败、超时、5xx）：流前 → JSON `50001`；流中 → `error` `50001`。
- **LLM 输出不是合法 JSON 或不符合 schema**：重试一次；仍失败则返回固定澄清话术（`intent = "direction_guide"`，附一级分类选项），正常发送 `done`，并记录 warn 日志（ACC-012 口径：降级不伪装成业务结论）。
- **课程列表为空**：固定话术 + `courses: []` + 引导留资，全程不调用 LLM（ACC-014）。
- **FAQ 全部低于阈值**：固定「无法可靠回答 + 建议咨询老师」话术，不调用 LLM，`sources: []`。

### 3.9 断线与重连

- 客户端断开后服务端不补发；重新提问即新一轮。
- 同一 `conversationId` 再次请求沿用内存中的已选分类状态（2 小时 TTL）；进程重启后状态丢失，但 `conversation_message` 历史保留。
- 本模块**不提供**会话历史查询接口：会话记录供后台管理端查看（FR-006），营销端只负责写入。

### 3.10 与 SRS / 架构的偏离说明

1. 分类树以内置 `data/seed/subjects.json` 为准，不调用 `getAllSubject`（D-20 覆盖 FR-001 的业务规则）；新增免登录只读接口 `GET /sales/subjects` 供门户课程页复用（D-20，已同步 `architecture.md` §8.1）。
2. 课程推荐不返回价格与课时数；`durationMinutes` 为课程总时长（D-20；FR-002 的「时长」）。
3. 游客会话 `userId = null`（FR-006 / D-07）。
4. FAQ 回答带 `sources`（D-29，`architecture.md` §8.2 已同步）。
5. FAQ 检索开发期默认使用 `EmbeddingsPort` + 本地 JSON 向量索引 + 余弦相似度，Milvus Lite 为可选适配器（D-18 修订）。

## 4. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.1 | 2026-12-10 | 初稿：SSE 事件、`done` 字段、错误语义、会话记录、分类树方案 |
| v0.2 | 2026-12-10 | L1：`done` 增加 `sources` / `subjectOptions`，`sources` 公共字段定为 `title/snippet/score`；L3：新增 `GET /sales/subjects`，`subjects.json` 为唯一来源；采纳答疑侧「同事务成对写、成功后才 `done`」；`conversationId` 增加字符集约束；时间格式与 `shared.to_iso_utc()` 对齐 |
| v0.3 | 2026-12-10 | 同步 main（4da6507）合并后的 D-18 / D-20 / D-29 与 architecture §8.1 / §8.2：`done` 的 `sources` / `subjectOptions` 标注为可选字段（本模块实现始终返回）；引用由 L1–L3 改为 D 编号；`GET /sales/subjects` 已进入架构 §8.1 |
| v0.4 | 2026-12-10 | 同步 main（b4bf472）已合并的 Vite 前端：`GET /sales/subjects` 的 `data` 改为**分类树数组本身**（去掉 `{version, updatedAt, subjects}` 包装，与 `frontend/src/constants/subjects.js` 的 `res.data` 对齐）；`icon` 改为 Element Plus 图标组件名（`Cpu` / `Monitor` / `Connection` / `Coin`） |
