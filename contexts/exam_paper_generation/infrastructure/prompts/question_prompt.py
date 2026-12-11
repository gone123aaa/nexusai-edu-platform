"""出题 prompt（SRS §8.3.14：概念题忽略代码块、纠正 OCR 错别字）。"""

from __future__ import annotations

from contexts.self_practice.domain.ports import QuestionCounts

_TYPE_NAMES = {
    "multi_choice": "不定项选择题（options 固定 4 项，referenceAnswer 为正确选项下标数组）",
    "short_answer": "论述题（options 为空，referenceAnswer 为 3–5 条要点字符串）",
    "scenario": "场景分析题（options 为空，scenario 非空，referenceAnswer 为参考思路）",
    "code_fill": "代码填空题（code 使用 ___(1)___ 连续编号空位，referenceAnswer 为逐空字符串数组）",
}


def build_messages(
    document: str,
    counts: QuestionCounts,
    *,
    context_label: str = "课程内容",
) -> list[dict[str, str]]:
    requirements = []
    for key, count in (
        ("multi_choice", counts.multi_choice),
        ("short_answer", counts.short_answer),
        ("scenario", counts.scenario),
        ("code_fill", counts.code_fill),
    ):
        if count:
            requirements.append(f"- {_TYPE_NAMES[key]}：{count} 道")
    body = "\n".join(requirements) or "- 无题目"
    return [
        {
            "role": "system",
            "content": (
                "你是编程课程出题助手。只依据给定内容考查知识点，不编造外部知识。"
                "概念题忽略内容中的代码块；纠正明显 OCR 错别字，但不改变原意。"
                '严格返回 JSON：{"questions":[...]}，不要 Markdown，不要解释。'
                "每道题字段：type/stem/options/scenario/code/referenceAnswer/explanation。"
                "题干与解析必须非空。代码填空填回参考答案后必须是合法 Python。"
            ),
        },
        {
            "role": "user",
            "content": f"{context_label}：\n{document}\n\n请按以下要求出题：\n{body}",
        },
    ]
