# src/customer_service_agent/agents/tools.py
<<<<<<< HEAD
import json
import logging
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import select

from customer_service_agent.agents.rag_service import rag_service
from customer_service_agent.db import session
from customer_service_agent.db.models import OrderRecord, ShipmentRecord

logger = logging.getLogger(__name__)


@tool
async def query_order_status(order_id: str) -> str:
    """根据订单号查询订单状态和基本信息。必须传入精确的订单号，例如 ORD-001。"""
=======
from langchain_core.tools import tool
from sqlalchemy import select
from customer_service_agent.db.models import OrderRecord, ShipmentRecord
from customer_service_agent.db import session
@tool
async def query_order_status(order_id: str) -> str:
    """根据订单号查询订单状态和基本信息。必须传入精确的订单号，例如 ORD-001。"""
    # 实时读取，拿到最新的factory，规避快照None
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
    factory = session.async_session_factory
    if factory is None:
        raise RuntimeError("数据库未初始化，请先调用 init_db_engine")
    async with factory() as db:
<<<<<<< HEAD
        result = await db.execute(
            select(OrderRecord).where(OrderRecord.order_id == order_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            return f"系统中未找到订单号为 {order_id} 的订单，请确认订单号是否正确。"
        return (
            f"订单号: {order.order_id}, 商品: {order.product_name}, "
            f"金额: {order.amount}元, 状态: {order.status}"
        )

=======
        result = await db.execute(select(OrderRecord).where(OrderRecord.order_id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return f"系统中未找到订单号为 {order_id} 的订单，请确认订单号是否正确。"
        return f"订单号: {order.order_id}, 商品: {order.product_name}, 金额: {order.amount}元, 状态: {order.status}"
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9

@tool
async def query_shipment_info(order_id: str) -> str:
    """根据订单号查询物流进度。必须传入精确的订单号，例如 ORD-001。"""
<<<<<<< HEAD
=======
    # 实时读取，拿到最新的factory，规避快照None
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
    factory = session.async_session_factory
    if factory is None:
        raise RuntimeError("数据库未初始化，请先调用 init_db_engine")
    async with factory() as db:
<<<<<<< HEAD
        result = await db.execute(
            select(ShipmentRecord).where(ShipmentRecord.order_id == order_id)
        )
        shipment = result.scalar_one_or_none()
        if not shipment:
            return f"未找到订单 {order_id} 的物流信息。"
        return (
            f"订单 {order_id} 由 {shipment.carrier} 承运，"
            f"运单号 {shipment.tracking_no}，当前位置: {shipment.current_location}，"
            f"状态: {shipment.status}"
        )


def _serialize_search_result(query: str, documents: list[dict[str, Any]]) -> str:
    if not documents:
        return json.dumps(
            {
                "found": False,
                "message": f"未检索到与“{query}”相关的知识库内容。",
                "documents": [],
            },
            ensure_ascii=False,
        )
    return json.dumps(
        {"found": True, "message": "检索成功", "documents": documents},
        ensure_ascii=False,
    )


@tool
async def search_knowledge_base(query: str) -> str:
    """检索电商政策知识库并返回最多三条高相关文档。

    如果一次搜索不够，你可以拆解问题、改写关键词并多次调用我。
    每次查询应聚焦一个明确的信息点；不要编造工具未返回的内容。
    """
    try:
        documents = await rag_service.search(query)
        return _serialize_search_result(query, documents)
    except Exception:
        logger.exception("知识库工具检索异常，按未命中降级")
        return _serialize_search_result(query, [])
=======
        result = await db.execute(select(ShipmentRecord).where(ShipmentRecord.order_id == order_id))
        shipment = result.scalar_one_or_none()
        if not shipment:
            return f"未找到订单 {order_id} 的物流信息。"
        return f"订单 {order_id} 由 {shipment.carrier} 承运，运单号 {shipment.tracking_no}，当前位置: {shipment.current_location}，状态: {shipment.status}"
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
