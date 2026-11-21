import pytest

from customer_service_agent.api.main import build_initial_state, sse
from customer_service_agent.pipeline.graph import route_decision


@pytest.mark.parametrize(
    ("primary_intent", "expected_node"),
    [
        ("order_query", "tool"),
        ("complaint", "escalation"),
        ("general", "summary"),
        ("summary", "summary"),
        ("product_inquiry", "knowledge"),
    ],
)
def test_router_decision_is_unchanged(primary_intent, expected_node):
    assert route_decision({"primary_intent": primary_intent}) == expected_node


def test_initial_state_keeps_existing_chat_state_contract():
    state = build_initial_state("测试问题")

    assert set(state) == {
        "messages",
        "user_message",
        "intents",
        "primary_intent",
        "pending_intents",
        "loop_count",
        "retrieved_docs",
        "tool_results",
        "knowledge_answer",
        "escalation_ticket",
        "final_response",
        "thought_chain",
    }


def test_sse_keeps_existing_wire_format():
    assert sse({"type": "token", "content": "你好"}) == (
        'data: {"type": "token", "content": "你好"}\n\n'
    )
