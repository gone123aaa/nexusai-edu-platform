from datetime import UTC, datetime

from shared.common.util.date_util import china_today_start_utc, to_iso_utc
from shared.common.util.json_util import extract_json_block, safe_json_loads, stringify_large_ints
from shared.common.util.string_util import mask_phone, normalize_whitespace, strip_html, truncate


def test_string_utils() -> None:
    assert strip_html("<p>Hello&nbsp;&amp;&nbsp;<b>World</b></p>") == "Hello & World"
    assert strip_html(None) == ""
    assert normalize_whitespace("  a\n\t  b  ") == "a b"
    assert truncate("abcdef", 5) == "ab..."
    assert truncate("abc", 5) == "abc"
    assert mask_phone("17696761346") == "176****1346"
    assert mask_phone("123") == "***"
    assert mask_phone(None) == ""


def test_json_utils_and_large_int_stringification() -> None:
    assert safe_json_loads('{"a": 1}') == {"a": 1}
    assert safe_json_loads("{bad") is None
    assert extract_json_block('prefix\n```json\n{"ok": true}\n```\nsuffix') == {"ok": True}
    assert extract_json_block('{"direct": 2}') == {"direct": 2}
    assert extract_json_block("not json") is None

    payload = {
        "id": 2038618646899777537,
        "small": 42,
        "flag": True,
        "nested": [{"videoId": 1947866074820304898, "count": 8}],
    }
    converted = stringify_large_ints(payload)
    assert converted["id"] == "2038618646899777537"
    assert converted["small"] == 42
    assert converted["flag"] is True
    assert converted["nested"][0]["videoId"] == "1947866074820304898"
    assert converted["nested"][0]["count"] == 8


def test_china_today_start_utc_boundary() -> None:
    # 2026-12-10 00:30:00+08:00 == 2026-12-09 16:30:00 UTC -> China midnight is 2026-12-09 16:00:00Z
    dt1 = datetime(2026, 12, 9, 16, 30, 0, tzinfo=UTC)
    assert china_today_start_utc(dt1) == datetime(2026, 12, 9, 16, 0, 0, tzinfo=UTC)

    # 2026-12-09 23:30:00+08:00 == 2026-12-09 15:30:00 UTC -> China midnight is 2026-12-08 16:00:00Z
    dt2 = datetime(2026, 12, 9, 15, 30, 0, tzinfo=UTC)
    assert china_today_start_utc(dt2) == datetime(2026, 12, 8, 16, 0, 0, tzinfo=UTC)

    assert to_iso_utc(dt1).endswith("+00:00")
