"""装配层测试：阈值来自配置、提示词路径可用。

不访问真实 mbz / LLM：端口用本地 Fake 实现。
"""

from __future__ import annotations

from contexts.learning_analytics.domain.models import PurchasedCourse, VideoProgress
from contexts.learning_analytics.domain.ports import AttributionRequest
from contexts.learning_analytics.interface.dependencies import (
    get_analytics_service,
    load_attribution_prompt,
)
from shared.infrastructure.config import Settings


class FakeStudyProgress:
    """返回一门课程、两个视频（79 分与 80 分）。"""

    def list_purchased_courses(self, token: str) -> list[PurchasedCourse]:
        return [PurchasedCourse(course_id="c1", title="课程一")]

    def list_videos(self, token: str, course_id: str) -> list[VideoProgress]:
        return [
            VideoProgress(video_id="v1", course_id=course_id, title="视频一", progress=79.0),
            VideoProgress(video_id="v2", course_id=course_id, title="视频二", progress=80.0),
        ]


class FakeRecordReader:
    """没有作答记录。"""

    def list_submitted_answers(self, student_id: str, session_types: list[str]) -> list:
        return []


class FakeAttribution:
    """不会被调用（无薄弱点）。"""

    def attribute(self, request: AttributionRequest) -> str:
        return "建议巩固基础。"


def test_completed_video_threshold_comes_from_settings() -> None:
    settings = Settings(_env_file=None, video_completed_progress_threshold=80.0)
    service = get_analytics_service(
        settings,
        FakeStudyProgress(),  # type: ignore[arg-type]
        FakeRecordReader(),  # type: ignore[arg-type]
        FakeAttribution(),  # type: ignore[arg-type]
    )

    overview = service.get_student_overview("s1", "s1", "tok")

    # 80.0 为闭区间，只有 v2 完成。
    assert overview.profile.completed_video_count == 1
    assert overview.profile.total_video_count == 2


def test_attribution_prompt_file_is_readable() -> None:
    content = load_attribution_prompt()

    assert content.strip()
    assert "数据" in content
    assert "JSON" in content
