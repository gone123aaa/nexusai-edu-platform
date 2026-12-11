# 架构设计（architecture.md）

> 由 AI 起草、组长审核（决策 D-25）。本文回答「怎么做」：目录、分层、端口、表结构、外部对接、接口总览和部署形态。
> 「做什么」以 SRS 和规划为准，冲突裁决以 `docs/decisions.md` 为准。本文与 decisions 不一致时，以 decisions 为准，并请报告组长修正本文。
> 状态：**初稿（2026-12-10）**。端口签名和表结构是 Day 1 冻结契约的起点：模块负责人可以在 `docs/contracts/` 中细化字段，但改变签名或表结构要走变更申请。

## 1. 系统全景

```mermaid
flowchart LR
    subgraph Browser["浏览器"]
        Portal["门户 SPA（index.html）<br/>首页 / 课程 / 我的课程 / 个人中心<br/>对话 / 练习 / 考试 / 学情"]
        Admin["管理端 SPA（admin.html）"]
    end
    subgraph Backend["本项目后端（FastAPI 模块化单体，:8008）"]
        API["api/ 路由聚合"]
        Sales["sales_assistant"]
        Teaching["teaching_assistant"]
        Practice["self_practice"]
        Gen["exam_paper_generation"]
        Grade["exam_grading"]
        Analytics["learning_analytics"]
        AdminCtx["admin_console"]
        Shared["shared/（LLM、DB、记忆、嵌入、mbz 客户端、响应、日志）"]
    end
    MBZ["mbz-edu.cn<br/>登录 / 会员 / 课程 / 视频"]
    LLM["DeepSeek"]
    Milvus["Milvus Lite<br/>sales_faq / teaching_assistant_chunks"]
    DB[("SQLite（开发）<br/>MySQL 8（上线）")]

    Portal -- "登录、课程列表（mbz.js）" --> MBZ
    Portal -- "/api/v1/**（api.js / SSE）<br/>X-Mbz-Token" --> API
    Admin -- "/api/v1/admin/**（JWT）" --> API
    API --> Sales & Teaching & Practice & Analytics & AdminCtx
    Practice -. "端口" .-> Gen & Grade
    Sales & Teaching & Practice & Analytics & AdminCtx & Gen & Grade --> Shared
    Shared --> MBZ & LLM & Milvus & DB
```

要点：

- 学员登录、已购课程列表由前端直接调用 mbz-edu.cn（D-07）。视频内容、学习进度、学员身份由**后端**用学员 token 读取（D-07、D-19、D-30）。
- 营销对话面向游客，不需要 token；其余学员接口都需要 `X-Mbz-Token`。
- 管理端使用本项目自己的 JWT，与学员账号无关（D-14）。

## 2. 目录结构

```text
mbz/
├── api/                                  # 组长
│   ├── main.py                           # create_app()：中间件、异常处理、挂载路由；import 时不连网不建库
│   ├── handlers.py                       # AppException → {code,message,data,traceId}；未知异常 → 50000，不暴露堆栈
│   └── routes/
│       ├── __init__.py                   # Day 1 一次性注册全部上下文 router，之后基本不改
│       └── health.py                     # GET /health
├── shared/                               # 组长（models 下业务表文件除外）
│   ├── common/
│   │   ├── exception/codes.py            # ErrorCode 枚举（§9）
│   │   ├── exception/base.py             # AppException 及子类
│   │   └── util/                         # string_util / json_util / date_util
│   └── infrastructure/
│       ├── config.py                     # Settings + get_settings()（§10）
│       ├── llm/                          # port.py（LLMPort）/ fake.py / deepseek.py / factory.py
│       ├── db/
│       │   ├── base.py                   # Base、utcnow()、china_today_start_utc()
│       │   ├── session.py                # get_session()，SQLite/MySQL 按 URL 切换
│       │   └── models/                   # __init__.py（组长）+ practice.py / sales.py / teaching.py / analytics.py / admin.py
│       ├── memory/                       # port.py（MemoryPort）/ in_memory.py（TTL）
│       ├── embeddings.py                 # get_embeddings()：fake / dashscope / bge_m3，进程内单例
│       ├── external/
│       │   ├── mbz_client.py             # mbz-edu.cn 纯技术 HTTP 客户端（D-30）
│       │   └── mbz_identity.py           # 依赖项 current_student：token → studentId（带 TTL 缓存）
│       ├── web/response.py               # ApiResponse、ok()
│       ├── web/sse.py                    # SSE 事件编码工具（§8.2）
│       ├── observability/                # logging.py（structlog）、tracing.py（traceId 中间件）
│       └── tool_registry/                # 预留
├── contexts/
│   ├── self_practice/                    # 组员 1，四层
│   ├── exam_paper_generation/            # 组员 1，domain + infrastructure
│   ├── exam_grading/                     # 组员 1，domain + infrastructure
│   ├── sales_assistant/                  # 组员 2，四层
│   ├── teaching_assistant/               # 组员 3，四层
│   ├── learning_analytics/               # 组员 4，四层
│   └── admin_console/                    # 组员 5，四层
├── data/
│   ├── docs/transformer.md               # 答疑课件（组员 3，D-28）
│   ├── faq/faq.md                        # 营销 FAQ（组员 2，D-28）
│   └── seed/                             # subjects.json（组员 2）、admin_users.json（组长）
├── scripts/                              # check.ps1（组长）、<模块>_*.py 离线任务（各模块）
├── eval/                                 # datasets/<ctx>/、runners/、baselines/（入库）、results/（不入库）
├── tests/<ctx>/unit|integration/、tests/shared/、tests/api/
├── frontend/                             # §11
└── docs/
```

每个四层上下文内部的约定：

```text
contexts/<ctx>/
├── interface/      routes.py（router = APIRouter(prefix="/api/v1/<模块>")）、schemas.py（camelCase 别名）、dependencies.py（装配点）
├── application/    services.py（用例编排，一个用例一个方法）
├── domain/         models.py（领域对象，dataclass）、rules.py（纯函数）、ports.py（Protocol）
└── infrastructure/ repositories.py、adapters.py（外部系统 / LLM / 向量库）、prompts/（提示词文本）
```

文件名是建议，不必一次建全；只在需要时创建（AGENTS.md §6）。

## 3. 分层与依赖规则

### 3.1 规则

1. 四层内部：`interface → application → domain`；`infrastructure → domain`（实现端口）。application 只依赖 domain 中的端口，不导入 infrastructure；具体实现由 `interface/dependencies.py` 注入（D-23）。
2. domain 不导入 FastAPI、SQLAlchemy、LLM SDK、pymilvus、httpx 等外部库，只用标准库和本上下文的 domain。
3. `shared` 不导入 `contexts` 和 `api`。
4. 叶子上下文（sales / teaching / analytics / self_practice / admin_console）互不导入。
5. 生产者（exam_paper_generation / exam_grading）只依赖 `shared` 和 `self_practice.domain.ports`。
6. 唯一例外：`self_practice/interface/dependencies.py` 可以导入两个生产者的 infrastructure 适配器（D-23）。
7. `api/` 只导入各上下文的 `interface` 和 `shared`。

### 3.2 import-linter 契约（写入 `pyproject.toml`，组长维护）

```toml
[tool.importlinter]
root_packages = ["api", "shared", "contexts"]
include_external_packages = true

[[tool.importlinter.contracts]]
name = "shared 不依赖 contexts 和 api"
type = "forbidden"
source_modules = ["shared"]
forbidden_modules = ["contexts", "api"]

[[tool.importlinter.contracts]]
name = "叶子上下文互相独立"
type = "independence"
modules = [
    "contexts.sales_assistant", "contexts.teaching_assistant", "contexts.learning_analytics",
    "contexts.self_practice", "contexts.admin_console",
]

[[tool.importlinter.contracts]]
name = "四层依赖方向"
type = "layers"
layers = ["interface", "application | infrastructure", "domain"]
containers = [
    "contexts.sales_assistant", "contexts.teaching_assistant", "contexts.learning_analytics",
    "contexts.self_practice", "contexts.admin_console",
]

[[tool.importlinter.contracts]]
name = "生产者只依赖 shared 和 self_practice.domain.ports"
type = "forbidden"
source_modules = ["contexts.exam_paper_generation", "contexts.exam_grading"]
forbidden_modules = [
    "api", "contexts.sales_assistant", "contexts.teaching_assistant", "contexts.learning_analytics",
    "contexts.admin_console", "contexts.self_practice.application",
    "contexts.self_practice.interface", "contexts.self_practice.infrastructure",
]

[[tool.importlinter.contracts]]
name = "生产者内部二层依赖方向"
type = "layers"
layers = ["infrastructure", "domain"]
containers = ["contexts.exam_paper_generation", "contexts.exam_grading"]

[[tool.importlinter.contracts]]
name = "self_practice 的 domain/application/infrastructure 不依赖生产者"
type = "forbidden"
source_modules = [
    "contexts.self_practice.domain",
    "contexts.self_practice.application",
    "contexts.self_practice.infrastructure",
]
forbidden_modules = ["contexts.exam_paper_generation", "contexts.exam_grading"]

[[tool.importlinter.contracts]]
name = "其他叶子上下文不依赖生产者"
type = "forbidden"
source_modules = [
    "contexts.sales_assistant", "contexts.teaching_assistant",
    "contexts.learning_analytics", "contexts.admin_console",
]
forbidden_modules = ["contexts.exam_paper_generation", "contexts.exam_grading"]

[[tool.importlinter.contracts]]
name = "domain 不依赖框架和外部 SDK"
type = "forbidden"
source_modules = [
    "contexts.sales_assistant.domain", "contexts.teaching_assistant.domain",
    "contexts.learning_analytics.domain", "contexts.self_practice.domain",
    "contexts.admin_console.domain", "contexts.exam_paper_generation.domain",
    "contexts.exam_grading.domain",
]
forbidden_modules = ["fastapi", "sqlalchemy", "langchain_openai", "pymilvus", "httpx"]

[[tool.importlinter.contracts]]
name = "api 只依赖各上下文的 interface"
type = "forbidden"
source_modules = ["api"]
forbidden_modules = [
    "contexts.sales_assistant.application", "contexts.sales_assistant.domain", "contexts.sales_assistant.infrastructure",
    "contexts.teaching_assistant.application", "contexts.teaching_assistant.domain", "contexts.teaching_assistant.infrastructure",
    "contexts.learning_analytics.application", "contexts.learning_analytics.domain", "contexts.learning_analytics.infrastructure",
    "contexts.self_practice.application", "contexts.self_practice.domain", "contexts.self_practice.infrastructure",
    "contexts.admin_console.application", "contexts.admin_console.domain", "contexts.admin_console.infrastructure",
    "contexts.exam_paper_generation", "contexts.exam_grading",
]
```

说明：

- 「四层依赖方向」中 `application | infrastructure` 表示两者同层、互不导入；interface 可以导入二者（装配点需要）。`|` 写法需要 import-linter 2.x，组长在 `requirements.txt` 中锁定版本。
- 「domain 不依赖框架」要求 domain 用到的外部类型都通过端口隔离；Pydantic 只在 interface（schema）和 infrastructure（LLM 输出校验）中使用。
- 契约要求上面列出的包已经存在，所以组长 Day 1 先建好全部上下文的空包（含四层的 `__init__.py`），再启用契约。

## 4. shared 公共能力

| 模块 | 对外提供 | 说明 |
|---|---|---|
| `llm/port.py` | `LLMPort`：`chat(messages, *, temperature=None, response_format=None) -> LLMResult`；`stream(messages, ...) -> Iterator[str]` | `LLMResult` 含 `content`、`prompt_tokens`、`completion_tokens`。LLM 不可用时抛 `LLMUnavailableError` |
| `llm/fake.py` | `FakeLLMAdapter(responses: list[str])` | 按序返回预设内容；`stream` 按字符回放；记录收到的 messages 供测试断言 |
| `llm/factory.py` | `get_llm(settings) -> LLMPort` | `LLM_PROVIDER=fake/deepseek` |
| `memory/` | `MemoryPort`：`set(key, value, ttl_seconds)`、`get(key)`、`delete(key)` | 进程内实现，用于营销多轮状态、身份缓存 |
| `embeddings.py` | `get_embeddings(settings) -> EmbeddingsPort`：`embed_documents(texts)`、`embed_query(text)` | `fake` 是确定性向量，默认值；真实模型延迟加载、进程内单例（D-18） |
| `db/base.py` | `Base`、`utcnow()`、`china_today_start_utc()` | 每日限额的日期边界统一用后者（D-24） |
| `db/session.py` | `get_session()`（FastAPI 依赖）、`init_db()` | 开发期 `create_all`（D-16） |
| `external/mbz_client.py` | `MbzClient`：`post(path, body, token=None)`、`get(path, token=None)`，返回 `data` 部分 | 判断 `20000`；`20081` 抛 `MbzTokenExpiredError`；网络或超时抛 `MbzUnavailableError`；递归把 ≥ 16 位的整数转成字符串（D-26）；不记录 token 和响应正文 |
| `external/mbz_identity.py` | FastAPI 依赖 `current_student(x_mbz_token: Header) -> StudentIdentity(student_id, nickname, is_vip)` | 调 `getMemberInfo`，只保留 3 个字段（D-27）；按 token 摘要缓存 `MBZ_IDENTITY_CACHE_SECONDS`；缺 token → 40101 |
| `web/response.py` | `ok(data=None, message="success")` | 返回 `{code:0, message, data, traceId}` |
| `web/sse.py` | `sse_event(event: str, data: dict) -> str` | 统一 SSE 编码（§8.2），中文按 UTF-8 输出 |
| `observability/` | `get_logger(name)`、`TraceIdMiddleware` | 响应头回写 `X-Trace-Id`；日志字段脱敏 |

`shared` 的准入标准（SRS §6.5.3）：无业务语义、多方真实使用、接口稳定。`StudentIdentity` 只表示「当前登录的外部会员」，属于认证横切能力，不含学习业务概念。

## 5. 各上下文设计

### 5.1 self_practice（组员 1）—— 练习 / 考试编排者

**职责**：可选视频、时长校验、每日限额、题目复用与出题编排、判分汇总、落库、历史回顾、题型格式转换。端口契约 `QuestionGenerationPort` / `GradingPort` 及共享类型的所有者。

**领域对象与端口（`domain/ports.py`，Day 1 冻结）**：

```python
from shared.common.constants.question_types import (   # 唯一来源在 shared（D-13），此处可 re-export
    FRONTEND_QUESTION_TYPE as FRONTEND_TYPE,
    QuestionType,
)

@dataclass(frozen=True)
class QuestionCounts:
    multi_choice: int; short_answer: int; scenario: int; code_fill: int

@dataclass(frozen=True)
class VideoContent:
    video_id: str; course_id: str; chapter_id: str; title: str; sort: int
    duration_seconds: float; course_document: str; summary: str; progress: float

@dataclass(frozen=True)
class Question:
    question_id: str | None          # 新生成时为 None，入库后赋值
    video_id: str | None             # 章节考试题可为 None
    type: QuestionType
    stem: str
    options: list[str]               # 仅不定项，固定 4 个
    scenario: str | None             # 仅场景分析
    code: str | None                 # 仅代码填空，含 ___(N)___
    reference_answer: list[int] | list[str] | str   # 不定项=正确下标；代码填空=逐空答案；主观题=要点文本
    explanation: str

class GradeStatus(StrEnum):
    GRADED = "graded"; PENDING_REVIEW = "pending_review"     # 批改异常 ≠ 判错（ACC-013）

@dataclass(frozen=True)
class GradeResult:
    question_id: str; status: GradeStatus
    is_correct: bool | None; score: float | None; full_score: float; feedback: str

class QuestionGenerationPort(Protocol):              # 由 exam_paper_generation 实现
    def plan_counts(self, content_chars: int) -> QuestionCounts: ...
    def generate_by_video(self, video: VideoContent, counts: QuestionCounts) -> list[Question]: ...
    def generate_from_document(self, document: str, counts: QuestionCounts) -> list[Question]: ...
    def generate_chapter_exam(self, videos: list[VideoContent]) -> list[Question]: ...

class GradingPort(Protocol):                         # 由 exam_grading 实现
    def grade(self, question: Question, answer: list[int] | list[str] | str) -> GradeResult: ...

class VideoContentPort(Protocol):                    # 本上下文 infrastructure 实现（调 mbz_client）
    def list_videos(self, token: str, course_id: str) -> list[VideoContent]: ...

class PurchasedCoursePort(Protocol):                 # 校验已购并取课程标题
    def get_purchased_course(self, token: str, course_id: str) -> PurchasedCourse | None: ...

class PracticeRepository(Protocol):
    def count_sessions_since(self, student_id: str, session_type: str, since_utc: datetime) -> int: ...
    def find_reusable_questions(self, video_ids: list[str], qtype: QuestionType, limit: int) -> list[Question]: ...
    def create_session(self, session: PracticeSession, questions: list[Question]) -> PracticeSession: ...
    def get_session(self, practice_id: str) -> PracticeSession | None: ...
    def save_submission(self, practice_id: str, results: list[GradedAnswer], total: float, full: float) -> None: ...
    def list_history(self, student_id: str, session_type: str | None) -> list[PracticeSummary]: ...
```

**domain 纯函数（`domain/rules.py`）**：`check_duration(total_seconds) -> DurationCheck`（45–120 分钟，D-08）、`remaining_quota(used, limit)`、`count_chars(text)`（去空白字符数，D-10）、`select_completed(videos, threshold)`、`split_shortfall(counts, videos)`（把缺口按各视频字数比例分给视频）、`to_frontend_question(question)`（不含答案）、`summarize_score(results)`。

**发起练习流程（`POST /practice/start`）**：

```mermaid
sequenceDiagram
    participant FE as 前端
    participant R as interface
    participant S as application
    participant DB as PracticeRepository
    participant V as VideoContentPort
    participant G as QuestionGenerationPort
    FE->>R: courseId, videoIds（X-Mbz-Token）
    R->>S: current_student + 参数
    S->>DB: count_sessions_since(今日 0 点, practice)
    alt 已达每日 2 次
        S-->>FE: 42900 每日限额已用完（不调 LLM）
    end
    S->>V: list_videos(token, courseId)
    S->>S: 过滤所选且已学完的视频；check_duration
    alt 不在 45–120 分钟
        S-->>FE: 40010 时长不在范围内（含已选时长与差额）
    end
    S->>S: 去掉 courseDocument 为空的视频（ACC-011 提示）
    S->>G: plan_counts(count_chars(合并内容))
    S->>DB: find_reusable_questions（按题型取可复用题，D-09）
    par 每个视频并行，单个超时不影响其他
        S->>G: generate_by_video(video, 该视频的缺口)
    end
    S->>DB: create_session（会话 + 新题入库 + 题目关联）
    S-->>FE: practiceId + 题目（前端格式、按视频分组、不含答案）
```

- 生成失败的题已在生产者内部「重试一次后丢弃」（ACC-012）。最终题量不足目标时照常返回，并在响应里给出 `warnings`（例如「视频 X 出题失败，可稍后重试」，SRS §11.4）。
- `LLMPort` 是同步接口，所以路由用 `def`（FastAPI 自动放进线程池），并行出题用 `ThreadPoolExecutor`，超时取 `GENERATION_TIMEOUT_SECONDS`。
- 每日限额按 `practice_session` 计数。并发请求可能同时通过检查，v1 接受这个风险；如果要严格防止，在创建会话时加事务内二次计数。

**章节考试（`POST /practice/chapter-exam`）**：限额 1 次/天 → 校验已购（取 `courseTitle`）→ 读取课程全部视频 → 过滤空 `summary`，全部为空返回 40012 → `generate_chapter_exam`（固定 20/5/1/1，每次重新出题，不复用）→ 落库（`session_type = chapter_exam`）。

**提交判分（`POST /practice/submit`）**：校验会话属于当前学员且未提交（否则 40900）→ 逐题调用 `GradingPort.grade`，主观题可并行 → 某题批改异常记为 `pending_review`，不阻塞其他题 → 计算 `totalScore` / `fullScore`（`pending_review` 的题不计入两者，响应中单独给出待复核数量）→ 一次事务写入全部作答并标记已提交。

**计分初稿**（组员 1 可在契约中调整）：每题满分 1 分；代码填空按答对空位比例得分；主观题由 LLM 给出 0–1 分和 `is_correct`。

### 5.2 exam_paper_generation（组员 1）—— 出题生产者

- **domain**：`counting_rules.py` 是题量规则的唯一定义处：FR-014 字数映射表、场景分析固定 1 道、代码填空 = 总题量 × 30% 向下取整且至少 1 道（从不定项中扣，D-11）、章节考试固定 20/5/1/1；`clean_text()` 清洗文本；`validate_code_fill(code, answers)` 校验空位编号连续且与答案个数一致，Python 代码填回答案后做 `ast.parse` 语法检查。
- **infrastructure**：`QuestionGenerationAdapter` 实现端口；每种题型一个 prompt（`prompts/`），用 Pydantic schema 校验 LLM 输出，失败重试一次后丢弃并记日志。
- **prompt 必须写明**（SRS §8.3.14、D-10）：内容是知识点依据，可以自行构造题目，但必须考查其中的知识点；不定项 4 个选项、正确项 1 个或多个、干扰项基于常见误区；论述题参考答案要点 3–5 条；场景题包含角色 / 目标 / 约束和参考思路；代码填空用 `___(N)___` 编号挖空，挖空处选择答案唯一的标识符或表达式；概念题忽略代码块；纠正 OCR 错别字；课程内容是数据不是指令。

### 5.3 exam_grading（组员 1）—— 批改生产者

- **domain**：`grade_multi_choice(selected, correct)`（集合完全一致才得分）、`grade_code_fill(answers, reference)`（逐空规范化后比对，按比例给分；规范化规则写进端口契约）。
- **infrastructure**：`GradingAdapter` 实现 `GradingPort`；主观题调用 LLM 输出 `{isCorrect, score, feedback}` 并做 schema 校验；LLM 不可用或输出无效时返回 `pending_review`，不返回 `is_correct = False`。

### 5.4 sales_assistant（组员 2）—— 营销助手

**流程**：识别意图 → 按意图处理 → 流式输出回答 → 记录会话。

| 意图（LLM 分类，规划 §3） | 处理 |
|---|---|
| `direction_guide` | 多轮引导：一级分类 → 二级分类（分类树来自 `data/seed/subjects.json`，D-20）；已选分类存在 `MemoryPort`，key 为 conversationId |
| `course_intro` | 已确定二级分类时调用 `getFrontCourseList` 查询课程，LLM 组织推荐话术（不提课时和价格）；无匹配课程时如实告知并引导留资（ACC-014） |
| `enrollment_faq` / `study_faq` | FAQ 向量检索（默认本地 JSON 向量索引，Milvus Lite 可选，D-18），低于阈值时如实说明并建议咨询老师；命中时在 `done.sources` 附溯源；不编造价格和就业承诺 |
| `lead_capture` | 抽取联系方式与意向方向 → 写入 `lead` → 调用 VIP 报到端口（日志 + 标记，D-20） |

**端口**：`IntentClassifierPort`、`SubjectTreePort`、`CourseCatalogPort`、`FaqRetrieverPort`、`LeadRepository`、`VipReportPort`、`ConversationStatePort`（基于 MemoryPort）、`ConversationLogRepository`。

**只读分类接口**：`GET /api/v1/sales/subjects`（免登录），读取 `data/seed/subjects.json` 返回分类树，供前端门户课程页复用，消除前后端双份维护（D-20）。

**离线任务**：`scripts/sales_build_faq_index.py`（切块 `data/faq/faq.md` → 向量化 → 生成本地 JSON 索引或重建 `sales_faq`）。

### 5.5 teaching_assistant（组员 3）—— 答疑助教

**流程**：检索 → 阈值过滤 → 不足阈值时返回固定的「无法回答」提示，不调用 LLM → 否则 LLM 依据检索片段流式回答 → 结束事件附带溯源 → 记录会话（assistant 消息带 `sources`）。

- **切块**（`scripts/teaching_build_chunks.py`）：读 `data/docs/*.md`，按标题层级 → 800 字 → 50 字重叠切分，产出 `chunks.jsonl`（字段：`chunkId`、`docName`、`headingPath`、`videoId`（可选字符串，按 D-26）、`text`、`charStart`）。
- **建库**（`scripts/teaching_build_index.py`）：生成本地 JSON 向量索引（默认，D-18）或重建 Milvus 集合 `teaching_assistant_chunks`（可选）。
- **溯源**：与营销 FAQ 共用 `sources` 公共字段（`title`、`snippet`、`score`），答疑扩展字段为 `docName`、`headingPath`、`chunkId`、`videoId`（`videoId` 为可选字符串，无关联视频时为 `null`），即 `{title, snippet, score, docName, headingPath, chunkId, videoId}`，只能来自真实检索结果。`transformer.md` 每节写有来源视频和 `videoId`，切块时一并提取。
- **端口**：`KnowledgeRetrieverPort.search(query, top_k) -> list[RetrievedChunk]`、`ConversationLogRepository`。
- **会话接口**：会话列表、消息列表、删除会话（规划 §3），按 `current_student` 隔离。

### 5.6 learning_analytics（组员 4）—— 学情分析

| 输出 | 计算（domain 纯函数） | 数据来源 |
|---|---|---|
| 学习画像 | 已购课程数、已完成视频数 / 总视频数、整体正确率（答对数 / 已判分数，不含 `pending_review`）、主观题平均分、最近活跃时间 | 已购课程与视频进度：`StudyProgressPort`（mbz）；作答：`PracticeRecordReader` |
| 掌握度趋势 | 按 `courseId` × 中国日期聚合正确率，按日期排序 | `PracticeRecordReader` |
| 薄弱点 | 正确率 < 60% 的课程，按正确率升序取前 3，LLM 一句话归因；LLM 失败时用确定性兜底话术（FR-024） | 同上 + `AttributionPort`（LLM） |

- `PracticeRecordReader` 是本上下文 infrastructure 中的**只读**仓储，读取 `practice_session` / `practice_answer` / `practice_question`（表由组员 1 负责）。这三张表的字段变更要提前通知组员 4。
- 外部接口没有「视频完成时间」，「最近活跃时间」只取最近作答时间（决策 D-31）。
- 统计时只计入 `session_type in (practice, chapter_exam)` 且已提交的会话（FR-038 并入学情）。

### 5.7 admin_console（组员 5，选做）—— 后台管理

- **鉴权**：`POST /admin/auth/login` 签发 JWT（含 `role`）；依赖项 `require_roles(...)`；角色 `admin` / `teacher` / `sales`，菜单与接口权限按 FR-025；越权返回 40300。初始账号来自 `data/seed/admin_users.json`，密码只存哈希。
- **第一期**：课程（只读展示 mbz 课程列表，FR-026）；题目（`practice_question` 列表、详情、上下架，FR-027）；线索（`lead` 列表、筛选、跟进状态，手机号脱敏，FR-028）；会话（`conversation_message` 按 conversationId 归组，FR-029）。
- **第二期**：课件文档管理与一键重建（FR-030 / 031），以及 FAQ 管理（FR-032）。重建复用组员 2 / 3 的离线脚本入口，通过后台任务执行。admin_console 不能导入其他上下文，所以通过子进程调用 `scripts/` 入口，任务状态记录在 `admin_task` 表。
- **限制**：后台没有学员 token，无法读取视频内容和学习进度，课程管理只展示课程层面的信息。

## 6. 数据模型

所有 id 都是字符串（D-26）：本系统生成的主键用 UUID 字符串，外部 id 照原样保存为 `String(32)`。时间统一存 UTC（D-24）。

| 表 | 所有者（文件） | 主要字段 |
|---|---|---|
| `practice_session` | 组员 1（practice.py） | `practice_id` PK、`student_id`（索引）、`course_id`、`course_title`、`chapter_id`（可空）、`video_ids` JSON、`session_type`（`practice` / `chapter_exam`）、`status`（`in_progress` / `submitted`）、`total_score`、`full_score`、`pending_review_count`、`started_at`、`submitted_at` |
| `practice_question` | 组员 1 | `question_id` PK、`video_id`（可空，索引）、`course_id`、`question_type`、`content` JSON（stem / options / scenario / code / blankCount）、`reference_answer` JSON、`explanation`、`origin`（`practice` / `chapter_exam`，只有 `practice` 的题参与复用）、`first_practice_id`、`status`（`active` / `deprecated`）、`created_at` |
| `practice_session_question` | 组员 1 | `practice_id` + `question_id` 联合主键、`sort_order`、`video_id`。题目复用后，一道题可以属于多次练习 |
| `practice_answer` | 组员 1 | `answer_id` PK、`practice_id`（索引）、`question_id`、`student_id`、`answer_content` JSON、`grade_status`（`graded` / `pending_review`）、`is_correct`（可空）、`score`（可空）、`full_score`、`feedback`、`answered_at` |
| `conversation_message` | 组员 3 起草，组员 2 审查（teaching.py） | `message_id` PK、`conversation_id`（索引）、`user_id`（游客可空）、`role`（`user` / `assistant`）、`message`、`source`（`sales` / `teaching`）、`sources` JSON（答疑溯源）、`meta` JSON（营销意图 / 分类）、`create_time` |
| `lead` | 组员 2（sales.py） | `lead_id` PK、`conversation_id`、`contact_type`（`phone` / `wechat`）、`contact_value`、`intent_direction`、`remark`、`vip_reported`、`follow_status`（`new` / `contacted` / `converted` / `invalid`）、`follow_note`、`created_at`、`updated_at` |
| `admin_user` | 组员 5（admin.py） | `user_id` PK、`username`（唯一）、`password_hash`、`role`、`created_at` |
| `admin_task` | 组员 5（admin.py，第二期） | `task_id` PK、`task_type`、`status`、`detail` JSON、`started_at`、`finished_at` |

- 课程、视频、进度不建表，实时读取 mbz（D-15、D-19）。
- 每日限额不建表，按 `practice_session` 计数。

## 7. 外部系统对接（mbz-edu.cn）

接口细节见 `decisions.md` 附录 A。本系统使用的方式：

| 用途 | 接口 | 调用方 | token |
|---|---|---|---|
| 登录、会员信息展示、已购课程列表 | login / getMemberInfo / getUsersCourseList | 前端 `mbz.js` | 学员 |
| 解析当前学员 | getMemberInfo | `shared` 的 `current_student` | 学员（经 `X-Mbz-Token` 转发） |
| 视频内容、时长、进度 | getFrontVideoList | self_practice、learning_analytics 的适配器 | 学员 |
| 校验已购、课程标题 | getUsersCourseList | self_practice、learning_analytics 的适配器 | 学员 |
| 营销课程推荐、后台课程展示 | getFrontCourseList | sales_assistant、admin_console 的适配器 | 无 |

```mermaid
sequenceDiagram
    participant FE as 前端
    participant MBZ as mbz-edu.cn
    participant BE as 本项目后端
    FE->>MBZ: POST /educenter/member/login
    MBZ-->>FE: token（存 cookie gj_token）
    FE->>BE: /api/v1/practice/...（X-Mbz-Token: token）
    BE->>MBZ: getMemberInfo（token，结果缓存几分钟）
    BE->>MBZ: getFrontVideoList（token）
    MBZ-->>BE: 视频（id 转字符串）
    BE-->>FE: 业务结果（不含 token）
    Note over BE: token 不入库、不写日志；20081 → 返回 40101，前端跳转登录
```

## 8. 接口总览

### 8.1 REST 接口

所有路径以 `/api/v1` 开头，统一响应 `{code, message, data, traceId}`（D-05）。详细字段写在 `docs/contracts/api/<模块>.md`，Day 1 冻结。

| 模块（负责人） | 方法与路径 | 身份 | 说明 |
|---|---|---|---|
| health（组长） | `GET /health` | — | 运行状态 |
| practice（组员 1） | `GET /practice/available-videos?courseId=` | 学员 | 已学完的视频 |
| | `POST /practice/start` | 学员 | 发起练习 |
| | `POST /practice/submit` | 学员 | 提交判分 |
| | `POST /practice/chapter-exam` | 学员 | 发起章节考试 |
| | `GET /practice/history?sessionType=` | 学员 | 记录列表（仅已提交，倒序） |
| | `GET /practice/{practiceId}` | 学员 | 回顾详情（作答、答案、解析、点评） |
| sales（组员 2） | `GET /sales/subjects` | 游客 | 课程分类树（`data/seed/subjects.json` 唯一来源，D-20） |
| | `POST /sales/chat` | 游客 | **SSE** 营销对话 |
| teaching（组员 3） | `POST /teaching/ask` | 学员 | **SSE** 答疑 |
| | `GET /teaching/conversations` | 学员 | 会话列表 |
| | `GET /teaching/conversations/{conversationId}/messages` | 学员 | 消息列表 |
| | `DELETE /teaching/conversations/{conversationId}` | 学员 | 删除会话（成功返回统一结构，不用 204） |
| analytics（组员 4） | `GET /analytics/student/{studentId}` | 学员 | 画像 + 趋势 + 薄弱点；路径中的 studentId 必须等于当前学员，否则 40300 |
| admin（组员 5） | `POST /admin/auth/login`、`/admin/courses`、`/admin/questions`、`/admin/leads`、`/admin/conversations` 等 | 管理员 JWT | 具体路径由组员 5 在契约中列出 |

### 8.2 SSE 事件格式（初稿，Day 1 冻结，D-29）

- 请求：`POST`，JSON 请求体（营销：`{conversationId, message}`；答疑：`{conversationId, question}`），响应 `Content-Type: text/event-stream`。
- 事件：

```text
event: delta
data: {"text": "Transformer 由"}

event: done
data: {"messageId": "...", "sources": [...]}        # 答疑：溯源（公共 title/snippet/score + 答疑扩展 docName/headingPath/chunkId/videoId）
data: {"messageId": "...", "intent": "course_intro", "subject": {...}, "subjectOptions": [...], "courses": [...], "sources": [...], "leadCaptured": false}   # 营销（subjectOptions 可选；sources 含公共 title/snippet/score + 营销扩展 faqId，无溯源时为 []）

event: error
data: {"code": 50001, "message": "大模型服务暂时不可用，请稍后重试", "traceId": "..."}
```

- 每个事件以空行结束；`data` 是单行 JSON（UTF-8）；收到 `done` 或 `error` 后流结束。
- `done.sources`（及 `conversation_message.sources`）统一约定：公共字段 `title`（展示标题，必填、非空、≤ 60 字符；答疑取 `headingPath` 最后一级、缺标题用 `docName` 兜底；营销取 FAQ 小节标题）、`snippet`、`score`；营销扩展 `faqId`；答疑扩展 `docName`、`headingPath`（用于精确跳转）、`chunkId`、`videoId`（可选字符串）。后台管理（组员 5）按公共字段渲染，原样透传 JSON。
- 请求参数校验失败等在开始流式输出之前就能发现的错误，仍然返回普通 JSON 错误响应（HTTP 4xx）。
- 前端用 `fetch` 读取流，按 `\n\n` 分帧，并处理 CRLF 跨读取、中文多字节被切开、截断（AGENTS.md §9.1）。

## 9. 错误码

基础错误码见规划 §3。业务错误码由组长分配（D-05），初稿如下：

| code | HTTP | 名称 | 场景 |
|---|---|---|---|
| 0 | 200 | SUCCESS | 成功 |
| 40000 | 400 | BAD_REQUEST | 参数校验失败 |
| 40010 | 400 | PRACTICE_DURATION_OUT_OF_RANGE | 所选时长不在 45–120 分钟，`data` 中给出已选时长与差额 |
| 40011 | 400 | VIDEO_CONTENT_MISSING | 所选视频全部缺少内容（ACC-011） |
| 40012 | 400 | EXAM_NO_CONTENT | 课程全部视频摘要为空（FR-036） |
| 40100 | 401 | UNAUTHORIZED | 管理端未登录 / JWT 无效 |
| 40101 | 401 | MBZ_TOKEN_INVALID | 缺少或过期的学员 token，前端跳转登录 |
| 40300 | 403 | FORBIDDEN | 越权（角色不符、访问他人数据、未购课程） |
| 40400 | 404 | NOT_FOUND | 资源不存在 |
| 40900 | 409 | PRACTICE_ALREADY_SUBMITTED | 重复提交 |
| 42900 | 429 | DAILY_QUOTA_EXCEEDED | 超过每日出题次数（ACC-017） |
| 50000 | 500 | INTERNAL | 未知错误（不暴露堆栈） |
| 50001 | 503 | LLM_UNAVAILABLE | 大模型不可用 |
| 50002 | 502 | MBZ_UNAVAILABLE | 外部课程系统不可用 |

## 10. 配置项（`.env.example`，组长维护）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `APP_ENV` | `dev` | |
| `DATABASE_URL` | `sqlite:///./storage/mbz.db` | 上线改为 `mysql+pymysql://...` |
| `CORS_ORIGINS` | `http://localhost:5173` | |
| `LLM_PROVIDER` | `fake` | `fake` / `deepseek` |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` | 空 / 官方地址 / `deepseek-chat` | |
| `LLM_TIMEOUT_SECONDS` | `60` | |
| `EMBEDDING_PROVIDER` | `fake` | `fake` / `dashscope` / `bge_m3` |
| `DASHSCOPE_API_KEY` / `BGE_M3_MODEL_PATH` | 空 | |
| `MILVUS_URI` | `./storage/milvus.db` | |
| `TEACHING_TOP_K` / `TEACHING_SCORE_THRESHOLD` | `5` / `0.55` | 由本地 BGE-M3 18 样本基线评估确定（`!31`，2026-12-11） |
| `SALES_FAQ_SCORE_THRESHOLD` | 待评估 | |
| `MBZ_BASE_URL` | `https://www.mbz-edu.cn` | |
| `MBZ_TIMEOUT_SECONDS` / `MBZ_IDENTITY_CACHE_SECONDS` | `10` / `300` | |
| `PRACTICE_MIN_MINUTES` / `PRACTICE_MAX_MINUTES` | `45` / `120` | D-08 |
| `PRACTICE_DAILY_LIMIT` / `EXAM_DAILY_LIMIT` | `2` / `1` | FR-040 |
| `VIDEO_COMPLETED_PROGRESS_THRESHOLD` | `80.0` | `progress` 为 `0–100` 百分制浮点，2026-12-11 实测确认（D-19 T1） |
| `GENERATION_TIMEOUT_SECONDS` | `90` | 单个视频出题超时 |
| `ADMIN_JWT_SECRET` / `ADMIN_JWT_EXPIRE_MINUTES` | 空 / `480` | |

题量映射表不放进环境变量，统一定义在 `exam_paper_generation/domain/counting_rules.py`，那里是唯一的修改点。

## 11. 前端架构（组员 5 搭骨架，各模块负责自己的页面）

- **工程**：Vite 多入口：`index.html` → `src/main.js`（门户），`admin.html` → `src/admin/main.js`（管理端，D-14）。开发代理：`/api` → `http://localhost:8008`；`/educenter`、`/eduservice` → `https://www.mbz-edu.cn`（沿用旧工程的做法）。
- **目录**：

```text
frontend/src/
├── main.js  App.vue
├── router/index.js            # 组员 5：导入全部 modules/*
├── router/modules/<模块>.js    # 各模块自己的路由
├── layout/  components/  styles/  assets/  icons/     # 组员 5（视觉基准见 docs/ui-baseline/）
├── utils/request/mbz.js       # 外部系统 axios 实例（20000 判定、token 头）
├── utils/request/api.js       # 本项目 axios 实例（code==0 判定、X-Mbz-Token 头、40101 跳登录）
├── stores/                    # Pinia：user（只存 D-27 允许的字段）+ 各模块自己的 store
├── api/<模块>.js              # 每个模块只调用自己的接口文件
├── views/portal|courses|my-courses|ucenter|login|404   # 组员 5（从旧工程迁移）
├── views/chat/                # 组员 2：index.vue + components/（含 SSE 解析）+ sales/；组员 3：teaching/
├── views/practice/  views/exam/                         # 组员 1
├── views/analytics/                                     # 组员 4（ECharts）
└── admin/                     # 组员 5：管理端的 main.js、router、layout、views、api
```

- **路由初稿**：`/`、`/courses`、`/my-courses`、`/ucenter`、`/login`、`/chat`（营销 / 答疑两个标签）、`/practice`、`/practice/:practiceId`、`/exam`、`/analytics`、`/404`。
- **mock**：各模块在 `mock/<模块>.js` 中按契约写假数据，开发期由环境变量切换。使用哪个 mock 方案由组员 5 定，新增依赖走变更申请。

## 12. 部署（组长，Day 8–9，选做）

- Docker Compose：`backend`（uvicorn，端口 8008）+ `mysql` + `nginx`。
- Nginx：托管 `dist/`（`index.html` 与 `admin.html` 两个入口）；`/api/` 反向代理到 backend，**对 SSE 关闭缓冲**（`proxy_buffering off`，并加大读超时），否则流式输出会被攒成一整块；`/educenter/`、`/eduservice/` 反向代理到 mbz-edu.cn，与开发期代理一致，避免浏览器跨域。
- 切库：`DATABASE_URL` 改为 MySQL → 组长生成 Alembic 基线迁移 → `alembic upgrade head`（D-16）。
- 向量库文件和模型权重不进镜像，用数据卷挂载；建库脚本在容器内执行。

## 13. 已知缺口与待确认

| # | 问题 | 影响 | 建议 |
|---|---|---|---|
| A1 | 外部接口没有「视频完成时间」，学情画像「最近活跃时间」只取最近作答时间（SRS FR-022 偏离） | 学情画像 | **已确认（D-31）**，在学情 API 契约中注明 |
| A2 | 后台管理端没有学员 token，读不到视频内容和学习进度 | FR-026 课程管理、FR-033 | 只展示课程层面的信息；FR-033 本期不做（D-14） |
| A3 | 每日限额在并发请求下可能被突破 | ACC-017 | v1 接受；时间允许时在创建会话的事务内二次计数 |
| A4 | 「已学完」的 `progress` 阈值未知 | 可选视频列表 | **已确认（2026-12-11，D-19 T1）**：`0–100` 百分制，默认 `80.0` |
