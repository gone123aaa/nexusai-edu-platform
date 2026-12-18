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
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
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
    LocalVideoProgressPort,
    PracticeRepository,
    PracticeSession,
    PurchasedCoursePort,
    Question,
    QuestionCounts,
    QuestionGenerationPort,
    QuestionType,
    VideoContent,
    VideoContentPort,
)
from contexts.self_practice.domain.rules import (
    check_duration,
    count_chars,
    exam_score_weights,
    is_contiguous_selection,
    merge_document,
    merge_video_progress,
    remaining_quota,
    score_weights_for_questions,
    select_completed,
    sort_videos_by_sort,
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
from shared.infrastructure.memory.port import LockPort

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
        local_video_progress: LocalVideoProgressPort | None = None,
        generation_lock: LockPort | None = None,
        generation_lock_ttl_seconds: int = 180,
        min_minutes: int = 45,
        max_minutes: int = 120,
        practice_daily_limit: int = 2,
        exam_daily_limit: int = 1,
        progress_threshold: float = 80.0,
    ) -> None:
        self._videos = video_content
        self._generation = generation
        self._grading = grading
        self._repo = repository
        self._purchased = purchased_course
        self._local_progress = local_video_progress
        self._generation_lock = generation_lock
        self._generation_lock_ttl = max(30, int(generation_lock_ttl_seconds))
        self._min_minutes = min_minutes
        self._max_minutes = max_minutes
        self._practice_limit = practice_daily_limit
        self._exam_limit = exam_daily_limit
        self._threshold = progress_threshold

    @contextmanager
    def _generation_guard(self, student_id: str, session_type: str) -> Iterator[None]:
        """按学员与会话类型加分布式防重锁，避免中途退出后重复发起出题（D-34）。"""
        if self._generation_lock is None:
            yield
            return
        lock_key = f"lock:practice_gen:{session_type}:{student_id}"
        lock_token = str(uuid.uuid4())
        acquired = True
        try:
            acquired = self._generation_lock.acquire_lock(
                lock_key, lock_token, self._generation_lock_ttl
            )
        except Exception:
            _logger.warning("获取出题防重锁失败，降级放行：key=%s", lock_key)
            yield
            return
        if not acquired:
            raise ConflictError("正在出题中，请勿重复提交，稍后可在记录中查看")
        try:
            yield
        finally:
            try:
                self._generation_lock.release_lock(lock_key, lock_token)
            except Exception:
                _logger.warning("释放出题防重锁失败：key=%s", lock_key)

    def _list_videos_with_progress(
        self, token: str, course_id: str, student_id: str | None
    ) -> list[VideoContent]:
        videos = self._videos.list_videos(token, course_id)
        if self._local_progress is None or not student_id:
            return videos
        local_map = self._local_progress.get_course_max_progress(student_id, course_id)
        return merge_video_progress(videos, local_map)

    # ---- 1. available-videos ----
    def available_videos(
        self, token: str, course_id: str, student_id: str | None = None
    ) -> AvailableVideosResult:
        """列出某课程已学完视频；未购课程 40300。"""
        course = self._require_purchased(token, course_id)
        videos = self._list_videos_with_progress(token, course_id, student_id)
        # 按 sort 排序，保证前端勾选顺序与 start() 的连续性判定基准一致（FR-010）。
        completed = sort_videos_by_sort(select_completed(videos, self._threshold))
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
        with self._generation_guard(student_id, "practice"):
            return self._start_unlocked(token, student_id, course_id, video_ids)

    def _start_unlocked(
        self, token: str, student_id: str, course_id: str, video_ids: list[str]
    ) -> StartResult:
        self._check_quota(student_id, "practice", self._practice_limit)

        course = self._require_purchased(token, course_id)
        all_videos = self._list_videos_with_progress(token, course_id, student_id)
        by_id = {v.video_id: v for v in all_videos}
        selected = [by_id[vid] for vid in video_ids if vid in by_id]
        completed = select_completed(selected, self._threshold)

        # SRS FR-010：以「课程全部已学完视频」按 sort 排序后的列表为基准（与前端
        # available-videos 勾选来源一致），所选 videoIds 的下标必须连续，不允许
        # 「选第 1 和第 3 个跳过第 2 个」。sort 外部跳号不影响（按下标而非数值判定）。
        # 不可用 completed（用户所选子集）作基准——那样下标恒从 0 连续，校验失效。
        available_completed = select_completed(all_videos, self._threshold)
        ordered_available_ids = [v.video_id for v in sort_videos_by_sort(available_completed)]
        if not is_contiguous_selection(ordered_available_ids, video_ids):
            raise BadRequestError("所选知识点必须连续，不能跨知识点选择")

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
        video_ids = [v.video_id for v in with_content]

        # 需求 9.1.3 / FR-017：每次发起练习均重新生成题目，不复用历史题（D-09 复用策略已废弃）。
        # 全部题量按视频轮询分摊，每次只传该视频应出的题量，避免每视频传全量 counts
        # 造成 N 倍题量（D-10）。
        questions: list[Question] = []
        for qtype, planned in (
            (QuestionType.MULTI_CHOICE, counts.multi_choice),
            (QuestionType.SHORT_ANSWER, counts.short_answer),
            (QuestionType.SCENARIO, counts.scenario),
            (QuestionType.CODE_FILL, counts.code_fill),
        ):
            if planned <= 0:
                continue
            allocation = self._allocate_shortfall(planned, len(with_content))
            for video, amount in zip(with_content, allocation, strict=True):
                if amount <= 0:
                    continue
                partial = QuestionCounts(
                    multi_choice=amount if qtype is QuestionType.MULTI_CHOICE else 0,
                    short_answer=amount if qtype is QuestionType.SHORT_ANSWER else 0,
                    scenario=amount if qtype is QuestionType.SCENARIO else 0,
                    code_fill=amount if qtype is QuestionType.CODE_FILL else 0,
                )
                try:
                    generated = self._generation.generate_by_video(video, partial)
                except LLMUnavailableError:
                    # 出题场景：LLM 不可用是接口级错误（§4.4），不伪装成无题目。
                    raise
                except Exception:
                    _logger.warning("视频出题失败：video_id=%s", video.video_id)
                    warnings.append(f"视频《{video.title}》出题失败，可稍后重试")
                    continue
                questions.extend(generated[:amount])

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
        with self._generation_guard(student_id, "chapter_exam"):
            return self._chapter_exam_unlocked(token, student_id, course_id, chapter_id)

    def _chapter_exam_unlocked(
        self, token: str, student_id: str, course_id: str, chapter_id: str | None = None
    ) -> StartResult:
        self._check_quota(student_id, "chapter_exam", self._exam_limit)
        course = self._require_purchased(token, course_id)
        videos = self._videos.list_videos(token, course_id)
        with_summary = [v for v in videos if v.summary.strip()]
        if not with_summary:
            raise BadRequestError("该课程暂无可考内容", code=ErrorCode.EXAM_NO_CONTENT)

        # 去重复：取当前学员在本课程下的历史题干注入出题 prompt 作负向约束，
        # 既避免本人重复刷原题，又不让其他学员耗尽本课程核心考点。非致命：查询失败则退回无约束出题。
        try:
            history_stems = self._repo.list_course_question_stems(student_id, course_id, 50)
        except Exception:
            _logger.warning("查询历史题干失败，跳过去重复：course_id=%s", course_id)
            history_stems = []
        try:
            questions = self._generation.generate_chapter_exam(with_summary, history_stems)
        except LLMUnavailableError:
            raise
        except Exception as exc:
            # 出题异常不落 0 题空会话：否则会白占当日 1 次考试限额。
            # LLM 不可用走上方 raise（接口级 50001）；其余异常改为可重试提示。
            _logger.warning("章节考试出题失败：course_id=%s", course_id)
            raise BadRequestError("本次考试出题失败，请稍后重试") from exc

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

        # 百分制（开发者 2026-12-12 指定）：按会话类型选择单题满分权重。
        # 自主练习按论述题数反推字数档位；章节考试用固定分值（满分 100）。
        if session.session_type == "practice":
            weights = score_weights_for_questions(questions)
        elif session.session_type == "chapter_exam":
            weights = exam_score_weights()
        else:
            weights = None

        graded: list[GradedAnswer] = []
        for question in questions:
            raw = answer_map[question.question_id]
            result = self._grade_one(question, raw)
            weight = (weights or {}).get(question.type)
            if weight is not None:
                result = replace(
                    result,
                    score=round(result.score * weight, 2) if result.score is not None else None,
                    full_score=weight,
                )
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
    @staticmethod
    def _allocate_shortfall(shortfall: int, video_count: int) -> list[int]:
        """把出题缺口尽量均匀分摊到各视频，返回与视频数等长的题量列表。"""
        if video_count <= 0:
            return []
        base, remainder = divmod(shortfall, video_count)
        return [base + (1 if i < remainder else 0) for i in range(video_count)]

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
