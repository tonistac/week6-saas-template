# Week 6 SaaS Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the Week 6 SaaS template into a working product — fix env config, port the Week 5 RAG agent, enforce monthly query limits, and connect the dashboard to live Supabase data.

**Architecture:** FastAPI backend runs a Claude+Pinecone RAG agent with a tool loop; query limit is enforced server-side by counting rows in `user_queries`; the React dashboard fetches usage and history directly from Supabase via the JS client using RLS.

**Tech Stack:** Python 3.11+, FastAPI, anthropic SDK, pinecone-client, openai (ada-002 embeddings), React 18, TypeScript, Supabase JS v2, Tailwind CSS, pytest

---

## File Map

| File | Action | Purpose |
|------|--------|---------|
| `.env` | Modify | Fix `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` placeholders |
| `requirements.txt` | Modify | Add `anthropic`, `pinecone`, `openai`, `pytest` |
| `backend/app/agent/tools.py` | **Create** | Pinecone search tool definition + executor |
| `backend/app/agent/run_agent.py` | Modify | Replace stub with real Claude agent loop |
| `backend/app/main.py` | Modify | Add profile upsert + query limit enforcement |
| `frontend/src/App.tsx` | Modify | Wire real usage count + query history in sidebar |
| `tests/test_agent_tools.py` | **Create** | Unit tests for tool dispatcher |
| `tests/test_run_agent.py` | **Create** | Unit tests for agent result shape |
| `tests/test_limit.py` | **Create** | Unit tests for limit enforcement helper |

---

## Task 1: Fix environment config and add Python dependencies

**Files:**
- Modify: `.env`
- Modify: `requirements.txt`

- [ ] **Step 1: Fix the two VITE placeholder values in `.env`**

  Open `.env` and replace these two lines:
  ```
  VITE_SUPABASE_URL=https://your-project.supabase.co
  VITE_SUPABASE_ANON_KEY=replace_me
  ```
  With:
  ```
  VITE_SUPABASE_URL=https://xhagogtobltvxuxmooca.supabase.co
  VITE_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InhoYWdvZ3RvYmx0dnh1eG1vb2NhIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODAyMTE5OTIsImV4cCI6MjA5NTc4Nzk5Mn0.FHLZhg6pn8eifTggm_zbPAUhvLLrLczyfvXh_bghDiY
  ```

- [ ] **Step 2: Add missing Python dependencies to `requirements.txt`**

  The current file ends at `pydantic-settings==2.7.1`. Append these lines:
  ```
  anthropic>=0.100.0
  pinecone>=7.3.0
  openai>=1.0.0
  pytest>=8.0.0
  ```

- [ ] **Step 3: Install the new dependencies**

  Run:
  ```bash
  pip install anthropic pinecone openai pytest
  ```
  Expected: all four packages install without errors.

- [ ] **Step 4: Commit**

  ```bash
  git add .env requirements.txt
  git commit -m "config: fix VITE supabase vars and add agent dependencies"
  ```

---

## Task 2: Create agent tools module

**Files:**
- Create: `backend/app/agent/tools.py`
- Create: `tests/test_agent_tools.py`

- [ ] **Step 1: Create `tests/` directory and write failing tests**

  Create `tests/__init__.py` (empty), then create `tests/test_agent_tools.py`:

  ```python
  from unittest.mock import patch


  def test_execute_tool_unknown_name_returns_error():
      from backend.app.agent.tools import execute_tool
      result = execute_tool("nonexistent", {})
      assert result.startswith("ERROR")


  def test_execute_tool_dispatches_pinecone_search():
      from backend.app.agent.tools import execute_tool
      with patch("backend.app.agent.tools.execute_pinecone_search", return_value="ok") as mock:
          result = execute_tool("pinecone_search", {"query": "agentic patterns"})
          mock.assert_called_once_with(query="agentic patterns")
          assert result == "ok"


  def test_tool_definitions_contains_pinecone_and_web():
      from backend.app.agent.tools import TOOL_DEFINITIONS
      names = [t.get("name") for t in TOOL_DEFINITIONS]
      assert "pinecone_search" in names
      assert "web_search" in names
      assert "web_fetch" in names
  ```

- [ ] **Step 2: Run tests to verify they fail**

  ```bash
  pytest tests/test_agent_tools.py -v
  ```
  Expected: `ModuleNotFoundError` or `ImportError` — `tools` module does not exist yet.

- [ ] **Step 3: Create `backend/app/agent/tools.py`**

  ```python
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
          return execute_pinecone_search(**tool_input)
      return f"ERROR: Unknown tool '{name}'"
  ```

- [ ] **Step 4: Run tests to verify they pass**

  ```bash
  pytest tests/test_agent_tools.py -v
  ```
  Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

  ```bash
  git add backend/app/agent/tools.py tests/__init__.py tests/test_agent_tools.py
  git commit -m "feat: add pinecone search tool for RAG agent"
  ```

---

## Task 3: Rewrite `run_agent.py` with real Claude agent loop

**Files:**
- Modify: `backend/app/agent/run_agent.py`
- Create: `tests/test_run_agent.py`

- [ ] **Step 1: Write failing tests**

  Create `tests/test_run_agent.py`:

  ```python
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
  ```

- [ ] **Step 2: Run tests to verify they fail**

  ```bash
  pytest tests/test_run_agent.py -v
  ```
  Expected: FAIL — the current stub returns a hardcoded answer and the tests won't match the expected structure.

- [ ] **Step 3: Rewrite `backend/app/agent/run_agent.py`**

  ```python
  import logging
  from dataclasses import dataclass, field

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
  ```

- [ ] **Step 4: Run tests to verify they pass**

  ```bash
  pytest tests/test_run_agent.py -v
  ```
  Expected: both tests PASS.

- [ ] **Step 5: Commit**

  ```bash
  git add backend/app/agent/run_agent.py tests/test_run_agent.py
  git commit -m "feat: port week5 RAG agent into week6 run_agent"
  ```

---

## Task 4: Add query limit enforcement to the API

**Files:**
- Modify: `backend/app/main.py`
- Create: `tests/test_limit.py`

- [ ] **Step 1: Write failing tests**

  Create `tests/test_limit.py`:

  ```python
  import pytest
  from unittest.mock import MagicMock
  from fastapi import HTTPException


  def _mock_supabase(count: int):
      mock = MagicMock()
      (mock.table.return_value
           .select.return_value
           .eq.return_value
           .gte.return_value
           .execute.return_value.count) = count
      return mock


  def test_limit_raises_429_when_at_limit():
      from backend.app.main import _check_query_limit
      from backend.app.config import Settings

      supabase = _mock_supabase(count=10)
      settings = Settings(monthly_free_query_limit=10)

      with pytest.raises(HTTPException) as exc:
          _check_query_limit(supabase, "u1", "free", settings, "2026-05-01T00:00:00+00:00")

      assert exc.value.status_code == 429


  def test_limit_passes_under_limit():
      from backend.app.main import _check_query_limit
      from backend.app.config import Settings

      supabase = _mock_supabase(count=5)
      settings = Settings(monthly_free_query_limit=10)

      count = _check_query_limit(supabase, "u1", "free", settings, "2026-05-01T00:00:00+00:00")
      assert count == 5


  def test_limit_pro_tier_uses_pro_limit():
      from backend.app.main import _check_query_limit
      from backend.app.config import Settings

      supabase = _mock_supabase(count=10)
      settings = Settings(monthly_free_query_limit=10, monthly_pro_query_limit=500)

      count = _check_query_limit(supabase, "u1", "pro", settings, "2026-05-01T00:00:00+00:00")
      assert count == 10
  ```

- [ ] **Step 2: Run tests to verify they fail**

  ```bash
  pytest tests/test_limit.py -v
  ```
  Expected: `ImportError` — `_check_query_limit` does not exist yet.

- [ ] **Step 3: Add the helper function and wire it into `main.py`**

  Add the import at the top of `backend/app/main.py` (after existing imports):

  ```python
  from datetime import datetime, timezone
  from fastapi import status
  ```

  Add this function before the route definitions (after the `app.add_middleware` block):

  ```python
  def _check_query_limit(
      supabase, user_id: str, tier: str, settings: Settings, month_start: str
  ) -> int:
      count_resp = (
          supabase.table("user_queries")
          .select("id", count="exact")
          .eq("user_id", user_id)
          .gte("created_at", month_start)
          .execute()
      )
      query_count = count_resp.count or 0
      limit = (
          settings.monthly_pro_query_limit
          if tier == "pro"
          else settings.monthly_free_query_limit
      )
      if query_count >= limit:
          from fastapi import HTTPException
          raise HTTPException(
              status_code=status.HTTP_429_TOO_MANY_REQUESTS,
              detail=f"Monthly limit of {limit} queries reached. Upgrade to Pro for more.",
          )
      return query_count
  ```

  Replace the body of the `query_agent` route with the limit-enforcing version:

  ```python
  @app.post("/api/agent/query", response_model=AgentQueryResponse)
  async def query_agent(
      body: AgentQueryRequest,
      user: dict = Depends(get_current_user),
      settings: Settings = Depends(get_settings),
      supabase=Depends(get_supabase_admin),
  ) -> AgentQueryResponse:
      # Ensure user profile row exists (INSERT ON CONFLICT DO NOTHING)
      supabase.table("user_profiles").upsert(
          {"id": user["id"]}, ignore_duplicates=True
      ).execute()

      # Read tier and enforce monthly limit
      profile_resp = (
          supabase.table("user_profiles")
          .select("subscription_tier")
          .eq("id", user["id"])
          .single()
          .execute()
      )
      tier = (profile_resp.data or {}).get("subscription_tier", "free")

      now = datetime.now(timezone.utc)
      month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
      _check_query_limit(supabase, user["id"], tier, settings, month_start)

      result = await run_capstone_agent(
          prompt=body.prompt,
          user_id=user["id"],
          model=settings.agent_model,
      )

      supabase.table("user_queries").insert(
          {
              "user_id": user["id"],
              "prompt": body.prompt,
              "answer": result.answer,
              "model": result.model,
          }
      ).execute()

      return AgentQueryResponse(
          answer=result.answer,
          sources=result.sources,
          model=result.model,
      )
  ```

  Also add the missing `status` import — update the existing FastAPI import line:

  ```python
  from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
  ```

- [ ] **Step 4: Run tests to verify they pass**

  ```bash
  pytest tests/test_limit.py -v
  ```
  Expected: all 3 tests PASS.

- [ ] **Step 5: Run all tests to check nothing is broken**

  ```bash
  pytest tests/ -v
  ```
  Expected: all tests PASS.

- [ ] **Step 6: Commit**

  ```bash
  git add backend/app/main.py tests/test_limit.py
  git commit -m "feat: enforce monthly query limits and auto-create user profiles"
  ```

---

## Task 5: Wire the dashboard sidebar with real Supabase data

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Add the `useQueryStats` hook to `App.tsx`**

  After the existing `useSession` hook (around line 36), add:

  ```tsx
  type QueryRow = { prompt: string; answer: string | null; created_at: string };
  type QueryStats = { count: number; limit: number; queries: QueryRow[] };

  function useQueryStats(session: Session | null): QueryStats {
    const [stats, setStats] = useState<QueryStats>({ count: 0, limit: 10, queries: [] });

    useEffect(() => {
      if (!session) return;

      const monthStart = new Date();
      monthStart.setDate(1);
      monthStart.setHours(0, 0, 0, 0);

      async function load() {
        const [countRes, historyRes] = await Promise.all([
          supabase
            .from("user_queries")
            .select("id", { count: "exact", head: true })
            .gte("created_at", monthStart.toISOString()),
          supabase
            .from("user_queries")
            .select("prompt, answer, created_at")
            .order("created_at", { ascending: false })
            .limit(5),
        ]);
        setStats({
          count: countRes.count ?? 0,
          limit: 10,
          queries: historyRes.data ?? [],
        });
      }

      load();
    }, [session]);

    return stats;
  }
  ```

- [ ] **Step 2: Use the hook in the `Dashboard` component**

  In the `Dashboard` function signature (around line 172), add the hook call after the existing hooks:

  ```tsx
  const stats = useQueryStats(session);
  ```

  The full updated `Dashboard` function starts:
  ```tsx
  function Dashboard() {
    const { session, loading } = useSession();
    const [prompt, setPrompt] = useState("");
    const [response, setResponse] = useState<AgentResponse | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const stats = useQueryStats(session);
    // ... rest unchanged
  ```

- [ ] **Step 3: Replace the Usage placeholder in the sidebar**

  Find and replace the Usage `<div>` in the `<aside>` (around line 272):

  Old:
  ```tsx
  <div className="border border-zinc-300 bg-white p-5">
    <h2 className="font-semibold">Usage</h2>
    <p className="mt-2 text-sm leading-6 text-zinc-600">
      Free tier starts at 10 agent queries per month. Students wire this
      to Supabase during the billing exercise.
    </p>
  </div>
  ```

  New:
  ```tsx
  <div className="border border-zinc-300 bg-white p-5">
    <h2 className="font-semibold">Usage</h2>
    <div className="mt-3">
      <div className="flex items-center justify-between text-sm">
        <span className="text-zinc-500">This month</span>
        <span className="font-semibold">{stats.count} / {stats.limit}</span>
      </div>
      <div className="mt-2 h-2 w-full rounded-full bg-zinc-100">
        <div
          className="h-2 rounded-full bg-zinc-950 transition-all"
          style={{ width: `${Math.min((stats.count / stats.limit) * 100, 100)}%` }}
        />
      </div>
      {stats.count >= stats.limit && (
        <p className="mt-2 text-xs text-red-600">Limit reached — upgrade to Pro.</p>
      )}
    </div>
  </div>
  ```

- [ ] **Step 4: Replace the Recent queries placeholder**

  Find and replace the Recent queries `<div>` (around line 279):

  Old:
  ```tsx
  <div className="border border-zinc-300 bg-white p-5">
    <h2 className="font-semibold">Recent queries</h2>
    <p className="mt-2 text-sm leading-6 text-zinc-600">
      Query history is inserted by the API. Students can replace this
      placeholder with a real list after Supabase is connected.
    </p>
  </div>
  ```

  New:
  ```tsx
  <div className="border border-zinc-300 bg-white p-5">
    <h2 className="font-semibold">Recent queries</h2>
    {stats.queries.length === 0 ? (
      <p className="mt-2 text-sm text-zinc-400">No queries yet.</p>
    ) : (
      <ul className="mt-3 grid gap-3">
        {stats.queries.map((q) => (
          <li key={q.created_at} className="border-b border-zinc-100 pb-3 last:border-0 last:pb-0">
            <p className="text-sm font-medium text-zinc-800 line-clamp-2">{q.prompt}</p>
            {q.answer && (
              <p className="mt-1 text-xs text-zinc-400 line-clamp-2">{q.answer}</p>
            )}
          </li>
        ))}
      </ul>
    )}
  </div>
  ```

- [ ] **Step 5: Also refresh stats after a successful agent query**

  In the `runQuery` function (around line 184), after `setResponse(result)` add a stat refresh:

  ```tsx
  async function runQuery(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      const result = await apiPost<AgentResponse>("/api/agent/query", { prompt });
      setResponse(result);
      // Refresh sidebar stats after a successful query
      const monthStart = new Date();
      monthStart.setDate(1);
      monthStart.setHours(0, 0, 0, 0);
      const [countRes, historyRes] = await Promise.all([
        supabase
          .from("user_queries")
          .select("id", { count: "exact", head: true })
          .gte("created_at", monthStart.toISOString()),
        supabase
          .from("user_queries")
          .select("prompt, answer, created_at")
          .order("created_at", { ascending: false })
          .limit(5),
      ]);
      setStats({
        count: countRes.count ?? 0,
        limit: stats.limit,
        queries: historyRes.data ?? [],
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent query failed.");
    } finally {
      setBusy(false);
    }
  }
  ```

  To make `setStats` available, promote `stats` state to be owned by Dashboard rather than the hook. Replace `const stats = useQueryStats(session)` with:

  ```tsx
  const [stats, setStats] = useState<QueryStats>({ count: 0, limit: 10, queries: [] });

  // Load stats on session change
  useEffect(() => {
    if (!session) return;
    const monthStart = new Date();
    monthStart.setDate(1);
    monthStart.setHours(0, 0, 0, 0);
    Promise.all([
      supabase
        .from("user_queries")
        .select("id", { count: "exact", head: true })
        .gte("created_at", monthStart.toISOString()),
      supabase
        .from("user_queries")
        .select("prompt, answer, created_at")
        .order("created_at", { ascending: false })
        .limit(5),
    ]).then(([countRes, historyRes]) => {
      setStats({
        count: countRes.count ?? 0,
        limit: 10,
        queries: historyRes.data ?? [],
      });
    });
  }, [session]);
  ```

  And remove the `useQueryStats` hook definition (no longer needed).

- [ ] **Step 6: Commit**

  ```bash
  git add frontend/src/App.tsx
  git commit -m "feat: wire dashboard usage counter and query history from Supabase"
  ```

---

## Self-Review Checklist

- [x] **Spec coverage**: `.env` fix ✓, agent port ✓, dependencies ✓, limit enforcement ✓, dashboard sidebar ✓
- [x] **No placeholders**: all code blocks are complete
- [x] **Type consistency**: `AgentResult` defined in Task 3 used by `main.py` in Task 4; `QueryStats` type defined before use in Task 5
- [x] **Import coverage**: `datetime`, `timezone`, `status` added to `main.py` in Task 4 Step 3
- [x] **`useQueryStats` hook**: removed in favour of inline state in Task 5 Step 5 to allow `setStats` in `runQuery` — no dangling reference

---

## Quick Start (local dev after all tasks complete)

```bash
# Terminal 1 — backend
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend && npm install && npm run dev
```

Open `http://localhost:5173`. Sign up with email, run a query, watch the sidebar update.
