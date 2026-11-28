"""Supabase authentication and shared-store helpers.

The app remains usable as a local demo when Supabase is not configured.  On a
hosted deployment, set SUPABASE_URL and SUPABASE_ANON_KEY as Streamlit secrets
or environment variables; data and identity then come from Supabase.
"""

from __future__ import annotations

import os
from typing import Any

import streamlit as st


def _setting(name: str) -> str:
    value = os.getenv(name, "")
    if value:
        return value
    try:
        section = st.secrets.get("supabase", {})
        return str(section.get(name.lower(), ""))
    except Exception:
        return ""


def is_configured() -> bool:
    return bool(_setting("SUPABASE_URL") and _setting("SUPABASE_ANON_KEY"))


def _client():
    if not is_configured():
        raise RuntimeError("Supabase is not configured.")
    try:
        from supabase import create_client
    except ImportError as exc:
        raise RuntimeError("Install the project dependencies before enabling Supabase.") from exc

    client = create_client(_setting("SUPABASE_URL"), _setting("SUPABASE_ANON_KEY"))
    tokens = st.session_state.get("supabase_tokens")
    if tokens:
        client.auth.set_session(tokens["access_token"], tokens["refresh_token"])
    return client


def _remember_session(session: Any) -> None:
    st.session_state["supabase_tokens"] = {
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
    }


def sign_up(email: str, password: str, display_name: str) -> tuple[bool, str]:
    response = _client().auth.sign_up(
        {
            "email": email,
            "password": password,
            "options": {"data": {"display_name": display_name}},
        }
    )
    if response.session:
        _remember_session(response.session)
        ensure_profile(display_name)
        return True, "Account created. You are signed in."
    return True, "Account created. Check your email to confirm it, then sign in."


def sign_in(email: str, password: str) -> tuple[bool, str]:
    response = _client().auth.sign_in_with_password({"email": email, "password": password})
    _remember_session(response.session)
    user = current_user()
    ensure_profile(str(user.user_metadata.get("display_name") or user.email.split("@", 1)[0]))
    return True, "Signed in."


def sign_out() -> None:
    try:
        _client().auth.sign_out()
    finally:
        st.session_state.pop("supabase_tokens", None)
        st.session_state.pop("supabase_profile", None)


def current_user() -> Any | None:
    if not is_configured() or not st.session_state.get("supabase_tokens"):
        return None
    try:
        return _client().auth.get_user().user
    except Exception:
        st.session_state.pop("supabase_tokens", None)
        return None


def ensure_profile(display_name: str | None = None) -> dict[str, Any] | None:
    user = current_user()
    if user is None:
        return None
    client = _client()
    name = (display_name or user.user_metadata.get("display_name") or user.email.split("@", 1)[0]).strip()
    client.table("profiles").upsert(
        {"id": user.id, "email": user.email, "display_name": name}, on_conflict="id"
    ).execute()
    response = client.table("profiles").select("id,email,display_name").eq("id", user.id).single().execute()
    st.session_state["supabase_profile"] = response.data
    return response.data


def current_profile() -> dict[str, Any] | None:
    user = current_user()
    if user is None:
        return None
    return ensure_profile()


def is_admin() -> bool:
    if not is_configured() or current_user() is None:
        return False
    response = _client().rpc("is_admin").execute()
    return bool(response.data)


def load_shared_store() -> dict[str, list[dict[str, Any]]]:
    client = _client()
    state = client.table("app_state").select("payload").eq("id", "default").single().execute().data
    entries = client.table("team_entries").select("*").order("created_at").execute().data
    return {"tournaments": state.get("payload", {}).get("tournaments", []), "teams": entries}


def save_tournaments(tournaments: list[dict[str, Any]]) -> None:
    _client().table("app_state").update({"payload": {"tournaments": tournaments}}).eq("id", "default").execute()


def submit_team(entry: dict[str, Any]) -> None:
    user = current_user()
    profile = current_profile()
    if user is None or profile is None:
        raise RuntimeError("Sign in before creating a team.")
    payload = {
        "id": entry["id"],
        "tournament_id": entry["tournament_id"],
        "user_id": user.id,
        "owner": profile["display_name"],
        "team_name": entry["team_name"],
        "players": entry["players"],
        "captain": entry["captain"],
        "vice_captain": entry["vice_captain"],
        "created_at": entry["created_at"],
    }
    _client().table("team_entries").insert(payload).execute()


def seed_entries(entries: list[dict[str, Any]]) -> None:
    """Import the prior local demo entries as entries owned by the first admin."""
    user = current_user()
    if user is None:
        raise RuntimeError("Sign in before importing demo data.")
    rows = [{**entry, "user_id": user.id} for entry in entries]
    if rows:
        _client().table("team_entries").insert(rows).execute()
