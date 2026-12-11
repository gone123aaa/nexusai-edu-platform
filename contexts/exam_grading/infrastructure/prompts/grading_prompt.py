"""主观题批改 prompt：只输出 JSON，不让模型决定业务阈值。"""

from __future__ import annotations


def build_messages(question: dict[str, object], answer: object) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是编程课程主观题批改助手。只依据题目参考答案评价学生回答，"
                '严格返回 JSON：{"score": 0.00-1.00, "feedback": "简短点评"}。'
                "不要输出 Markdown，不要包含额外文字。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"题干：{question.get('stem', '')}\n"
                f"场景：{question.get('scenario') or '无'}\n"
                f"参考答案：{question.get('reference_answer', '')}\n"
                f"学生回答：{answer}"
            ),
        },
    ]
