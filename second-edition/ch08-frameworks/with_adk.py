"""The desk, built with Google's Agent Development Kit (ADK). The model is still the one on your laptop."""
from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.adk.tools import FunctionTool
from google.genai import types

ASKS = "adk_request_confirmation"       # with this name, ADK tells us that it waits


def run(shop, message, address):
    agent = LlmAgent(
        name="desk",
        model=LiteLlm("openai/small", api_base=address, api_key="none", num_retries=0),
        instruction=lambda context: shop.rules,
        tools=[shop.search_guide, shop.look_up_order, FunctionTool(shop.refund, require_confirmation=True), shop.reply, shop.hand_over],
    )
    runner = InMemoryRunner(agent, app_name="desk")
    session = runner.session_service.create_session_sync(app_name="desk", user_id="owner")
    parts = [types.Part(text=message)]
    while parts:
        waiting = []
        for event in runner.run(user_id="owner", session_id=session.id, new_message=types.Content(role="user", parts=parts),
                                run_config=RunConfig(max_llm_calls=shop.limit)):
            waiting += [call for call in event.get_function_calls() if call.name == ASKS]
        parts = []
        for call in waiting:                                        # it waits for the owner
            yes = shop.allow(call.args["originalFunctionCall"]["args"])
            parts.append(types.Part(function_response=types.FunctionResponse(id=call.id, name=ASKS, response={"confirmed": yes})))
