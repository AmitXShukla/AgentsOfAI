"""The desk, built with the OpenAI Agents SDK. The model is still the one on your laptop."""
from agents import Agent, OpenAIChatCompletionsModel, RunConfig, Runner, function_tool, set_tracing_disabled
from openai import AsyncOpenAI

set_tracing_disabled(True)              # if not, it wants to send a record of each run to OpenAI


# Small models make mistakes with tools. These two settings tell the model what was wrong, and the run goes on.
GO_ON = RunConfig(tool_not_found_behavior="return_error_to_model")


def explain(context, error):
    return f"Error: {error}"


def run(shop, message, address):
    client = AsyncOpenAI(base_url=address, api_key="none", max_retries=0)
    tool = lambda function, **more: function_tool(function, failure_error_function=explain, **more)
    agent = Agent(
        name="Desk",
        instructions=shop.rules,
        model=OpenAIChatCompletionsModel("small", client),
        tools=[tool(shop.search_guide), tool(shop.look_up_order), tool(shop.refund, needs_approval=True), tool(shop.reply),
               tool(shop.hand_over)],
    )
    result = Runner.run_sync(agent, message, max_turns=shop.limit, run_config=GO_ON)
    while result.interruptions:                                     # it waits for the owner
        state = result.to_state()
        for call in result.interruptions:
            if shop.allow(call.arguments):
                state.approve(call)
            else:
                state.reject(call, rejection_message=shop.no)
        result = Runner.run_sync(agent, state, max_turns=shop.limit, run_config=GO_ON)
