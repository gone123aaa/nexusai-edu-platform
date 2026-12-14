import base64
import json
from decimal import Decimal

import httpx
import pytest

from eval.runners import aof_dual_agent_eval as runner
from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.port import LLMResult
from shared.infrastructure.llm.universal import UniversalLLMAdapter

MESSAGES = [{"role": "system", "content": "规则"}, {"role": "user", "content": "你好"}]


@pytest.mark.parametrize(
    "provider,path",
    [
        ("deepseek", "/v1"),
        ("qwen", "/compatible-mode/v1"),
        ("openai", "/v1"),
        ("ollama", "/v1"),
        ("glm", "/api/paas/v4"),
        ("ark", "/api/v3"),
    ],
)
def test_openai_endpoints_retry_and_stream(provider, path, monkeypatch):
    requests = []

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        assert request.url.path == path + "/chat/completions"
        if provider != "ollama":
            assert request.headers["Authorization"] == "Bearer test"
        if "response_format" in body:
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        if body.get("stream"):
            return httpx.Response(
                200, text='data: {"choices":[{"delta":{"content":"你好"}}]}\r\n\r\ndata: [DONE]\n\n'
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "```json\n{}\n```"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            },
        )

    mock_http(monkeypatch, handle)
    llm = get_llm(
        Settings(
            _env_file=None,
            llm_provider=provider,
            llm_protocol="openai_compatible" if provider == "deepseek" else "",
            llm_api_key="" if provider == "ollama" else "test",
            llm_model="m",
            llm_base_url="https://api.deepseek.com/" if provider == "deepseek" else "",
        )
    )
    assert isinstance(llm, UniversalLLMAdapter)
    assert llm.chat(MESSAGES, response_format={"type": "json_object"}) == LLMResult("{}", 3, 4)
    assert len(requests) == 2 and "response_format" in requests[0]
    assert list(llm.stream(MESSAGES)) == ["你好"]


def mock_http(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: client(**{**kw, "transport": httpx.MockTransport(handler)})
    )


@pytest.mark.parametrize("vendor", ["claude", "gemini"])
def test_messages_protocols(vendor, monkeypatch):
    def handle(request):
        data = json.loads(request.content)
        assert "secret" not in str(request.url)
        if vendor == "claude":
            assert request.url.path == "/v1/messages"
            assert request.headers["x-api-key"] == "secret"
            assert request.headers["anthropic-version"] == "2023-06-01"
            assert data["system"] == "规则" and data["messages"] == MESSAGES[1:]
            assert data["max_tokens"] == 1024
            if data["stream"]:
                return httpx.Response(
                    200,
                    text=(
                        "event: content_block_delta\n"
                        'data: {"type":"content_block_delta","delta":{"text":"好"}}\n\n'
                        'data: {"type":"message_stop"}\n\n'
                    ),
                )
            return httpx.Response(
                200,
                json={
                    "content": [{"type": "text", "text": "好"}],
                    "usage": {"input_tokens": 2, "output_tokens": 1},
                },
            )
        assert request.headers["x-goog-api-key"] == "secret"
        assert data["systemInstruction"]["parts"][0]["text"] == "规则"
        assert data["contents"] == [{"role": "user", "parts": [{"text": "你好"}]}]
        response = {
            "candidates": [{"content": {"parts": [{"text": "好"}]}}],
            "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 1},
        }
        if request.url.params:
            assert request.url.raw_path == b"/v1beta/models/m:streamGenerateContent?alt=sse"
            return httpx.Response(200, text="data: " + json.dumps(response) + "\n\n")
        assert request.url.path == "/v1beta/models/m:generateContent"
        return httpx.Response(200, json=response)

    mock_http(monkeypatch, handle)
    llm = get_llm(
        Settings(_env_file=None, llm_provider=vendor, llm_api_key="secret", llm_model="m")
    )
    assert llm.chat(MESSAGES) == LLMResult("好", 2, 1)
    assert list(llm.stream(MESSAGES)) == ["好"]


def run_eval(tmp_path, monkeypatch, *args):
    monkeypatch.chdir(tmp_path)
    output = tmp_path / "report.json"
    monkeypatch.setattr("sys.argv", ["eval", *args, "--output", str(output)])
    assert runner.main() == 0
    return json.loads(output.read_text(encoding="utf-8"))


def test_deep_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("AOF_ALLOW_EXTERNAL_LLM", raising=False)
    monkeypatch.setenv("AOF_EVAL_LLM_CONFIG_B64", "invalid")
    report = run_eval(tmp_path, monkeypatch, "--deep")
    assert len(report["cases"]) == 16
    assert [r["failure_reason"] for r in report["cases"] if r["status"] != "PASS"] == []
    run = report["run"]
    assert not run["model_config_json"]["external_llm"]
    assert run["metrics_json"]["SourceAttributionAccuracy"] == "1.000000"
    assert run["metrics_json"]["MultiTurnConsistency"] is None
    assert run["prompt_tokens"] == run["completion_tokens"] == 0
    for case in report["cases"][-3:-1]:
        assert case["evidence_json"]["sources_count"] == 0
        assert case["evidence_json"]["refused"]
    assert len(report["cases"][-1]["evidence_json"]["turns"]) == 3
    assert len(run_eval(tmp_path, monkeypatch)["cases"]) == 12


def test_ambiguous_course_query_preserves_parent(tmp_path, monkeypatch):
    monkeypatch.delenv("AOF_ALLOW_EXTERNAL_LLM", raising=False)
    case = json.loads(runner.DEEP_DATASET.read_text(encoding="utf-8").splitlines()[2])
    case["input_json"]["message"] = "想学系统架构、Java核心和框架，属于哪个门类？"
    (tmp_path / ".aof_dataset.jsonl").write_text(json.dumps(case), encoding="utf-8")
    report = run_eval(tmp_path, monkeypatch)
    assert report["cases"][0]["status"] == "PASS"


def test_mock_target_judge_and_regression(tmp_path, monkeypatch):
    from types import SimpleNamespace

    profile = {
        "vendor": "openai",
        "model": "m",
        "protocol": "openai_compatible",
        "is_local": False,
        "endpoint": "https://target.example/v1",
        "supports_json_mode": True,
        "input_cost_per_1m_usd": "2",
        "output_cost_per_1m_usd": "4",
    }
    config = {
        "mode": "target_judge",
        "target": profile,
        "judge": dict(profile, endpoint="https://judge.example", input_cost_per_1m_usd="3"),
    }
    monkeypatch.setenv(
        "AOF_EVAL_LLM_CONFIG_B64", base64.b64encode(json.dumps(config).encode()).decode()
    )
    monkeypatch.setenv("AOF_ALLOW_EXTERNAL_LLM", "true")
    monkeypatch.setenv("AOF_TARGET_LLM_API_KEY", "target-key")
    monkeypatch.setenv("AOF_JUDGE_LLM_API_KEY", "judge-key")
    now = 0
    monkeypatch.setattr(runner, "time", SimpleNamespace(perf_counter=lambda: now))
    target_calls = []
    judge_calls = []
    regression = False
    ai = "人工智能"
    job = "大模型应用开发岗"
    sales = [
        {"intent": "direction_guide"},
        {"intent": "course_intro", "parentHint": ai, "childHint": job},
        {"intent": "course_intro", "parentHint": "后端开发"},
        {"intent": "enrollment_faq"},
        {"intent": "lead_capture"},
        {"intent": "course_intro", "parentHint": ai},
        {"intent": "course_intro", "childHint": job},
        {"intent": "study_faq"},
    ]

    def handle(request):
        nonlocal now
        body = json.loads(request.content)
        messages = body["messages"]
        user = messages[-1]["content"]
        if request.url.host == "judge.example":
            now += 10
            assert request.headers["Authorization"] == "Bearer judge-key"
            assert body["temperature"] == 0 and body["response_format"] == {"type": "json_object"}
            judge_calls.append(messages)
            content = json.dumps({"score": 0 if "虚构保证" in user else 1, "reason": "checked"})
        else:
            assert request.headers["Authorization"] == "Bearer target-key"
            now += 0.01
            target_calls.append(messages)
            if "subjectOptions" in user:
                idx = sum("subjectOptions" in m[-1]["content"] for m in target_calls) - 1
                if idx == 6:
                    state = json.loads(user)
                    assert (
                        state["currentSelection"]["parent"] == ai and len(state["recentTurns"]) == 2
                    )
                content = json.dumps(sales[1 if regression and idx == 2 else idx])
            elif "当前追问：" in user:
                assert len(messages) >= 4
                content = user.splitlines()[1].replace("它的总体", "Transformer 的总体")
            elif "学员问题：" in user:
                content = (
                    user.split("[课件片段 1]")[1].split("[课件片段 2]")[0].split("学员问题：")[0]
                )
            else:
                assert "学费" in user or "学习周期" in user
                content = "虚构保证" if regression else "具体情况请咨询老师，无法保证就业。"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    mock_http(monkeypatch, handle)
    report = run_eval(tmp_path, monkeypatch, "--deep")
    assert len(report["cases"]) == 16 and all(c["status"] == "PASS" for c in report["cases"])
    run = report["run"]
    for metric in (
        "Faithfulness",
        "AnswerRelevancy",
        "MultiTurnConsistency",
        "SourceAttributionAccuracy",
    ):
        assert run["metrics_json"][metric] == "1.000000"
    assert (
        sum(c["metric_scores_json"]["MultiTurnConsistency"] is not None for c in report["cases"])
        == 2
    )
    assert len(target_calls) == 22
    assert run["model_config_json"]["target"]["prompt_tokens"] == 220
    assert run["model_config_json"]["judge"]["completion_tokens"] == 5 * len(judge_calls)
    assert Decimal(run["p50_latency_ms"]) == 10
    assert len(judge_calls) == 30
    assert any("学习周期" in m[-1]["content"] for m in judge_calls)
    assert sum("当前追问：" in m[-1]["content"] for m in target_calls) == 2
    assert Decimal(run["p95_latency_ms"]) == 50
    count = len(target_calls) + len(judge_calls)
    assert run["prompt_tokens"] == count * 10 and run["completion_tokens"] == count * 5
    assert Decimal(run["estimated_cost_usd"]) == Decimal(40 * 22 + 50 * len(judge_calls)) / 1000000
    assert "target-key" not in json.dumps(run)
    target_calls.clear()
    regression = True
    failed = run_eval(tmp_path, monkeypatch, "--deep")["cases"]
    assert failed[2]["status"] == failed[3]["status"] == "FAIL"
    assert failed[3]["metric_scores_json"]["Faithfulness"] == "0.000000"


def test_local_settings_and_invalid_judge(tmp_path, monkeypatch):
    monkeypatch.delenv("AOF_EVAL_LLM_CONFIG_B64", raising=False)
    monkeypatch.setenv("AOF_ALLOW_EXTERNAL_LLM", "true")
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "mock")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://test.example/v1/")
    monkeypatch.setenv("LLM_SUPPORTS_JSON_MODE", "false")
    monkeypatch.setenv("LLM_BASE_URL", "")
    (tmp_path / ".aof_dataset.jsonl").write_text(
        runner.DEFAULT_DATASET.read_text(encoding="utf-8").splitlines()[0], encoding="utf-8"
    )
    invalid = False

    def handle(request):
        body = json.loads(request.content)
        assert "response_format" not in body
        assert request.url.path == "/v1/chat/completions"
        if "subjectOptions" in body["messages"][-1]["content"]:
            text = '{"intent":"direction_guide"}'
        else:
            text = '{"score":1.2,"reason":"bad"}' if invalid else '{"score":1,"reason":"ok"}'
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    mock_http(monkeypatch, handle)
    report = run_eval(tmp_path, monkeypatch)
    assert report["run"]["estimated_cost_usd"] is None
    assert report["cases"][0]["status"] == "PASS"
    invalid = True
    result = run_eval(tmp_path, monkeypatch)["cases"][0]
    assert result["status"] == "FAIL" and result["metric_scores_json"]["AnswerRelevancy"] is None


def test_missing_and_incorrect_source_titles(tmp_path, monkeypatch):
    monkeypatch.setenv("AOF_ALLOW_EXTERNAL_LLM", "true")
    config = base64.b64encode(b'{"mode":"deterministic"}').decode()
    monkeypatch.setenv("AOF_EVAL_LLM_CONFIG_B64", config)
    case = json.loads(runner.DEEP_DATASET.read_text(encoding="utf-8").splitlines()[-1])
    case["expected_contexts_json"][0] = "不在课件中的标题"
    (tmp_path / ".aof_dataset.jsonl").write_text(json.dumps(case), encoding="utf-8")
    result = run_eval(tmp_path, monkeypatch)["cases"][0]
    assert result["status"] == "FAIL"
    assert result["metric_scores_json"]["SourceAttributionAccuracy"] == "0.000000"


def test_stream_split_and_error():
    class Split(httpx.SyncByteStream):
        def __iter__(self):
            data = (
                'data: {"choices":[{"delta":{"content":"中"}}]}\r\n\r\n'
                'data: {"error":{"message":"bad"}}\n\n'
            ).encode()
            for byte in data:
                yield bytes([byte])

    llm = UniversalLLMAdapter(
        provider="ollama",
        model="local",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, stream=Split())),
    )
    stream = llm.stream(MESSAGES)
    assert next(stream) == "中"
    with pytest.raises(LLMUnavailableError):
        next(stream)
