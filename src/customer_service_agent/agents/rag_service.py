# src/customer_service_agent/agents/rag_service.py
<<<<<<< HEAD
"""企业级混合检索：向量召回 + PostgreSQL 全文检索 + RRF + Cross-Encoder。"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, TypedDict

from langchain_openai import OpenAIEmbeddings
from sqlalchemy import select, text

from customer_service_agent.config import settings
from customer_service_agent.db import session
from customer_service_agent.db.models import KnowledgeDoc

logger = logging.getLogger(__name__)

VECTOR_TOP_K = 10
KEYWORD_TOP_K = 10
FUSION_TOP_K = 10
FINAL_TOP_K = 3
RRF_K = 60


class RetrievedDoc(TypedDict, total=False):
    id: str
    title: str
    content: str
    category: str
    vector_rank: int
    keyword_rank: int
    rrf_score: float
    rerank_score: float


def rrf_fuse(
    vector_docs: list[dict[str, Any]],
    keyword_docs: list[dict[str, Any]],
    *,
    k: int = RRF_K,
    limit: int = FUSION_TOP_K,
) -> list[RetrievedDoc]:
    """使用 Reciprocal Rank Fusion 合并两路有序召回结果。"""
    if k <= 0:
        raise ValueError("RRF 参数 k 必须大于 0")
    if limit <= 0:
        return []

    fused: dict[str, dict[str, Any]] = {}

    for route_name, documents in (("vector", vector_docs), ("keyword", keyword_docs)):
        for rank, document in enumerate(documents, start=1):
            doc_id = str(document.get("id") or "")
            if not doc_id:
                continue

            entry = fused.setdefault(
                doc_id,
                {
                    "id": doc_id,
                    "title": document.get("title", ""),
                    "content": document.get("content", ""),
                    "category": document.get("category", ""),
                    "rrf_score": 0.0,
                    "_best_rank": rank,
                },
            )
            entry["rrf_score"] += 1.0 / (k + rank)
            entry["_best_rank"] = min(entry["_best_rank"], rank)

            if route_name == "vector":
                entry["vector_rank"] = rank
            else:
                entry["keyword_rank"] = rank

    ordered = sorted(
        fused.values(),
        key=lambda item: (-item["rrf_score"], item["_best_rank"], item["id"]),
    )[:limit]

    for item in ordered:
        item.pop("_best_rank", None)
        item["rrf_score"] = float(item["rrf_score"])
    return ordered


class RAGService:
    def __init__(self, embeddings: Any | None = None) -> None:
        # 保留 embeddings 属性，知识入库脚本仍可使用。
        self.embeddings = embeddings or OpenAIEmbeddings(
            api_key=settings.EMBEDDING_API_KEY,
            base_url=settings.EMBEDDING_BASE_URL,
            model=settings.EMBEDDING_MODEL,
        )
        self._reranker: Any | None = None
        self._reranker_lock = threading.Lock()

    async def warm_up_reranker(self) -> None:
        """后台预热模型；失败只记录日志，不影响应用启动。"""
        try:
            await asyncio.to_thread(self._get_reranker)
            logger.info("Cross-Encoder 精排模型预加载完成")
        except Exception:
            logger.exception("Cross-Encoder 精排模型预加载失败，将在检索时自动降级")

    def _get_reranker(self) -> Any:
        if self._reranker is not None:
            return self._reranker

        with self._reranker_lock:
            if self._reranker is None:
                # 延迟导入可确保未安装模型依赖时，关键词/向量检索仍可工作。
                from sentence_transformers import CrossEncoder
                import torch

                self._reranker = CrossEncoder(
                    settings.RERANKER_MODEL_NAME,
                    device=settings.RERANKER_DEVICE,
                    max_length=512,
                    activation_fn=torch.nn.Sigmoid(),
                )
        return self._reranker

    async def _embed_query(self, query: str) -> list[float] | None:
        try:
            return await self.embeddings.aembed_query(query)
        except Exception:
            logger.exception("Query Embedding 失败，降级为全文检索")
            return None

    async def _vector_recall(self, query_vector: list[float]) -> list[dict[str, Any]]:
        factory = session.async_session_factory
        if factory is None:
            raise RuntimeError("数据库未初始化，请先调用 init_db_engine")

        distance = KnowledgeDoc.embedding.cosine_distance(query_vector).label("distance")
        stmt = (
            select(
                KnowledgeDoc.id,
                KnowledgeDoc.title,
                KnowledgeDoc.content,
                KnowledgeDoc.category,
            )
            .where(KnowledgeDoc.embedding.is_not(None))
            .order_by(distance)
            .limit(VECTOR_TOP_K)
        )
        async with factory() as db:
            result = await db.execute(stmt)
            rows = result.mappings().all()

        return [
            {
                "id": str(row["id"]),
                "title": row["title"],
                "content": row["content"],
                "category": row["category"],
                "vector_rank": rank,
            }
            for rank, row in enumerate(rows, start=1)
        ]

    async def _keyword_recall(self, query: str) -> list[dict[str, Any]]:
        factory = session.async_session_factory
        if factory is None:
            raise RuntimeError("数据库未初始化，请先调用 init_db_engine")

        stmt = text(
            """
            WITH query_terms AS (
                SELECT plainto_tsquery('simple', :query) AS ts_query
            )
            SELECT
                k.id,
                k.title,
                k.content,
                k.category,
                ts_rank(
                    to_tsvector('simple', k.content),
                    query_terms.ts_query
                ) AS rank
            FROM knowledge_docs AS k
            CROSS JOIN query_terms
            WHERE to_tsvector('simple', k.content) @@ query_terms.ts_query
            ORDER BY rank DESC, k.id ASC
            LIMIT :limit
            """
        )
        async with factory() as db:
            result = await db.execute(stmt, {"query": query, "limit": KEYWORD_TOP_K})
            rows = result.mappings().all()

        return [
            {
                "id": str(row["id"]),
                "title": row["title"],
                "content": row["content"],
                "category": row["category"],
                "keyword_rank": rank,
            }
            for rank, row in enumerate(rows, start=1)
        ]

    async def _safe_vector_recall(self, query: str) -> list[dict[str, Any]]:
        query_vector = await self._embed_query(query)
        if query_vector is None:
            return []
        try:
            return await self._vector_recall(query_vector)
        except Exception:
            logger.exception("向量召回失败，降级为全文检索")
            return []

    async def _safe_keyword_recall(self, query: str) -> list[dict[str, Any]]:
        try:
            return await self._keyword_recall(query)
        except Exception:
            logger.exception("全文检索失败，降级为向量检索")
            return []

    def _predict_scores_sync(
        self,
        pairs: list[tuple[str, str]],
    ) -> list[float]:
        model = self._get_reranker()
        scores = model.predict(
            pairs,
            batch_size=settings.RERANKER_BATCH_SIZE,
            show_progress_bar=False,
        )
        return [float(score) for score in scores]

    async def _rerank(
        self,
        query: str,
        documents: list[RetrievedDoc],
    ) -> list[RetrievedDoc]:
        if not documents:
            return []

        pairs = [
            (query, f"{doc.get('title', '')}\n{doc.get('content', '')}".strip())
            for doc in documents
        ]
        scores = await asyncio.to_thread(self._predict_scores_sync, pairs)
        if len(scores) != len(documents):
            raise ValueError("Cross-Encoder 返回的分数数量与文档数量不一致")

        ranked: list[RetrievedDoc] = []
        for document, score in zip(documents, scores, strict=True):
            if score < settings.RERANKER_SCORE_THRESHOLD:
                continue
            item = dict(document)
            item["rerank_score"] = score
            ranked.append(item)  # type: ignore[arg-type]

        ranked.sort(key=lambda item: (-item["rerank_score"], item["id"]))
        return ranked[:FINAL_TOP_K]

    async def search(self, query: str) -> list[RetrievedDoc]:
        """执行双路召回、RRF 融合和精排，任何检索异常都降级而不是抛出。"""
        normalized_query = query.strip()
        if not normalized_query:
            return []

        vector_docs, keyword_docs = await asyncio.gather(
            self._safe_vector_recall(normalized_query),
            self._safe_keyword_recall(normalized_query),
        )
        fused = rrf_fuse(vector_docs, keyword_docs)

        if not fused:
            logger.warning("知识库双路召回均未命中: %s", normalized_query)
            return []

        try:
            return await self._rerank(normalized_query, fused)
        except Exception:
            logger.exception("Cross-Encoder 精排失败，降级返回 RRF Top 3")
            return fused[:FINAL_TOP_K]

    async def query_similar_docs(
        self,
        query: str,
        limit: int = 3,
        threshold: float = 0.5,
    ) -> list[str]:
        """兼容旧调用方：返回纯文本结果。新代码应使用 search()。"""
        documents = await self.search(query)
        contents: list[str] = []
        for document in documents:
            rerank_score = document.get("rerank_score")
            if rerank_score is not None and rerank_score < threshold:
                continue
            contents.append(document.get("content", ""))
            if len(contents) >= limit:
                break
        return [content for content in contents if content]


rag_service = RAGService()
=======
from sqlalchemy import select
from customer_service_agent.db import session
from customer_service_agent.db.models import KnowledgeDoc
from langchain_openai import OpenAIEmbeddings
from customer_service_agent.config import settings
import asyncio

class RAGService:
    def __init__(self):
        # 使用 OpenAI 兼容的 Embedding 模型（DeepSeek 官方暂未提供 Embedding，可以使用阿里云百炼的 text-embedding-v3，或者本地的 BGE）
        # 为了演示，这里假设你 config 里配了支持 embedding 的 base_url 和 key
        self.embeddings = OpenAIEmbeddings(
            api_key=settings.EMBEDDING_API_KEY,
            base_url=settings.EMBEDDING_BASE_URL,
            model=settings.EMBEDDING_MODEL
        )

    async def query_similar_docs(self, query: str, limit: int = 3, threshold: float = 0.5) -> list[str]:
        """真实的向量检索"""
        # 实时读取，拿到最新的factory，规避快照None
        factory = session.async_session_factory
        if factory is None:
            raise RuntimeError("数据库未初始化，请先调用 init_db_engine")
        # 1. 把用户的问题向量化
        try:
            query_vector = await self.embeddings.aembed_query(query)
        except Exception as e:
            print(f"⚠️ Embedding 失败，请检查模型配置: {e}")
            return []

        # 2. 去 pgvector 里做余弦相似度查询
        async with factory() as db:
            stmt = (
            select(
                KnowledgeDoc.content,
                KnowledgeDoc.embedding.cosine_distance(query_vector).label("distance"),
            )
            .order_by("distance")
            .limit(limit)
           )
            
            result = await db.execute(stmt)
            rows = result.all() 
        filtered = [row.content for row in rows if row.distance < threshold]
        if not filtered:
            print(f"   ⚠️ 检索到 {len(rows)} 条，但全部超过阈值 {threshold}，判定为不相关")
        else:
            print(f"   ✅ 命中 {len(filtered)} 条，最低距离 {rows[0].distance:.4f}")

        return filtered

rag_service = RAGService()
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
