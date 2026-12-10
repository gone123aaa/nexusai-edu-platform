# 答疑助教 API 契约

> 状态：**已冻结 v1.0（2026-12-10）**。组长批准、组员 2 复核同意，架构 §5.5 / §8.2 已同步。
> 冻结后实现必须与本契约逐字段一致；修改契约走 `AGENTS.md` §4.3 的变更申请。

## 1. 通用约定

- 路由前缀：`/api/v1/teaching`
- 所有接口必须携带学员凭证头 `X-Mbz-Token`。
- 学员身份由 `current_student` 从外部 token 解析，不接受请求体或查询参数传入的 `studentId`。
- 所有外部 id 和本模块生成的消息 id 都按字符串处理。
- 成功 JSON 响应统一使用 `{code, message, data, traceId}`；SSE 接口使用独立事件格式，不使用该包装。
- 时间使用 `shared.common.util.date_util.to_iso_utc()` 输出带时区的 UTC ISO 8601 字符串，例如 `2026-12-10T12:30:00+00:00`。
- 本契约中的 `conversationId` 由前端生成，只允许 `[A-Za-z0-9_-]`，trim 后长度为 1–64；sales 使用相同规则。
- 分页参数 `page` 从 1 开始；`pageSize` 默认值和上限见各接口。

### 1.1 溯源结构

`sources` 在接口和入库时始终为数组，禁止写入 `null`。user 消息和低置信度 assistant 消息存 `[]`；assistant 消息的 `sources` 只能来自真实检索结果。读取历史数据时如收到 `null`，统一兜底为 `[]`。

```json
{
  "title": "为什么需要多头注意力",
  "docName": "transformer.md",
  "headingPath": [
    "第五模块：Transformer 热身赛",
    "6. Transformer 训练原理（多头注意力机制）",
    "6.1 为什么需要多头注意力"
  ],
  "chunkId": "f2f5d7b2d6d8c2240c1c04f1c34f8f10",
  "score": 0.87,
  "snippet": "多个注意力头可以从不同表示子空间关注输入信息……",
  "videoId": "2038619012735361025"
}
```

字段约束：

- `title`：展示用来源标题，必填、非空、最多 60 个 Unicode 字符。teaching 取 `headingPath` 最后一个非空标题并去掉标题序号前缀（例如 `6.1 `）；缺失时用 `docName` 兜底；不得由 LLM 生成。
- `docName`：课件文件名，例如 `transformer.md`。
- `headingPath`：从一级标题开始的完整标题路径，不能为空。
- `chunkId`：课件切块稳定 ID。
- `score`：检索相关度，越高越相关；v1 统一在 `[0, 1]`。使用余弦相似度时，原始值小于 0 按 0 处理。
- `snippet`：从真实切块文本截取并压平空白，最多 200 个 Unicode 字符，不得由 LLM 生成。
- `videoId`：可选字段。有来源视频时为字符串，无关联视频时为 `null`。

### 1.2 sources 统一结构（C1，已由组长批准）

营销和答疑统一采用“数组 + 公共字段 + 模块扩展字段”：

```text
公共字段：title, snippet, score
营销扩展：faqId
答疑扩展：docName, headingPath, chunkId, videoId
```

`title` 从真实切块元数据生成；`videoId` 为可选字符串，无关联视频时为 `null`。后端 `conversation_message.sources` 原样保存该 JSON，不做业务字段改写。

`conversation_message.meta` 是共享表中的模块私有 JSON：sales 写入 `intent`、`subject` 等营销状态；teaching v1 不写入 `meta`。

## 2. 提问

### 2.1 请求

```http
POST /api/v1/teaching/ask
Content-Type: application/json
X-Mbz-Token: <学员 token>
```

```json
{
  "conversationId": "9f5f08c6-cc78-4b5f-b821-6d6176619370",
  "question": "为什么 Transformer 需要多头注意力？"
}
```

校验规则：

- `conversationId`：必填，trim 后长度为 1–64，只允许 `[A-Za-z0-9_-]`。
- `question`：必填，trim 后非空且最多 2000 个 Unicode 字符；入库文本为 trim 后的内容。
- 归属校验只统计 `source="teaching"` 的行；`source="sales"` 不参与校验。如果 `conversationId` 已被其他学员的 teaching 消息使用，返回 `40400`，不泄露该会话是否存在。

### 2.2 成功响应

成功响应的 HTTP 状态为 `200`，响应头至少包含：

```text
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
```

SSE 采用 LF 换行，每个事件以空行结束；`data` 是单行 JSON。事件顺序为：

```text
event: delta
data: {"text":"多头注意力可以让模型"}

event: delta
data: {"text":"同时关注不同位置和不同表示子空间的信息。"}

event: done
data: {"messageId":"f57b99ce-f8d9-4294-9481-d7ee790341a8","sources":[{"title":"为什么需要多头注意力","docName":"transformer.md","headingPath":["第五模块：Transformer 热身赛","6. Transformer 训练原理（多头注意力机制）","6.1 为什么需要多头注意力"],"chunkId":"f2f5d7b2d6d8c2240c1c04f1c34f8f10","score":0.87,"snippet":"多个注意力头可以从不同表示子空间关注输入信息……","videoId":"2038619012735361025"}]}
```

约定：

- 服务端只发送 `\n` 换行；客户端公共解析器必须兼容服务端 LF 以及代理或网络层可能产生的 `\r\n`。
- 不使用 `id:`、`retry:`、心跳注释或其他 SSE 扩展字段。
- `delta.text` 是本次增量文本。
- `done` 必须是最后一个事件；收到 `done` 后流结束，不再发送 `[DONE]` 等额外结束标记。
- `done.messageId` 是 assistant 消息入库后的消息 ID。
- `done.sources` 是检索并通过阈值过滤的真实来源；低置信度路径为 `[]`。
- `done` 只能在 user 与 assistant 两条记录成功提交后发送。
- 营销与答疑共用 `event: delta / done / error` 的事件框架，但 `done` 的扩展字段按模块区分。teaching 解析器只读取 `messageId` 和 `sources`，忽略未知字段；营销解析器同理。

### 2.3 低置信度响应

当检索结果没有任何片段达到 `TEACHING_SCORE_THRESHOLD` 时，不调用 LLM，发送固定文案：

```text
event: delta
data: {"text":"根据现有课件，我无法可靠回答这个问题，请换个问法或联系老师确认。"}

event: done
data: {"messageId":"18b970bb-b0a3-4e1a-855b-c256f1b94d0d","sources":[]}
```

固定文案是唯一来源，不得由 prompt 或前端另行改写。低置信度属于正常完成的一轮问答，仍需写入 user 和 assistant 两条记录。

### 2.4 流式错误

开始流式响应后发生的 LLM、数据库或其他异常使用 `error` 事件。此时 HTTP 状态已经固定为 `200`，业务错误通过事件表达：

```text
event: error
data: {"code":50001,"message":"大模型服务暂时不可用，请稍后重试","traceId":"trace-abc-123"}
```

规则：

- 收到 `error` 后流结束，不再发送 `done`。
- `error` 是终止事件；不得在 `error` 前后发送 `id:`、`retry:` 或额外结束标记。
- LLM 不可用使用 `50001`；未知内部错误或落库失败使用 `50000`。
- 不把 LLM 异常伪装成低置信度的固定“无法回答”文案。

客户端错误展示与记录约定：

| 场景 | UI | 服务端记录 |
|---|---|---|
| 用户停止、切换标签或关闭页面（abort） | 标为“已取消”，不弹错误条，不提示重试 | 提交前中断不写；提交成功后未收到 `done` 时，完整一轮已落库且不回滚 |
| 流式 `error` 事件 | 保留已收到的增量文本，显示错误条并允许重试 | 无半轮记录 |
| 流前 HTTP 错误（普通 JSON） | 不生成 assistant 气泡，显示 toast 或错误条 | 无记录 |
| 截断或网络中断 | 按错误处理，提示“回答未完成” | 无记录 |
| 帧格式或 JSON 解析失败 | 显示错误条并记录前端日志 | 无记录 |

### 2.5 落库语义

- 高置信度正常完成或低置信度固定回复都算一轮成功，成对写入 user 与 assistant。
- 两条记录使用同一个 `conversationId`、当前学员 `studentId` 和 `source="teaching"`。
- assistant 记录写入完整回答及 `sources`。
- 提交前参数校验失败、开始流前鉴权失败、流式生成失败、客户端中断或落库失败时，不写入半轮记录；不伪造 assistant 回答。
- 两条记录提交成功后，即使响应在 `done` 送达前因客户端中断而结束，完整一轮也保留，不回滚。
- user 与 assistant 两条记录必须在同一事务中提交，提交成功后才能发送 `done`。

### 2.6 错误

- `40000`：请求体校验失败，返回普通 JSON。
- `40101`：缺少、无效或过期学员 token，返回普通 JSON。
- `40400`：`conversationId` 已被其他学员使用，返回普通 JSON。
- `50002`：解析学员身份时外部课程系统不可用，返回普通 JSON。
- `50001`：流式生成期间 LLM 不可用，返回 SSE `error` 事件。
- `50000`：流式生成期间数据库或未知内部错误，返回 SSE `error` 事件。

## 3. 会话列表

### 3.1 请求

```http
GET /api/v1/teaching/conversations?page=1&pageSize=20
X-Mbz-Token: <学员 token>
```

- `page`：可选，默认 `1`，最小 `1`。
- `pageSize`：可选，默认 `20`，范围 `1–100`。
- 只查询当前学员、`source="teaching"` 的消息。
- 按最后一条消息时间倒序排列。

### 3.2 成功响应

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "conversationId": "9f5f08c6-cc78-4b5f-b821-6d6176619370",
        "title": "为什么 Transformer 需要多头注意力？",
        "lastMessage": "多头注意力可以让模型同时关注不同位置……",
        "messageCount": 6,
        "createdAt": "2026-12-10T12:30:00+00:00",
        "updatedAt": "2026-12-10T12:35:00+00:00"
      }
    ],
    "page": 1,
    "pageSize": 20,
    "total": 1
  },
  "traceId": "trace-abc-123"
}
```

字段约束：

- `title`：该会话最早一条 user 消息，压平空白后最多 60 个字符；超出时末尾加 `…`。
- `lastMessage`：最新一条消息，压平空白后最多 100 个字符；超出时末尾加 `…`。
- `messageCount`：该会话下 teaching 消息总数。
- `total`：当前学员的 teaching 会话总数。

### 3.3 错误

- `40000`：分页参数不合法。
- `40101`：缺少、无效或过期学员 token。
- `50002`：外部课程系统无法解析学员身份。

## 4. 消息列表

### 4.1 请求

```http
GET /api/v1/teaching/conversations/{conversationId}/messages?page=1&pageSize=50
X-Mbz-Token: <学员 token>
```

- `pageSize`：可选，默认 `50`，范围 `1–100`。
- 只返回当前学员、指定 `conversationId`、`source="teaching"` 的消息。
- 消息按 `createdAt` 升序；相同时按 `messageId` 升序。写入方保证同一轮 `assistant.createdAt` 严格晚于 `user.createdAt`：user 行使用请求开始时间，assistant 行使用提交时间。
- 会话不存在或属于其他学员时返回 `40400`。

### 4.2 成功响应

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "conversationId": "9f5f08c6-cc78-4b5f-b821-6d6176619370",
    "items": [
      {
        "messageId": "f4bfc480-99aa-44b5-874f-8dfd63f6b0b5",
        "role": "user",
        "message": "为什么 Transformer 需要多头注意力？",
        "sources": [],
        "createdAt": "2026-12-10T12:30:00+00:00"
      },
      {
        "messageId": "f57b99ce-f8d9-4294-9481-d7ee790341a8",
        "role": "assistant",
        "message": "多头注意力可以让模型同时关注不同位置……",
        "sources": [
          {
            "title": "为什么需要多头注意力",
            "docName": "transformer.md",
            "headingPath": [
              "第五模块：Transformer 热身赛",
              "6. Transformer 训练原理（多头注意力机制）",
              "6.1 为什么需要多头注意力"
            ],
            "chunkId": "f2f5d7b2d6d8c2240c1c04f1c34f8f10",
            "score": 0.87,
            "snippet": "多个注意力头可以从不同表示子空间关注输入信息……",
            "videoId": "2038619012735361025"
          }
        ],
        "createdAt": "2026-12-10T12:30:04+00:00"
      }
    ],
    "page": 1,
    "pageSize": 50,
    "total": 2
  },
  "traceId": "trace-abc-123"
}
```

`role` 只能为 `user` 或 `assistant`。所有消息都必须返回 `sources` 数组。

### 4.3 错误

- `40000`：分页参数或 `conversationId` 不合法。
- `40101`：缺少、无效或过期学员 token。
- `40400`：当前学员下不存在该 teaching 会话。
- `50002`：外部课程系统无法解析学员身份。

## 5. 删除会话

### 5.1 请求

```http
DELETE /api/v1/teaching/conversations/{conversationId}
X-Mbz-Token: <学员 token>
```

无语义请求体。

### 5.2 成功响应

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "conversationId": "9f5f08c6-cc78-4b5f-b821-6d6176619370",
    "deletedMessageCount": 6
  },
  "traceId": "trace-abc-123"
}
```

删除语义：

- 硬删除，不保留回收站。
- 只删除 `studentId + conversationId + source="teaching"` 匹配的记录。
- 不影响其他学员记录，也不影响相同 `conversationId` 下的 `source="sales"` 记录。
- 会话不存在或属于其他学员时统一返回 `40400`，避免泄露资源是否存在。
- 删除在单个事务中完成；重复删除同一会话返回 `40400`。

### 5.3 错误

- `40000`：`conversationId` 格式不合法。
- `40101`：缺少、无效或过期学员 token。
- `40400`：当前学员下不存在该 teaching 会话。
- `50002`：外部课程系统无法解析学员身份。
- `50000`：删除事务失败。

## 6. 需求与实现口径

- 关联需求：FR-008、FR-009、ACC-004、ACC-005。
- 知识库使用 `data/docs/*.md`，不引用防盗链 PDF；溯源定位到 Markdown 标题路径与真实片段。
- 检索达到阈值后才调用 LLM；低置信度必须返回固定文案且不调用 LLM。
- 每轮成功答疑写入 user 与 assistant 两条记录，assistant 带真实 sources。
- SSE 与 `POST /api/v1/sales/chat` 共用 `delta` / `done` / `error` 事件格式；done 的内容字段按模块不同。
- 本契约不新增成功业务错误码，全部使用 `docs/architecture.md` §9 已分配错误码。

## 7. 与组员 2 的对齐结果

已对齐：

1. 事件只使用 `delta`、`done`、`error`；`data` 为单行 JSON；服务端发送 `\n`，客户端兼容 `\r\n`；`done` 或 `error` 后结束，无 `id:`、`retry:`。
2. `done` 的公共字段为 `messageId`、`sources`。营销扩展字段为 `intent`、`subject`、`subjectOptions`、`courses`、`leadCaptured`；teaching 只依赖 `sources`。双方解析器忽略未知字段。
3. 流开始前错误返回普通 JSON，流开始后错误返回 `error` 事件且不再发送 `done`；错误码与架构 §9 一致。
4. 公共聊天组件由组员 2 提供：`views/chat/index.vue`、`views/chat/components/useChatStream.js`、`ChatPanel.vue`、消息气泡和输入框。组员 3 只实现 `views/chat/teaching/`，不得直接修改公共组件；任何一方先改公共组件前必须通知另一方。
5. `useChatStream.js` 是传输层 composable，`ChatPanel.vue` 是纯展示组件，鉴权分支不进入展示组件。接口为：

```js
const { start, abort, streaming } = useChatStream({
  url: "/api/v1/teaching/ask",
  headers: () => ({ "X-Mbz-Token": getToken() }),
  signal: externalSignal,
  onDelta(text) {},
  onDone(data) {},
  onError(error) {},
  onFinally() {},
});

start({ conversationId, question });
```

`headers` 支持对象或函数，每次 `start` 时求值；`signal` 可选；`onError` 参数为 `{kind, status?, code?, message, traceId?}`。SSE 必须使用 `fetch`，不复用 `utils/request/api.js`。`api.js` 的 40101 自动跳登录不作用于 SSE，teaching 页面收到 `code=40101` 后自行跳转登录。
6. `ChatPanel.vue` 的 props 为 `messages`、`loading`、`error`、`placeholder`、`disabled`、`emptyText`；emits 为 `send`、`retry`、`stop`、`source-click`。`messages` 每项包含 `{id, role, text, sources, status?}`，`status` 取 `streaming / done / error / aborted`。
7. 双方共用 `conversation_message`，表结构不变。teaching 所有列表、消息、删除查询都必须带 `source="teaching"`；sales 对应查询带 `source="sales"`。
8. `FakeLLMAdapter.stream()` 按字符回放。组员 2 与组员 3 各自覆盖自己的 SSE 字节切分测试，并共同遵循下方的解析器行为清单。
9. 组长已批准统一 `sources` 结构：公共字段 `title`、`snippet`、`score`；teaching 扩展 `docName`、`headingPath`、`chunkId`、`videoId`。

## 8. 公共 SSE 解析器行为清单

这份清单先随 teaching 契约维护；若要作为独立共享契约长期维护，由组长决定最终文件位置。

1. 按字节读入，使用 `TextDecoder(stream: true)` 解码；中文多字节字符被切开时不得产生乱码。
2. `\r\n`、`\r` 统一为 `\n`；跨两次读取的 CRLF 也必须正确处理。
3. 以 `\n\n` 切帧，不完整帧保留在缓冲区；EOF 时仍有不完整帧则为 `truncated`。
4. `event:`、`data:` 后允许 0 或 1 个空格。
5. 忽略 `:` 注释行、`id:`、`retry:` 和未知字段。
6. 多行 `data:` 按 SSE 规范用 `\n` 连接后再 `JSON.parse`；服务端仍只发送单行 `data`。
7. `done` 或 `error` 到达后立即停止读取并释放 reader。
8. JSON 解析失败产生 `protocol` 错误，不能静默丢弃。
9. 未收到终止事件即 EOF 时产生 `truncated` 错误。
10. 服务端只发送 LF，但客户端解析器不得依赖 LF。

## 9. 冻结门禁

- 组员 3 已确认事件分帧、错误语义、公共组件边界、来源过滤和测试方式。
- 组长已批准 `sources` C1 变更，并已同步 `docs/architecture.md` §5.5 / §8.2。
- 组员 2 已复核并明确同意冻结；3 处编辑性修正已落实。
- 本文件随契约冻结 PR 合入 `main`；冻结后的修改必须走变更申请。
