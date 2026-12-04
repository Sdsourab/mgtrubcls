"""Authenticated user/role helpers for UniSync management APIs."""

from flask import jsonify, request

from core.supabase_client import get_supabase, get_supabase_admin


def _bearer_token() -> str:
    value = (request.headers.get("Authorization") or "").strip()
    if not value.lower().startswith("bearer "):
        return ""
    return value[7:].strip()


def require_profile(allowed_roles=None):
    """Verify the Supabase access token and return the matching profile.

    Returns:
        (profile, None) on success
        (None, (json_response, status)) on failure
    """
    token = _bearer_token()
    if not token:
        return None, (jsonify({"error": "Authentication required"}), 401)

    try:
        client = get_supabase()
        auth_user = client.auth.get_user(token)
        user = getattr(auth_user, "user", None)
        user_id = getattr(user, "id", None)
        if not user_id:
            return None, (jsonify({"error": "Invalid or expired session"}), 401)
    except Exception:
        return None, (jsonify({"error": "Invalid or expired session"}), 401)

    try:
        sb = get_supabase_admin()
        row = (
            sb.table("profiles")
            .select("*")
            .eq("id", user_id)
            .single()
            .execute()
        )
        profile = row.data or {}
    except Exception:
        return None, (jsonify({"error": "Profile not found"}), 403)

    role = profile.get("role") or "student"
    if allowed_roles and role not in allowed_roles:
        return None, (
            jsonify({"error": "You do not have permission for this action"}),
            403,
        )

    profile["_auth_user_id"] = user_id
    profile["_access_token"] = token

    if role == "teacher":
        teacher_profile = {}
        try:
            tp = (
                sb.table("teacher_profiles")
                .select("teacher_code, degree, designation, bio")
                .eq("user_id", user_id)
                .single()
                .execute()
            )
            teacher_profile = tp.data or {}
        except Exception:
            teacher_profile = {}

        # Backward-compatible fallback: older teacher accounts may not have
        # a teacher_profiles row yet. Resolve the verified faculty code from
        # the canonical teacher mapping using the signed-in user's full name.
        if not (teacher_profile.get("teacher_code") or "").strip():
            try:
                mapped = (
                    sb.table("mappings")
                    .select("code, full_name, type")
                    .eq("type", "teacher")
                    .eq("full_name", profile.get("full_name") or "")
                    .limit(1)
                    .execute()
                    .data
                    or []
                )
                if mapped:
                    teacher_profile["teacher_code"] = mapped[0].get("code") or ""
            except Exception:
                pass

        profile["_teacher_profile"] = teacher_profile

    return profile, None


def is_admin(profile: dict) -> bool:
    return bool(profile and profile.get("role") == "admin")


def current_teacher_code(profile: dict) -> str:
    if not profile:
        return ""
    tp = profile.get("_teacher_profile") or {}
    return (tp.get("teacher_code") or "").strip().upper()
