# ruff: noqa: E501
"""Seed realistic student study, practice, chapter-exam, and Q&A records into the database.

Usage (on server or locally):
  # Option 1: auto-resolve student_id, purchased courses, and real videos via X-Mbz-Token
  .venv/bin/python scripts/seed_student_records.py --token "<X-Mbz-Token>" --reset

  # Option 2: specify student_id directly (works without network access to mbz)
  .venv/bin/python scripts/seed_student_records.py --student-id "123456" --course-id "184231" --course-title "第五模块：Transformer热身赛" --reset
"""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import delete, exists, select  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from shared.common.constants.question_types import QuestionType  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.db.models.analytics import StudyTimeDaily  # noqa: E402
from shared.infrastructure.db.models.practice import (  # noqa: E402
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)
from shared.infrastructure.db.models.teaching import ConversationMessage  # noqa: E402
from shared.infrastructure.db.models.video import VideoPlayProgress  # noqa: E402
from shared.infrastructure.db.session import create_db_engine, init_db  # noqa: E402
from shared.infrastructure.external.mbz_client import MbzClient  # noqa: E402

_CHINA_TZ = timezone(timedelta(hours=8))
_NS = uuid.UUID("7f3b5c92-4e1a-4b8d-9c2f-6a1d8e3f0b45")


@dataclass(frozen=True)
class CourseSpec:
    course_id: str
    title: str
    video_ids: list[str]
    video_durations: dict[str, float]


@dataclass(frozen=True)
class QuestionSeed:
    qtype: QuestionType
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None
    reference_answer: Any
    explanation: str
    student_answer: Any
    score_ratio: float
    is_correct: bool
    feedback: str


def _det_uuid(key: str) -> str:
    return str(uuid.uuid5(_NS, key))


def _utc_days_ago(days: int, hour_cn: int, minute_cn: int = 15) -> datetime:
    now_cn = datetime.now(_CHINA_TZ)
    target_cn = (now_cn - timedelta(days=days)).replace(
        hour=hour_cn, minute=minute_cn, second=28, microsecond=0
    )
    return target_cn.astimezone(UTC)


def _extract_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("items", "records", "list", "rows"):
            val = payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


def _resolve_from_token(token: str) -> tuple[str, list[CourseSpec]]:
    client = MbzClient.from_settings(get_settings())
    user_info = client.get("/educenter/member/getMemberInfo", token=token)
    if isinstance(user_info, dict) and isinstance(user_info.get("userInfo"), dict):
        user_info = user_info["userInfo"]
    if not isinstance(user_info, dict) or not user_info.get("id"):
        raise RuntimeError("无法从 token 解析学员信息，请检查 token 是否有效。")
    student_id = str(user_info["id"])

    courses_payload = client.post(
        "/eduservice/coursefront/getUsersCourseList/1/50", {}, token=token
    )
    specs: list[CourseSpec] = []
    for item in _extract_list(courses_payload)[:2]:
        cid = str(item.get("id") or item.get("courseId") or "").strip()
        title = str(item.get("title") or "").strip()
        if not cid:
            continue
        vid_payload = client.post(f"/eduvod/video/getFrontVideoList/{cid}/1/100", {}, token=token)
        vids: list[str] = []
        durs: dict[str, float] = {}
        for v in _extract_list(vid_payload):
            vid = str(v.get("id") or v.get("videoId") or "").strip()
            if not vid:
                continue
            vids.append(vid)
            try:
                durs[vid] = float(v.get("duration") or 600.0)
            except (TypeError, ValueError):
                durs[vid] = 600.0
        specs.append(
            CourseSpec(
                course_id=cid, title=title or f"课程 {cid}", video_ids=vids, video_durations=durs
            )
        )

    if not specs:
        raise RuntimeError("该账号下未查询到已购课程，请改用 --student-id 与 --course-id 参数。")
    return student_id, specs


# ---------------------------------------------------------------------------
# Authentic Transformer / Deep Learning question bank (no placeholder terms)
# ---------------------------------------------------------------------------


def _choice(
    stem: str,
    options: list[str],
    ref: list[int],
    explanation: str,
    *,
    correct: bool,
    wrong_ans: list[int] | None = None,
) -> QuestionSeed:
    ans = (
        list(ref)
        if correct
        else (list(wrong_ans) if wrong_ans is not None else [0 if 0 not in ref else 1])
    )
    return QuestionSeed(
        qtype=QuestionType.MULTI_CHOICE,
        stem=stem,
        options=options,
        scenario=None,
        code=None,
        reference_answer=list(ref),
        explanation=explanation,
        student_answer=ans,
        score_ratio=1.0 if correct else 0.0,
        is_correct=correct,
        feedback="正确。" if correct else "所选答案与参考答案不一致。",
    )


def _short(
    stem: str,
    ref: str,
    explanation: str,
    student_answer: str,
    ratio: float,
    feedback: str,
) -> QuestionSeed:
    return QuestionSeed(
        qtype=QuestionType.SHORT_ANSWER,
        stem=stem,
        options=[],
        scenario=None,
        code=None,
        reference_answer=ref,
        explanation=explanation,
        student_answer=student_answer,
        score_ratio=ratio,
        is_correct=ratio >= 0.6,
        feedback=feedback,
    )


def _code_fill(
    stem: str,
    code: str,
    ref: list[str],
    explanation: str,
    student_answer: list[str],
) -> QuestionSeed:
    hits = sum(1 for a, r in zip(student_answer, ref, strict=False) if a.strip() == r.strip())
    ratio = round(hits / len(ref), 2) if ref else 0.0
    all_ok = hits == len(ref)
    return QuestionSeed(
        qtype=QuestionType.CODE_FILL,
        stem=stem,
        options=[],
        scenario=None,
        code=code,
        reference_answer=list(ref),
        explanation=explanation,
        student_answer=list(student_answer),
        score_ratio=ratio,
        is_correct=all_ok,
        feedback="全部空位正确。" if all_ok else "部分空位不匹配。",
    )


def _scenario(
    stem: str,
    scenario_text: str,
    ref: str,
    explanation: str,
    student_answer: str,
    ratio: float,
    feedback: str,
) -> QuestionSeed:
    return QuestionSeed(
        qtype=QuestionType.SCENARIO,
        stem=stem,
        options=[],
        scenario=scenario_text,
        code=None,
        reference_answer=ref,
        explanation=explanation,
        student_answer=student_answer,
        score_ratio=ratio,
        is_correct=ratio >= 0.6,
        feedback=feedback,
    )


def _practice_question_set(accuracy_tier: str) -> list[QuestionSeed]:
    """Build a 14-question practice paper matching Band 1 (<1500 chars: 100 pts total):
    9 multi_choice (x4 = 36) + 1 code_fill (x4 = 4) + 3 short_answer (x10 = 30) + 1 scenario (x30 = 30).
    """
    high = accuracy_tier == "high"
    mid = accuracy_tier == "mid"
    low = accuracy_tier == "low"

    c_flags = (
        [True, True, True, True, True, True, True, True, False]
        if high
        else [True, True, True, True, True, True, False, False, True]
        if mid
        else [True, True, False, True, False, False, True, False, False]
    )

    choices = [
        _choice(
            "传统 Seq2Seq 架构在处理长序列时存在的主要瓶颈包括哪些？",
            [
                "编码器需要将整个输入序列压缩到固定长度的上下文向量中，容易造成信息丢失",
                "RNN/LSTM 按时间步串行计算，难以充分利用 GPU 并行加速",
                "编码器无法接收变长输入序列",
                "长距离依赖在反向传播过程中容易出现梯度消失",
            ],
            [0, 1, 3],
            "Seq2Seq 可以接收变长序列，但受限于定长上下文向量瓶颈、串行计算效率低以及长程梯度消失。",
            correct=c_flags[0],
            wrong_ans=[0, 1],
        ),
        _choice(
            "在 Scaled Dot-Product Attention 中，将 QK^T 除以 sqrt(d_k) 的核心目的是什么？",
            [
                "防止点积数值随维度 d_k 增大而方差过大，导致 Softmax 进入梯度饱和区",
                "减少矩阵乘法的计算复杂度",
                "稳定反向传播时的梯度分布，利于模型收敛",
                "将注意力权重直接限制在 [-1, 1] 区间内",
            ],
            [0, 2],
            "当 d_k 较大时，点积方差与 d_k 成正比，除以 sqrt(d_k) 可将方差拉回 1，避免 Softmax 饱和。",
            correct=c_flags[1],
            wrong_ans=[0, 3],
        ),
        _choice(
            "关于 Transformer 位置编码（Positional Encoding）的说法，正确的有哪些？",
            [
                "自注意力机制本身对序列顺序不敏感，因此必须注入位置信息",
                "正余弦位置编码可以通过线性变换表示相对位置关系",
                "位置编码的维度与词嵌入维度 d_model 保持一致，以便逐元素相加",
                "位置编码只能在解码器端添加，编码器端不需要",
            ],
            [0, 1, 2],
            "编码器和解码器输入都需要叠加位置编码，且维度与 d_model 一致。",
            correct=c_flags[2],
            wrong_ans=[0, 2],
        ),
        _choice(
            "多头注意力机制（Multi-Head Attention）相比单头注意力的优势体现在哪些方面？",
            [
                "能够在多个不同的表示子空间中并行捕捉不同类型的语义与句法依赖",
                "每个头的维度拆分为 d_k = d_model / h，整体计算量与单头相近",
                "可以完全替代前馈神经网络（FFN）的非线性变换",
                "将各头输出拼接后再经线性投影融合多视角特征",
            ],
            [0, 1, 3],
            "多头注意力不会替代 FFN，FFN 负责对每个位置独立做非线性特征变换。",
            correct=c_flags[3],
            wrong_ans=[0, 3],
        ),
        _choice(
            "Transformer 编码器单个 Block 内部通常包含哪些核心组件？",
            [
                "多头自注意力层（Multi-Head Self-Attention）",
                "逐位置前馈网络（Position-wise FFN）",
                "残差连接与层归一化（Add & Norm）",
                "带因果掩码的交叉注意力层（Masked Cross-Attention）",
            ],
            [0, 1, 2],
            "因果掩码注意力与交叉注意力属于解码器组件，编码器只包含自注意力、FFN 和 Add & Norm。",
            correct=c_flags[4],
            wrong_ans=[0, 1, 2, 3],
        ),
        _choice(
            "解码器（Decoder）中的 Masked Multi-Head Self-Attention 使用下三角掩码的作用是什么？",
            [
                "在训练并行计算时防止当前位置看到未来的目标 Token，避免信息泄露",
                "将未来位置的注意力分数置为负无穷，经 Softmax 后权重变为 0",
                "屏蔽输入序列中的 Padding 位置",
                "保持训练阶段与自回归推理阶段的条件依赖一致",
            ],
            [0, 1, 3],
            "Padding 掩码用于屏蔽填充位，因果下三角掩码用于屏蔽未来位置。",
            correct=c_flags[5],
            wrong_ans=[0, 2],
        ),
        _choice(
            "在解码器的编码器-解码器注意力（Cross-Attention）中，Q、K、V 的来源分别是？",
            [
                "Q 来自解码器上一子层的输出",
                "K 和 V 来自编码器最终输出的记忆表示",
                "Q、K、V 全部来自解码器自身",
                "K 来自解码器，Q 和 V 来自编码器",
            ],
            [0, 1],
            "Cross-Attention 用解码器当前状态作为 Query，去查询编码器输出的 Key 和 Value。",
            correct=c_flags[6],
            wrong_ans=[2],
        ),
        _choice(
            "关于 Transformer 中残差连接（Residual Connection）与 LayerNorm 的作用，正确的有？",
            [
                "残差连接为深层网络提供梯度直通路径，缓解梯度消失",
                "LayerNorm 在特征维度上做归一化，不依赖 Batch Size 大小",
                "LayerNorm 与 BatchNorm 在变长序列 NLP 任务中效果完全相同",
                "有助于加速训练收敛并提升深层堆叠时的稳定性",
            ],
            [0, 1, 3],
            "变长序列中不同样本长度不一致，LayerNorm 按单样本特征维归一化，比 BatchNorm 更适合 NLP。",
            correct=c_flags[7],
            wrong_ans=[0, 1],
        ),
        _choice(
            "关于 Transformer 训练阶段与推理阶段的差异，下列描述正确的有？",
            [
                "训练阶段可采用 Teacher Forcing 配合因果掩码一次并行计算所有目标位置",
                "推理阶段需要按时间步自回归逐个生成 Token，直至输出结束符 EOS",
                "推理阶段同样可以一次性并行输出全部未知目标序列",
                "推理时常通过缓存历史 K、V（KV Cache）减少重复计算",
            ],
            [0, 1, 3],
            "推理阶段无法预知后续 Token，必须逐步自回归生成，可借助 KV Cache 加速。",
            correct=c_flags[8],
            wrong_ans=[0, 1],
        ),
    ]

    code_q = _code_fill(
        "补全 Scaled Dot-Product Attention 的核心 PyTorch 计算代码。",
        (
            "import math\n"
            "import torch\n"
            "import torch.nn.functional as F\n\n"
            "def scaled_dot_product_attention(q, k, v, mask=None):\n"
            "    d_k = q.size(-1)\n"
            "    scores = torch.matmul(q, k.transpose(-2, -1)) / __BLANK_1__\n"
            "    if mask is not None:\n"
            "        scores = scores.masked_fill(mask == 0, float('-inf'))\n"
            "    attn = F.__BLANK_2__(scores, dim=-1)\n"
            "    return torch.matmul(attn, v)\n"
        ),
        ["math.sqrt(d_k)", "softmax"],
        "点积结果需除以 math.sqrt(d_k) 缩放，随后沿最后一维做 softmax 得到注意力权重。",
        ["math.sqrt(d_k)", "softmax"] if not low else ["d_k", "softmax"],
    )

    shorts = [
        _short(
            "简述自注意力机制（Self-Attention）中 Q、K、V 三个矩阵各自的语义角色及计算流程。",
            "Query 表示当前需要聚合信息的查询向量，Key 表示序列中各位置用于被匹配的索引向量，Value 表示对应位置实际携带的内容信息。计算时先用 Q 与 K^T 做点积并除以 sqrt(d_k)，再经 Softmax 得到归一化权重，最后对 V 加权求和输出上下文表示。",
            "重点考查 Q/K/V 职责区分以及点积-缩放-Softmax-加权求和四步流程。",
            (
                "Q 是当前词发出的查询，K 是序列中各个词的特征键，V 是对应的语义值。先计算 Q 和 K 转置的点积并除以根号 d_k，再通过 Softmax 归一化成权重，最后与 V 相乘求和得到新的上下文表示。"
                if not low
                else "Q、K、V 是由输入乘以权重矩阵得到的，通过 Q 和 K 相乘再乘以 V 得到注意力输出。"
            ),
            0.92 if high else (0.78 if mid else 0.45),
            (
                "Q/K/V 职责与计算流程阐述完整清晰。"
                if high
                else "主流程正确，可再补充缩放因子对梯度稳定性的作用。"
                if mid
                else "缺少缩放步骤与 Softmax 归一化说明，语义角色表述不够具体。"
            ),
        ),
        _short(
            "为什么 Transformer 选择 LayerNorm 而不是 BatchNorm？请结合序列任务特点说明。",
            "NLP 序列任务中每个样本长度不同且经常存在 Padding，BatchNorm 沿 Batch 维统计均值方差会受到不同长度样本和较小 Batch Size 的干扰；LayerNorm 对单个样本的单个时间步在特征维度独立归一化，与 Batch 大小无关，且训练与推理行为一致。",
            "核心要点：变长序列与 Padding 影响、Batch Size 敏感度、单时间步特征维归一化。",
            (
                "因为文本序列长短不一且有 Padding，BatchNorm 跨样本统计容易不稳定，且受 Batch Size 限制；LayerNorm 在单个样本的特征维上归一化，不依赖批次大小，更适合 Transformer。"
                if not low
                else "LayerNorm 对每个样本单独做归一化，在 NLP 里比 BatchNorm 更常用。"
            ),
            0.90 if high else (0.75 if mid else 0.50),
            (
                "结合了变长序列、Padding 与批次大小三个关键点，回答准确。"
                if high
                else "核心原因抓住了，可补充训练与推理一致性。"
                if mid
                else "结论正确，但未解释为什么 BatchNorm 在变长序列上不稳定。"
            ),
        ),
        _short(
            "说明 Transformer 中 Padding Mask 与 Causal Mask（Look-Ahead Mask）的区别与各自使用位置。",
            "Padding Mask 用于屏蔽输入序列末尾补齐的无效 PAD 位置，应用于编码器自注意力及解码器交叉注意力；Causal Mask 为上三角屏蔽矩阵，用于阻止解码器在训练并行计算时关注未来位置，应用于解码器 Masked Self-Attention。",
            "需明确两者屏蔽的对象和所在的模块位置。",
            (
                "Padding Mask 用来屏蔽补齐的 PAD 位，避免无效 Token 参与注意力计算，用在编码器自注意力和交叉注意力；Causal Mask 屏蔽未来位置的词，防止训练时信息泄露，用在解码器的自注意力中。"
                if high
                else "Padding Mask 屏蔽填充位，Causal Mask 屏蔽后面的词，分别用于编码器和解码器。"
                if mid
                else "两种掩码都是把不需要关注的位置设为负无穷。"
            ),
            0.95 if high else (0.72 if mid else 0.40),
            (
                "概念区分清晰，使用位置准确无误。"
                if high
                else "基本区分了作用，交叉注意力中的 Padding Mask 可再明确。"
                if mid
                else "只说明了掩码实现手法，未区分两者的业务目的与使用位置。"
            ),
        ),
    ]

    scen = _scenario(
        "请分析该长文本翻译模型训练不收敛且显存溢出的原因，并给出针对性的工程优化方案。",
        (
            "团队基于标准 Transformer 训练中英技术文档翻译模型，输入序列长度从 512 提升到 4096 后，"
            "出现两个问题：一是单卡显存瞬间 OOM；二是调小 Batch Size 后训练初期 Loss 剧烈震荡甚至发散。"
        ),
        (
            "1) 显存 OOM 根因：标准自注意力计算矩阵大小为 O(L^2)，序列长度翻 8 倍后注意力矩阵显存暴增 64 倍。"
            "优化方案：启用 FlashAttention / 分块注意力、开启梯度检查点（Gradient Checkpointing）与混合精度（BF16/FP16）。"
            "2) Loss 震荡根因：Post-LN 在深层与小 Batch 下初期梯度较大且缺少学习率预热。"
            "优化方案：采用 Pre-LN 结构、配合 Warmup + Cosine/Inverse-Sqrt 学习率调度、梯度裁剪（Gradient Clipping）及梯度累积恢复有效 Batch Size。"
        ),
        "考查自注意力 O(L^2) 复杂度分析、显存优化手段以及 Transformer 训练稳定性策略。",
        (
            "1. 显存 OOM 是因为自注意力矩阵复杂度是 O(L^2)，长度从 512 增到 4096 显存增长 64 倍。可以通过 FlashAttention、梯度检查点和 BF16 混合精度显著降低显存占用。\n"
            "2. 训练初期震荡是因为小 Batch 梯度噪声大且未做学习率 Warmup。可以采用梯度累积恢复等效 Batch Size，加上 Warmup 学习率调度、梯度裁剪，并将 Post-LN 调整为 Pre-LN 提升深层稳定性。"
            if high
            else "长度变长后注意力计算量平方级增长导致 OOM，可以用混合精度和梯度检查点降低显存；Loss 震荡可以加学习率 Warmup 和梯度裁剪，并用梯度累积弥补小 Batch。"
            if mid
            else "显存溢出是因为输入太长了，需要把序列截断或者换更大的显卡；Loss 震荡可以把学习率调小一点。"
        ),
        0.92 if high else (0.76 if mid else 0.48),
        (
            "根因分析到位，显存优化与训练稳定性方案覆盖全面，具备直接落地性。"
            if high
            else "抓住了 O(L^2) 复杂度与 Warmup/梯度累积要点，如能补充 FlashAttention 与 Pre-LN 会更完整。"
            if mid
            else "缺少对自注意力平方复杂度的定位及梯度累积、Warmup 等核心工程手段。"
        ),
    )

    return [*choices, code_q, *shorts, scen]


def _chapter_exam_question_set() -> list[QuestionSeed]:
    """Build a 27-question chapter exam matching exact exam weights (100 pts total):
    20 multi_choice (x2 = 40) + 5 short_answer (x4 = 20) + 1 code_fill (x20 = 20) + 1 scenario (x20 = 20).
    """
    base_practice = _practice_question_set("high")
    base_choices = [q for q in base_practice if q.qtype is QuestionType.MULTI_CHOICE]

    extra_choices = [
        _choice(
            "在 Transformer 输入层中，词嵌入向量常乘以 sqrt(d_model) 的原因是什么？",
            [
                "放大词嵌入幅值，避免与位置编码相加时语义信息被位置编码淹没",
                "确保词嵌入维度能够被多头数整除",
                "使词嵌入与位置编码处于相近的数值量级",
                "直接替代 LayerNorm 的归一化作用",
            ],
            [0, 2],
            "乘以 sqrt(d_model) 用于平衡词嵌入与 [-1, 1] 范围位置编码的数值量级。",
            correct=True,
        ),
        _choice(
            "关于 Transformer 位置前馈网络（Position-wise FFN）的描述，正确的是？",
            [
                "由两层线性变换和中间的非线性激活函数（如 ReLU 或 GELU）组成",
                "对序列中的每个位置独立且共享参数地进行变换",
                "隐藏层维度通常小于输入维度 d_model",
                "用于增强模型的非线性表达能力",
            ],
            [0, 1, 3],
            "FFN 的中间隐藏层维度通常扩展为 4 * d_model，而非缩小。",
            correct=True,
        ),
        _choice(
            "多头注意力中，将单头拆分为 h 个头后，每个头的 Q、K、V 维度通常如何设置？",
            [
                "d_k = d_v = d_model / h",
                "d_k = d_v = d_model * h",
                "各头拼接后的总维度恢复为 d_model",
                "最后需再经过输出投影矩阵 W_O 融合多头信息",
            ],
            [0, 2, 3],
            "标准实现中每个头维度为 d_model / h，拼接后经 W_O 投影回 d_model。",
            correct=True,
        ),
        _choice(
            "相比于 Pre-LN（先归一化再进子层），原始论文的 Post-LN 具有哪些特点？",
            [
                "深层堆叠时在训练初期对学习率 Warmup 更加敏感",
                "残差主干直接经过 LayerNorm，梯度直通性弱于 Pre-LN",
                "完全不需要学习率调度即可稳定收敛",
                "在配合充分 Warmup 时通常能取得良好的最终收敛精度",
            ],
            [0, 1, 3],
            "Post-LN 对 Warmup 依赖强，但训练充分时表现优秀。",
            correct=False,
            wrong_ans=[0, 1],
        ),
        _choice(
            "在解码器自回归生成阶段，常用的解码策略包括哪些？",
            [
                "贪心搜索（Greedy Search）",
                "束搜索（Beam Search）",
                "Top-k / Top-p（Nucleus）采样",
                "反向传播搜索（Backprop Search）",
            ],
            [0, 1, 2],
            "解码阶段不涉及反向传播，常见策略为贪心、束搜索与温度/Top-k/Top-p 采样。",
            correct=True,
        ),
        _choice(
            "关于注意力权重的性质，以下说法正确的有？",
            [
                "同一 Query 对所有可见 Key 的注意力权重之和等于 1",
                "注意力权重均为非负数",
                "注意力权重矩阵一定是对称矩阵",
                "权重大小反映当前 Query 对不同位置 Value 的聚合比例",
            ],
            [0, 1, 3],
            "由于 Q 和 K 使用不同投影矩阵，注意力矩阵通常不对称。",
            correct=True,
        ),
        _choice(
            "以下哪些架构属于基于 Transformer 的典型衍生分支？",
            [
                "仅编码器架构（Encoder-Only，如 BERT）",
                "仅解码器架构（Decoder-Only，如 GPT 系列）",
                "编码器-解码器架构（Encoder-Decoder，如 T5）",
                "纯卷积池化架构（如 VGG）",
            ],
            [0, 1, 2],
            "BERT、GPT、T5 分别代表 Transformer 的三大主流变体。",
            correct=True,
        ),
        _choice(
            "在 Transformer 训练中使用标签平滑（Label Smoothing）的作用包括？",
            [
                "防止模型对预测结果过度自信，缓解过拟合",
                "改善模型校准度并提升泛化能力",
                "会轻微增大训练集交叉熵损失，但有助于提升 BLEU/测试表现",
                "将多分类问题转化为二分类问题",
            ],
            [0, 1, 2],
            "Label Smoothing 把 one-hot 标签软化，降低过自信并提升泛化。",
            correct=True,
        ),
        _choice(
            "如果去掉 Transformer 中的所有位置编码，模型会出现什么现象？",
            [
                "对输入序列的任意排列都具有置换等变性，无法区分词序",
                "“猫追狗”和“狗追猫”在相同词集合下会得到一致的全局交互结构",
                "梯度将全部变为 0，模型完全无法更新参数",
                "序列顺序敏感的语法与指代任务性能显著下降",
            ],
            [0, 1, 3],
            "去掉位置编码不会导致梯度全零，但模型退化为无序词袋式的集合交互。",
            correct=True,
        ),
        _choice(
            "在自注意力机制中，当序列长度为 L、隐藏维度为 d 时，单层自注意力的时间复杂度主要表现为？",
            [
                "QK^T 矩阵乘法复杂度为 O(L^2 * d)",
                "线性投影 Q/K/V 与输出投影复杂度为 O(L * d^2)",
                "当 L >> d 时，O(L^2 * d) 成为主要计算瓶颈",
                "复杂度始终与序列长度 L 无关",
            ],
            [0, 1, 2],
            "长序列场景下，L^2 项主导时间与显存开销。",
            correct=False,
            wrong_ans=[0, 2],
        ),
        _choice(
            "关于 KV Cache 在 Decoder-Only 大模型推理中的作用，正确的有？",
            [
                "缓存已生成历史 Token 的 K 和 V，避免每步重复计算历史投影",
                "以显存空间换取推理计算时间，显著降低单步解码延迟",
                "需要同时缓存所有历史 Token 的 Query 向量",
                "每生成一个新 Token 只需计算当前步的 Q、K、V 并拼接到缓存中",
            ],
            [0, 1, 3],
            "自回归推理只需当前步的 Q 与历史+当前 K/V 做注意力，无需缓存历史 Q。",
            correct=True,
        ),
    ]

    all_choices = [*base_choices, *extra_choices]
    assert len(all_choices) == 20

    base_shorts = [q for q in base_practice if q.qtype is QuestionType.SHORT_ANSWER]
    extra_shorts = [
        _short(
            "为什么训练 Transformer 时通常采用 Warmup 学习率策略？",
            "训练初期参数随机初始化，梯度方差较大且 Adam 的二阶矩估计尚不稳定；通过 Warmup 从较小学习率线性上升，可避免初期大步长破坏底层表示与注意力分布，待统计量稳定后再按调度衰减。",
            "考查初期梯度方差、Adam 动量预热与注意力分布稳定。",
            "训练刚开始参数是随机的，梯度波动比较大，直接用大学习率容易把模型拉飞；Warmup 先用小学习率热身，等梯度和 Adam 统计稳定后再逐渐升高并衰减。",
            0.88,
            "原因解释清晰，涵盖初期梯度不稳定与 Adam 预热要点。",
        ),
        _short(
            "对比 Encoder-Only（如 BERT）与 Decoder-Only（如 GPT）在注意力掩码与适用任务上的区别。",
            "Encoder-Only 使用双向自注意力（无因果掩码），每个位置可同时看到上下文左右信息，适合文本分类、命名实体识别与语义检索；Decoder-Only 使用单向因果掩码，只关注左侧历史信息，天然契合自回归文本生成与对话任务。",
            "核心差异：双向 vs 单向因果掩码、理解类 vs 生成类任务。",
            "BERT 是双向注意力，能同时看前后文，适合理解、分类和向量检索任务；GPT 用因果掩码只能看前面的词，适合自回归续写和对话生成。",
            0.90,
            "对比准确简明，掩码机制与任务场景对应正确。",
        ),
    ]
    all_shorts = [*base_shorts, *extra_shorts]
    assert len(all_shorts) == 5

    code_q = _code_fill(
        "补全多头注意力中将张量拆分多头（split_heads）与合并多头（combine_heads）的关键代码。",
        (
            "def split_heads(x, num_heads):\n"
            "    batch_size, seq_len, d_model = x.size()\n"
            "    head_dim = d_model // num_heads\n"
            "    return x.view(batch_size, seq_len, num_heads, head_dim).__BLANK_1__(1, 2)\n\n"
            "def combine_heads(x):\n"
            "    batch_size, num_heads, seq_len, head_dim = x.size()\n"
            "    return x.transpose(1, 2).__BLANK_2__().view(batch_size, seq_len, num_heads * head_dim)\n"
        ),
        ["transpose", "contiguous"],
        "split_heads 需 transpose(1, 2) 把 num_heads 提到 seq_len 前；combine_heads 在 transpose 后需调用 contiguous() 才能安全 view。",
        ["transpose", "contiguous"],
    )

    scen_q = _scenario(
        "请诊断该在线智能客服在长对话推理延迟飙升的原因，并提出架构与推理层优化方案。",
        (
            "某基于 Transformer 解码器的在线问答系统在用户多轮追问超过 15 轮后，单次首字延迟（TTFT）"
            "和逐字生成耗时显著上升，GPU 显存占用持续攀升。"
        ),
        (
            "1) 原因分析：历史对话不断拼接导致上下文长度 L 线性增长，Prefill 阶段复杂度按 O(L^2) 上升推高 TTFT；"
            "Decode 阶段若未启用 KV Cache 会重复计算全部历史层，启用后 KV Cache 显存随轮次和并发线性膨胀。"
            "2) 优化方案：对话层采用滑动窗口+历史摘要控制上下文预算；推理层启用 KV Cache、PagedAttention 减少显存碎片，"
            "并结合 Prefix Caching 复用系统提示词与高频前缀计算。"
        ),
        "考查 Prefill/Decode 两阶段瓶颈区分、KV Cache 显存管理与上下文预算控制。",
        (
            "延迟上升主要来自两方面：一是历史对话越来越长，Prefill 阶段的注意力计算按 O(L^2) 增长导致首字延迟变高；"
            "二是 Decode 阶段如果没开 KV Cache 会重复算历史 Token，开了之后显存也会随上下文长度持续增加。\n"
            "优化建议：业务上对多轮历史做窗口截断和摘要压缩；推理引擎开启 KV Cache、PagedAttention 提升显存利用率，并对固定系统提示词做 Prefix Caching。"
        ),
        0.85,
        "准确区分了 Prefill 与 Decode 阶段瓶颈，给出了上下文管理与推理加速的完整组合方案。",
    )

    return [*all_choices, *all_shorts, code_q, scen_q]


def _weights_for_session(session_type: str) -> dict[QuestionType, float]:
    if session_type == "chapter_exam":
        return {
            QuestionType.MULTI_CHOICE: 2.0,
            QuestionType.SHORT_ANSWER: 4.0,
            QuestionType.CODE_FILL: 20.0,
            QuestionType.SCENARIO: 20.0,
        }
    return {
        QuestionType.MULTI_CHOICE: 4.0,
        QuestionType.CODE_FILL: 4.0,
        QuestionType.SHORT_ANSWER: 10.0,
        QuestionType.SCENARIO: 30.0,
    }


def _reset_student_records(db: Session, student_id: str) -> None:
    session_ids = list(
        db.scalars(
            select(PracticeSession.practice_id).where(PracticeSession.student_id == student_id)
        )
    )
    if session_ids:
        db.execute(delete(PracticeAnswer).where(PracticeAnswer.practice_id.in_(session_ids)))
        db.execute(
            delete(PracticeSessionQuestion).where(
                PracticeSessionQuestion.practice_id.in_(session_ids)
            )
        )
        db.execute(delete(PracticeSession).where(PracticeSession.practice_id.in_(session_ids)))
        # 仅清理不再被任何作答或会话引用的孤儿题，避免删除其他学员复用的题目导致 MySQL 1451 外键冲突
        referenced_by_answer = exists(
            select(1).where(PracticeAnswer.question_id == PracticeQuestion.question_id)
        )
        referenced_by_session = exists(
            select(1).where(PracticeSessionQuestion.question_id == PracticeQuestion.question_id)
        )
        db.execute(
            delete(PracticeQuestion).where(
                PracticeQuestion.first_practice_id.in_(session_ids),
                ~referenced_by_answer,
                ~referenced_by_session,
            )
        )
    db.execute(delete(PracticeAnswer).where(PracticeAnswer.student_id == student_id))
    db.execute(delete(StudyTimeDaily).where(StudyTimeDaily.student_id == student_id))
    db.execute(delete(VideoPlayProgress).where(VideoPlayProgress.student_id == student_id))
    db.execute(
        delete(ConversationMessage).where(
            ConversationMessage.user_id == student_id,
            ConversationMessage.source == "teaching",
        )
    )
    db.commit()


def _insert_session(
    db: Session,
    *,
    student_id: str,
    course: CourseSpec,
    session_key: str,
    session_type: str,
    started_at: datetime,
    submitted_at: datetime,
    questions: list[QuestionSeed],
) -> tuple[str, float, float]:
    practice_id = _det_uuid(f"session:{student_id}:{course.course_id}:{session_key}")
    existing = db.get(PracticeSession, practice_id)
    if existing is not None:
        return practice_id, float(existing.total_score or 0.0), float(existing.full_score or 0.0)

    weights = _weights_for_session(session_type)
    total_score = 0.0
    full_score = 0.0
    for q in questions:
        w = weights[q.qtype]
        total_score += round(q.score_ratio * w, 2)
        full_score += w
    total_score = round(total_score, 2)
    full_score = round(full_score, 2)

    used_video_ids = course.video_ids[:5] if course.video_ids else [f"{course.course_id}-v1"]
    db.add(
        PracticeSession(
            practice_id=practice_id,
            student_id=student_id,
            course_id=course.course_id,
            course_title=course.title,
            chapter_id=None,
            video_ids=used_video_ids,
            session_type=session_type,
            status="submitted",
            total_score=total_score,
            full_score=full_score,
            pending_review_count=0,
            started_at=started_at,
            submitted_at=submitted_at,
        )
    )
    db.flush()

    for idx, q in enumerate(questions):
        qid = _det_uuid(f"question:{practice_id}:{idx}")
        vid = used_video_ids[idx % len(used_video_ids)]
        if db.get(PracticeQuestion, qid) is None:
            db.add(
                PracticeQuestion(
                    question_id=qid,
                    video_id=vid,
                    course_id=course.course_id,
                    question_type=q.qtype.value,
                    content={
                        "stem": q.stem,
                        "options": q.options,
                        "scenario": q.scenario,
                        "code": q.code,
                    },
                    reference_answer=q.reference_answer,
                    explanation=q.explanation,
                    origin=session_type,
                    first_practice_id=practice_id,
                    status="active",
                    created_at=started_at,
                )
            )
    db.flush()

    for idx, q in enumerate(questions):
        qid = _det_uuid(f"question:{practice_id}:{idx}")
        vid = used_video_ids[idx % len(used_video_ids)]
        w = weights[q.qtype]
        q_score = round(q.score_ratio * w, 2)
        db.add(
            PracticeSessionQuestion(
                practice_id=practice_id,
                question_id=qid,
                sort_order=idx,
                video_id=vid,
            )
        )
        db.add(
            PracticeAnswer(
                answer_id=_det_uuid(f"answer:{practice_id}:{idx}"),
                practice_id=practice_id,
                question_id=qid,
                student_id=student_id,
                answer_content=q.student_answer,
                grade_status="graded",
                is_correct=q.is_correct,
                score=q_score,
                full_score=w,
                feedback=q.feedback,
                answered_at=submitted_at,
            )
        )
    db.commit()
    return practice_id, total_score, full_score


def _seed_study_time_and_progress(db: Session, student_id: str, courses: list[CourseSpec]) -> None:
    today_cn: date = datetime.now(_CHINA_TZ).date()
    daily_minutes = [42, 55, 38, 0, 64, 48, 30, 52, 68, 25, 46, 60, 35, 28]
    for offset, mins in enumerate(daily_minutes):
        if mins <= 0:
            continue
        stat_date = today_cn - timedelta(days=offset)
        existing = db.scalar(
            select(StudyTimeDaily).where(
                StudyTimeDaily.student_id == student_id,
                StudyTimeDaily.stat_date == stat_date,
            )
        )
        if existing is None:
            db.add(
                StudyTimeDaily(
                    id=_det_uuid(f"study-time:{student_id}:{stat_date.isoformat()}"),
                    student_id=student_id,
                    stat_date=stat_date,
                    video_seconds=mins * 60,
                    updated_at=_utc_days_ago(offset, 21, 10),
                )
            )

    for c_idx, course in enumerate(courses):
        for v_idx, vid in enumerate(course.video_ids):
            dur = float(course.video_durations.get(vid, 600.0))
            if c_idx == 0:
                pct = 96.0 if v_idx < max(1, len(course.video_ids) - 1) else 58.0
            else:
                pct = 88.0 if v_idx < max(1, len(course.video_ids) // 2) else 35.0
            pos = round(dur * pct / 100.0, 1)
            existing_vp = db.scalar(
                select(VideoPlayProgress).where(
                    VideoPlayProgress.student_id == student_id,
                    VideoPlayProgress.video_id == vid,
                )
            )
            if existing_vp is None:
                db.add(
                    VideoPlayProgress(
                        id=_det_uuid(f"video-progress:{student_id}:{vid}"),
                        student_id=student_id,
                        course_id=course.course_id,
                        video_id=vid,
                        position_seconds=pos,
                        duration_seconds=dur,
                        max_progress=pct,
                        updated_at=_utc_days_ago(max(0, 6 - v_idx), 20, 30),
                    )
                )
    db.commit()


def _seed_teaching_conversations(db: Session, student_id: str, primary_course: CourseSpec) -> None:
    first_vid = primary_course.video_ids[0] if primary_course.video_ids else None
    exchanges = [
        (
            f"conv-attn-{student_id}",
            _utc_days_ago(2, 20, 10),
            "为什么自注意力里要把 Q 和 K 的点积除以根号 d_k？",
            (
                "当键向量维度 d_k 较大时，Q 和 K 做点积后的数值方差会随 d_k 线性放大。"
                "如果直接送入 Softmax，极大或极小的分数会让 Softmax 分布趋于极端（接近 0 或 1），"
                "从而进入梯度饱和区导致反向传播梯度极小。除以 sqrt(d_k) 可以把点积方差重新拉回 1，"
                "保持 Softmax 梯度平稳，训练更容易收敛。"
            ),
            [
                {
                    "title": "Scaled Dot-Product Attention",
                    "snippet": "点积结果除以 sqrt(d_k) 以防止维度较大时 Softmax 进入梯度饱和区。",
                    "score": 0.93,
                    "docName": "05_Transformer.md",
                    "headingPath": ["Transformer", "自注意力机制", "缩放点积注意力"],
                    "chunkId": "transformer-attn-01",
                    "videoId": first_vid,
                }
            ],
        ),
        (
            f"conv-norm-{student_id}",
            _utc_days_ago(1, 19, 40),
            "Transformer 里用 LayerNorm 而不是 BatchNorm 的核心原因是什么？",
            (
                "主要与序列任务的变长特性有关：1. 文本样本长度不一致且包含 Padding，"
                "BatchNorm 跨样本计算均值和方差容易受填充位和批次大小波动影响；"
                "2. LayerNorm 针对单个样本的单个时间步在特征维度独立归一化，"
                "不依赖 Batch Size，且训练与推理计算方式完全一致。"
            ),
            [
                {
                    "title": "Add & Norm 与 LayerNorm",
                    "snippet": "LayerNorm 在单样本特征维度上归一化，不依赖 Batch Size，更适合变长序列。",
                    "score": 0.91,
                    "docName": "05_Transformer.md",
                    "headingPath": ["Transformer", "编码器结构", "残差连接与层归一化"],
                    "chunkId": "transformer-norm-02",
                    "videoId": first_vid,
                }
            ],
        ),
    ]

    for conv_id, ts, q_text, a_text, sources in exchanges:
        uid = _det_uuid(f"msg-u:{conv_id}")
        aid = _det_uuid(f"msg-a:{conv_id}")
        if db.get(ConversationMessage, uid) is not None:
            continue
        db.add(
            ConversationMessage(
                message_id=uid,
                conversation_id=conv_id,
                user_id=student_id,
                role="user",
                message=q_text,
                source="teaching",
                sources=None,
                create_time=ts,
            )
        )
        db.add(
            ConversationMessage(
                message_id=aid,
                conversation_id=conv_id,
                user_id=student_id,
                role="assistant",
                message=a_text,
                source="teaching",
                sources=sources,
                create_time=ts + timedelta(seconds=6),
            )
        )
    db.commit()


def seed_student_records(
    db: Session,
    *,
    student_id: str,
    courses: list[CourseSpec],
    reset: bool = False,
) -> dict[str, Any]:
    if reset:
        _reset_student_records(db, student_id)

    primary = courses[0]
    created_sessions: list[tuple[str, str, float, float]] = []

    # Primary course: clear upward mastery curve over 4 practice sessions + 1 chapter exam
    practice_plan = [
        ("practice-1", 10, 20, "low"),
        ("practice-2", 7, 21, "mid"),
        ("practice-3", 4, 19, "mid"),
        ("practice-4", 1, 20, "high"),
    ]
    for key, days_ago, hour_cn, tier in practice_plan:
        started = _utc_days_ago(days_ago, hour_cn, 5)
        submitted = started + timedelta(minutes=24)
        pid, total, full = _insert_session(
            db,
            student_id=student_id,
            course=primary,
            session_key=key,
            session_type="practice",
            started_at=started,
            submitted_at=submitted,
            questions=_practice_question_set(tier),
        )
        created_sessions.append((pid, "practice", total, full))

    exam_started = _utc_days_ago(3, 20, 0)
    exam_submitted = exam_started + timedelta(minutes=38)
    exam_id, exam_total, exam_full = _insert_session(
        db,
        student_id=student_id,
        course=primary,
        session_key="chapter-exam-1",
        session_type="chapter_exam",
        started_at=exam_started,
        submitted_at=exam_submitted,
        questions=_chapter_exam_question_set(),
    )
    created_sessions.append((exam_id, "chapter_exam", exam_total, exam_full))

    # Optional second course: lower accuracy so weak-point panel shows actionable insight
    if len(courses) >= 2:
        secondary = courses[1]
        for key, days_ago, tier in [("practice-sec-1", 6, "low"), ("practice-sec-2", 2, "low")]:
            started = _utc_days_ago(days_ago, 21, 0)
            submitted = started + timedelta(minutes=22)
            pid, total, full = _insert_session(
                db,
                student_id=student_id,
                course=secondary,
                session_key=key,
                session_type="practice",
                started_at=started,
                submitted_at=submitted,
                questions=_practice_question_set(tier),
            )
            created_sessions.append((pid, "practice", total, full))

    _seed_study_time_and_progress(db, student_id, courses)
    _seed_teaching_conversations(db, student_id, primary)

    return {
        "student_id": student_id,
        "courses": [c.title for c in courses],
        "sessions": created_sessions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed realistic student learning records.")
    parser.add_argument("--token", help="Student X-Mbz-Token to auto-resolve student_id & courses.")
    parser.add_argument("--student-id", help="Target student_id (when --token is not provided).")
    parser.add_argument(
        "--course-id",
        action="append",
        default=[],
        help="Course ID (repeatable; used when --token is not provided).",
    )
    parser.add_argument(
        "--course-title",
        action="append",
        default=[],
        help="Course title matching --course-id (repeatable).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing records of this student before inserting.",
    )
    args = parser.parse_args()

    if args.token:
        student_id, courses = _resolve_from_token(args.token.strip())
    else:
        if not args.student_id:
            parser.error("请提供 --token 或 --student-id")
        student_id = args.student_id.strip()
        if args.course_id:
            courses = []
            for idx, cid in enumerate(args.course_id):
                title = args.course_title[idx] if idx < len(args.course_title) else f"课程 {cid}"
                vids = [f"{cid}-v{i}" for i in range(1, 9)]
                courses.append(
                    CourseSpec(
                        course_id=str(cid),
                        title=title,
                        video_ids=vids,
                        video_durations={v: 600.0 for v in vids},
                    )
                )
        else:
            default_cid = "course-transformer"
            vids = [f"{default_cid}-v{i}" for i in range(1, 9)]
            courses = [
                CourseSpec(
                    course_id=default_cid,
                    title="第五模块：Transformer热身赛",
                    video_ids=vids,
                    video_durations={v: 600.0 for v in vids},
                )
            ]

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with session_factory() as db:
        summary = seed_student_records(
            db,
            student_id=student_id,
            courses=courses,
            reset=args.reset,
        )

    print(
        f"已完成学员 {summary['student_id']} 的学习记录写入（课程：{', '.join(summary['courses'])}）："
    )
    for pid, stype, total, full in summary["sessions"]:
        print(f"  - [{stype}] {pid}: {total} / {full} 分")


if __name__ == "__main__":
    main()
