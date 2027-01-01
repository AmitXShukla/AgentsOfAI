"""The desk, built with LangChain and LangGraph."""
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command


def run(shop, message, address):
    agent = create_agent(
        ChatOpenAI(model="small", base_url=address, api_key="none", max_retries=0),
        tools=[shop.search_guide, shop.look_up_order, shop.refund, shop.reply, shop.hand_over],
        system_prompt=shop.rules,
        middleware=[HumanInTheLoopMiddleware({"refund": True}), ModelCallLimitMiddleware(run_limit=shop.limit)],
        checkpointer=InMemorySaver(),
    )
    place = {"configurable": {"thread_id": "1"}, "max_concurrency": 1}
    result = agent.invoke({"messages": [{"role": "user", "content": message}]}, place)
    while stops := result.get("__interrupt__"):                     # it waits for the owner
        answers = [{"type": "approve"} if shop.allow(call["args"]) else {"type": "reject", "message": shop.no}
                   for call in stops[0].value["action_requests"]]
        result = agent.invoke(Command(resume={"decisions": answers}), place)
