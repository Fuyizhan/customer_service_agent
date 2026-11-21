# src/customer_service_agent/agents/tool_agent.py
from __future__ import annotations

from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from customer_service_agent.agents.llm_utils import get_llm
from customer_service_agent.agents.tools import query_order_status, query_shipment_info
from customer_service_agent.pipeline.state import ChatState

TOOL_SYSTEM_PROMPT = """你是一个电商订单查询助手。请根据用户的提问，提取正确的参数并调用工具。

【重要要求】
1. 如果用户没有提供订单号（如 ORD-001），请先查看历史对话中是否提到过订单号。如果历史对话中也没有，请绝对不要瞎猜，直接告知用户需要提供订单号。
2. 如果用户提供了订单号（或通过历史对话找到了），必须原样提取，不要修改大小写或符号。
3. 只允许调用给出的 query_order_status 和 query_shipment_info 工具，禁止编造不存在的工具、参数或查询结果。
4. 参数严格按照工具定义传递，订单号必须完整原样传入，不要截断、改写。
5. 工具执行后，根据工具结果生成简洁、明确的中文回答；如果工具没有返回数据，不得猜测订单状态或物流信息。
6. 不要向用户展示内部推理过程、工具调用参数或原始工具 JSON。
"""

MISSING_ORDER_MESSAGE = "未能在对话中识别出有效的订单号，请提示用户提供订单号。"

TOOL_NAMES = {query_order_status.name, query_shipment_info.name}


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content or "")


class ToolAgent:
    def __init__(self) -> None:
        self.llm = get_llm()
        self.agent = create_agent(
            model=self.llm,
            tools=[query_order_status, query_shipment_info],
            system_prompt=TOOL_SYSTEM_PROMPT,
        )

    async def __call__(self, state: ChatState) -> dict:
        print("-> [Tool Agent] 正在查询订单/物流...")

        history = list(state.get("messages", [])[-10:])
        user_message = state["user_message"]
        if not history or not isinstance(history[-1], HumanMessage):
            history.append(HumanMessage(content=user_message))

        result = await self.agent.ainvoke(
            {"messages": history},
            config={"recursion_limit": 5},
        )
        agent_messages = list(result.get("messages", []))

        tool_results = [
            _content_to_text(message.content)
            for message in agent_messages
            if isinstance(message, ToolMessage) and message.name in TOOL_NAMES
        ]

        final_text = ""
        for message in reversed(agent_messages):
            if isinstance(message, AIMessage):
                final_text = _content_to_text(message.content).strip()
                break

        if not tool_results:
            # 没有执行工具时，模型通常会要求用户补充订单号；保留该回答供 Summary 使用。
            tool_results = [final_text or MISSING_ORDER_MESSAGE]

        print(f"   ✅ 工具执行结果: {tool_results}")
        return {
            "tool_results": tool_results,
            "thought_chain": state.get("thought_chain", []) + [
                {
                    "agent": "tool",
                    "output": f"执行 {len(tool_results)} 条工具结果",
                }
            ],
        }
