# src/customer_service_agent/api/main.py
<<<<<<< HEAD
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
=======
import json
import asyncio
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
from contextlib import asynccontextmanager
from langchain_core.messages import HumanMessage, AIMessage
from customer_service_agent.api.schemas import ChatRequest, ChatResponse
from customer_service_agent.pipeline.graph import agent_graph
from customer_service_agent.config import settings
from customer_service_agent.db import session
from customer_service_agent.db.session import init_db_engine, create_tables_and_extension
from customer_service_agent.db.seed_data import seed_db
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_engine(settings.DATABASE_URL)
    await create_tables_and_extension()
    await seed_db()
<<<<<<< HEAD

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
=======
    yield
    if session.engine:
        await session.engine.dispose()
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9


app = FastAPI(lifespan=lifespan, title="智能客服Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def sse(data: dict) -> str:
<<<<<<< HEAD
    """统一 SSE 序列化，保留中文。"""
=======
    """统一 SSE 序列化，保留中文"""
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_initial_state(message: str) -> dict:
<<<<<<< HEAD
    """两个接口共用，避免字段漂移。"""
=======
    """两个接口共用，避免字段漂移"""
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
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

<<<<<<< HEAD
=======
'''
@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    config = {"configurable": {"thread_id": req.thread_id}}
    result = await agent_graph.ainvoke(build_initial_state(req.message), config=config)
    return ChatResponse(
        reply=result.get("final_response", ""),
        intent=result.get("primary_intent") or "",
        thought_chain=result.get("thought_chain", []),
    )

'''

>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9

@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    config = {"configurable": {"thread_id": req.thread_id}}

    async def event_generator():
<<<<<<< HEAD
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
=======
        seen_event_ids = set()   # 记录已经处理过的 LLM 调用链
        try:
            async for event in agent_graph.astream_events(
                build_initial_state(req.message), config=config, version="v2"
            ):
                kind = event["event"]
                node = (event.get("metadata") or {}).get("langgraph_node")

                # 节点开始：用 event["name"]（节点注册名）判断最准
                if kind == "on_chain_start" and event.get("name") in (
                    "router", "tool", "knowledge", "escalation", "summary"
                ):
                    yield sse({"type": "status", "content": f'正在执行: {event["name"]}...'})

                # 模型吐字：用 metadata.langgraph_node 判断（此时 name 是模型名）
                elif kind == "on_chat_model_stream" :
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
                    tags = event.get("tags") or []
                    if "summary_stream" in tags:
                        content = event["data"]["chunk"].content
                        if content:
                            yield sse({"type": "token", "content": content})

            yield sse({"type": "done"})

        except asyncio.CancelledError:
<<<<<<< HEAD
=======
            # 客户端主动断开，正常退出
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
            raise
        except Exception as e:
            yield sse({"type": "error", "content": str(e)})
            yield sse({"type": "done"})

    return StreamingResponse(event_generator(), media_type="text/event-stream")

<<<<<<< HEAD

@app.get("/api/chat/history")
async def get_history(thread_id: str):
    """读取某个会话的历史消息。"""
=======
@app.get("/api/chat/history")
async def get_history(thread_id: str):
    """读取某个会话的历史消息"""
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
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
<<<<<<< HEAD
=======
        # 只返回用户和 AI 的对话，忽略 ToolMessage 等内部消息
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
        if isinstance(msg, HumanMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            result.append({"role": "assistant", "content": msg.content})

<<<<<<< HEAD
    return {"messages": result}
=======
    return {"messages": result}
>>>>>>> 3a3eb50a4d2bb3ca76974e09ec5dacb7750b0ea9
