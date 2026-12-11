from contexts.sales_assistant.domain.models import SubjectSelection
from contexts.sales_assistant.infrastructure.course_catalog import MbzCourseCatalog


class FakeMbz:
    def __init__(self, responses: list[object]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict | None]] = []

    def post(self, path: str, body: dict | None = None, *, token: str | None = None) -> object:
        self.calls.append((path, body))
        return self.responses.pop(0)


SELECTION = SubjectSelection(
    parent_id="1934275035996008450",
    parent_title="人工智能",
    child_id="2114657204919508994",
    child_title="大模型应用开发岗",
)


def test_list_courses_maps_items_and_drops_price_and_lesson_num() -> None:
    client = FakeMbz(
        [
            {
                "current": 1,
                "hasNext": False,
                "items": [
                    {
                        "id": "1947866074820304898",
                        "title": "第五模块：Transformer 热身赛",
                        "duration": 5293.016,
                        "description": "<p>课程&nbsp;简介</p>",
                        "cover": "https://example.com/cover.jpg",
                        "price": 0,
                        "lessonNum": 8,
                    }
                ],
            }
        ]
    )
    catalog = MbzCourseCatalog(client)

    cards = catalog.list_courses(SELECTION)

    assert len(cards) == 1
    card = cards[0]
    assert card.course_id == "1947866074820304898"
    assert card.title == "第五模块：Transformer 热身赛"
    assert card.duration_minutes == 88
    assert card.description == "课程 简介"
    assert card.cover == "https://example.com/cover.jpg"
    assert not hasattr(card, "price")
    assert not hasattr(card, "lesson_num")
    assert client.calls[0][0] == "/eduservice/coursefront/getFrontCourseList/1/100/undefined"
    assert client.calls[0][1] == {
        "subjectParentId": "1934275035996008450",
        "subjectId": "2114657204919508994",
    }


def test_list_courses_follows_pagination_until_has_next_is_false() -> None:
    client = FakeMbz(
        [
            {
                "hasNext": True,
                "items": [{"id": "1", "title": "课程一", "duration": 60}],
            },
            {
                "hasNext": False,
                "items": [{"id": "2", "title": "课程二", "duration": 120}],
            },
        ]
    )
    catalog = MbzCourseCatalog(client)

    cards = catalog.list_courses(SELECTION)

    assert [card.course_id for card in cards] == ["1", "2"]
    assert [call[0] for call in client.calls] == [
        "/eduservice/coursefront/getFrontCourseList/1/100/undefined",
        "/eduservice/coursefront/getFrontCourseList/2/100/undefined",
    ]


def test_list_courses_skips_items_without_id_or_title() -> None:
    client = FakeMbz(
        [
            {
                "hasNext": False,
                "items": [
                    {"title": "缺少 id"},
                    {"id": "2"},
                    {"id": "3", "title": "正常课程", "duration": "120"},
                ],
            }
        ]
    )
    catalog = MbzCourseCatalog(client)

    cards = catalog.list_courses(SELECTION)

    assert [card.course_id for card in cards] == ["3"]
    assert cards[0].duration_minutes == 2


def test_list_courses_returns_empty_when_payload_is_unexpected() -> None:
    client = FakeMbz([None, {"items": []}])

    assert MbzCourseCatalog(client).list_courses(SELECTION) == []
