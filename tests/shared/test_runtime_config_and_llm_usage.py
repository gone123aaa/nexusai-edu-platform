"""Tests for FR-034 runtime_config.env whitelist overrides and FR-035 llm_usage persistence."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from shared.infrastructure.config import (
    RUNTIME_CONFIG_WHITELIST,
    Settings,
    apply_runtime_config_overrides,
    parse_runtime_config_env,
)
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models.llm_usage import LLMUsage  # noqa: F401
from shared.infrastructure.db.session import create_db_engine
from shared.infrastructure.llm.deepseek import DeepSeekAdapter
from shared.infrastructure.llm.universal import UniversalLLMAdapter
from shared.infrastructure.llm.usage_recorder import build_usage_recorder, record_llm_usage


def test_parse_runtime_config_env_filters_secrets() -> None:
    content = """
    # comment line
    PRACTICE_DAILY_LIMIT=5
    TEACHING_SCORE_THRESHOLD="0.62"
    LLM_PROVIDER='deepseek'
    DEEPSEEK_API_KEY=sk-should-be-ignored
    ADMIN_JWT_SECRET=super-secret
    MYSQL_PASSWORD=db-secret
    DATABASE_URL=mysql+pymysql://evil
    """
    parsed = parse_runtime_config_env(content)
    assert parsed == {
        "PRACTICE_DAILY_LIMIT": "5",
        "TEACHING_SCORE_THRESHOLD": "0.62",
        "LLM_PROVIDER": "deepseek",
    }
    assert len(RUNTIME_CONFIG_WHITELIST) == 14
    assert "SALES_FAQ_CHUNK_SIZE" in RUNTIME_CONFIG_WHITELIST


def test_apply_runtime_config_overrides_beats_initial_env_and_protects_secrets(
    tmp_path: Path,
) -> None:
    override_file = tmp_path / "runtime_config.env"
    override_file.write_text(
        "PRACTICE_DAILY_LIMIT=6\n"
        "PDF_CHUNK_SIZE=700\n"
        "DEEPSEEK_API_KEY=leaked-key\n"
        "ADMIN_JWT_SECRET=hacked\n",
        encoding="utf-8",
    )
    env = {
        "PRACTICE_DAILY_LIMIT": "2",
        "DEEPSEEK_API_KEY": "real-secret-key",
        "ADMIN_JWT_SECRET": "real-jwt-secret",
    }

    applied = apply_runtime_config_overrides(override_file, environ=env)
    assert applied == {"PRACTICE_DAILY_LIMIT": "6", "PDF_CHUNK_SIZE": "700"}
    assert env["PRACTICE_DAILY_LIMIT"] == "6"
    assert env["PDF_CHUNK_SIZE"] == "700"
    assert env["DEEPSEEK_API_KEY"] == "real-secret-key"
    assert env["ADMIN_JWT_SECRET"] == "real-jwt-secret"


def test_apply_runtime_config_overrides_missing_file_returns_empty(tmp_path: Path) -> None:
    env: dict[str, str] = {"PRACTICE_DAILY_LIMIT": "2"}
    assert apply_runtime_config_overrides(tmp_path / "missing.env", environ=env) == {}
    assert env == {"PRACTICE_DAILY_LIMIT": "2"}


def test_record_llm_usage_upserts_and_matches_monitor_query(tmp_path: Path) -> None:
    db_path = tmp_path / "usage.db"
    engine = create_db_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    d1 = date(2026, 12, 13)
    d2 = date(2026, 12, 14)

    record_llm_usage(
        factory, model="deepseek-chat", prompt_tokens=100, completion_tokens=50, usage_date=d1
    )
    record_llm_usage(
        factory, model="deepseek-chat", prompt_tokens=200, completion_tokens=80, usage_date=d1
    )
    record_llm_usage(
        factory, model="deepseek-chat", prompt_tokens=40, completion_tokens=20, usage_date=d2
    )
    record_llm_usage(
        factory, model="qwen-flash", prompt_tokens=30, completion_tokens=10, usage_date=d2
    )

    with factory() as session:
        rows = session.execute(
            text(
                "SELECT model, date, prompt_tokens, completion_tokens, call_count "
                "FROM llm_usage ORDER BY date DESC, model ASC LIMIT :limit"
            ),
            {"limit": 70},
        ).fetchall()

    assert rows == [
        ("deepseek-chat", "2026-12-14", 40, 20, 1),
        ("qwen-flash", "2026-12-14", 30, 10, 1),
        ("deepseek-chat", "2026-12-13", 300, 130, 2),
    ]
    engine.dispose()


def test_universal_adapter_records_chat_and_stream_usage() -> None:
    recorded: list[tuple[str, int, int]] = []
    seen_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_payloads.append(body)
        if body.get("stream"):
            sse = (
                'data: {"choices":[{"delta":{"content":"你好"}}]}\n\n'
                'data: {"choices":[],"usage":{"prompt_tokens":18,"completion_tokens":7}}\n\n'
                "data: [DONE]\n\n"
            )
            return httpx.Response(200, content=sse.encode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "回答"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        )

    adapter = UniversalLLMAdapter(
        provider="deepseek",
        model="deepseek-chat",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        usage_recorder=lambda m, pt, ct: recorded.append((m, pt, ct)),
    )

    result = adapter.chat([{"role": "user", "content": "hi"}])
    assert result.content == "回答"
    chunks = list(adapter.stream([{"role": "user", "content": "hi"}]))
    assert "".join(chunks) == "你好"
    assert seen_payloads[1]["stream_options"] == {"include_usage": True}
    assert recorded == [("deepseek-chat", 12, 5), ("deepseek-chat", 18, 7)]


def test_deepseek_adapter_records_chat_and_stream_usage(monkeypatch) -> None:
    recorded: list[tuple[str, int, int]] = []
    build_kwargs: list[dict] = []

    class FakeClient:
        def invoke(self, _messages):
            return SimpleNamespace(
                content="ok",
                usage_metadata={"input_tokens": 11, "output_tokens": 4},
            )

        def stream(self, _messages):
            yield SimpleNamespace(content="流式", usage_metadata=None)
            yield SimpleNamespace(
                content="",
                usage_metadata={"input_tokens": 22, "output_tokens": 9},
            )

    adapter = DeepSeekAdapter(
        api_key="test-key",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
        usage_recorder=lambda m, pt, ct: recorded.append((m, pt, ct)),
    )

    def fake_build_client(**kwargs):
        build_kwargs.append(kwargs)
        return FakeClient()

    monkeypatch.setattr(adapter, "_build_client", fake_build_client)

    assert adapter.chat([{"role": "user", "content": "hi"}]).content == "ok"
    assert "".join(adapter.stream([{"role": "user", "content": "hi"}])) == "流式"
    assert build_kwargs[1]["stream_usage"] is True
    assert recorded == [("deepseek-chat", 11, 4), ("deepseek-chat", 22, 9)]


def test_build_usage_recorder_swallows_db_errors() -> None:
    bad_settings = Settings(database_url="sqlite:///Z:/nonexistent_drive_path/cannot_open.db")
    recorder = build_usage_recorder(bad_settings)
    # Must never raise even if DB is unreachable
    recorder("deepseek-chat", 10, 5)
