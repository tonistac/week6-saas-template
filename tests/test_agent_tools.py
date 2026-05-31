from unittest.mock import patch


def test_execute_tool_unknown_name_returns_error():
    from backend.app.agent.tools import execute_tool
    result = execute_tool("nonexistent", {})
    assert result.startswith("ERROR")


def test_execute_tool_dispatches_pinecone_search():
    from backend.app.agent.tools import execute_tool
    with patch("backend.app.agent.tools.execute_pinecone_search", return_value="ok") as mock:
        result = execute_tool("pinecone_search", {"query": "agentic patterns"})
        mock.assert_called_once_with(query="agentic patterns", top_k=5)
        assert result == "ok"


def test_tool_definitions_contains_pinecone_and_web():
    from backend.app.agent.tools import TOOL_DEFINITIONS
    names = [t.get("name") for t in TOOL_DEFINITIONS]
    assert "pinecone_search" in names
    assert "web_search" in names
    assert "web_fetch" in names
