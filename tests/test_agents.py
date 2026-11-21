import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from customer_service_agent.agents import knowledge_agent as knowledge_module
from customer_service_agent.agents.knowledge_agent import (
    KNOWLEDGE_SYSTEM_PROMPT,
    NO_KNOWLEDGE_RESPONSE,
    KnowledgeAgent,
)
from customer_service_agent.agents import tool_agent as tool_module
from customer_service_agent.agents.tool_agent import ToolAgent


def make_state(message: str) -> dict:
    return {
        "messages": [HumanMessage(content=message)],
        "user_message": message,
        "intents": [],
        "primary_intent": None,
        "pending_intents": [],
        "loop_count": 0,
        "retrieved_docs": [],
        "tool_results": [],
        "knowledge_answer": None,
        "escalation_ticket": None,
        "final_response": None,
        "thought_chain": [],
    }


class FakeAgent:
    def __init__(self, messages):
        self.messages = messages
        self.input_state = None
        self.config = None

    async def ainvoke(self, state, config):
        self.input_state = state
        self.config = config
        return {"messages": [*state["messages"], *self.messages]}


def test_knowledge_agent_uses_create_agent(monkeypatch):
    captured = {}
    fake_llm = object()

    def fake_create_agent(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(knowledge_module, "get_llm", lambda: fake_llm)
    monkeypatch.setattr(knowledge_module, "create_agent", fake_create_agent)

    KnowledgeAgent()

    assert captured["model"] is fake_llm
    assert captured["tools"] == [knowledge_module.search_knowledge_base]
    assert captured["system_prompt"] == KNOWLEDGE_SYSTEM_PROMPT


async def test_knowledge_agent_collects_documents_and_uses_recursion_limit():
    payload = {
        "found": True,
        "documents": [
            {
                "id": "doc-1",
                "title": "退货规则",
                "content": "签收七天内可申请退货。",
                "category": "退换货政策",
                "rerank_score": 0.9,
            }
        ],
    }
    fake_agent = FakeAgent(
        [
            ToolMessage(
                content=json.dumps(payload, ensure_ascii=False),
                tool_call_id="call-1",
                name="search_knowledge_base",
            ),
            AIMessage(content="签收后七天内可以申请退货。"),
        ]
    )
    agent = object.__new__(KnowledgeAgent)
    agent.llm = None
    agent.agent = fake_agent

    result = await agent(make_state("怎么退货"))

    assert fake_agent.config == {"recursion_limit": 5}
    assert result["retrieved_docs"][0]["id"] == "doc-1"
    assert result["knowledge_answer"] == "签收后七天内可以申请退货。"
    assert "escalation_ticket" not in result


async def test_knowledge_agent_creates_ticket_when_no_documents():
    fake_agent = FakeAgent(
        [
            ToolMessage(
                content=json.dumps(
                    {"found": False, "message": "未检索到", "documents": []},
                    ensure_ascii=False,
                ),
                tool_call_id="call-1",
                name="search_knowledge_base",
            ),
            AIMessage(content="这是模型编造的内容"),
        ]
    )
    agent = object.__new__(KnowledgeAgent)
    agent.llm = None
    agent.agent = fake_agent

    result = await agent(make_state("支持哪些付款方式"))

    assert result["knowledge_answer"] == NO_KNOWLEDGE_RESPONSE
    assert result["retrieved_docs"] == []
    assert result["escalation_ticket"]["category"] == "知识库未命中"
    assert result["escalation_ticket"]["ticket_id"].startswith("TK-")


def test_tool_agent_uses_create_agent(monkeypatch):
    captured = {}
    fake_llm = object()

    def fake_create_agent(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(tool_module, "get_llm", lambda: fake_llm)
    monkeypatch.setattr(tool_module, "create_agent", fake_create_agent)

    ToolAgent()

    assert captured["model"] is fake_llm
    assert captured["tools"] == [tool_module.query_order_status, tool_module.query_shipment_info]


async def test_tool_agent_returns_tool_message_and_uses_recursion_limit():
    fake_agent = FakeAgent(
        [
            ToolMessage(
                content="订单号: ORD-001, 状态: 已发货",
                tool_call_id="call-1",
                name="query_order_status",
            ),
            AIMessage(content="订单 ORD-001 已发货。"),
        ]
    )
    agent = object.__new__(ToolAgent)
    agent.llm = None
    agent.agent = fake_agent

    result = await agent(make_state("查一下 ORD-001"))

    assert fake_agent.config == {"recursion_limit": 5}
    assert result["tool_results"] == ["订单号: ORD-001, 状态: 已发货"]


async def test_tool_agent_preserves_missing_order_response():
    fake_agent = FakeAgent([AIMessage(content="请提供完整订单号。")])
    agent = object.__new__(ToolAgent)
    agent.llm = None
    agent.agent = fake_agent

    result = await agent(make_state("查一下订单"))

    assert result["tool_results"] == ["请提供完整订单号。"]
