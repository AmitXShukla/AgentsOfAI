"""The desk, built with Pydantic AI."""
from openai import AsyncOpenAI
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, Tool, ToolDenied, UsageLimits
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.providers.ollama import OllamaProvider


def run(shop, message, address):
    client = AsyncOpenAI(base_url=address, api_key="none", max_retries=0)
    agent = Agent(
        OllamaModel("small", provider=OllamaProvider(openai_client=client)),
        instructions=shop.rules,
        tools=[shop.search_guide, shop.look_up_order, Tool(shop.refund, requires_approval=True), shop.reply, shop.hand_over],
        output_type=[str, DeferredToolRequests],
    )
    limits = UsageLimits(request_limit=shop.limit)
    result = agent.run_sync(message, usage_limits=limits)
    while isinstance(result.output, DeferredToolRequests):          # it waits for the owner
        answers = DeferredToolResults()
        for call in result.output.approvals:
            answers.approvals[call.tool_call_id] = shop.allow(call.args) or ToolDenied(shop.no)
        result = agent.run_sync(message_history=result.all_messages(), deferred_tool_results=answers, usage_limits=limits)
