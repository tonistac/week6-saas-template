from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from backend.app.agent.run_agent import run_capstone_agent
from backend.app.auth.supabase_client import get_current_user, get_supabase_admin
from backend.app.billing.stripe_client import (
    construct_webhook_event,
    create_checkout_session,
)
from backend.app.config import Settings, get_settings
from backend.app.models import AgentQueryRequest, AgentQueryResponse, CheckoutResponse

app = FastAPI(title="Week 6 SaaS Template API")

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_url, "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Monthly limit of {limit} queries reached. Upgrade to Pro for more.",
        )
    return query_count


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "service": "week6-saas-template"}


@app.get("/api/auth/callback")
async def auth_callback() -> dict:
    return {
        "ok": True,
        "message": "Supabase client-side auth callback reached the API.",
    }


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


@app.post("/api/billing/create-checkout-session", response_model=CheckoutResponse)
async def checkout(
    user: dict = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> CheckoutResponse:
    url = create_checkout_session(
        settings=settings,
        user_id=user["id"],
        email=user.get("email"),
    )

    return CheckoutResponse(url=url)


@app.post("/api/billing/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(default=None, alias="stripe-signature"),
    settings: Settings = Depends(get_settings),
    supabase=Depends(get_supabase_admin),
) -> dict:
    payload = await request.body()
    event = construct_webhook_event(settings, payload, stripe_signature)

    if event["type"] in {"checkout.session.completed", "customer.subscription.updated"}:
        data = event["data"]["object"]
        user_id = data.get("client_reference_id") or data.get("metadata", {}).get("user_id")
        if user_id:
            supabase.table("user_profiles").upsert(
                {
                    "id": user_id,
                    "subscription_tier": "pro",
                    "stripe_customer_id": data.get("customer"),
                    "stripe_subscription_id": data.get("subscription"),
                }
            ).execute()

    return {"received": True}
