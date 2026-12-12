# 自主练习 / 章节考试 API 契约（practice.md）

> 状态：**组员 1 已定稿（2026-12-10），待组长审核后冻结**。冻结后只有组长能修改（docs/contracts/README.md）。
> 路由前缀：`/api/v1/practice`（`contexts/self_practice/interface/routes.py` 已预注册）。
> 鉴权：除 `GET /health` 外，本模块 6 个接口均需请求头 `X-Mbz-Token`；后端经 `current_student` 解析学员身份，请求体**不传** `studentId`（D-07）。
> 通用响应：`{code, message, data, traceId}`，成功 `code = 0`（D-05）；错误码只用 `docs/architecture.md` §9 组长分配的值。
> 命名：JSON 字段 camelCase，Python 内部 snake_case，Pydantic `alias_generator=to_camel` + `populate_by_name=True`（D-24）。所有 id 均为字符串（D-26）。时间统一 UTC，接口返回带时区 ISO 8601（D-24）。

## 通用数据结构

### 题目对象（前端格式，`to_frontend_question` 产出，不含答案）

```json
{
  "questionId": "q-9f3c1a7b",
  "videoId": "1949536597392482306",
  "type": "indefinite",
  "stem": "关于 Transformer 的 Encoder 层，下列说法正确的是？",
  "options": ["自注意力层后接前馈网络", "仅包含循环结构", "使用残差连接", "位置编码可缺省"],
  "scenario": null,
  "code": null
}
```

- `type` 取值：`indefinite` / `essay` / `scenario` / `code`（D-13 前端枚举）。
- `indefinite`：`options` 固定 4 项；`scenario`/`code` 为 `null`。
- `essay`：`options` 为 `[]`；`scenario`/`code` 为 `null`。
- `scenario`：`options` 为 `[]`；`scenario` 为非空场景文本。
- `code`：`options` 为 `[]`；`code` 为含 `___(N)___` 挖空的代码文本。
- 发起练习/考试时**不返回** `referenceAnswer` / `explanation`；仅在提交结果与回顾详情中返回。

### 结果条目（提交判分 / 回顾）

```json
{
  "questionId": "q-9f3c1a7b",
  "type": "indefinite",
  "stem": "关于 Transformer 的 Encoder 层，下列说法正确的是？",
  "options": ["自注意力层后接前馈网络", "仅包含循环结构", "使用残差连接", "位置编码可缺省"],
  "scenario": null,
  "code": null,
  "answer": [0, 2],
  "status": "graded",
  "isCorrect": true,
  "score": 1.0,
  "fullScore": 1.0,
  "feedback": "正确。Encoder 层由自注意力与前馈网络组成，并含残差连接。",
  "referenceAnswer": [0, 2],
  "explanation": "自注意力 + 前馈 + 残差是标准 Encoder 结构。"
}
```

- `status`：`graded` / `pending_review`。`pending_review` 时 `isCorrect` / `score` 为 `null`，`feedback` 为「待人工复核」，不得写成 `isCorrect = false`（ACC-013）。
- `answer` 形态：`indefinite` 为整数下标数组；`code` 为字符串数组（逐空答案）；`essay`/`scenario` 为字符串。

---

## 1. GET /api/v1/practice/available-videos

**作用**：列出某课程下当前学员**已学完**的视频（含标题、时长）。前端据此勾选练习视频。

**请求**：Query 参数

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `courseId` | string | 是 | 外部课程 id，按字符串处理 |

```
GET /api/v1/practice/available-videos?courseId=1947866074820304898
X-Mbz-Token: <学员外部 token>
```

**成功响应 200**：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "b7d2e4a1904c",
  "data": {
    "courseTitle": "第五模块：Transformer 热身赛",
    "videos": [
      {
        "videoId": "1949536597392482306",
        "title": "seq2seq模型架构",
        "sort": 1,
        "durationSeconds": 431.019,
        "completed": true
      }
    ]
  }
}
```

- `durationSeconds` 单位秒、带小数，前端展示时换算为分钟（D-19）。
- 「已学完」用 `progress >= get_settings().video_completed_progress_threshold` 判定（默认 `80.0`，按 `0–100` 百分制刻度，**不硬编码**；已于 2026-12-11 经 T1 实测确认，看完实测为 `89.0–99.0`）。
- 前端展示的时长是秒，前端勾选后即时计算累计时长并拦截（2700–7200 秒，即 45–120 分钟）；后端在 start 时再校验一次（D-08）。

**错误码**：`40000`（缺 courseId）、`40101`（缺/过期 token）、`40300`（未购该课程）、`50002`（外部系统不可用）。

---

## 2. POST /api/v1/practice/start

**作用**：发起自主练习。前置步骤与校验顺序固定：**每日限额 → 已购校验 → 过滤已学完视频 → 时长范围 → 读取视频内容 → 出题**（D-08）。其中「过滤已学完视频」指后端对每个 `videoId` 校验 `progress >= get_settings().video_completed_progress_threshold`（默认 `80.0`，`0–100` 百分制），未学完的视频不纳入出题；被拒请求不占用每日次数、不调用 LLM。按需求 9.1.3 / FR-017，**每次发起练习均重新生成题目，不复用历史题**。

**请求**：

```json
{
  "courseId": "1947866074820304898",
  "videoIds": [
    "1949536597392482306",
    "1949536597392482307"
  ]
}
```

- `videoIds`：字符串数组，至少 1 项，不多于该课程视频数；后端按 `courseDocument` 非空过滤（ACC-011）。
- 前端**不上传**任何课程内容（D-06 / D-19），后端用 `X-Mbz-Token` 调 mbz 视频接口读取 `course_document` / `duration` / `progress`。

**成功响应 200**：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "c81f0a2d55e7",
  "data": {
    "practiceId": "3f9a2c10-7b4e-11f0-9a31-0242ac130003",
    "sessionType": "practice",
    "totalDurationSeconds": 3115.6,
    "questions": [
      {
        "questionId": "q-9f3c1a7b",
        "videoId": "1949536597392482306",
        "type": "indefinite",
        "stem": "关于 Transformer 的 Encoder 层，下列说法正确的是？",
        "options": ["自注意力层后接前馈网络", "仅包含循环结构", "使用残差连接", "位置编码可缺省"],
        "scenario": null,
        "code": null
      },
      {
        "questionId": "q-5d1e8c02",
        "videoId": "1949536597392482306",
        "type": "code",
        "stem": "补全下方实现多头注意力的 Python 代码",
        "options": [],
        "scenario": null,
        "code": "def multi_head(___(1)___, heads):\n    return ___(2)___"
      }
    ],
    "warnings": [
      "视频《Transformer训练原理(目标)》的 courseDocument 为空，已跳过，请教研补录"
    ]
  }
}
```

- `questions` 按视频分组、组内打乱；**全部为本次新生成题，不混入历史复用题**（需求 9.1.3，D-09 复用策略已废弃）。
- `warnings`：非致命提示（内容缺失、个别视频出题失败），题目照常返回（ACC-011 / ACC-012）。
- 题量：按合并后清洗字数映射基础题量，场景固定 1 道，代码填空约占总量 30%（向下取整、至少 1，从不定项扣）（D-10 / D-11）。规则唯一定义在 `exam_paper_generation/domain/counting_rules.py`。

**错误码**：

| code | HTTP | 场景 |
|---|---|---|
| `40000` | 400 | 参数缺失 / 格式错误（如 `videoIds` 为空） |
| `40010` | 400 | 累计时长不在 45–120 分钟（`data` 含 `selectedMinutes`、`lowerMinutes`、`upperMinutes`、`diffMinutes`） |
| `40011` | 400 | 所选视频全部缺少 `courseDocument`（ACC-011） |
| `40101` | 401 | 缺/过期 token |
| `40300` | 403 | 未购该课程 |
| `42900` | 429 | 今日练习已发起 2 次（ACC-017） |
| `50001` | 503 | LLM 不可用 |
| `50002` | 502 | 外部课程系统不可用 |

**40010 的 `data` 示例**：

```json
{ "selectedMinutes": 30.5, "lowerMinutes": 45, "upperMinutes": 120, "diffMinutes": 14.5 }
```

---

## 3. POST /api/v1/practice/chapter-exam

**作用**：发起章节考试。校验顺序固定：**每日限额 → 已购校验 → 读取课程全部视频 `summary` → 过滤空摘要 → 取本课程历史题干 → 固定 20/5/1/1 重新出题（不复用、去重复）→ 落库 `session_type = chapter_exam`**（D-08 / D-09 / D-10 / D-12）。先查每日限额，被拒请求不占用次数、不调用 LLM；考试每次重新出题，不复用历史题（D-09）。为缓解同素材多次出题趋同，取本课程最近 50 道题的题干注入出题 prompt 作负向去重约束（要求换考点/问法、选项重写）；历史题干查询失败非致命，退回无约束出题。

**请求**：

```json
{
  "courseId": "1947866074820304898",
  "chapterId": "1949536597392482305"
}
```

- `chapterId` 可选（D-12：考试按课程聚合，`chapterId` 仅作视频属性照实保存）。

**成功响应 200**：结构与 `/start` 相同，`data.sessionType = "chapter_exam"`；`questions` 共 27 道（20 不定项 + 5 论述 + 1 代码填空 + 1 场景分析），不分组、不复用。下面给出完整 data 骨架（4 种题型各列一项代表，其余题目结构相同、按固定题量补齐）：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "a41c6e9302bd",
  "data": {
    "practiceId": "8b1e4d20-7b4e-11f0-9a31-0242ac130003",
    "sessionType": "chapter_exam",
    "totalDurationSeconds": 0,
    "questions": [
      {
        "questionId": "q-exam-01",
        "videoId": null,
        "type": "indefinite",
        "stem": "关于 Transformer 的 Encoder 层，下列说法正确的是？",
        "options": ["自注意力层后接前馈网络", "仅包含循环结构", "使用残差连接", "位置编码可缺省"],
        "scenario": null,
        "code": null
      },
      {
        "questionId": "q-exam-21",
        "videoId": null,
        "type": "essay",
        "stem": "简述自注意力机制的计算过程。",
        "options": [],
        "scenario": null,
        "code": null
      },
      {
        "questionId": "q-exam-26",
        "videoId": null,
        "type": "code",
        "stem": "补全下方实现多头注意力的 Python 代码",
        "options": [],
        "scenario": null,
        "code": "def multi_head(___(1)___, heads):\n    return ___(2)___"
      },
      {
        "questionId": "q-exam-27",
        "videoId": null,
        "type": "scenario",
        "stem": "作为算法工程师，如何为长文本场景选择注意力实现？",
        "options": [],
        "scenario": "角色：算法工程师；目标：为长文本选择合适注意力实现；约束：显存有限。",
        "code": null
      }
    ],
    "warnings": []
  }
}
```

- 章节考试按课程聚合摘要出题，题目不绑定单个视频，故 `videoId = null`；`totalDurationSeconds = 0`（考试不按时长校验，无时长概念）。
- `questions` 实际返回 27 道：上方 4 项为各题型代表；完整结果为 20 道 `indefinite` + 5 道 `essay` + 1 道 `code` + 1 道 `scenario`。

**错误码**：`40000`、`40012`（课程全部视频摘要为空，提示「该课程暂无可考内容」，FR-036）、`40101`、`40300`、`42900`（今日考试已发起 1 次）、`50001`、`50002`。

---

## 4. POST /api/v1/practice/submit

**作用**：提交作答并判分。校验会话属于当前学员且未提交 → 逐题 `GradingPort.grade` → 汇总 → 一次事务写入全部作答并标记已提交。

**请求**：

```json
{
  "practiceId": "3f9a2c10-7b4e-11f0-9a31-0242ac130003",
  "answers": [
    { "questionId": "q-9f3c1a7b", "answer": [0, 2] },
    { "questionId": "q-5d1e8c02", "answer": ["num_heads", "x.view(...)"] },
    { "questionId": "q-77ab120c", "answer": "自注意力通过计算 Query 与 Key 的相似度分配权重……" }
  ]
}
```

- `answers` 必须覆盖本次会话全部题目（缺题按 `40000` 拒绝），不得重复 `questionId`。
- `answer` 形态见「通用数据结构 → 结果条目」。

**成功响应 200**：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "d92b4c73ee18",
  "data": {
    "practiceId": "3f9a2c10-7b4e-11f0-9a31-0242ac130003",
    "totalScore": 24.0,
    "fullScore": 26.0,
    "pendingReviewCount": 1,
    "results": [
      {
        "questionId": "q-9f3c1a7b",
        "type": "indefinite",
        "stem": "关于 Transformer 的 Encoder 层，下列说法正确的是？",
        "options": ["自注意力层后接前馈网络", "仅包含循环结构", "使用残差连接", "位置编码可缺省"],
        "scenario": null,
        "code": null,
        "answer": [0, 2],
        "status": "graded",
        "isCorrect": true,
        "score": 1.0,
        "fullScore": 1.0,
        "feedback": "正确。",
        "referenceAnswer": [0, 2],
        "explanation": "自注意力 + 前馈 + 残差是标准 Encoder 结构。"
      },
      {
        "questionId": "q-5d1e8c02",
        "type": "code",
        "stem": "补全下方实现多头注意力的 Python 代码",
        "options": [],
        "scenario": null,
        "code": "def multi_head(___(1)___, heads):\n    return ___(2)___",
        "answer": ["num_heads", "x.view(...)"],
        "status": "graded",
        "isCorrect": false,
        "score": 0.5,
        "fullScore": 1.0,
        "feedback": "第 2 空不匹配，请检查 reshape 的写法。",
        "referenceAnswer": ["num_heads", "x.view(b, h, d, -1).transpose(1, 2)"],
        "explanation": "多头注意力需先把通道拆成多个头再转置。"
      },
      {
        "questionId": "q-77ab120c",
        "type": "essay",
        "stem": "简述自注意力的计算过程。",
        "options": [],
        "scenario": null,
        "code": null,
        "answer": "自注意力通过计算 Query 与 Key 的相似度分配权重……",
        "status": "pending_review",
        "isCorrect": null,
        "score": null,
        "fullScore": 1.0,
        "feedback": "待人工复核",
        "referenceAnswer": "要点：计算 QK^T / sqrt(d)、softmax 得权重、加权求和 V。",
        "explanation": ""
      }
    ]
  }
}
```

- 计分口径见 `docs/contracts/ports.md` §4.3：**自主练习为百分制**（满分 100），按字数档位给各题型单题满分：`<1500 字` 选择/代码 4、论述 10、场景 30；`1500–4000 字` 选择/代码 4、论述 8、场景 20；`>4000 字` 选择/代码 3、论述 6、场景 25。**章节考试为固定分值百分制**（满分 100）：不定项 2、论述 4、代码填空 20、场景分析 20（题量固定 20/5/1/1，合计 100）。批改适配器给 0–1 比例，服务端按权重换算为绝对分。代码填空按答对空数比例（2 位小数）；主观题 LLM 给 0–1 分；`pending_review` 题不计入 `totalScore`/`fullScore`，单列 `pendingReviewCount`。
- 某题批改异常标记 `pending_review`，不阻塞其他题（ACC-013）。**LLM 不可用时统一降级**：`grade()` 内部捕获 `LLMUnavailableError`，涉及的主观题按 `pending_review`（`is_correct=None`、`score=None`、`feedback="待人工复核"`）返回，**不返回 `50001`、不中断其他题**（architecture.md §5.3 / ports.md §4.4 / ACC-013）。客观题仍确定性判分，不受 LLM 影响。
- 因此 `/submit` 的成功响应中可能出现全部主观题 `pending_review` 的情况；`pendingReviewCount` 据实累计，不计入 `totalScore`/`fullScore`。

**错误码**：`40000`（答案缺失/重复/格式错）、`40101`、`40300`（会话不属于当前学员）、`40400`（practiceId 不存在）、`40900`（重复提交）。注：`/submit` 不再返回 `50001`——LLM 不可用时按上条降级为 `pending_review`；`50001` 仅出现在出题类接口（`/start`、`/chapter-exam`）。

---

## 5. GET /api/v1/practice/history

**作用**：练习 / 考试记录列表。仅已提交、按 `startedAt` 倒序。

**请求**：Query 参数 `sessionType`（可选）：`practice` / `chapter_exam`，缺省返回全部（D-06）。

```
GET /api/v1/practice/history?sessionType=chapter_exam
```

**成功响应 200**：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "e1a7c302946b",
  "data": {
    "sessions": [
      {
        "practiceId": "7c2e9b40-8f5d-11f0-a3c7-0242ac130003",
        "sessionType": "chapter_exam",
        "courseTitle": "第五模块：Transformer 热身赛",
        "startedAt": "2026-12-10T10:15:00Z",
        "submittedAt": "2026-12-10T10:52:00Z",
        "totalScore": 24.0,
        "fullScore": 26.0,
        "status": "submitted"
      }
    ]
  }
}
```

**错误码**：`40000`（`sessionType` 非法枚举）、`40101`。

---

## 6. GET /api/v1/practice/{practiceId}

**作用**：单次练习或考试回顾详情（作答、答案、解析、AI 点评）。

**请求**：Path 参数 `practiceId`（字符串）。

```
GET /api/v1/practice/3f9a2c10-7b4e-11f0-9a31-0242ac130003
```

**成功响应 200**：结构与 `/submit` 的 `data` 一致，另加会话级字段：

```json
{
  "code": 0,
  "message": "success",
  "traceId": "f03c8d119a42",
  "data": {
    "practiceId": "3f9a2c10-7b4e-11f0-9a31-0242ac130003",
    "sessionType": "practice",
    "courseTitle": "第五模块：Transformer 热身赛",
    "status": "submitted",
    "startedAt": "2026-12-10T09:00:00Z",
    "submittedAt": "2026-12-10T09:24:00Z",
    "totalScore": 24.0,
    "fullScore": 26.0,
    "pendingReviewCount": 1,
    "results": []
  }
}
```

- `results` 数组元素同 §4 结果条目（含 `answer` / `isCorrect` / `score` / `feedback` / `referenceAnswer` / `explanation`）。
- 仅可查看当前学员自己的会话；未提交（`in_progress`）的会话返回 `40400`。

**错误码**：`40101`、`40300`（访问他人会话）、`40400`（不存在或未提交）。

---

## 与 SRS 的偏离说明

| 项 | SRS 原述 | 本契约口径 | 依据 |
|---|---|---|---|
| 出题内容来源 | FR-012 / ACC-007：前端提交 `courseDocument` | 前端只传 `courseId` + `videoIds`，后端用 token 读视频内容 | D-06 / D-19，防前端篡改 |
| 时长校验 | FR-011：后端不校验 | 前端即时拦截 + 后端 `domain` 再校验一次 | D-08 |
| 代码填空 | FR-015 / FR-037：仅上下文含 ≥15 行代码块时出 1 道、确定性挖空 | LLM 依据知识点生成，不要求原文含代码块；练习约占总量 30%、考试固定 1 道 | D-11 |
| 出题策略 | FR-017：每次重新生成、不复用 | 自主练习与章节考试均每次全量重新出题、不复用历史题；考试另取历史题干注入 prompt 作去重复约束 | D-09 / 需求 9.1.3 |
| 题量映射 | FR-014：仅不定项 + 论述 | 增加场景固定 1；代码填空从不定项扣减 | D-10 / D-11 |
| 学员身份 | FR-037 输入含 `studentId` | 由 `current_student` 从 token 解析，不传 `studentId` | D-07 |
| 章节考试依据 | FR-037：前端传 summary | 后端读课程全部视频 `summary`，前端不传 | D-19 |
| 最近活跃时间 | FR-022：取最近完成视频与最近作答的较晚者 | 仅取最近作答时间（属学情模块，本模块仅提供作答数据） | D-31 |
