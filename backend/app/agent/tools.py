import logging
import os
from typing import Any

from openai import OpenAI
from pinecone import Pinecone

log = logging.getLogger(__name__)

TOOL_DEFINITIONS: list[dict] = [
    {
        "type": "web_search_20250305",
        "name": "web_search",
    },
    {
        "type": "web_fetch_20260309",
        "name": "web_fetch",
    },
    {
        "name": "pinecone_search",
        "description": "Search the agentic handbook knowledge base for relevant context.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural-language search query.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return.",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
]


def _pinecone_index():
    pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
    return pc.Index(os.environ["PINECONE_INDEX"])


def _embed_query(text: str) -> list[float]:
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.embeddings.create(model="text-embedding-ada-002", input=text)
    return response.data[0].embedding


def execute_pinecone_search(query: str, top_k: int = 5) -> str:
    try:
        if not query or not query.strip():
            return "ERROR: Query cannot be empty."
        vector = _embed_query(query)
        results = _pinecone_index().query(
            namespace="__default__",
            vector=vector,
            top_k=top_k,
            include_metadata=True,
        )
        matches = results.get("matches", [])
        if not matches:
            return "No relevant documents found."
        lines = []
        for i, m in enumerate(matches, 1):
            meta = m.get("metadata", {})
            text = meta.get("text") or meta.get("_node_content") or str(meta)
            lines.append(f"[{i}] (score={m['score']:.3f}) {text[:500]}")
        return "\n\n".join(lines)
    except Exception as exc:
        log.exception("pinecone_search failed")
        return f"ERROR: {exc}"


def execute_tool(name: str, tool_input: dict[str, Any]) -> str:
    if name == "pinecone_search":
        return execute_pinecone_search(
            query=tool_input["query"],
            top_k=tool_input.get("top_k", 5),
        )
    return f"ERROR: Unknown tool '{name}'"
