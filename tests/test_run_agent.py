import asyncio
from unittest.mock import MagicMock, patch


def _make_text_block(text: str):
    block = MagicMock()
    block.type = "text"
    block.text = text
    return block


def _make_mock_response(text: str, stop_reason: str = "end_turn"):
    resp = MagicMock()
    resp.stop_reason = stop_reason
    resp.content = [_make_text_block(text)]
    resp.usage.input_tokens = 100
    resp.usage.output_tokens = 50
    return resp


def test_run_capstone_agent_returns_agent_result():
    from backend.app.agent.run_agent import AgentResult, run_capstone_agent

    mock_response = _make_mock_response("Here is your answer.")

    with patch("backend.app.agent.run_agent.anthropic.Anthropic") as MockClient:
        MockClient.return_value.messages.create.return_value = mock_response
        result = asyncio.run(
            run_capstone_agent("What is an agent?", "user-abc", "claude-sonnet-4-6")
        )

    assert isinstance(result, AgentResult)
    assert result.answer == "Here is your answer."
    assert result.model == "claude-sonnet-4-6"
    assert isinstance(result.sources, list)


def test_run_capstone_agent_sources_include_web_when_web_tool_used():
    from backend.app.agent.run_agent import run_capstone_agent

    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "web_search"
    tool_block.id = "tu_001"
    tool_block.input = {"query": "agentic patterns"}

    tool_response = MagicMock()
    tool_response.stop_reason = "tool_use"
    tool_response.content = [tool_block]
    tool_response.usage.input_tokens = 80
    tool_response.usage.output_tokens = 20

    final_response = _make_mock_response("Summary from web.")

    with patch("backend.app.agent.run_agent.anthropic.Anthropic") as MockClient:
        MockClient.return_value.messages.create.side_effect = [tool_response, final_response]
        result = asyncio.run(
            run_capstone_agent("Summarise agentic patterns", "user-abc", "claude-sonnet-4-6")
        )

    assert "web" in result.sources
