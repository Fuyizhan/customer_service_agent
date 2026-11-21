# src/customer_service_agent/api/main.py
import asyncio
import json
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage

from customer_service_agent.agents.rag_service import rag_service
from customer_service_agent.api.schemas import ChatRequest
from customer_service_agent.config import settings
from customer_service_agent.db import session
from customer_service_agent.db.seed_data import seed_db
from customer_service_agent.db.session import create_tables_and_extension, init_db_engine
from customer_service_agent.pipeline.graph import agent_graph


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_engine(settings.DATABASE_URL)
    await create_tables_and_extension()
    await seed_db()

    # 首次部署会下载模型；后台预热避免阻塞 API 可用性。
    warmup_task = asyncio.create_task(rag_service.warm_up_reranker())
    try:
        yield
    finally:
        if not warmup_task.done():
            warmup_task.cancel()
            with suppress(asyncio.CancelledError):
                await warmup_task
        if session.engine:
            await session.engine.dispose()


app = FastAPI(lifespan=lifespan, title="智能客服Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def sse(data: dict) -> str:
    """统一 SSE 序列化，保留中文。"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_initial_state(message: str) -> dict:
    """两个接口共用，避免字段漂移。"""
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


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    config = {"configurable": {"thread_id": req.thread_id}}

    async def event_generator():
        try:
            async for event in agent_graph.astream_events(
                build_initial_state(req.message),
                config=config,
                version="v2",
            ):
                kind = event["event"]

                # 节点开始：只暴露外层客服图的节点名。
                if kind == "on_chain_start" and event.get("name") in (
                    "router",
                    "tool",
                    "knowledge",
                    "escalation",
                    "summary",
                ):
                    yield sse(
                        {
                            "type": "status",
                            "content": f'正在执行: {event["name"]}...',
                        }
                    )

                # 只有 Summary 的带 tag 流会发送给前端，内部 Agent 不泄漏 token。
                elif kind == "on_chat_model_stream":
                    tags = event.get("tags") or []
                    if "summary_stream" in tags:
                        content = event["data"]["chunk"].content
                        if content:
                            yield sse({"type": "token", "content": content})

            yield sse({"type": "done"})

        except asyncio.CancelledError:
            raise
        except Exception as e:
            yield sse({"type": "error", "content": str(e)})
            yield sse({"type": "done"})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/chat/history")
async def get_history(thread_id: str):
    """读取某个会话的历史消息。"""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = await agent_graph.aget_state(config)
    except Exception:
        return {"messages": []}

    if not snapshot or not snapshot.values:
        return {"messages": []}

    raw_messages = snapshot.values.get("messages", [])
    result = []
    for msg in raw_messages:
        if isinstance(msg, HumanMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            result.append({"role": "assistant", "content": msg.content})

    return {"messages": result}
