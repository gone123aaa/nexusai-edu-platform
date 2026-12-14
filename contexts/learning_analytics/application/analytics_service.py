"""学情分析应用服务。

用途：编排一次「学员学情总览」查询：
1. 校验路径学员与当前登录学员一致；
2. 从外部课程系统读取已购课程和视频进度；
3. 从本地只读仓储读取已提交会话中的作答；
4. 调用 domain 纯函数完成统计；
5. 逐项生成薄弱点归因，单项失败用确定性兜底；
6. 组装 `AnalyticsOverview` 返回给 interface 层。

本层不直接访问 HTTP / SQLAlchemy / LLM SDK，全部通过端口调用，测试用 Fake 实现。
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

from contexts.learning_analytics.domain.models import (
    AnalyticsOverview,
    GradedAnswer,
    LearningProfile,
    VideoProgress,
    WeakPoint,
    WeakPointCourse,
)
from contexts.learning_analytics.domain.ports import (
    AttributionPort,
    AttributionRequest,
    LocalVideoProgressReader,
    PracticeRecordReader,
    StudyProgressPort,
)
from contexts.learning_analytics.domain.rules import (
    INCLUDED_SESSION_TYPES,
    build_mastery_trend,
    calculate_overall_accuracy,
    calculate_subjective_average,
    count_completed_videos,
    fallback_attribution,
    find_last_active_at,
    find_weak_points,
    is_counted_answer,
    resolve_course_titles,
)
from shared.common.exception.base import ForbiddenError, LLMUnavailableError

_logger = logging.getLogger(__name__)

# 归因输入最多带 5 条错题题干，每条截断到 120 字（契约 §7）。
ATTRIBUTION_STEM_LIMIT = 5
ATTRIBUTION_STEM_MAX_CHARS = 120


class AnalyticsService:
    """学情总览用例的应用服务。"""

    def __init__(
        self,
        study_progress: StudyProgressPort,
        record_reader: PracticeRecordReader,
        attribution: AttributionPort,
        progress_threshold: float,
        local_video_progress: LocalVideoProgressReader | None = None,
    ) -> None:
        """保存端口依赖与视频完成阈值。

        Args:
            study_progress: 外部课程系统端口。
            record_reader: 本地练习记录只读端口。
            attribution: 薄弱点归因端口。
            progress_threshold: 视频完成阈值，由装配层从配置读取
                （`video_completed_progress_threshold`，默认 80.0，0–100 刻度）。
            local_video_progress: 站内视频最高播放进度只读端口（可选）。
        """
        self._study_progress = study_progress
        self._record_reader = record_reader
        self._attribution = attribution
        self._progress_threshold = progress_threshold
        self._local_video_progress = local_video_progress

    def get_student_overview(
        self, student_id: str, current_student_id: str, token: str
    ) -> AnalyticsOverview:
        """查询指定学员的学情总览。

        Args:
            student_id: 路径参数中的学员 id。
            current_student_id: 当前登录学员 id（由凭证解析得到）。
            token: 学员登录凭证，只透传给外部系统，不落库、不写日志。

        Returns:
            学习画像、掌握度趋势与薄弱点。

        Raises:
            ForbiddenError: 路径学员与当前登录学员不一致。
            MbzUnavailableError: 外部课程系统不可用（由端口抛出）。
            MbzTokenExpiredError: 凭证缺失或失效（由端口抛出）。
        """
        if student_id != current_student_id:
            raise ForbiddenError("只能查看自己的学情数据")

        courses = self._study_progress.list_purchased_courses(token)
        # 外部列表可能重复返回同一门课程，计数和视频汇总都按 courseId 去重。
        unique_courses = {course.course_id: course for course in courses}
        videos: list[VideoProgress] = []
        for course_id in unique_courses:
            videos.extend(self._study_progress.list_videos(token, course_id))

        if self._local_video_progress is not None and videos:
            local_progress = self._local_video_progress.get_student_max_progress(student_id)
            if local_progress:
                videos = [
                    VideoProgress(
                        video_id=v.video_id,
                        course_id=v.course_id,
                        title=v.title,
                        progress=max(
                            v.progress,
                            min(100.0, max(0.0, float(local_progress.get(v.video_id, 0.0)))),
                        ),
                    )
                    for v in videos
                ]

        answers = self._record_reader.list_submitted_answers(student_id, INCLUDED_SESSION_TYPES)
        titles = resolve_course_titles(answers, list(unique_courses.values()))

        profile = LearningProfile(
            purchased_course_count=len(unique_courses),
            completed_video_count=count_completed_videos(videos, self._progress_threshold),
            total_video_count=len(videos),
            overall_accuracy=calculate_overall_accuracy(answers),
            subjective_average_score=calculate_subjective_average(answers),
            last_active_at=find_last_active_at(answers),
        )
        weak_points = [
            self._build_weak_point(candidate, answers, titles)
            for candidate in find_weak_points(answers)
        ]
        return AnalyticsOverview(
            profile=profile,
            mastery_trend=build_mastery_trend(answers, titles),
            weak_points=weak_points,
        )

    def _build_weak_point(
        self,
        candidate: WeakPointCourse,
        answers: Sequence[GradedAnswer],
        titles: Mapping[str, str],
    ) -> WeakPoint:
        """为一个薄弱课程补齐标题与一句话归因。

        Args:
            candidate: domain 筛出的薄弱课程（含正确率）。
            answers: 全部作答，用于挑选错题题干与统计样本数。
            titles: `course_id -> title` 映射。

        Returns:
            带标题和归因的薄弱点。

        归因失败只影响当前项：记录 warning 后使用确定性兜底话术，
        不影响其他薄弱点，也不让整个接口报错（FR-024）。
        """
        course_id = candidate.course_id
        title = titles.get(course_id, "")
        request = AttributionRequest(
            course_id=course_id,
            course_title=title,
            accuracy=candidate.accuracy,
            wrong_question_stems=_collect_wrong_stems(answers, course_id),
            graded_answer_count=sum(
                1
                for answer in answers
                if answer.course_id == course_id and is_counted_answer(answer)
            ),
        )
        try:
            attribution = self._attribution.attribute(request)
        except (LLMUnavailableError, ValueError) as exc:
            # 只记录课程 id 和异常类型，题干与用户内容不进日志。
            _logger.warning(
                "薄弱点归因失败，使用兜底话术：course_id=%s, error=%s",
                course_id,
                type(exc).__name__,
            )
            attribution = fallback_attribution(title, candidate.accuracy)
        return WeakPoint(
            course_id=course_id,
            course_title=title,
            accuracy=candidate.accuracy,
            attribution=attribution,
        )


def _collect_wrong_stems(answers: Sequence[GradedAnswer], course_id: str) -> list[str]:
    """收集某课程的错题题干，供 LLM 归因使用。

    Args:
        answers: 全部作答。
        course_id: 目标课程 id。

    Returns:
        去重后的错题题干：跳过空题干与非 `graded` 作答，按出现顺序最多取 5 条，
        每条截断到 120 字（契约 §7）。

    只取 `is_correct` 明确为 `False` 的作答；`pending_review` 的作答
    （`is_correct is None`）不是错题，不进入归因输入。
    """
    stems: list[str] = []
    seen: set[str] = set()
    for answer in answers:
        if answer.course_id != course_id or not is_counted_answer(answer):
            continue
        if answer.is_correct:
            continue
        stem = answer.question_stem.strip()
        if not stem or stem in seen:
            continue
        seen.add(stem)
        stems.append(stem[:ATTRIBUTION_STEM_MAX_CHARS])
        if len(stems) >= ATTRIBUTION_STEM_LIMIT:
            break
    return stems
