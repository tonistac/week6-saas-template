# Week 6 SaaS Build — Design Spec
Date: 2026-05-31

## Overview
Wire up the Week 6 SaaS template into a working product: fix environment config, port the Week 5 RAG agent, enforce query limits, and connect the frontend dashboard to live Supabase data.

## Scope

### 1. Environment Fix
- Set `VITE_SUPABASE_URL=https://xhagogtobltvxuxmooca.supabase.co`
- Set `VITE_SUPABASE_ANON_KEY` to the real anon key (already present as `SUPABASE_ANON_KEY`)

### 2. Agent Integration (`backend/app/agent/run_agent.py`)
Port Week 5 agent logic:
- Claude `claude-sonnet-4-6` with tool loop (max 10 iterations)
- Tools: `pinecone_search` (OpenAI ada-002 embeddings → Pinecone `agentic-handbook` index), `web_search`, `web_fetch`
- Drop `save_to_memory` tool — Week 6 API handles persistence in `user_queries`
- Stateless per query (no session history loaded)
- Returns `AgentResult(answer, sources, model)`
- Sources: list of Pinecone match metadata or `["web"]` if only web tools used

### 3. Dependencies (`requirements.txt`)
Add: `anthropic>=0.100.0`, `pinecone>=7.3.0`, `openai>=1.0.0`

### 4. Query Limit Enforcement (`backend/app/main.py`)
In `/api/agent/query`:
- Upsert `user_profiles` row before querying (ensures profile exists)
- Count rows in `user_queries` for user where `created_at >= first day of current month`
- Read tier from `user_profiles.subscription_tier`
- If count >= limit (free: 10, pro: 500): return HTTP 429 with detail message
- Proceed to agent only if under limit

### 5. Dashboard Sidebar (`frontend/src/App.tsx`)
Replace placeholder sidebar boxes with live data fetched from Supabase JS client:
- **Usage box**: count `user_queries` rows this month, show `X / LIMIT queries used`
- **Recent queries box**: last 5 rows from `user_queries`, show prompt + truncated answer

## Architecture
- Agent is stateless per call — no cross-request memory
- `user_queries` is the single source of truth for history and usage counting
- Supabase RLS ensures users only see their own data in the frontend fetch
- Backend uses service role key for limit enforcement (bypasses RLS to count accurately)

## Out of Scope
- Stripe configuration (keys not yet filled in)
- Google OAuth (Supabase project config required)
- Vercel deployment
