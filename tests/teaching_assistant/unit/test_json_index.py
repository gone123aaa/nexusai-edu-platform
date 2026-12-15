import json
from pathlib import Path

import pytest

from contexts.teaching_assistant.domain.models import DocumentChunk
from contexts.teaching_assistant.domain.rules import select_relevant_chunks
from contexts.teaching_assistant.infrastructure.json_index import (
    MAX_EXPANDED_CHUNK_CHARS,
    MAX_PARENT_EXPANSION_ANCHORS,
    JsonKnowledgeRetriever,
    build_json_index,
)


class _StubEmbeddings:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.vectors[text] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.vectors[text]


def _chunk(
    chunk_id: str,
    text: str,
    *,
    doc_name: str = "transformer.md",
    doc_id: str | None = None,
    heading_path: tuple[str, ...] | None = None,
    char_start: int = 0,
) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        doc_name=doc_name,
        doc_id=doc_id,
        heading_path=heading_path or ("课程", chunk_id),
        video_id=f"video-{chunk_id}",
        text=text,
        char_start=char_start,
        char_end=char_start + len(text),
    )


def test_json_index_builds_and_retrieves_by_cosine_similarity(tmp_path: Path) -> None:
    chunks = [
        _chunk("a", "注意力", doc_id="doc-a"),
        _chunk("b", "编码器", doc_id="doc-b"),
        _chunk("c", "无关", doc_id="doc-c"),
    ]
    embeddings = _StubEmbeddings(
        {
            "课程\na\n注意力": [1.0, 0.0],
            "课程\nb\n编码器": [0.8, 0.6],
            "课程\nc\n无关": [-1.0, 0.0],
            "注意力是什么": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "index.json"

    build_json_index(chunks, embeddings, index_path)
    retriever = JsonKnowledgeRetriever(index_path, embeddings)
    results = retriever.search("注意力是什么", top_k=2)

    assert [item.chunk.chunk_id for item in results] == ["a", "b"]
    assert [item.score for item in results] == pytest.approx([1.0, 0.8])
    assert results[0].chunk.video_id == "video-a"
    stored = json.loads(index_path.read_text(encoding="utf-8"))
    assert stored["version"] == 1
    assert [item["chunkId"] for item in stored["items"]] == ["a", "b", "c"]


def test_json_index_missing_file_and_invalid_top_k_fail(tmp_path: Path) -> None:
    retriever = JsonKnowledgeRetriever(tmp_path / "missing.json", _StubEmbeddings({}))

    with pytest.raises(FileNotFoundError):
        retriever.search("问题", top_k=1)
    with pytest.raises(ValueError):
        retriever.search("问题", top_k=0)


@pytest.mark.parametrize(
    ("query", "lexical_chunk_id", "lexical_text"),
    [
        (
            "langchain-core 在生态里负责什么",
            "core",
            "langchain-core 提供基础抽象与表达式语言，并定义模型、工具等接口。",
        ),
        (
            "@classmethod 的 cls 参数是什么",
            "classmethod",
            "@classmethod 装饰的方法第一个参数为 cls，可通过类或实例调用。",
        ),
        (
            "RRF 中 1/(k+r) 如何累加",
            "rrf",
            "RRF 对每路排名的贡献使用 1/(k+r)，最后将各路线性累加。",
        ),
    ],
)
def test_hybrid_retrieval_promotes_exact_identifier_and_formula(
    tmp_path: Path,
    query: str,
    lexical_chunk_id: str,
    lexical_text: str,
) -> None:
    chunks = [
        _chunk("dense-1", "LangChain 基础介绍"),
        _chunk("dense-2", "装饰器与类方法概览"),
        _chunk("dense-3", "混合排序的一般说明"),
        _chunk(lexical_chunk_id, lexical_text),
    ]
    vectors = {
        "课程\ndense-1\nLangChain 基础介绍": [1.0, 0.0],
        "课程\ndense-2\n装饰器与类方法概览": [0.98, 0.2],
        "课程\ndense-3\n混合排序的一般说明": [0.97, 0.24],
        f"课程\n{lexical_chunk_id}\n{lexical_text}": [0.6, 0.8],
        query: [1.0, 0.0],
    }
    embeddings = _StubEmbeddings(vectors)
    index_path = tmp_path / "hybrid.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search(query, top_k=1)

    assert [item.chunk.chunk_id for item in results] == [lexical_chunk_id]
    # 精确标识符可提供有上限的混合置信度补充，原始语义分仍是基础。
    assert 0.6 < results[0].score < 0.7


def test_hybrid_retrieval_keeps_unrelated_question_below_threshold(tmp_path: Path) -> None:
    chunks = [
        _chunk("attention", "注意力机制使用查询和键计算相关性。"),
        _chunk("encoder", "编码器将输入序列转换为上下文表示。"),
    ]
    embeddings = _StubEmbeddings(
        {
            "课程\nattention\n注意力机制使用查询和键计算相关性。": [1.0, 0.0],
            "课程\nencoder\n编码器将输入序列转换为上下文表示。": [0.9, 0.1],
            "Kubernetes 如何滚动更新": [0.0, 1.0],
        }
    )
    index_path = tmp_path / "unrelated.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search(
        "Kubernetes 如何滚动更新",
        top_k=5,
    )

    assert all(item.score < 0.55 for item in results)
    assert select_relevant_chunks(results, score_threshold=0.55, top_k=5) == ()


def test_hybrid_confidence_lifts_identifier_anchor_across_calibrated_threshold(
    tmp_path: Path,
) -> None:
    dense_score = 0.5774
    chunk = _chunk(
        "agent-core",
        "Agent 的四大核心模块包含记忆。",
        heading_path=("课程", "Agent", "核心组成"),
    )
    embeddings = _StubEmbeddings(
        {
            "课程\nAgent\n核心组成\nAgent 的四大核心模块包含记忆。": [
                dense_score,
                (1 - dense_score**2) ** 0.5,
            ],
            "Agent 的四大核心模块是什么？": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "identifier-confidence.json"
    build_json_index([chunk], embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search(
        "Agent 的四大核心模块是什么？",
        top_k=1,
    )

    assert results[0].score > 0.585
    assert select_relevant_chunks(results, score_threshold=0.585, top_k=1)


def test_hybrid_confidence_keeps_non_identifier_negative_below_calibrated_threshold(
    tmp_path: Path,
) -> None:
    dense_score = 0.5787
    chunk = _chunk(
        "course-goal",
        "课程学习目标。",
        heading_path=("课程", "课程目标"),
    )
    embeddings = _StubEmbeddings(
        {
            "课程\n课程目标\n课程学习目标。": [
                dense_score,
                (1 - dense_score**2) ** 0.5,
            ],
            "课程学完是否保证就业？": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "negative-confidence.json"
    build_json_index([chunk], embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search(
        "课程学完是否保证就业？",
        top_k=1,
    )

    assert results[0].score == pytest.approx(dense_score, abs=1e-4)
    assert select_relevant_chunks(results, score_threshold=0.585, top_k=1) == ()


def test_hybrid_confidence_does_not_rescue_low_semantic_identifier_match(
    tmp_path: Path,
) -> None:
    chunk = _chunk(
        "low-semantic",
        "Agent 相关词面内容",
        heading_path=("课程", "Agent"),
    )
    embeddings = _StubEmbeddings(
        {
            "课程\nAgent\nAgent 相关词面内容": [0.2, 0.9798],
            "Agent 的问题": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "low-semantic.json"
    build_json_index([chunk], embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("Agent 的问题", top_k=1)

    assert results[0].score < 0.4
    assert select_relevant_chunks(results, score_threshold=0.55, top_k=1) == ()


def test_retrieval_expands_same_section_neighbors_without_cross_document_mix(
    tmp_path: Path,
) -> None:
    heading = ("课程", "六大防线")
    chunks = [
        _chunk(
            "part-1",
            "第一道防线：输入过滤。",
            doc_name="security.md",
            doc_id="security",
            heading_path=heading,
            char_start=0,
        ),
        _chunk(
            "part-2",
            "第二道防线：Prompt 约束。",
            doc_name="security.md",
            doc_id="security",
            heading_path=heading,
            char_start=20,
        ),
        _chunk(
            "part-3",
            "第三道防线：SQL 关键字检查。",
            doc_name="security.md",
            doc_id="security",
            heading_path=heading,
            char_start=40,
        ),
        _chunk(
            "other-doc",
            "另一篇文档的无关内容。",
            doc_name="other.md",
            doc_id="other",
            heading_path=heading,
            char_start=20,
        ),
    ]
    embeddings = _StubEmbeddings(
        {
            "课程\n六大防线\n第一道防线：输入过滤。": [0.7, 0.714],
            "课程\n六大防线\n第二道防线：Prompt 约束。": [1.0, 0.0],
            "课程\n六大防线\n第三道防线：SQL 关键字检查。": [0.7, 0.714],
            "课程\n六大防线\n另一篇文档的无关内容。": [0.3, 0.954],
            "第二道防线 Prompt 约束": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "neighbor.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search(
        "第二道防线 Prompt 约束",
        top_k=3,
    )

    assert results
    expanded = results[0].chunk
    assert expanded.chunk_id == "part-2"
    assert expanded.text.index("第一道防线") < expanded.text.index("第二道防线")
    assert expanded.text.index("第二道防线") < expanded.text.index("第三道防线")
    assert "另一篇文档" not in expanded.text
    assert expanded.char_start == 0
    assert len(expanded.text) <= MAX_EXPANDED_CHUNK_CHARS


def test_neighbor_expansion_respects_character_budget(tmp_path: Path) -> None:
    heading = ("课程", "长清单")
    chunks = [
        _chunk(
            f"long-{index}",
            f"{index}：" + chr(65 + index) * 900,
            doc_name="long.md",
            doc_id="long",
            heading_path=heading,
            char_start=index * 900,
        )
        for index in range(3)
    ]
    embeddings = _StubEmbeddings(
        {
            f"课程\n长清单\n0：{'A' * 900}": [0.6, 0.8],
            f"课程\n长清单\n1：{'B' * 900}": [1.0, 0.0],
            f"课程\n长清单\n2：{'C' * 900}": [0.6, 0.8],
            "完整长清单": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "budget.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("完整长清单", top_k=1)

    assert results
    assert len(results[0].chunk.text) <= MAX_EXPANDED_CHUNK_CHARS
    assert 2400 <= MAX_EXPANDED_CHUNK_CHARS <= 2800
    assert "0：" in results[0].chunk.text
    assert "1：" in results[0].chunk.text
    assert "2：" not in results[0].chunk.text


def test_parent_sibling_expansion_adds_ordered_sections_without_cross_mixing(
    tmp_path: Path,
) -> None:
    parent = ("课程", "六道防线")
    chunks = [
        _chunk(
            "s1",
            "第一节正文",
            doc_name="security.md",
            doc_id="security",
            heading_path=parent + ("1.1 输入过滤",),
            char_start=10,
        ),
        _chunk(
            "s2",
            "第二节正文",
            doc_name="security.md",
            doc_id="security",
            heading_path=parent + ("1.2 Prompt 约束",),
            char_start=20,
        ),
        _chunk(
            "s3",
            "第三节正文",
            doc_name="security.md",
            doc_id="security",
            heading_path=parent + ("1.3 SQL 检查",),
            char_start=30,
        ),
        _chunk(
            "s4",
            "第四节正文",
            doc_name="security.md",
            doc_id="security",
            heading_path=parent + ("1.4 只读连接",),
            char_start=40,
        ),
        _chunk(
            "other-parent",
            "另一个父级的无关小节",
            doc_name="security.md",
            doc_id="security",
            heading_path=("课程", "另一个父级", "2.1"),
            char_start=35,
        ),
        _chunk(
            "other-doc",
            "另一文档的同名小节",
            doc_name="other.md",
            doc_id="other",
            heading_path=parent + ("1.2 Prompt 约束",),
            char_start=20,
        ),
    ]
    vectors = {
        "课程\n六道防线\n1.1 输入过滤\n第一节正文": [0.7, 0.714],
        "课程\n六道防线\n1.2 Prompt 约束\n第二节正文": [1.0, 0.0],
        "课程\n六道防线\n1.3 SQL 检查\n第三节正文": [0.65, 0.76],
        "课程\n六道防线\n1.4 只读连接\n第四节正文": [0.6, 0.8],
        "课程\n另一个父级\n2.1\n另一个父级的无关小节": [0.2, 0.98],
        "课程\n六道防线\n1.2 Prompt 约束\n另一文档的同名小节": [0.2, 0.98],
        "锚点词": [1.0, 0.0],
    }
    embeddings = _StubEmbeddings(vectors)
    index_path = tmp_path / "parent-siblings.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("锚点词", top_k=1)

    assert results
    expanded = results[0].chunk
    assert expanded.chunk_id == "s2"
    assert expanded.text.index("1.1 输入过滤") < expanded.text.index("第一节正文")
    assert expanded.text.index("第一节正文") < expanded.text.index("1.2 Prompt 约束")
    assert expanded.text.index("1.2 Prompt 约束") < expanded.text.index("第二节正文")
    assert expanded.text.index("第二节正文") < expanded.text.index("1.3 SQL 检查")
    assert expanded.text.index("1.3 SQL 检查") < expanded.text.index("第三节正文")
    assert expanded.text.index("第三节正文") < expanded.text.index("1.4 只读连接")
    assert expanded.text.index("1.4 只读连接") < expanded.text.index("第四节正文")
    assert "另一个父级" not in expanded.text
    assert "另一文档" not in expanded.text
    assert len(expanded.text) <= MAX_EXPANDED_CHUNK_CHARS


def test_parent_sibling_expansion_covers_first_four_distinct_parent_groups(
    tmp_path: Path,
) -> None:
    chunks = []
    vectors = {"命中探针": [1.0, 0.0]}
    for group, anchor_score in (
        ("甲", 0.99),
        ("乙", 0.98),
        ("丙", 0.97),
        ("丁", 0.96),
        ("戊", 0.95),
    ):
        parent = ("课程", f"父级{group}")
        anchor_id = f"anchor-{group}"
        sibling_id = f"sibling-{group}"
        anchor_text = f"{anchor_id} 内容"
        sibling_text = f"{sibling_id} 相邻小节"
        chunks.extend(
            [
                _chunk(
                    anchor_id,
                    anchor_text,
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.1 命中",),
                    char_start=0 if group == "甲" else (100 if group == "乙" else 200),
                ),
                _chunk(
                    sibling_id,
                    sibling_text,
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.2 相邻",),
                    char_start=10,
                ),
            ]
        )
        vectors[f"课程\n父级{group}\n1.1 命中\n{anchor_text}"] = [
            anchor_score,
            round((1 - anchor_score**2) ** 0.5, 6),
        ]
        vectors[f"课程\n父级{group}\n1.2 相邻\n{sibling_text}"] = [0.1, 0.995]
    embeddings = _StubEmbeddings(vectors)
    index_path = tmp_path / "top-four.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("命中探针", top_k=5)

    assert MAX_PARENT_EXPANSION_ANCHORS == 4
    by_id = {item.chunk.chunk_id: item.chunk.text for item in results}
    assert set(by_id) == {
        "anchor-甲",
        "anchor-乙",
        "anchor-丙",
        "anchor-丁",
        "anchor-戊",
    }
    assert "sibling-甲" in by_id["anchor-甲"]
    assert "sibling-乙" in by_id["anchor-乙"]
    assert "sibling-丙" in by_id["anchor-丙"]
    assert "sibling-丁" in by_id["anchor-丁"]
    assert "sibling-戊" not in by_id["anchor-戊"]


def test_low_confidence_anchors_do_not_consume_parent_expansion_slots(
    tmp_path: Path,
) -> None:
    chunks = []
    vectors = {"命中探针": [1.0, 0.0]}
    for index in range(4):
        parent = ("课程", f"低分父级{index}")
        chunks.extend(
            [
                _chunk(
                    f"low-{index}",
                    "命中探针 命中探针 命中探针",
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.1 低分项",),
                    char_start=index * 20,
                ),
                _chunk(
                    f"low-sibling-{index}",
                    f"低分相邻{index}",
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.2 相邻项",),
                    char_start=index * 20 + 10,
                ),
            ]
        )
        vectors[f"课程\n低分父级{index}\n1.1 低分项\n命中探针 命中探针 命中探针"] = [
            0.2,
            0.979796,
        ]
        vectors[f"课程\n低分父级{index}\n1.2 相邻项\n低分相邻{index}"] = [0.1, 0.994987]

    chunks.extend(
        [
            _chunk(
                "qualified",
                "高分目标内容",
                doc_name="same.md",
                doc_id="same",
                heading_path=("课程", "高分父级", "1.1 命中项"),
                char_start=200,
            ),
            _chunk(
                "qualified-sibling",
                "高分相邻内容",
                doc_name="same.md",
                doc_id="same",
                heading_path=("课程", "高分父级", "1.2 相邻项"),
                char_start=210,
            ),
        ]
    )
    vectors["课程\n高分父级\n1.1 命中项\n高分目标内容"] = [0.8, 0.6]
    vectors["课程\n高分父级\n1.2 相邻项\n高分相邻内容"] = [0.1, 0.994987]
    embeddings = _StubEmbeddings(vectors)
    index_path = tmp_path / "qualified-anchors.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(
        index_path,
        embeddings,
        score_threshold=0.55,
    ).search("命中探针", top_k=5)

    by_id = {item.chunk.chunk_id: item.chunk for item in results}
    assert set(by_id) == {
        "low-0",
        "low-1",
        "low-2",
        "low-3",
        "qualified",
    }
    assert "高分相邻内容" in by_id["qualified"].text


def test_parent_expansion_deduplicates_parent_groups_without_swallowing_hits(
    tmp_path: Path,
) -> None:
    parent_a = ("课程", "父级甲")
    chunks = [
        _chunk(
            "a1",
            "a1 内容",
            doc_name="same.md",
            doc_id="same",
            heading_path=parent_a + ("1.1 第一项",),
            char_start=0,
        ),
        _chunk(
            "a2",
            "a2 内容",
            doc_name="same.md",
            doc_id="same",
            heading_path=parent_a + ("1.2 第二项",),
            char_start=10,
        ),
        _chunk(
            "a3",
            "a3 补充",
            doc_name="same.md",
            doc_id="same",
            heading_path=parent_a + ("1.3 第三项",),
            char_start=20,
        ),
    ]
    vectors = {
        "命中探针": [1.0, 0.0],
        "课程\n父级甲\n1.1 第一项\na1 内容": [0.99, 0.141067],
        "课程\n父级甲\n1.2 第二项\na2 内容": [0.98, 0.198997],
        "课程\n父级甲\n1.3 第三项\na3 补充": [0.1, 0.994987],
    }
    for group, anchor_score, sibling_score in (
        ("乙", 0.97, 0.11),
        ("丙", 0.96, 0.12),
        ("丁", 0.95, 0.13),
    ):
        parent = ("课程", f"父级{group}")
        anchor_id = f"{group}-1"
        sibling_id = f"{group}-2"
        chunks.extend(
            [
                _chunk(
                    anchor_id,
                    f"{anchor_id} 内容",
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.1 命中",),
                    char_start=100,
                ),
                _chunk(
                    sibling_id,
                    f"{sibling_id} 相邻",
                    doc_name="same.md",
                    doc_id="same",
                    heading_path=parent + ("1.2 相邻",),
                    char_start=110,
                ),
            ]
        )
        vectors[f"课程\n父级{group}\n1.1 命中\n{anchor_id} 内容"] = [
            anchor_score,
            round((1 - anchor_score**2) ** 0.5, 6),
        ]
        vectors[f"课程\n父级{group}\n1.2 相邻\n{sibling_id} 相邻"] = [
            sibling_score,
            round((1 - sibling_score**2) ** 0.5, 6),
        ]

    embeddings = _StubEmbeddings(vectors)
    index_path = tmp_path / "dedup-parents.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("命中探针", top_k=5)

    by_id = {item.chunk.chunk_id: item.chunk for item in results}
    assert set(by_id) == {"a1", "a2", "乙-1", "丙-1", "丁-1"}
    assert "a3 补充" in by_id["a1"].text
    assert by_id["a2"].heading_path == parent_a + ("1.2 第二项",)
    assert by_id["a2"].text == "a2 内容"
    assert "乙-2 相邻" in by_id["乙-1"].text
    assert "丙-2 相邻" in by_id["丙-1"].text
    assert "丁-2 相邻" in by_id["丁-1"].text


def test_borrowed_parent_siblings_do_not_suppress_independent_hits(
    tmp_path: Path,
) -> None:
    parent = ("课程", "核心组成")
    chunks = [
        _chunk(
            "part-1",
            "第一项内容",
            doc_name="lesson.md",
            doc_id="lesson",
            heading_path=parent + ("1.1 第一项",),
            char_start=0,
        ),
        _chunk(
            "part-2",
            "第二项内容",
            doc_name="lesson.md",
            doc_id="lesson",
            heading_path=parent + ("1.2 第二项",),
            char_start=10,
        ),
        _chunk(
            "part-3",
            "第三项内容",
            doc_name="lesson.md",
            doc_id="lesson",
            heading_path=parent + ("1.3 第三项",),
            char_start=20,
        ),
        _chunk(
            "part-4",
            "第四项内容",
            doc_name="lesson.md",
            doc_id="lesson",
            heading_path=parent + ("1.4 第四项",),
            char_start=30,
        ),
    ]
    embeddings = _StubEmbeddings(
        {
            "命中探针": [1.0, 0.0],
            "课程\n核心组成\n1.1 第一项\n第一项内容": [0.8, 0.6],
            "课程\n核心组成\n1.2 第二项\n第二项内容": [1.0, 0.0],
            "课程\n核心组成\n1.3 第三项\n第三项内容": [0.95, 0.31225],
            "课程\n核心组成\n1.4 第四项\n第四项内容": [0.7, 0.714143],
        }
    )
    index_path = tmp_path / "borrowed-siblings.json"
    build_json_index(chunks, embeddings, index_path)

    results = JsonKnowledgeRetriever(index_path, embeddings).search("命中探针", top_k=3)

    assert [item.chunk.chunk_id for item in results] == ["part-2", "part-3", "part-1"]
    assert "第三项内容" in results[0].chunk.text
    assert results[1].chunk.heading_path == parent + ("1.3 第三项",)
    assert results[1].chunk.text == "第三项内容"
    assert results[2].chunk.heading_path == parent + ("1.1 第一项",)
