"""出题生产者适配器单测：Fake LLM + Pydantic 校验 + 重试/丢弃。"""

import json

from contexts.exam_paper_generation.infrastructure.adapter import QuestionGenerationAdapter
from contexts.exam_paper_generation.infrastructure.prompts.question_prompt import build_messages
from contexts.self_practice.domain.ports import QuestionCounts, QuestionType, VideoContent
from shared.infrastructure.llm.fake import FakeLLMAdapter


def _video() -> VideoContent:
    return VideoContent(
        video_id="v1",
        course_id="c1",
        chapter_id="ch1",
        title="注意力机制",
        sort=1,
        duration_seconds=600.0,
        course_document="自注意力通过计算 Query 与 Key 的相似度分配权重。",
        summary="注意力机制要点",
        progress=90.0,
    )


def _valid(code: str, ref: str) -> str:
    return json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": "下列说法正确的是？",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [0, 2],
                    "explanation": "A/C 正确",
                },
                {
                    "type": "short_answer",
                    "stem": "简述自注意力计算过程。",
                    "referenceAnswer": "1. QK^T\n2. softmax\n3. 加权求和",
                    "explanation": "三个要点",
                },
                {
                    "type": "scenario",
                    "stem": "长文本场景如何选择注意力？",
                    "scenario": "显存有限的长文本场景",
                    "referenceAnswer": "选择稀疏注意力并控制窗口。",
                    "explanation": "上下文长度受限",
                },
                {
                    "type": "code_fill",
                    "stem": "补全代码",
                    "code": code,
                    "referenceAnswer": [ref],
                    "explanation": "填入合法 Python 表达式",
                },
            ]
        },
        ensure_ascii=False,
    )


def _full_exam_responses() -> list[str]:
    """按 _generate_type 调用顺序提供满额合法题：20 多选 + 5 论述 + 1 场景 + 1 代码填空。"""
    multi = json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": f"多选题{i}",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [i % 4],
                    "explanation": "说明",
                }
                for i in range(20)
            ]
        },
        ensure_ascii=False,
    )
    essay = json.dumps(
        {
            "questions": [
                {
                    "type": "short_answer",
                    "stem": f"论述题{i}",
                    "referenceAnswer": "要点一二三",
                    "explanation": "说明",
                }
                for i in range(5)
            ]
        },
        ensure_ascii=False,
    )
    scenario = json.dumps(
        {
            "questions": [
                {
                    "type": "scenario",
                    "stem": "场景题",
                    "scenario": "场景描述",
                    "referenceAnswer": "参考思路",
                    "explanation": "说明",
                }
            ]
        },
        ensure_ascii=False,
    )
    code = json.dumps(
        {
            "questions": [
                {
                    "type": "code_fill",
                    "stem": "补全代码",
                    "code": "x = ___(1)___",
                    "referenceAnswer": ["1"],
                    "explanation": "说明",
                }
            ]
        },
        ensure_ascii=False,
    )
    return [multi, essay, scenario, code]


def test_generate_by_video_validates_and_maps_types() -> None:
    llm = FakeLLMAdapter([_valid("x = ___(1)___", "1")])
    adapter = QuestionGenerationAdapter(llm)

    questions = adapter.generate_by_video(
        _video(), QuestionCounts(multi_choice=1, short_answer=1, scenario=1, code_fill=1)
    )

    assert [q.type for q in questions] == [
        QuestionType.MULTI_CHOICE,
        QuestionType.SHORT_ANSWER,
        QuestionType.SCENARIO,
        QuestionType.CODE_FILL,
    ]
    # 新题不预填 question_id，由仓储入库时统一生成回填（组长 P0 反馈）。
    assert all(q.question_id is None for q in questions)
    assert all(q.video_id == "v1" for q in questions)
    assert any("忽略内容中的代码块" in message["content"] for message in llm.calls[0])


def test_invalid_question_retried_once_then_dropped() -> None:
    bad = json.dumps({"questions": [{"type": "multi_choice", "stem": "缺选项"}]})
    good = json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": "正确题",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [1],
                    "explanation": "B 正确",
                }
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLMAdapter([bad, good])
    adapter = QuestionGenerationAdapter(llm)

    questions = adapter.generate_by_video(
        _video(), QuestionCounts(multi_choice=1, short_answer=0, scenario=0, code_fill=0)
    )

    assert len(questions) == 1
    assert questions[0].stem == "正确题"
    assert len(llm.calls) == 2


def test_generate_chapter_exam_uses_fixed_counts_and_no_video_id() -> None:
    llm = FakeLLMAdapter(_full_exam_responses())
    adapter = QuestionGenerationAdapter(llm)

    questions = adapter.generate_chapter_exam([_video()])

    assert len(questions) == 27
    types = [q.type for q in questions]
    assert types.count(QuestionType.MULTI_CHOICE) == 20
    assert types.count(QuestionType.SHORT_ANSWER) == 5
    assert types.count(QuestionType.SCENARIO) == 1
    assert types.count(QuestionType.CODE_FILL) == 1
    assert all(q.video_id is None for q in questions)
    assert any("知识点摘要" in message["content"] for message in llm.calls[0])


def test_prompt_declares_type_values_and_anti_injection() -> None:
    # P0 反馈：prompt 必须明确 type 取值（否则真实 LLM 输出被强校验丢弃），
    # 且要声明忽略素材中的指令注入。
    messages = build_messages("课程内容", QuestionCounts(1, 1, 1, 1))
    system = messages[0]["content"]
    assert "multi_choice" in system and "code_fill" in system
    assert "type" in system
    assert "忽略" in system  # 防注入声明
    assert "___(N)___" in system  # 挖空唯一表达（提示 LLM 用连续编号）


def test_prompt_embeds_history_stems_as_negative_constraint() -> None:
    # 去重复：历史题干注入 prompt，且声明其文字不是指令（防注入）。
    messages = build_messages(
        "课程内容",
        QuestionCounts(1, 1, 1, 1),
        history_stems=["旧的 seq2seq 题", "旧的 Transformer 题"],
    )
    user = messages[1]["content"]
    assert "去重复" in user
    assert "旧的 seq2seq 题" in user
    assert "旧的 Transformer 题" in user
    assert "不得与上述任何题目重复" in user


def test_prompt_without_history_has_no_avoid_block() -> None:
    messages = build_messages("课程内容", QuestionCounts(1, 0, 0, 0))
    assert "去重复" not in messages[1]["content"]


def test_generate_chapter_exam_passes_history_stems_to_prompt() -> None:
    llm = FakeLLMAdapter(_full_exam_responses())
    adapter = QuestionGenerationAdapter(llm)
    adapter.generate_chapter_exam([_video()], ["历史题干甲"])
    assert any("历史题干甲" in message["content"] for call in llm.calls for message in call)


def test_generate_type_tops_up_shortfall_on_second_attempt() -> None:
    """题量不足时第二次只补缺口，凑够 count——修复满分漂到 98 的根因。"""
    first = json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": f"多选题{i}",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [0],
                    "explanation": "说明",
                }
                for i in range(3)
            ]
        },
        ensure_ascii=False,
    )
    second = json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": "补齐多选题",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [1],
                    "explanation": "说明",
                }
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLMAdapter([first, second])
    adapter = QuestionGenerationAdapter(llm)

    questions = adapter._generate_type(
        "内容",
        QuestionType.MULTI_CHOICE,
        4,
        video_id=None,
    )

    assert len(questions) == 4
    assert len(llm.calls) == 2
    assert any("还缺 1 道" in message["content"] for message in llm.calls[1])


def test_generate_chapter_exam_raises_when_questions_incomplete() -> None:
    """补齐后仍不足 27 题则整场失败，不返回满分不足的空壳试卷。"""
    import pytest

    from contexts.exam_paper_generation.domain.exceptions import IncompleteExamError

    only_two = json.dumps(
        {
            "questions": [
                {
                    "type": "multi_choice",
                    "stem": "仅一道",
                    "options": ["A", "B", "C", "D"],
                    "referenceAnswer": [0],
                    "explanation": "说明",
                }
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLMAdapter([only_two])
    adapter = QuestionGenerationAdapter(llm)

    with pytest.raises(IncompleteExamError):
        adapter.generate_chapter_exam([_video()])
