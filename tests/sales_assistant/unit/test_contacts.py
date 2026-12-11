import pytest

from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import ContactType


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("我的手机号是 17612345678", [(ContactType.PHONE, "17612345678")]),
        (
            "可以打 17612345678 或 17687654321",
            [(ContactType.PHONE, "17612345678"), (ContactType.PHONE, "17687654321")],
        ),
        ("微信：coder_2026", [(ContactType.WECHAT, "coder_2026")]),
        ("vx: abc12345", [(ContactType.WECHAT, "abc12345")]),
        ("WeChat ID: hello_2026", [(ContactType.WECHAT, "hello_2026")]),
        ("微信号是 coder_2026", [(ContactType.WECHAT, "coder_2026")]),
        ("没有联系方式", []),
        ("12345678901", []),
        ("1761234567", []),
        (
            "17612345678 微信：coder_2026",
            [
                (ContactType.PHONE, "17612345678"),
                (ContactType.WECHAT, "coder_2026"),
            ],
        ),
    ],
)
def test_detect_contacts_extracts_phone_and_wechat(
    text: str, expected: list[tuple[ContactType, str]]
) -> None:
    detected = [(item.contact_type, item.contact_value) for item in rules.detect_contacts(text)]
    assert detected == expected


@pytest.mark.parametrize(
    ("contact_type", "value", "valid"),
    [
        (ContactType.PHONE, "17612345678", True),
        (ContactType.PHONE, "1761234567", False),
        (ContactType.PHONE, "27612345678", False),
        (ContactType.PHONE, "1761234567a", False),
        (ContactType.WECHAT, "coder_2026", True),
        (ContactType.WECHAT, "abc12345", True),
        (ContactType.WECHAT, "123456", False),
        (ContactType.WECHAT, "ab", False),
        (ContactType.WECHAT, "has space", False),
    ],
)
def test_validate_contact(contact_type: ContactType, value: str, valid: bool) -> None:
    assert rules.validate_contact(contact_type, value) is valid
