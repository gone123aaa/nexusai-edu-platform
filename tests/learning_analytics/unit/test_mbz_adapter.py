"""`MbzStudyProgressAdapter` 的适配器测试（Fake `MbzClient`）。

覆盖：
- 已购课程 / 视频接口的路径、请求体与 token 透传；
- 分页（`hasNext`、缺省时按整页判断）与空页终止；
- 外部 id 转字符串、字段容错；
- `MbzClient` 抛出的异常原样透传。
"""

from typing import Any

import pytest

from contexts.learning_analytics.infrastructure.mbz_adapter import MbzStudyProgressAdapter
from shared.common.exception.base import MbzTokenExpiredError, MbzUnavailableError

COURSES_PATH = "/eduservice/coursefront/getUsersCourseList/{page}/50"
VIDEOS_PATH = "/eduvod/video/getFrontVideoList/{course_id}/{page}/50"


class FakeMbzClient:
    """按路径返回预设 payload，并记录每次调用。"""

    def __init__(
        self,
        responses: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.responses = responses or {}
        self.error = error
        self.calls: list[tuple[str, dict[str, Any], str | None]] = []

    def post(
        self,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        token: str | None = None,
    ) -> Any:
        """记录调用；配置了 error 时抛出，否则按路径返回预设值（未知路径返回 None）。"""
        self.calls.append((path, dict(body or {}), token))
        if self.error is not None:
            raise self.error
        return self.responses.get(path)


def make_adapter(
    responses: dict[str, Any] | None = None,
    *,
    error: Exception | None = None,
    page_size: int = 50,
) -> tuple[MbzStudyProgressAdapter, FakeMbzClient]:
    """组装被测适配器与 Fake 客户端。"""
    client = FakeMbzClient(responses, error)
    return MbzStudyProgressAdapter(client, page_size=page_size), client


class TestPurchasedCourses:
    def test_single_page_maps_courses_and_sends_token(self):
        adapter, client = make_adapter(
            {
                COURSES_PATH.format(page=1): {
                    "hasNext": False,
                    "items": [
                        {"id": "c1", "title": "课程一"},
                        {"id": "c2", "title": "课程二"},
                    ],
                }
            }
        )

        courses = adapter.list_purchased_courses("tk")

        assert [(course.course_id, course.title) for course in courses] == [
            ("c1", "课程一"),
            ("c2", "课程二"),
        ]
        assert client.calls == [(COURSES_PATH.format(page=1), {}, "tk")]

    def test_follows_has_next_pages(self):
        adapter, client = make_adapter(
            {
                COURSES_PATH.format(page=1): {
                    "hasNext": True,
                    "current": 1,
                    "items": [{"id": "c1", "title": "课程一"}],
                },
                COURSES_PATH.format(page=2): {
                    "hasNext": False,
                    "current": 2,
                    "items": [{"id": "c2", "title": "课程二"}],
                },
            }
        )

        courses = adapter.list_purchased_courses("tk")

        assert [course.course_id for course in courses] == ["c1", "c2"]
        assert [call[0] for call in client.calls] == [
            COURSES_PATH.format(page=1),
            COURSES_PATH.format(page=2),
        ]

    def test_pages_by_full_page_when_has_next_missing(self):
        # 没有 hasNext / total 时，以「本页是否满 page_size」判断是否还有下一页。
        adapter, client = make_adapter(
            {
                "/eduservice/coursefront/getUsersCourseList/1/2": {
                    "items": [{"id": "c1"}, {"id": "c2"}],
                },
                "/eduservice/coursefront/getUsersCourseList/2/2": {
                    "items": [{"id": "c3"}],
                },
            },
            page_size=2,
        )

        courses = adapter.list_purchased_courses("tk")

        assert [course.course_id for course in courses] == ["c1", "c2", "c3"]
        assert len(client.calls) == 2

    def test_empty_page_stops_even_if_has_next_true(self):
        adapter, client = make_adapter(
            {
                COURSES_PATH.format(page=1): {"hasNext": True, "items": []},
            }
        )

        assert adapter.list_purchased_courses("tk") == []
        assert len(client.calls) == 1

    def test_non_dict_payload_returns_empty(self):
        adapter, client = make_adapter({COURSES_PATH.format(page=1): None})

        assert adapter.list_purchased_courses("tk") == []
        assert len(client.calls) == 1

    def test_skips_course_without_id_and_tolerates_missing_title(self):
        adapter, _ = make_adapter(
            {
                COURSES_PATH.format(page=1): {
                    "hasNext": False,
                    "items": [{"id": ""}, {"title": "无 id"}, {"id": "c1"}],
                }
            }
        )

        courses = adapter.list_purchased_courses("tk")

        assert [(course.course_id, course.title) for course in courses] == [("c1", "")]

    def test_token_expired_error_propagates(self):
        adapter, _ = make_adapter(error=MbzTokenExpiredError())

        with pytest.raises(MbzTokenExpiredError):
            adapter.list_purchased_courses("tk")


class TestVideos:
    def test_single_page_maps_video_progress(self):
        adapter, client = make_adapter(
            {
                VIDEOS_PATH.format(course_id="c1", page=1): {
                    "hasNext": False,
                    "items": [
                        {
                            "id": "v1",
                            "title": "视频一",
                            "courseId": "c1",
                            "progress": 88.5,
                        },
                        {"id": "v2", "title": "视频二", "progress": 100},
                    ],
                }
            }
        )

        videos = adapter.list_videos("tk", "c1")

        assert [
            (video.video_id, video.course_id, video.title, video.progress) for video in videos
        ] == [
            ("v1", "c1", "视频一", 88.5),
            ("v2", "c1", "视频二", 100.0),
        ]
        assert client.calls == [(VIDEOS_PATH.format(course_id="c1", page=1), {}, "tk")]

    def test_missing_or_invalid_progress_defaults_to_zero(self):
        adapter, _ = make_adapter(
            {
                VIDEOS_PATH.format(course_id="c1", page=1): {
                    "hasNext": False,
                    "items": [
                        {"id": "v1"},
                        {"id": "v2", "progress": "88%"},
                    ],
                }
            }
        )

        videos = adapter.list_videos("tk", "c1")

        assert [video.progress for video in videos] == [0.0, 0.0]

    def test_skips_video_without_id(self):
        adapter, _ = make_adapter(
            {
                VIDEOS_PATH.format(course_id="c1", page=1): {
                    "hasNext": False,
                    "items": [{"title": "无 id"}, {"id": "v1", "progress": 90.0}],
                }
            }
        )

        videos = adapter.list_videos("tk", "c1")

        assert [video.video_id for video in videos] == ["v1"]

    def test_uses_requested_course_id_when_item_missing_it(self):
        adapter, _ = make_adapter(
            {
                VIDEOS_PATH.format(course_id="c9", page=1): {
                    "hasNext": False,
                    "items": [{"id": "v1"}],
                }
            }
        )

        [video] = adapter.list_videos("tk", "c9")

        assert video.course_id == "c9"

    def test_mbz_unavailable_error_propagates(self):
        adapter, _ = make_adapter(error=MbzUnavailableError())

        with pytest.raises(MbzUnavailableError):
            adapter.list_videos("tk", "c1")

    def test_follows_pages(self):
        adapter, client = make_adapter(
            {
                VIDEOS_PATH.format(course_id="c1", page=1): {
                    "hasNext": True,
                    "items": [{"id": "v1"}],
                },
                VIDEOS_PATH.format(course_id="c1", page=2): {
                    "hasNext": False,
                    "items": [{"id": "v2"}],
                },
            }
        )

        videos = adapter.list_videos("tk", "c1")

        assert [video.video_id for video in videos] == ["v1", "v2"]
        assert len(client.calls) == 2
