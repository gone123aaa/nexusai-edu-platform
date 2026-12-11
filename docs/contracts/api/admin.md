# 后台管理端 API 契约（`docs/contracts/api/admin.md`）

> 状态：**已冻结（2026-12-10）**，覆盖第一期 `FR-025 ~ FR-029`。
> 通用约定：所有接口前缀为 `/api/v1/admin`；统一响应包装为 `{code, message, data, traceId}`（D-05）；JSON 字段使用 camelCase（D-24）；所有 id（含外部课程/视频/学员 id）一律按字符串处理（D-26）；时间使用 UTC ISO 8601 字符串。

---

## 1. 鉴权规则（FR-025）

- 除 `POST /api/v1/admin/auth/login` 外，所有 `/api/v1/admin/**` 接口均需在请求头携带管理员 JWT：
  - `Authorization: Bearer <token>`
- 角色权限矩阵：
  - `admin`：全部模块（课程、题目、线索、会话）
  - `teacher`：课程、题目、会话（助教答疑 `source=teaching`）
  - `sales`：线索、会话（营销客服 `source=sales`）
- 错误码约定（取自 `shared/common/exception/codes.py`）：
  - `40100`（HTTP 401）：未登录、JWT 无效或已过期、账号密码错误
  - `40300`（HTTP 403）：当前角色无权访问该接口或数据范围
  - `40000`（HTTP 400）：参数校验失败
  - `40400`（HTTP 404）：目标资源不存在
  - `50002`（HTTP 502）：外部课程系统不可用

---

## 2. 接口明细

### 2.1 管理员登录（FR-025）

- **方法与路径**：`POST /api/v1/admin/auth/login`
- **鉴权**：公开

**请求示例**

```json
{
  "username": "admin",
  "password": "Admin@123456"
}
```

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "expiresIn": 28800,
    "user": {
      "userId": "01945000-0000-7000-8000-000000000001",
      "username": "admin",
      "role": "admin",
      "menus": ["courses", "questions", "leads", "conversations"]
    }
  },
  "traceId": "tr-admin-login-001"
}
```

**可能返回的错误码**：`40000`、`40100`。

---

### 2.2 获取当前管理员信息（FR-025）

- **方法与路径**：`GET /api/v1/admin/auth/me`
- **鉴权**：管理员 JWT（`admin` / `teacher` / `sales`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "userId": "01945000-0000-7000-8000-000000000001",
    "username": "admin",
    "role": "admin",
    "menus": ["courses", "questions", "leads", "conversations"]
  },
  "traceId": "tr-admin-me-001"
}
```

**可能返回的错误码**：`40100`。

---

### 2.3 课程列表（只读，FR-026）

- **方法与路径**：`GET /api/v1/admin/courses`
- **鉴权**：管理员 JWT（`admin` / `teacher`）
- **查询参数**：`keyword`（可选）、`page`（默认 `1`）、`pageSize`（默认 `10`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "courseId": "1947866074820304898",
        "title": "第五模块：Transformer 热身赛",
        "subjectParentId": "1947865000000000001",
        "subjectId": "1947865000000000011",
        "lessonNum": 8,
        "durationSeconds": 5293.016,
        "price": 0.0,
        "cover": "https://www.mbz-edu.cn/cover/transformer.png"
      }
    ],
    "total": 38,
    "page": 1,
    "pageSize": 10
  },
  "traceId": "tr-admin-courses-001"
}
```

**可能返回的错误码**：`40100`、`40300`、`50002`。

> **price 字段类型约定**：`price` 统一为**数字**（如 `0.0`），与外部课程系统原始返回一致（实测返回数字 `0.0`，非字符串），前后端按数字处理，不做两位小数字符串格式化。

---

### 2.4 题目列表（FR-027）

- **方法与路径**：`GET /api/v1/admin/questions`
- **鉴权**：管理员 JWT（`admin` / `teacher`）
- **查询参数**：`videoId`（可选）、`questionType`（可选：`multi_choice` / `short_answer` / `scenario` / `code_fill`）、`status`（可选：`active` / `deprecated`）、`page`（默认 `1`）、`pageSize`（默认 `20`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "questionId": "q-1001",
        "videoId": "1949536597392482306",
        "courseId": "1947866074820304898",
        "questionType": "multi_choice",
        "stem": "关于 Transformer 自注意力机制的说法，正确的有哪些？",
        "origin": "practice",
        "status": "active",
        "createdAt": "2026-12-10T08:30:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "pageSize": 20
  },
  "traceId": "tr-admin-questions-001"
}
```

**可能返回的错误码**：`40000`、`40100`、`40300`。

---

### 2.5 题目详情（FR-027）

- **方法与路径**：`GET /api/v1/admin/questions/{questionId}`
- **鉴权**：管理员 JWT（`admin` / `teacher`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "questionId": "q-1001",
    "videoId": "1949536597392482306",
    "courseId": "1947866074820304898",
    "questionType": "multi_choice",
    "content": {
      "stem": "关于 Transformer 自注意力机制的说法，正确的有哪些？",
      "options": ["选项 A", "选项 B", "选项 C", "选项 D"],
      "scenario": null,
      "code": null,
      "blankCount": null
    },
    "referenceAnswer": [0, 2],
    "explanation": "解析说明...",
    "origin": "practice",
    "status": "active",
    "createdAt": "2026-12-10T08:30:00Z"
  },
  "traceId": "tr-admin-question-detail-001"
}
```

**可能返回的错误码**：`40100`、`40300`、`40400`。

---

### 2.6 题目上下架（FR-027）

- **方法与路径**：`PATCH /api/v1/admin/questions/{questionId}/status`
- **鉴权**：管理员 JWT（`admin` / `teacher`）

**请求示例**

```json
{
  "status": "deprecated"
}
```

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "questionId": "q-1001",
    "status": "deprecated"
  },
  "traceId": "tr-admin-question-status-001"
}
```

**可能返回的错误码**：`40000`、`40100`、`40300`、`40400`。

---

### 2.7 线索列表（FR-028）

- **方法与路径**：`GET /api/v1/admin/leads`
- **鉴权**：管理员 JWT（`admin` / `sales`）
- **查询参数**：`direction`（可选）、`vipReported`（可选：`true`/`false`）、`followStatus`（可选：`new` / `contacted` / `converted` / `invalid`）、`page`（默认 `1`）、`pageSize`（默认 `20`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "leadId": "lead-001",
        "conversationId": "conv-sales-001",
        "contactType": "phone",
        "contactValue": "13800138000",
        "intentDirection": "大模型应用开发岗",
        "remark": "想了解进阶班课表",
        "vipReported": false,
        "followStatus": "new",
        "followNote": "",
        "createdAt": "2026-12-10T09:00:00Z",
        "updatedAt": "2026-12-10T09:00:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "pageSize": 20
  },
  "traceId": "tr-admin-leads-001"
}
```

**可能返回的错误码**：`40000`、`40100`、`40300`。

> **联系方式展示约定（D-32，2026-12-11 修订）**：本接口仅对已鉴权的 `admin` / `sales` 角色开放，为便于销售直接跟进回访，`contactValue` 返回完整联系方式（不再对手机号脱敏）；日志中仍严禁记录完整联系方式。

---

### 2.8 更新线索跟进状态（FR-028）

- **方法与路径**：`PATCH /api/v1/admin/leads/{leadId}/follow`
- **鉴权**：管理员 JWT（`admin` / `sales`）

**请求示例**

```json
{
  "followStatus": "contacted",
  "followNote": "已电话沟通，预约周六试听"
}
```

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "leadId": "lead-001",
    "followStatus": "contacted",
    "followNote": "已电话沟通，预约周六试听",
    "updatedAt": "2026-12-10T10:15:00Z"
  },
  "traceId": "tr-admin-lead-follow-001"
}
```

**可能返回的错误码**：`40000`、`40100`、`40300`、`40400`。

---

### 2.9 会话列表（FR-029）

- **方法与路径**：`GET /api/v1/admin/conversations`
- **鉴权**：管理员 JWT（`admin` / `teacher` / `sales`；其中 `teacher` 仅允许 `source=teaching`，`sales` 仅允许 `source=sales`）
- **查询参数**：`source`（可选：`sales` / `teaching`）、`studentId`（可选）、`startTime`（可选，ISO 8601）、`endTime`（可选，ISO 8601）、`page`（默认 `1`）、`pageSize`（默认 `20`）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "conversationId": "conv-teaching-001",
        "source": "teaching",
        "userId": "1947866000000000001",
        "messageCount": 4,
        "lastMessageAt": "2026-12-10T11:20:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "pageSize": 20
  },
  "traceId": "tr-admin-conversations-001"
}
```

**可能返回的错误码**：`40000`、`40100`、`40300`。

---

### 2.10 会话详情（FR-029）

- **方法与路径**：`GET /api/v1/admin/conversations/{conversationId}`
- **鉴权**：管理员 JWT（`admin` / `teacher` / `sales`；按 `source` 校验权限）

**成功响应示例**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "conversationId": "conv-teaching-001",
    "source": "teaching",
    "userId": "1947866000000000001",
    "messages": [
      {
        "messageId": "msg-001",
        "role": "user",
        "message": "什么是多头注意力机制？",
        "sources": null,
        "createTime": "2026-12-10T11:19:30Z"
      },
      {
        "messageId": "msg-002",
        "role": "assistant",
        "message": "多头注意力机制通过多个并行的注意力头捕获不同子空间的特征……",
        "sources": [
          {
            "title": "Transformer训练原理（多头注意力机制）",
            "snippet": "多头注意力机制通过多个并行的注意力头捕获不同子空间的特征……",
            "score": 0.91,
            "docName": "transformer.md",
            "headingPath": "6. Transformer训练原理(多头注意力机制)",
            "chunkId": "chunk-012",
            "videoId": "1949536597392482306"
          }
        ],
        "createTime": "2026-12-10T11:19:35Z"
      }
    ]
  },
  "traceId": "tr-admin-conversation-detail-001"
}
```

**可能返回的错误码**：`40100`、`40300`、`40400`。

> **sources 字段结构约定（全项目统一）**：后端原样透传 `conversation_message.sources` JSON，不做字段裁剪。公共字段：`title`（必填、非空、≤60 字符）、`snippet`、`score`；营销场景（`source=sales`）扩展 `faqId`；答疑场景（`source=teaching`）扩展 `docName`、`headingPath`、`chunkId`、`videoId`（可选字符串，无关联视频时为 `null`）。前端按公共字段 `title` / `snippet` / `score` 渲染即可。

---

## 3. 与 SRS 的偏离说明

1. **FR-026 课程管理（D-14 / `architecture.md` §5.7）**：后台没有学员 token，无法调用外部视频接口读取视频内容和进度，因此第一期课程管理只通过外部 `getFrontCourseList` 只读展示课程级别列表，不提供章节/视频编辑写入。
2. **FR-028 线索列表字段**：使用 `lead` 表字段 `contactType`、`contactValue`、`intentDirection`、`vipReported`、`followStatus`、`followNote`，手机号经 `shared` 提供的 `mask_phone` 脱敏返回。
