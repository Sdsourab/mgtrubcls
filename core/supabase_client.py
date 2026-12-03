"""
core/supabase_client.py

Serverless-safe Supabase client for supabase-py v2.x.
- No module-level singletons (avoids stale state across warm Lambda reuse)
- Reads credentials from environment variables at call time
- No credentials are stored in source control
- get_supabase_with_token() updated for supabase-py v2 API
"""

import os
from supabase import create_client, Client

def _get_credentials():
    """Read Supabase credentials fresh from environment (serverless-safe)."""
    url = (os.environ.get("SUPABASE_URL") or "").strip()
    anon_key = (os.environ.get("SUPABASE_ANON_KEY") or "").strip()
    svc_key = (os.environ.get("SUPABASE_SERVICE_KEY") or "").strip()

    missing = [
        name for name, value in (
            ("SUPABASE_URL", url),
            ("SUPABASE_ANON_KEY", anon_key),
            ("SUPABASE_SERVICE_KEY", svc_key),
        )
        if not value
    ]
    if missing:
        raise RuntimeError("Missing Supabase environment variable(s): " + ", ".join(missing))
    return url, anon_key, svc_key


def get_supabase() -> Client:
    """Returns a Supabase anon client (respects RLS)."""
    url, anon_key, _ = _get_credentials()
    return create_client(url, anon_key)


def get_supabase_admin() -> Client:
    """Returns a Supabase service-role client (bypasses RLS). Admin use only."""
    url, _, svc_key = _get_credentials()
    return create_client(url, svc_key)


def get_supabase_with_token(token: str) -> Client:
    """
    Returns a Supabase client authenticated with a user JWT token.
    Updated for supabase-py v2.x — uses postgrest.auth() which is the
    correct way to pass a Bearer token to PostgREST queries in v2.
    """
    url, anon_key, _ = _get_credentials()
    client = create_client(url, anon_key)
    # In supabase-py v2, set the auth header on the postgrest sub-client directly
    client.postgrest.auth(token)
    return client