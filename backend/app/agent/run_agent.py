import logging
from dataclasses import dataclass

import anthropic

from backend.app.agent.tools import TOOL_DEFINITIONS, execute_tool

log = logging.getLogger(__name__)

MAX_ITERATIONS = 10
SYSTEM = (
    "You are a research assistant specialising in agentic AI patterns. "
    "Search the knowledge base first, then the web if needed. "
    "Be concise, cite sources, and reason step by step."
)


@dataclass
class AgentResult:
    answer: str
    sources: list[str]
    model: str


def _text(content: list) -> str:
    return " ".join(b.text for b in content if hasattr(b, "text")).strip()


async def run_capstone_agent(prompt: str, user_id: str, model: str) -> AgentResult:
    client = anthropic.Anthropic(timeout=60.0)
    messages = [{"role": "user", "content": prompt}]
    sources: list[str] = []
    response = None

    for iteration in range(MAX_ITERATIONS):
        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=SYSTEM,
            tools=TOOL_DEFINITIONS,
            messages=messages,
        )

        log.info(
            "iter=%d stop=%s in=%d out=%d",
            iteration + 1,
            response.stop_reason,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            break

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            result = execute_tool(block.name, block.input)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result,
            })
            if block.name == "pinecone_search":
                sources.append(f"pinecone:{block.input.get('query', '')}")
            elif block.name in ("web_search", "web_fetch") and "web" not in sources:
                sources.append("web")

        messages.append({"role": "user", "content": tool_results})
    else:
        log.warning("max_iterations=%d reached for user=%s", MAX_ITERATIONS, user_id)

    if response is None:
        return AgentResult(answer="ERROR: No response from model.", sources=[], model=model)

    answer = _text(response.content)
    if not answer:
        answer = "Agent reached max iterations without a final answer."

    return AgentResult(
        answer=answer,
        sources=sources if sources else ["agentic-handbook"],
        model=model,
    )
