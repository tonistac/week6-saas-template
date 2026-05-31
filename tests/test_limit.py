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
