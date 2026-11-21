"""数据库连接与 Session 管理。"""
from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from customer_service_agent.config import settings


class Base(DeclarativeBase):
    pass


# 全局占位，懒加载
engine = None
async_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db_engine(database_url: str) -> None:
    """同步初始化引擎和 session 工厂，由应用 lifespan 调用。"""
    global engine, async_session_factory
    engine = create_async_engine(
        database_url,
        echo=False,
        pool_pre_ping=True,
    )
    async_session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def create_tables_and_extension() -> None:
    """开启 pgvector、建表，并创建幂等的检索索引。"""
    if engine is None:
        raise RuntimeError("引擎未初始化，请先调用 init_db_engine")

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        # HNSW 用于余弦近邻检索；GIN 用于 PostgreSQL 原生全文检索。
        await conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_knowledge_docs_embedding_hnsw
                ON knowledge_docs USING hnsw (embedding vector_cosine_ops)
                """
            )
        )
        await conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_knowledge_docs_content_fts
                ON knowledge_docs USING gin (to_tsvector('simple', content))
                """
            )
        )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 数据库依赖。"""
    if async_session_factory is None:
        raise RuntimeError("数据库工厂未初始化，请先执行 init_db_engine")
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
