from agents import Agent, OpenAIProvider, RunConfig, Runner
from openai import AsyncOpenAI

from app.agent.instructions import farmer_assistant_instructions, memory_reviewer_instructions
from app.agent.memory_tools import (
    FarmerAgentContext,
    diagnose_leaf,
    manage_memory,
    search_conversation_history,
    search_my_documents,
    web_extract,
    web_search,
)
from app.core.config import settings
from app.services.memory_store import MemorySnapshot


class AgentUnavailableError(Exception):
    pass


def _api_key() -> str:
    key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
    if not key:
        raise AgentUnavailableError("Chat is not configured yet. Set OPENAI_API_KEY in .env.")
    return key


def ensure_agent_configured() -> None:
    _api_key()


async def run_farmer_agent(
    *,
    input_text: str,
    snapshot: MemorySnapshot,
    language: str,
    context: FarmerAgentContext,
) -> str:
    key = _api_key()
    agent = Agent[FarmerAgentContext](
        name="Farmer Assistant",
        instructions=farmer_assistant_instructions(snapshot, language),
        model=settings.openai_chat_model,
        tools=[
            manage_memory,
            search_conversation_history,
            search_my_documents,
            diagnose_leaf,
            web_search,
            web_extract,
        ],
    )
    async with AsyncOpenAI(api_key=key) as client:
        result = await Runner.run(
            agent,
            input=input_text,
            context=context,
            run_config=RunConfig(
                model=settings.openai_chat_model,
                model_provider=OpenAIProvider(openai_client=client, use_responses=True),
                tracing_disabled=True,
                workflow_name="farmer-assistant-chat",
            ),
            max_turns=8,
        )
    return str(result.final_output)


async def review_memory(
    *,
    transcript: str,
    snapshot: MemorySnapshot,
    context: FarmerAgentContext,
) -> None:
    key = _api_key()
    reviewer = Agent[FarmerAgentContext](
        name="Farm Memory Reviewer",
        instructions=memory_reviewer_instructions(snapshot),
        model=settings.memory_review_model,
        tools=[manage_memory],
    )
    async with AsyncOpenAI(api_key=key) as client:
        await Runner.run(
            reviewer,
            input=transcript,
            context=context,
            run_config=RunConfig(
                model=settings.memory_review_model,
                model_provider=OpenAIProvider(openai_client=client, use_responses=True),
                tracing_disabled=True,
                workflow_name="farmer-assistant-memory-review",
            ),
            max_turns=4,
        )
