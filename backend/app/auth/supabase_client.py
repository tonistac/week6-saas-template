from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, status
from supabase import Client, create_client

from backend.app.config import Settings, get_settings


def get_supabase_admin(settings: Settings = Depends(get_settings)) -> Client:
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supabase service role key is not configured.",
        )

    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    return authorization.removeprefix("Bearer ").strip()


async def get_current_user(
    authorization: Annotated[Optional[str], Header()] = None,
    supabase: Client = Depends(get_supabase_admin),
) -> dict:
    token = _extract_bearer_token(authorization)

    try:
        response = supabase.auth.get_user(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Supabase session.",
        ) from exc

    user = getattr(response, "user", None)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Supabase session.",
        )

    return {
        "id": user.id,
        "email": user.email,
    }
