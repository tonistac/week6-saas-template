from __future__ import annotations

from typing import Optional

import stripe
from fastapi import HTTPException, status

from backend.app.config import Settings


def configure_stripe(settings: Settings) -> None:
    if settings.stripe_secret_key:
        stripe.api_key = settings.stripe_secret_key


def create_checkout_session(settings: Settings, user_id: str, email: Optional[str]) -> str:
    configure_stripe(settings)

    if not settings.stripe_secret_key or not settings.stripe_pro_price_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stripe secret key or Pro price ID is not configured.",
        )

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer_email=email,
        client_reference_id=user_id,
        line_items=[{"price": settings.stripe_pro_price_id, "quantity": 1}],
        success_url=f"{settings.app_url}/dashboard?checkout=success",
        cancel_url=f"{settings.app_url}/dashboard?checkout=cancelled",
        metadata={"user_id": user_id},
    )

    if not session.url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stripe did not return a checkout URL.",
        )

    return session.url


def construct_webhook_event(settings: Settings, payload: bytes, signature: Optional[str]):
    configure_stripe(settings)

    if not settings.stripe_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stripe webhook secret is not configured.",
        )

    try:
        return stripe.Webhook.construct_event(
            payload=payload,
            sig_header=signature,
            secret=settings.stripe_webhook_secret,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid Stripe payload.") from exc
    except stripe.SignatureVerificationError as exc:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature.") from exc
