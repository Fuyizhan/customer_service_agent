<<<<<<< HEAD
# src/customer_service_agent/agents/knowledge_agent.py
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from customer_service_agent.agents.llm_utils import get_llm
from customer_service_agent.agents.tools import search_knowledge_base
from customer_service_agent.pipeline.state import ChatState

KNOWLEDGE_SYSTEM_PROMPT = """你是一个严谨的电商知识库问答专家。你可以自主使用知识库检索工具。

【检索要求】
1. 回答前必须调用 search_knowledge_base。若一次搜索不够，可以拆解问题、改写关键词并多次调用工具。
2. 工具结果中的 documents 是你唯一可用的事实来源，绝对不允许编造不存在的信息。
3. 如果所有工具结果都显示 found=false 或“未检索到”，必须只回复：
   “抱歉，我暂时没有查询到相关政策，建议您转接人工客服处理。”
4. 回答要简洁专业，控制在 200 字以内。
5. 不要向用户展示工具 JSON、内部推理过程或未采用的搜索结果。

【输出格式】
只输出最终给用户看的中文回答，不要 JSON，不要 Markdown。"""

NO_KNOWLEDGE_RESPONSE = "抱歉，我暂时没有查询到相关政策，建议您转接人工客服处理。"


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


def _collect_search_documents(messages: list[Any]) -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue
        if message.name not in (None, search_knowledge_base.name):
            continue

        try:
            payload = json.loads(_content_to_text(message.content))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not payload.get("found"):
            continue

        for document in payload.get("documents", []):
            if not isinstance(document, dict):
                continue
            doc_id = str(document.get("id") or "")
            if not doc_id or doc_id in seen_ids:
                continue
            seen_ids.add(doc_id)
            documents.append(document)

    return documents


def _build_knowledge_escalation_ticket(user_message: str) -> dict[str, Any]:
    summary = " ".join(user_message.split())[:20] or "知识库未命中，需要人工协助"
    return {
        "ticket_id": f"TK-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "summary": summary,
        "category": "知识库未命中",
        "urgency": "medium",
        "suggested_action": "请人工客服核实用户问题并补充相关知识库内容",
    }


class KnowledgeAgent:
    def __init__(self) -> None:
        self.llm = get_llm()
        self.agent = create_agent(
            model=self.llm,
            tools=[search_knowledge_base],
            system_prompt=KNOWLEDGE_SYSTEM_PROMPT,
        )

    async def __call__(self, state: ChatState) -> dict:
        print("-> [Knowledge Agent] 正在自主检索知识库...")

        history = list(state.get("messages", [])[-10:])
        user_message = state["user_message"]
        if not history or not isinstance(history[-1], HumanMessage):
            history.append(HumanMessage(content=user_message))

        result = await self.agent.ainvoke(
            {"messages": history},
            config={"recursion_limit": 5},
        )
        agent_messages = list(result.get("messages", []))
        retrieved_docs = _collect_search_documents(agent_messages)

        thought_chain = state.get("thought_chain", []) + [
            {"agent": "knowledge", "output": f"自主检索命中 {len(retrieved_docs)} 条文档"}
        ]

        if not retrieved_docs:
            ticket = _build_knowledge_escalation_ticket(user_message)
            print(f"   ⚠️ 知识库未命中，已生成转人工工单 {ticket['ticket_id']}")
            return {
                "retrieved_docs": [],
                "knowledge_answer": NO_KNOWLEDGE_RESPONSE,
                "escalation_ticket": ticket,
                "thought_chain": thought_chain + [
                    {"agent": "knowledge", "output": "知识库未命中，已转人工"}
                ],
            }

        final_text = ""
        for message in reversed(agent_messages):
            if isinstance(message, AIMessage):
                final_text = _content_to_text(message.content).strip()
                break
        if not final_text:
            final_text = "\n".join(
                document.get("content", "") for document in retrieved_docs
            ).strip()

        print(f"   ✅ 知识库回答生成完毕，命中 {len(retrieved_docs)} 条")
        return {
            "retrieved_docs": retrieved_docs,
            "knowledge_answer": final_text,
            "thought_chain": thought_chain,
        }
=======
from langchain_core.messages import SystemMessage, HumanMessage
from customer_service_agent.agents.llm_utils import get_llm
from customer_service_agent.pipeline.state import ChatState
from customer_service_agent.agents.llm_utils import get_llm, structured_llm_call
from customer_service_agent.agents.schemas import KnowledgeResponse
from customer_service_agent.agents.rag_service import rag_service

KNOWLEDGE_SYSTEM_PROMPT = """你是一个严谨的电商知识库问答专家。你的任务是根据【参考资料】回答用户的问题。

【重要要求】
1. 必须完全基于【参考资料】中的内容进行回答，绝对不允许编造参考资料中没有的信息。
2. 如果【参考资料】为空，或者资料不足以回答问题，请务必输出这句标准话术：“抱歉，我暂时没有查询到相关政策，建议您转接人工客服处理。”
3. 回答要简洁专业，控制在 200 字以内。
【输出格式】
只返回JSON，有且仅有一个字段 answer，不要额外文字、不要markdown、不要```包裹。
示例：{"answer":"这里是回答内容"}"""

class KnowledgeAgent:
    def __init__(self):
        self.llm = get_llm()

    async def __call__(self, state: ChatState) -> dict:
        print("-> [Knowledge Agent] 正在检索知识库...")
        
        # 1. 模拟检索
        user_query = state["user_message"]
        # 调用向量检索函数
        retrieved_docs = await rag_service.query_similar_docs(query=user_query, limit=3)
        
        # 2. 组装消息
        context = "\n".join(retrieved_docs)
        messages = [SystemMessage(content=KNOWLEDGE_SYSTEM_PROMPT)]
        history_messages = state.get("messages", [])
        messages.extend(history_messages[-10:])

        messages.append(HumanMessage(content=f"用户问题：{state['user_message']}\n\n【参考资料】\n{context}"))

        # 3. 使用带重试和强校验的结构化调用
        result = await structured_llm_call(self.llm, messages, KnowledgeResponse)
        
        # 这里 result 是 KnowledgeResponse 对象，使用 .answer 获取文本
        print(f"   ✅ 知识库回答生成完毕")
        
        return {
            "retrieved_docs": retrieved_docs,
            "knowledge_answer": result.answer, 
            "thought_chain": state.get("thought_chain", []) + [{"agent": "knowledge", "output": "已生成知识库解答"}]
        }
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
