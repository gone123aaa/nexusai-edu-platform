# 后端端口契约（ports.md）

> 状态：**组员 1 已定稿（2026-12-10），待组长审核后改为「已冻结」**。
> 端口由消费者 `self_practice` 在 `contexts/self_practice/domain/ports.py` 中定义，由生产者 `exam_paper_generation` 和 `exam_grading` 实现（消费者驱动契约）。
> 本文件是 `domain/ports.py` 的唯一签字依据；签名或字段变更须走变更申请（AGENTS.md §4.3），由组长更新。

## 1. 初稿依据

- 签名与共享类型初稿见 `docs/architecture.md` §5.1；本文件在其基础上补全冻结所需的细节。
- 已确认裁决：D-10（题量/依据）、D-11（代码填空）、D-13（题型映射，2026-12-10 修订：唯一来源在 `shared/common/constants/question_types.py`）、D-23（装配点）、ACC-012 / ACC-013（异常口径）。

## 2. 枚举与共享类型

```python
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

# D-13（2026-12-10 修订）：题型枚举与存储↔前端映射的唯一定义在 shared。
# self_practice/domain/ports.py 仅 re-export，不再本地定义；各上下文统一从 shared 导入。
# 唯一来源：shared/common/constants/question_types.py
from shared.common.constants.question_types import (
    FRONTEND_QUESTION_TYPE as FRONTEND_TYPE,
    OBJECTIVE_QUESTION_TYPES,
    SUBJECTIVE_QUESTION_TYPES,
    QuestionType,
    to_frontend_question_type,
)
# 可用成员：QuestionType.{MULTI_CHOICE, SHORT_ANSWER, SCENARIO, CODE_FILL}
# FRONTEND_TYPE 映射：multi_choice→indefinite, short_answer→essay,
#                     scenario→scenario, code_fill→code

class GradeStatus(StrEnum):
    GRADED = "graded"
    PENDING_REVIEW = "pending_review"   # 批改异常 ≠ 判错（ACC-013）

@dataclass(frozen=True)
class QuestionCounts:
    multi_choice: int
    short_answer: int
    scenario: int
    code_fill: int

@dataclass(frozen=True)
class VideoContent:
    video_id: str
    course_id: str
    chapter_id: str
    title: str
    sort: int
    duration_seconds: float             # 单位秒，来自 mbz 视频接口 duration
    course_document: str                # 自主练习出题依据（D-10）
    summary: str                        # 章节考试出题依据（D-10）
    progress: float                     # 「已学完」判定用，阈值见 §5

@dataclass(frozen=True)
class Question:
    question_id: str | None             # 新生成时为 None，入库后由仓储赋值
    video_id: str | None                # 章节考试题可为 None
    type: QuestionType
    stem: str
    options: list[str]                  # 仅不定项，固定 4 项；其余题型为空列表
    scenario: str | None                # 仅场景分析
    code: str | None                    # 仅代码填空，含 ___(N)___ 编号空位
    reference_answer: list[int] | list[str] | str
    explanation: str

@dataclass(frozen=True)
class GradeResult:
    question_id: str
    status: GradeStatus
    is_correct: bool | None             # PENDING_REVIEW 时为 None，不可写成 False
    score: float | None                 # PENDING_REVIEW 时为 None
    full_score: float
    feedback: str

# —— 以下辅助类型为冻结端口签名所需的最小补全（保持与 architecture §6 表字段一致）——
@dataclass(frozen=True)
class DurationCheck:
    ok: bool
    selected_seconds: float
    lower_bound_seconds: float          # PRACTICE_MIN_MINUTES * 60
    upper_bound_seconds: float          # PRACTICE_MAX_MINUTES * 60
    message: str                        # 不通过时含已选时长与差额（40010）

@dataclass(frozen=True)
class PurchasedCourse:
    course_id: str
    title: str

@dataclass(frozen=True)
class PracticeSession:
    practice_id: str
    student_id: str
    course_id: str                      # 非空；组员4 按此字段关联会话取课程（跨组确认）
    course_title: str
    chapter_id: str | None
    video_ids: list[str]
    session_type: str                   # practice / chapter_exam
    status: str                         # in_progress / submitted
    started_at: datetime
    submitted_at: datetime | None       # 未提交为 None
    total_score: float | None           # 未提交为 None；仅计 GRADED 题（§4.3）
    full_score: float | None            # 未提交为 None；GRADED 题数 × 1.0
    pending_review_count: int           # 待复核题数，默认 0；不计入 total/full

@dataclass(frozen=True)
class GradedAnswer:
    question_id: str
    answer: list[int] | list[str] | str
    result: GradeResult

@dataclass(frozen=True)
class PracticeSummary:
    practice_id: str
    session_type: str
    course_title: str
    status: str                         # in_progress / submitted；list_history 仅返回 submitted
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    pending_review_count: int           # 待复核题数（与 PracticeSession 一致）
```

## 3. 端口签名

### 3.1 跨上下文端口（由生产者实现，消费者 self_practice 调用）

```python
from typing import Protocol

class QuestionGenerationPort(Protocol):        # exam_paper_generation 实现
    def plan_counts(self, content_chars: int) -> QuestionCounts:
        """按清洗后总字数映射题量（D-10）；代码填空从不定项扣减（D-11）。"""

    def generate_by_video(self, video: VideoContent, counts: QuestionCounts) -> list[Question]:
        """依据单个视频 course_document 出题；自主练习每次全部题目由此新生成（不复用）。"""

    def generate_from_document(self, document: str, counts: QuestionCounts) -> list[Question]:
        """依据合并文档出题（无视频上下文）。"""

    def generate_chapter_exam(
        self, videos: list[VideoContent], history_stems: list[str] | None = None
    ) -> list[Question]:
        """依据全部视频 summary 拼接出题，固定 20/5/1/1，每次重新出题（D-09）。

        history_stems 为本课程历史题干，注入 prompt 作负向去重约束（避免同素材趋同重复）。
        """

class GradingPort(Protocol):                    # exam_grading 实现
    def grade(self, question: Question, answer: list[int] | list[str] | str) -> GradeResult:
        """客观题确定性判分；主观题调 LLM；异常一律返回 PENDING_REVIEW，不抛异常。"""
```

### 3.2 本上下文内部端口（self_practice.infrastructure 实现）

```python
class VideoContentPort(Protocol):
    def list_videos(self, token: str, course_id: str) -> list[VideoContent]:
        """调 MbzClient.getFrontVideoList，逐条转领域对象；id 转字符串（D-26）。"""

class PurchasedCoursePort(Protocol):
    def get_purchased_course(self, token: str, course_id: str) -> PurchasedCourse | None:
        """校验已购并返回课程标题；未购返回 None（→ 40300）。"""

class PracticeRepository(Protocol):
    def count_sessions_since(self, student_id: str, session_type: str, since_utc: datetime) -> int:
        """统计某学员某类型在某 UTC 时刻之后创建的会话数（每日限额，D-24）。"""

    def find_reusable_questions(
        self, video_ids: list[str], qtype: QuestionType, limit: int
    ) -> list[Question]:
        """复用 status=active 且 origin=practice 的历史题，返回前需打乱顺序（D-09）。

        注：自主练习已改为每次全量新生成（需求 9.1.3），start() 不再调用本方法；
        保留仅为仓储能力，当前无业务调用方。
        """

    def list_course_question_stems(self, course_id: str, limit: int) -> list[str]:
        """取某课程最近若干道题的题干（按创建时间倒序），供考试出题去重复使用。"""

    def create_session(self, session: PracticeSession, questions: list[Question]) -> PracticeSession:
        """一次事务写入会话 + 新题入库 + 题目关联；为新题回填 question_id。"""

    def get_session(self, practice_id: str) -> PracticeSession | None:
        """按主键取会话。"""

    def get_questions(self, practice_id: str) -> list[Question]:
        """按会话取全部题目（含答案/解析字段），按题目关联顺序返回；供 /submit 判分与回顾详情。"""

    def get_answers(self, practice_id: str) -> list[GradedAnswer]:
        """按会话取已提交的作答及判分结果；仅 submitted 会话有数据，回顾详情用。"""

    def save_submission(
        self, practice_id: str, results: list[GradedAnswer], total: float, full: float
    ) -> None:
        """一次事务写入全部作答并标记 submitted；同时写 pending_review_count。"""

    def list_history(self, student_id: str, session_type: str | None) -> list[PracticeSummary]:
        """仅已提交，按 started_at 倒序；session_type=None 返回全部。"""
```

## 4. 冻结细则（补全初稿 §2 的四项）

### 4.1 Question 各题型字段约束

| 题型 | 必填字段 | 必须为 `None` / 空 | 校验规则 |
| --- | --- | --- | --- |
| `MULTI_CHOICE` | `stem`, `options`(4), `reference_answer`, `explanation` | `scenario`, `code` | `options` 恰好 4 项、非重复、非空；`reference_answer` 为 `list[int]`，下标 ∈ [0,3]，长度 1–4、非重复 |
| `SHORT_ANSWER` | `stem`, `reference_answer`, `explanation` | `options`(`[]`), `scenario`, `code` | `reference_answer` 为 `str`，要点 3–5 条（换行或序号分隔） |
| `SCENARIO` | `stem`, `scenario`, `reference_answer`, `explanation` | `options`(`[]`), `code` | `scenario` 非空；`reference_answer` 为 `str`（参考解题思路），非空 |
| `CODE_FILL` | `stem`, `code`, `reference_answer`, `explanation` | `options`(`[]`), `scenario` | `code` 含 `___(N)___` 从 1 连续编号；`reference_answer` 为 `list[str]` 且长度 == 空位数；Python 代码填回后须 `ast.parse` 通过 |

- 通用：`question_id` 新题为 `None`（入库后赋值）；`video_id` 章节考试题可为 `None`；`stem` / `explanation` 一律非空。
- 上述校验用 Pydantic schema 在 `exam_paper_generation.infrastructure` 完成；校验失败重试一次，仍失败丢弃该题并记日志（§4.4、ACC-012）。

### 4.2 代码填空逐空比对的文本规范化（D-11）

判分前对考生答案与参考答案的**每一空**均执行同一函数 `normalize_code_answer(s: str) -> str`（确定性纯函数，在 `exam_grading/domain` 定义并单测）：

1. `strip()` 去首尾空白（含换行、制表符）。
2. 连续空白（空白/换行/制表符）折叠为单个空格。
3. **忽略引号风格差异**：`'` 与 `"` 视为等价（统一替换为 `"`，用于字符串字面量答案）。
4. **区分大小写**：Python 标识符与关键字大小写敏感，不做 lower/upper。

逐空比对：第 N 空规范化后相等才计为答对。空位编号与答案个数由 `validate_code_fill` 保证一一对应。

- 已知风险（D-11）：写法不同但同样正确的答案可能被判错。缓解：prompt 要求挖空处选择答案唯一的标识符或表达式；此类样本纳入评估集（AGENTS.md §9.2）。
- 不引入同义改写、语义等价判断等 LLM 兜底；判分保持确定性。

### 4.3 计分规则

- **自主练习为百分制**（开发者 2026-12-12 指定）：单题满分按字数档位与题型确定；批改适配器仍给出 `score ∈ [0,1]` 的比例，application 层 `/submit` 按权重放大为绝对分。档位由该题组的**论述题数**反推（D-10 题量映射中论述数 3/4/5 唯一对应三档）：

  | 字数档位 | 论述题数 | 不定项/代码填空（单题） | 论述（单题） | 场景分析（单题） | 满分 |
  |---|---|---|---|---|---|
  | `< 1500` | 3 | 4 | 10 | 30 | 100 |
  | `1500–4000` | 4 | 4 | 8 | 20 | 100 |
  | `> 4000` | 5 | 3 | 6 | 25 | 100 |

  代码填空归入选择题分值（否则三档满分不为 100）。`score_absolute = round(score_ratio × 权重, 2)`，`full_score = 权重`。无法判档（论述题数非 3/4/5）时保持每题 1.0 原行为。
- **章节考试为固定分值百分制**（开发者 2026-12-12 指定）：不走字数档位，单题满分按题型固定——不定项 2、论述 4、代码填空 20、场景分析 20。题量固定 20/5/1/1（D-10 / FR-037），`20×2 + 5×4 + 1×20 + 1×20 = 100`，满分恰好 100。`score_absolute = round(score_ratio × 权重, 2)`，`full_score = 权重`。
- **不定项**：考生所选下标集合与正确下标集合完全一致得满分，否则 0.0（顺序无关）。
- **代码填空**：`score = round(答对空数 / 总空数, 2)`，采用四舍五入（`ROUND_HALF_UP`），保留 2 位小数；`is_correct = (答对空数 == 总空数)`，即**仅全部空位答对才为 `True`，部分答对为 `False` 但仍按答对比例给分**（避免部分正确被误标为完全正确）。
- **主观题（论述 / 场景）**：LLM 给出 `score ∈ [0, 1]`（2 位小数）与 `is_correct`；`is_correct = score >= 0.6`（阈值 0.6 为本模块自定，记入 `docs/progress/member1.md`）。
- **待复核题**：`status = PENDING_REVIEW`、`is_correct = None`、`score = None`；**不计入** `totalScore` 与 `fullScore`，并在会话上单独累计 `pending_review_count`（百分制下其单题 `full_score` 仍为对应权重，但因不计入汇总不影响 `fullScore`）。
- **汇总**：`totalScore = Σ 各 GRADED 题（加权后）score`；`fullScore = Σ 各 GRADED 题 full_score`（不含待复核题），均保留 2 位小数。自主练习满分 100，章节考试满分 100（固定 20/5/1/1 题量下）。

### 4.4 异常约定

- **出题失败**（单题 schema 校验失败 / 重试验尽）：该题丢弃并记结构化日志（不含密钥、token），其余题照常返回；在响应 `warnings` 中给出「视频 X 出题失败，可稍后重试」（ACC-012）。**不得**用占位题凑数。
- **LLM 不可用（出题场景）**：`LLMPort` 抛 `LLMUnavailableError` → 接口级错误 `50001`（`/start`、`/chapter-exam`），不伪装成「无题目」。
- **LLM 不可用（批改场景）**：`/submit` 中 `grade()` 捕获 `LLMUnavailableError`，受影响的主观题转 `PENDING_REVIEW`（`is_correct=None`、`score=None`），**不返回 `50001`**、不阻塞其他题（ACC-013；architecture.md §5.3）。客观题仍确定性判分。
- **批改异常**：`grade()` 内部捕获所有解析/LLM 异常，返回 `GradeResult(status=PENDING_REVIEW, is_correct=None, score=None, feedback="待人工复核")`，**不抛异常**、不把异常写成 `is_correct = False`。
- **降级顺序**：先在已有结果上追加标注，不得用占位文案覆盖已拿到的有效结果。

## 5. 配置项与已拍板事项（不阻塞本模块启动）

| 项 | 口径 | 依据 |
| --- | --- | --- |
| 「已学完」阈值 | 读 `get_settings().video_completed_progress_threshold`（默认 `80.0`，`0–100` 百分制刻度，不硬编码）；判定写成纯函数 `select_completed(videos, threshold)` | D-19 T1，组长实测确认 2026-12-11 |
| 业务错误码 40010 / 40011 / 40012 | 用 `BadRequestError("...", code=ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE / VIDEO_CONTENT_MISSING / EXAM_NO_CONTENT)`，不新增异常类 | 组长拍板 2026-12-11 |
| 主观题 `is_correct` 阈值 0.6、分值精度 2 位小数 | 本模块自定，已记入 `docs/progress/member1.md` | AGENTS.md §2 已批准范围内小细节 |
