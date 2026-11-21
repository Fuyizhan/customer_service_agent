import json

import pytest

from customer_service_agent.agents.rag_service import RAGService, rrf_fuse
from customer_service_agent.agents.tools import search_knowledge_base


def doc(doc_id: str, content: str = "content") -> dict:
    return {
        "id": doc_id,
        "title": f"title-{doc_id}",
        "content": content,
        "category": "policy",
    }


class FailingEmbeddings:
    async def aembed_query(self, query: str):
        raise RuntimeError("embedding unavailable")


class StaticEmbeddings:
    async def aembed_query(self, query: str):
        return [0.1, 0.2, 0.3]


def test_rrf_fuses_and_boosts_overlapping_document():
    vector = [doc("a"), doc("b"), doc("c")]
    keyword = [doc("b"), doc("d")]

    result = rrf_fuse(vector, keyword)

    assert result[0]["id"] == "b"
    assert result[0]["rrf_score"] == pytest.approx(1 / 62 + 1 / 61)
    assert result[0]["vector_rank"] == 2
    assert result[0]["keyword_rank"] == 1
    assert len({item["id"] for item in result}) == len(result)


def test_rrf_supports_single_route_and_limit():
    vector = [doc(str(index)) for index in range(15)]

    result = rrf_fuse(vector, [], limit=10)

    assert len(result) == 10
    assert [item["id"] for item in result] == [str(index) for index in range(10)]
    assert all("keyword_rank" not in item for item in result)


async def test_embedding_failure_degrades_to_keyword(monkeypatch):
    service = RAGService(embeddings=FailingEmbeddings())
    keyword = [doc("keyword", "退货政策")]

    async def keyword_recall(query: str):
        return keyword

    async def rerank(query: str, documents: list[dict]):
        return [{**item, "rerank_score": 0.9} for item in documents]

    monkeypatch.setattr(service, "_keyword_recall", keyword_recall)
    monkeypatch.setattr(service, "_rerank", rerank)

    result = await service.search("如何退货")

    assert [item["id"] for item in result] == ["keyword"]


async def test_keyword_failure_degrades_to_vector(monkeypatch):
    service = RAGService(embeddings=StaticEmbeddings())
    vector = [doc("vector", "保修政策")]

    async def vector_recall(query_vector: list[float]):
        return vector

    async def keyword_recall(query: str):
        raise RuntimeError("fts unavailable")

    async def rerank(query: str, documents: list[dict]):
        return [{**item, "rerank_score": 0.8} for item in documents]

    monkeypatch.setattr(service, "_vector_recall", vector_recall)
    monkeypatch.setattr(service, "_keyword_recall", keyword_recall)
    monkeypatch.setattr(service, "_rerank", rerank)

    result = await service.search("电子保修多久")

    assert [item["id"] for item in result] == ["vector"]


async def test_rerank_failure_returns_rrf_top_three(monkeypatch):
    service = RAGService(embeddings=StaticEmbeddings())
    vector = [doc("a"), doc("b"), doc("c"), doc("d")]

    async def vector_recall(query_vector: list[float]):
        return vector

    async def keyword_recall(query: str):
        return []

    monkeypatch.setattr(service, "_vector_recall", vector_recall)
    monkeypatch.setattr(service, "_keyword_recall", keyword_recall)
    monkeypatch.setattr(
        service,
        "_predict_scores_sync",
        lambda pairs: (_ for _ in ()).throw(RuntimeError("reranker unavailable")),
    )

    result = await service.search("policy")

    assert [item["id"] for item in result] == ["a", "b", "c"]


async def test_both_recall_failures_return_empty(monkeypatch):
    service = RAGService(embeddings=FailingEmbeddings())

    async def fail_recall(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(service, "_keyword_recall", fail_recall)

    result = await service.search("policy")

    assert result == []


async def test_rerank_sorts_filters_and_limits(monkeypatch):
    service = RAGService(embeddings=StaticEmbeddings())
    documents = [doc("a"), doc("b"), doc("c"), doc("d")]
    monkeypatch.setattr(service, "_predict_scores_sync", lambda pairs: [0.4, 0.9, 0.2, 0.7])

    result = await service._rerank("query", documents)

    assert [item["id"] for item in result] == ["b", "d", "a"]
    assert all(item["rerank_score"] >= 0.3 for item in result)


async def test_search_tool_never_raises(monkeypatch):
    async def fail_search(query: str):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(
        "customer_service_agent.agents.tools.rag_service.search",
        fail_search,
    )

    raw = await search_knowledge_base.ainvoke({"query": "退款政策"})
    payload = json.loads(raw)

    assert payload["found"] is False
    assert "未检索到" in payload["message"]
