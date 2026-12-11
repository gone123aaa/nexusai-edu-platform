"""自主练习 / 章节考试应用服务。

编排 6 个用例：available-videos / start / chapter-exam / submit / history / detail。
通过构造注入端口，全部 I/O（外部课程系统、数据库、LLM）走端口，测试用 Fake。

校验顺序与降级口径见 `docs/contracts/api/practice.md` 与 architecture.md §5.2：
- start：每日限额 → 已购 → 过滤已学完 → 时长 → 内容 → 复用/出题；
- chapter-exam：每日限额 → 已购 → 读 summary → 过滤空 → 固定出题（不复用）；
- submit：会话归属/状态 → 逐题判分（LLM 异常降级 pending_review）→ 汇总 → 落库。
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from contexts.self_practice.application.dtos import (
    AvailableVideosResult,
    DetailResult,
    HistoryItem,
    HistoryResult,
    ResultItem,
    StartResult,
    SubmitResult,
    VideoListItem,
    frontend_type,
    to_frontend_question_dto,
)
from contexts.self_practice.domain.ports import (
    GradedAnswer,
    GradeResult,
    GradeStatus,
    GradingPort,
    PracticeRepository,
    PracticeSession,
    PurchasedCoursePort,
    Question,
    QuestionGenerationPort,
    VideoContentPort,
)
from contexts.self_practice.domain.rules import (
    check_duration,
    count_chars,
    merge_document,
    remaining_quota,
    select_completed,
    summarize_score,
)
from shared.common.exception.base import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    LLMUnavailableError,
    NotFoundError,
    RateLimitError,
)
from shared.common.exception.codes import ErrorCode
from shared.common.util.date_util import china_today_start_utc

_logger = logging.getLogger(__name__)

_VALID_SESSION_TYPES = frozenset({"practice", "chapter_exam"})


class PracticeService:
    """六个用例的应用服务（无框架依赖）。"""

    def __init__(
        self,
        *,
        video_content: VideoContentPort,
        generation: QuestionGenerationPort,
        grading: GradingPort | None,
        repository: PracticeRepository,
        purchased_course: PurchasedCoursePort | None = None,
        min_minutes: int = 45,
        max_minutes: int = 120,
        practice_daily_limit: int = 2,
        exam_daily_limit: int = 1,
        progress_threshold: float = 0.8,
    ) -> None:
        self._videos = video_content
        self._generation = generation
        self._grading = grading
        self._repo = repository
        self._purchased = purchased_course
        self._min_minutes = min_minutes
        self._max_minutes = max_minutes
        self._practice_limit = practice_daily_limit
        self._exam_limit = exam_daily_limit
        self._threshold = progress_threshold

    # ---- 1. available-videos ----
    def available_videos(self, token: str, course_id: str) -> AvailableVideosResult:
        """列出某课程已学完视频；未购课程 40300。"""
        course = self._require_purchased(token, course_id)
        videos = self._videos.list_videos(token, course_id)
        completed = select_completed(videos, self._threshold)
        return AvailableVideosResult(
            course_title=course.title,
            videos=[
                VideoListItem(
                    video_id=v.video_id,
                    title=v.title,
                    sort=v.sort,
                    duration_seconds=v.duration_seconds,
                    completed=True,
                )
                for v in completed
            ],
        )

    # ---- 2. start ----
    def start(
        self, token: str, student_id: str, course_id: str, video_ids: list[str]
    ) -> StartResult:
        """发起自主练习：限额 → 已购 → 已学完 → 时长 → 内容 → 出题 → 落库。"""
        if not video_ids:
            raise BadRequestError("videoIds 不能为空")
        self._check_quota(student_id, "practice", self._practice_limit)

        course = self._require_purchased(token, course_id)
        all_videos = self._videos.list_videos(token, course_id)
        by_id = {v.video_id: v for v in all_videos}
        selected = [by_id[vid] for vid in video_ids if vid in by_id]
        completed = select_completed(selected, self._threshold)

        selected_seconds = sum(v.duration_seconds for v in completed)
        duration = check_duration(selected_seconds, self._min_minutes, self._max_minutes)
        if not duration.ok:
            raise BadRequestError(
                duration.message,
                code=ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE,
                data={
                    "selectedMinutes": round(selected_seconds / 60, 2),
                    "lowerMinutes": self._min_minutes,
                    "upperMinutes": self._max_minutes,
                    "diffMinutes": round(
                        abs(
                            selected_seconds
                            - (
                                self._min_minutes
                                if selected_seconds < self._min_minutes * 60
                                else self._max_minutes
                            )
                            * 60
                        )
                        / 60,
                        2,
                    ),
                },
            )

        warnings: list[str] = []
        with_content = [v for v in completed if v.course_document.strip()]
        missing = [v for v in completed if not v.course_document.strip()]
        if missing:
            names = "、".join(v.title for v in missing)
            warnings.append(f"视频《{names}》的 courseDocument 为空，已跳过，请教研补录")
        if not with_content:
            raise BadRequestError("所选视频全部缺少课程内容", code=ErrorCode.VIDEO_CONTENT_MISSING)

        document = merge_document(with_content)
        counts = self._generation.plan_counts(count_chars(document))
        questions: list[Question] = []
        for video in with_content:
            try:
                questions.extend(self._generation.generate_by_video(video, counts))
            except LLMUnavailableError:
                # 出题场景：LLM 不可用是接口级错误（§4.4），不伪装成无题目。
                raise
            except Exception:
                _logger.warning("视频出题失败：video_id=%s", video.video_id)
                warnings.append(f"视频《{video.title}》出题失败，可稍后重试")

        session = PracticeSession(
            practice_id=str(uuid.uuid4()),
            student_id=student_id,
            course_id=course_id,
            course_title=course.title,
            chapter_id=None,
            video_ids=video_ids,
            session_type="practice",
            status="in_progress",
            started_at=datetime.now(UTC),
            submitted_at=None,
            total_score=None,
            full_score=None,
            pending_review_count=0,
        )
        self._repo.create_session(session, questions)
        return StartResult(
            practice_id=session.practice_id,
            session_type="practice",
            total_duration_seconds=selected_seconds,
            questions=[to_frontend_question_dto(q) for q in questions],
            warnings=warnings,
        )

    # ---- 3. chapter-exam ----
    def chapter_exam(
        self, token: str, student_id: str, course_id: str, chapter_id: str | None = None
    ) -> StartResult:
        """发起章节考试：限额 → 已购 → 读 summary → 过滤空 → 固定出题（不复用）。"""
        self._check_quota(student_id, "chapter_exam", self._exam_limit)
        course = self._require_purchased(token, course_id)
        videos = self._videos.list_videos(token, course_id)
        with_summary = [v for v in videos if v.summary.strip()]
        if not with_summary:
            raise BadRequestError("该课程暂无可考内容", code=ErrorCode.EXAM_NO_CONTENT)

        try:
            questions = self._generation.generate_chapter_exam(with_summary)
        except LLMUnavailableError:
            raise
        except Exception:
            _logger.warning("章节考试出题失败：course_id=%s", course_id)
            questions = []

        session = PracticeSession(
            practice_id=str(uuid.uuid4()),
            student_id=student_id,
            course_id=course_id,
            course_title=course.title,
            chapter_id=chapter_id,
            video_ids=[v.video_id for v in videos],
            session_type="chapter_exam",
            status="in_progress",
            started_at=datetime.now(UTC),
            submitted_at=None,
            total_score=None,
            full_score=None,
            pending_review_count=0,
        )
        self._repo.create_session(session, questions)
        warnings = [] if questions else ["本次考试出题失败，请稍后重试"]
        return StartResult(
            practice_id=session.practice_id,
            session_type="chapter_exam",
            total_duration_seconds=0,
            questions=[to_frontend_question_dto(q) for q in questions],
            warnings=warnings,
        )

    # ---- 4. submit ----
    def submit(
        self,
        token: str,
        student_id: str,
        practice_id: str,
        answers: list[dict],
    ) -> SubmitResult:
        """提交判分：归属/状态校验 → 逐题判分 → 汇总 → 落库。"""
        session = self._repo.get_session(practice_id)
        if session is None:
            raise NotFoundError("练习会话不存在")
        if session.student_id != student_id:
            raise ForbiddenError("只能提交自己的练习")
        if session.status == "submitted":
            raise ConflictError("该练习已提交")

        questions = self._repo.get_questions(practice_id)
        answer_map: dict[str, object] = {}
        for item in answers:
            qid = item.get("questionId")
            if not qid or qid in answer_map:
                raise BadRequestError("答案缺失或 questionId 重复")
            answer_map[qid] = item.get("answer")
        expected = {q.question_id for q in questions}
        if set(answer_map) != expected:
            raise BadRequestError("答案必须覆盖本次会话全部题目")

        graded: list[GradedAnswer] = []
        for question in questions:
            raw = answer_map[question.question_id]
            result = self._grade_one(question, raw)
            graded.append(GradedAnswer(question_id=question.question_id, answer=raw, result=result))

        total, full, pending = summarize_score([g.result for g in graded])
        self._repo.save_submission(practice_id, graded, total, full)

        results = [
            self._to_result_item(q, g.answer, g.result)
            for q, g in zip(questions, graded, strict=True)
        ]
        return SubmitResult(
            practice_id=practice_id,
            total_score=total,
            full_score=full,
            pending_review_count=pending,
            results=results,
        )

    # ---- 5. history ----
    def history(self, student_id: str, session_type: str | None) -> HistoryResult:
        """已提交会话列表；session_type 非法枚举 → 40000。"""
        if session_type is not None and session_type not in _VALID_SESSION_TYPES:
            raise BadRequestError("sessionType 非法")
        summaries = self._repo.list_history(student_id, session_type)
        return HistoryResult(
            sessions=[
                HistoryItem(
                    practice_id=s.practice_id,
                    session_type=s.session_type,
                    course_title=s.course_title,
                    started_at=s.started_at,
                    submitted_at=s.submitted_at,
                    total_score=s.total_score,
                    full_score=s.full_score,
                    status=s.status,
                )
                for s in summaries
            ]
        )

    # ---- 6. detail ----
    def detail(self, token: str, student_id: str, practice_id: str) -> DetailResult:
        """回顾详情：仅本人、仅已提交；否则 40400。"""
        session = self._repo.get_session(practice_id)
        if session is None or session.status != "submitted":
            raise NotFoundError("会话不存在或未提交")
        if session.student_id != student_id:
            raise ForbiddenError("只能查看自己的练习")

        questions = self._repo.get_questions(practice_id)
        answers = self._repo.get_answers(practice_id)
        answer_by_id = {a.question_id: a for a in answers}
        results = []
        for q in questions:
            existing = answer_by_id.get(q.question_id)
            if existing is None:
                continue
            results.append(self._to_result_item(q, existing.answer, existing.result))

        total, full, pending = summarize_score([a.result for a in answers])
        return DetailResult(
            practice_id=session.practice_id,
            session_type=session.session_type,
            course_title=session.course_title,
            status=session.status,
            started_at=session.started_at,
            submitted_at=session.submitted_at,
            total_score=total,
            full_score=full,
            pending_review_count=pending,
            results=results,
        )

    # ---- helpers ----
    def _require_purchased(self, token: str, course_id: str):
        if self._purchased is None:
            # 装配层应为 start/chapter-exam/available-videos 注入此端口。
            raise BadRequestError("缺少已购课程校验端口")
        course = self._purchased.get_purchased_course(token, course_id)
        if course is None:
            raise ForbiddenError("未购买该课程")
        return course

    def _check_quota(self, student_id: str, session_type: str, limit: int) -> None:
        used = self._repo.count_sessions_since(student_id, session_type, china_today_start_utc())
        if remaining_quota(used, limit) <= 0:
            raise RateLimitError("今日次数已用完")

    def _grade_one(self, question: Question, raw: object) -> GradeResult:
        """单题判分；LLM 不可用/解析异常一律降级 pending_review，不抛异常。"""
        if self._grading is None:
            raise BadRequestError("缺少批改端口")
        try:
            return self._grading.grade(question, raw)  # type: ignore[arg-type]
        except (LLMUnavailableError, Exception):
            _logger.warning("批改异常，降级 pending_review：question_id=%s", question.question_id)
            return GradeResult(
                question_id=question.question_id or "",
                status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
                score=None,
                full_score=1.0,
                feedback="待人工复核",
            )

    @staticmethod
    def _to_result_item(question: Question, answer: object, result: GradeResult) -> ResultItem:
        """组装结果条目（含答案/参考答案/解析）。"""
        return ResultItem(
            question_id=question.question_id,
            type=frontend_type(question.type),
            stem=question.stem,
            options=question.options,
            scenario=question.scenario,
            code=question.code,
            answer=answer,  # type: ignore[arg-type]
            status=result.status,
            is_correct=result.is_correct,
            score=result.score,
            full_score=result.full_score,
            feedback=result.feedback,
            reference_answer=question.reference_answer,
            explanation=question.explanation,
        )
