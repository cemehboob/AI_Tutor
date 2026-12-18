"""Full Supabase Auth + PostgreSQL Repository (Per-User JWT, RLS Enforced).

Implements the same repository interface as LocalSQLiteRepository so all domain
services work identically against Supabase in production and SQLite in offline tests.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from config import AppSettings
from database.repository import AuthSession, AuthorizationError, DuplicateSubmissionError, RepositoryError
from database.supabase_client import create_anon_supabase_client, create_user_supabase_client

# Short-lived in-process PKCE code_verifier store (TTL 30 min) so password-reset links
# opened in a new browser tab on Streamlit Cloud can complete exchange_code_for_session.
_PKCE_VERIFIERS: list[tuple[float, str]] = []
_PKCE_TTL_SECONDS = 1800


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SupabaseRepository:
    """Supabase Auth + PostgreSQL repository using per-user JWT clients (RLS enforced)."""

    def __init__(self, settings: AppSettings, access_token: str = ""):
        self.settings = settings
        self._access_token = access_token
        self._cached_client: Any = None

    def set_access_token(self, access_token: str) -> None:
        if access_token != self._access_token:
            self._access_token = access_token
            self._cached_client = None

    def _client(self) -> Any:
        if not self._access_token:
            raise AuthorizationError("Authenticated Supabase session token is required.")
        if self._cached_client is None:
            self._cached_client = create_user_supabase_client(self.settings, self._access_token)
        return self._cached_client

    # --- Auth ---
    def signup(self, email: str, password: str, display_name: str, preferred_language: str = "en") -> AuthSession:
        email_clean = email.strip().lower()
        if not email_clean or "@" not in email_clean:
            raise RepositoryError("Please enter a valid email address.")
        if len(password) < 8:
            raise RepositoryError("Password must be at least 8 characters long.")
        lang = "ur" if preferred_language == "ur" else "en"

        client = create_anon_supabase_client(self.settings)
        try:
            res = client.auth.sign_up(
                {
                    "email": email_clean,
                    "password": password,
                    "options": {
                        "data": {
                            "display_name": display_name.strip() or "Learner",
                            "preferred_language": lang,
                        }
                    },
                }
            )
        except Exception as exc:
            raise RepositoryError(f"Registration failed: {exc}") from exc

        if not res or not res.user:
            raise RepositoryError("Registration failed. Please check your details.")

        # Supabase returns an empty identities list when email already exists and confirmation is enabled
        identities = getattr(res.user, "identities", None)
        if identities is not None and len(identities) == 0:
            raise RepositoryError("An account with this email already exists. Please log in instead.")

        if not res.session:
            raise RepositoryError(
                "User created successfully! Please check your email inbox to confirm your address, then log in."
            )

        self._access_token = res.session.access_token
        self.log_app_audit(res.user.id, "user_signup", "auth", "allowed", {"email": email_clean})
        return AuthSession(
            user_id=res.user.id,
            email=res.user.email or email_clean,
            display_name=display_name.strip() or "Learner",
            role="student",
            access_token=res.session.access_token,
            refresh_token=res.session.refresh_token or "",
            preferred_language=lang,
            onboarding_completed=False,
        )

    def login(self, email: str, password: str) -> AuthSession:
        email_clean = email.strip().lower()
        client = create_anon_supabase_client(self.settings)
        try:
            res = client.auth.sign_in_with_password({"email": email_clean, "password": password})
        except Exception as exc:
            raise RepositoryError(f"Login failed: {exc}") from exc

        if not res or not res.user or not res.session:
            raise RepositoryError("Invalid email or password.")

        self._access_token = res.session.access_token
        c = self._client()
        prof_resp = c.table("profiles").select("*").eq("id", res.user.id).maybe_single().execute()
        prof = (prof_resp.data if prof_resp else None) or {}
        self.log_app_audit(res.user.id, "user_login", "auth", "allowed", {"role": prof.get("role") or "student"})

        return AuthSession(
            user_id=res.user.id,
            email=prof.get("email") or res.user.email or email_clean,
            display_name=prof.get("display_name") or "Learner",
            role=prof.get("role") or "student",
            access_token=res.session.access_token,
            refresh_token=res.session.refresh_token or "",
            preferred_language=prof.get("preferred_language") or "en",
            onboarding_completed=bool(prof.get("onboarding_completed", False)),
        )

    def _log_public_auth_event(self, action: str, resource: str, outcome: str, details: dict[str, Any]) -> None:
        """Record unauthenticated auth/reset events via SECURITY DEFINER RPC."""
        try:
            client = create_anon_supabase_client(self.settings)
            client.rpc(
                "log_auth_event",
                {"p_action": action, "p_resource": resource, "p_outcome": outcome, "p_details": details},
            ).execute()
        except Exception:
            pass

    def request_password_reset(self, email: str) -> str:
        email_clean = email.strip().lower()
        if not email_clean or "@" not in email_clean:
            raise RepositoryError("Please enter a valid email address.")
        client = create_anon_supabase_client(self.settings)
        try:
            client.auth.reset_password_for_email(email_clean)
            # Capture the generated PKCE code_verifier so a new tab clicking ?code=... can exchange it
            storage = getattr(client.auth, "_storage", None)
            storage_key = getattr(client.auth, "_storage_key", "")
            verifier = None
            if storage is not None and storage_key:
                verifier = storage.get_item(f"{storage_key}-code-verifier")
            if verifier:
                now = time.time()
                _PKCE_VERIFIERS[:] = [(ts, v) for ts, v in _PKCE_VERIFIERS if now - ts < _PKCE_TTL_SECONDS]
                _PKCE_VERIFIERS.append((now, str(verifier)))
            self._log_public_auth_event(
                "password_reset_requested",
                "auth_reset",
                "allowed",
                {"email": email_clean, "pkce_captured": bool(verifier)},
            )
        except Exception as exc:
            err_str = str(exc)
            self._log_public_auth_event(
                "password_reset_failed",
                "auth_reset",
                "error",
                {"email": email_clean, "error": err_str[:250]},
            )
            if "rate limit" in err_str.lower() or "429" in err_str or "over_email_send_rate_limit" in err_str.lower():
                raise RepositoryError(
                    "Supabase email rate limit reached (the built-in free sender allows ~2 emails/hour). "
                    "Please wait before trying again, or configure a free Custom SMTP provider in Supabase Auth settings."
                ) from exc
            raise RepositoryError(f"Could not send reset email: {err_str}") from exc
        return "If an account exists for that email, a password reset link has been sent."

    def complete_password_reset(
        self,
        new_password: str,
        auth_code: str | None = None,
        token_hash: str | None = None,
    ) -> str:
        if len(new_password) < 8:
            raise RepositoryError("Password must be at least 8 characters long.")

        client = create_anon_supabase_client(self.settings)
        session_established = False
        last_err: Exception | None = None

        if token_hash:
            try:
                res = client.auth.verify_otp({"token_hash": token_hash, "type": "recovery"})
                session_established = bool(res and res.session)
            except Exception as exc:
                last_err = exc
        elif auth_code:
            now = time.time()
            candidates = [v for ts, v in reversed(_PKCE_VERIFIERS) if now - ts < _PKCE_TTL_SECONDS]
            for verifier in candidates:
                try:
                    res = client.auth.exchange_code_for_session(
                        {"auth_code": auth_code, "code_verifier": verifier}
                    )
                    if res and res.session:
                        session_established = True
                        break
                except Exception as exc:
                    last_err = exc
            if not session_established:
                try:
                    res = client.auth.exchange_code_for_session({"auth_code": auth_code})
                    session_established = bool(res and res.session)
                except Exception as exc:
                    last_err = exc

        if not session_established:
            raise RepositoryError(
                "This password reset link is expired or was generated before the app restarted. "
                "Please request a fresh password reset link from the Reset Password tab."
                + (f" ({last_err})" if last_err else "")
            )

        try:
            client.auth.update_user({"password": new_password})
        except Exception as exc:
            self._log_public_auth_event("password_reset_failed", "auth_update_password", "error", {"error": str(exc)[:250]})
            raise RepositoryError(f"Could not update password: {exc}") from exc

        self._log_public_auth_event("password_reset_completed", "auth_update_password", "allowed", {})
        return "Your password has been updated successfully! You can now log in with your new password."

    # --- Profile & Onboarding ---
    def get_profile_bundle(self, actor_user_id: str, target_user_id: str) -> dict[str, Any]:
        if actor_user_id != target_user_id:
            raise AuthorizationError("Cross-user profile access is prohibited.")
        if not hasattr(self, "_req_profile_cache"):
            self._req_profile_cache: dict[str, dict[str, Any]] = {}
        if target_user_id in self._req_profile_cache:
            return self._req_profile_cache[target_user_id]
        c = self._client()
        p = (c.table("profiles").select("*").eq("id", target_user_id).maybe_single().execute().data) or {}
        sp = (c.table("student_profiles").select("*").eq("user_id", target_user_id).maybe_single().execute().data) or {}
        lp = (c.table("learning_preferences").select("*").eq("user_id", target_user_id).maybe_single().execute().data) or {}
        bundle = {
            "profile": p,
            "student_profile": sp,
            "preferences": {
                **lp,
                "subjects_of_interest": lp.get("subjects_of_interest") or [],
            },
        }
        self._req_profile_cache[target_user_id] = bundle
        return bundle

    def update_profile_and_onboarding(
        self, actor_user_id: str, target_user_id: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        if actor_user_id != target_user_id:
            raise AuthorizationError("Cannot modify another learner's profile.")
        if "role" in data:
            raise AuthorizationError("Role self-modification is strictly prohibited.")
        c = self._client()
        lang = "ur" if data.get("preferred_language") == "ur" else "en"
        mode = data.get("current_learning_mode", "ai_led")
        if mode not in ("student_led", "ai_led"):
            mode = "ai_led"

        c.table("profiles").update(
            {
                "display_name": data.get("display_name"),
                "preferred_language": lang,
                "onboarding_completed": True,
            }
        ).eq("id", target_user_id).execute()

        c.table("student_profiles").upsert(
            {
                "user_id": target_user_id,
                "age_range": data.get("age_range", "10-13"),
                "education_background": data.get("education_background", ""),
                "previous_schooling": data.get("previous_schooling", ""),
                "learning_goals": data.get("learning_goals", ""),
                "learning_challenges": data.get("learning_challenges", ""),
                "current_learning_mode": mode,
                "updated_at": _utc_now_iso(),
            }
        ).execute()

        c.table("learning_preferences").upsert(
            {
                "user_id": target_user_id,
                "preferred_language": lang,
                "subjects_of_interest": data.get("subjects_of_interest", ["math", "english", "urdu"]),
                "daily_study_minutes": int(data.get("daily_study_minutes", 30)),
                "study_days_per_week": int(data.get("study_days_per_week", 5)),
                "preferred_time_of_day": data.get("preferred_time_of_day", "afternoon"),
                "updated_at": _utc_now_iso(),
            }
        ).execute()
        return self.get_profile_bundle(actor_user_id, target_user_id)

    def update_learning_mode(self, actor_user_id: str, mode: str) -> None:
        if mode not in ("student_led", "ai_led"):
            raise ValueError("Invalid learning mode.")
        c = self._client()
        c.table("student_profiles").update(
            {"current_learning_mode": mode, "updated_at": _utc_now_iso()}
        ).eq("user_id", actor_user_id).execute()
        self.record_history(actor_user_id, None, None, "mode_switched", mode, {"new_mode": mode})

    # --- Learning Plans ---
    def save_learning_plan(
        self,
        actor_user_id: str,
        subject_id: str,
        status: str,
        rationale_en: str,
        rationale_ur: str,
        activities: list[dict[str, Any]],
        learner_note: str = "",
        plan_id: str | None = None,
    ) -> dict[str, Any]:
        c = self._client()
        now = _utc_now_iso()
        if plan_id:
            existing = c.table("learning_plans").select("*").eq("id", plan_id).maybe_single().execute().data
            if not existing or existing["user_id"] != actor_user_id:
                raise AuthorizationError("Cannot edit another learner's plan.")
            version = int(existing["active_version"]) + 1
            c.table("learning_plans").update(
                {"active_version": version, "status": status, "updated_at": now}
            ).eq("id", plan_id).eq("user_id", actor_user_id).execute()
            c.table("learning_plan_activities").delete().eq("plan_id", plan_id).eq("user_id", actor_user_id).execute()
        else:
            plan_id = str(uuid.uuid4())
            version = 1
            c.table("learning_plans").insert(
                {
                    "id": plan_id,
                    "user_id": actor_user_id,
                    "subject_id": subject_id,
                    "active_version": version,
                    "status": status,
                    "created_at": now,
                    "updated_at": now,
                }
            ).execute()

        c.table("learning_plan_versions").insert(
            {
                "id": str(uuid.uuid4()),
                "plan_id": plan_id,
                "user_id": actor_user_id,
                "version_number": version,
                "status": status,
                "rationale_en": rationale_en,
                "rationale_ur": rationale_ur,
                "plan_snapshot_json": activities,
                "learner_note": learner_note,
                "created_at": now,
            }
        ).execute()

        rows = [
            {
                "id": act.get("id") or str(uuid.uuid4()),
                "plan_id": plan_id,
                "user_id": actor_user_id,
                "topic_id": act["topic_id"],
                "activity_type": act.get("activity_type", "lesson"),
                "sequence_order": idx,
                "recommended_date": act.get("recommended_date"),
                "status": act.get("status", "pending"),
                "updated_at": now,
            }
            for idx, act in enumerate(activities, start=1)
        ]
        if rows:
            c.table("learning_plan_activities").insert(rows).execute()

        return self.get_learning_plan(actor_user_id, subject_id)  # type: ignore[return-value]

    def get_learning_plan(self, actor_user_id: str, subject_id: str) -> dict[str, Any] | None:
        c = self._client()
        plans = (
            c.table("learning_plans")
            .select("*")
            .eq("user_id", actor_user_id)
            .eq("subject_id", subject_id)
            .order("updated_at", desc=True)
            .limit(1)
            .execute()
            .data
        )
        if not plans:
            return None
        plan = plans[0]
        acts = (
            c.table("learning_plan_activities")
            .select("*")
            .eq("plan_id", plan["id"])
            .eq("user_id", actor_user_id)
            .order("sequence_order", desc=False)
            .execute()
            .data
        ) or []
        versions = (
            c.table("learning_plan_versions")
            .select("*")
            .eq("plan_id", plan["id"])
            .eq("user_id", actor_user_id)
            .order("version_number", desc=True)
            .execute()
            .data
        ) or []
        latest_v = versions[0] if versions else {}
        return {
            **plan,
            "rationale_en": latest_v.get("rationale_en", ""),
            "rationale_ur": latest_v.get("rationale_ur", ""),
            "learner_note": latest_v.get("learner_note", ""),
            "activities": acts,
            "versions": versions,
        }

    def list_user_plans(self, actor_user_id: str) -> list[dict[str, Any]]:
        c = self._client()
        rows = c.table("learning_plans").select("subject_id").eq("user_id", actor_user_id).execute().data or []
        seen: set[str] = set()
        plans = []
        for r in rows:
            sid = r["subject_id"]
            if sid not in seen:
                seen.add(sid)
                p = self.get_learning_plan(actor_user_id, sid)
                if p:
                    plans.append(p)
        return plans

    def update_plan_activity_status(self, actor_user_id: str, activity_id: str, status: str) -> None:
        if status not in ("pending", "in_progress", "completed", "skipped", "revised"):
            raise ValueError("Invalid activity status.")
        now = _utc_now_iso()
        payload: dict[str, Any] = {"status": status, "updated_at": now}
        if status == "completed":
            payload["completed_at"] = now
        c = self._client()
        c.table("learning_plan_activities").update(payload).eq("id", activity_id).eq("user_id", actor_user_id).execute()

    # --- Assessments & Scoring ---
    def save_assessment_attempt(
        self,
        actor_user_id: str,
        assessment_id: str,
        subject_id: str,
        topic_id: str | None,
        assessment_type: str,
        submission_token: str,
        curriculum_version: int,
        objective_earned: float,
        objective_possible: float,
        objective_percentage: float,
        subjective_count: int,
        answers: list[dict[str, Any]],
        summary: dict[str, Any],
    ) -> dict[str, Any]:
        c = self._client()
        attempt_id = str(uuid.uuid4())
        now = _utc_now_iso()
        try:
            c.table("student_assessments").insert(
                {
                    "id": attempt_id,
                    "user_id": actor_user_id,
                    "assessment_id": assessment_id,
                    "subject_id": subject_id,
                    "topic_id": topic_id,
                    "assessment_type": assessment_type,
                    "submission_token": submission_token,
                    "curriculum_version": curriculum_version,
                    "status": "scored",
                    "submitted_at": now,
                }
            ).execute()
        except Exception as exc:
            if "duplicate key" in str(exc).lower() or "23505" in str(exc):
                raise DuplicateSubmissionError("This assessment submission was already recorded.") from exc
            raise RepositoryError(f"Could not save assessment attempt: {exc}") from exc

        c.table("assessment_results").insert(
            {
                "id": str(uuid.uuid4()),
                "student_assessment_id": attempt_id,
                "user_id": actor_user_id,
                "objective_earned": objective_earned,
                "objective_possible": objective_possible,
                "objective_percentage": objective_percentage,
                "subjective_count": subjective_count,
                "summary_json": summary,
            }
        ).execute()

        if answers:
            ans_rows = [
                {
                    "id": str(uuid.uuid4()),
                    "student_assessment_id": attempt_id,
                    "user_id": actor_user_id,
                    "question_id": a["question_id"],
                    "topic_id": a["topic_id"],
                    "question_type": a["question_type"],
                    "submitted_answer": a.get("submitted_answer", ""),
                    "is_correct": a.get("is_correct"),
                    "objective_score": a.get("objective_score"),
                    "max_score": a.get("max_score", 1.0),
                    "advisory_feedback_json": a.get("advisory_feedback"),
                    "is_advisory_only": bool(a.get("is_advisory_only", False)),
                }
                for a in answers
            ]
            try:
                c.table("student_answers").insert(ans_rows).execute()
            except Exception:
                # Preserve assessment summary even if an adaptive bank question_id is not yet seeded in assessment_questions
                pass

        self.log_app_audit(
            actor_user_id,
            "assessment_submitted",
            assessment_id,
            "allowed",
            {"subject_id": subject_id, "type": assessment_type, "pct": objective_percentage},
        )
        return {"id": attempt_id, "submitted_at": now}

    def list_assessment_attempts(self, actor_user_id: str, target_user_id: str | None = None) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Cannot view another learner's assessment attempts.")
        c = self._client()
        attempts = (
            c.table("student_assessments")
            .select("*, assessment_results(*)")
            .eq("user_id", uid)
            .order("submitted_at", desc=True)
            .execute()
            .data
        ) or []
        results = []
        for a in attempts:
            res_obj = a.pop("assessment_results", None)
            if isinstance(res_obj, list):
                res_obj = res_obj[0] if res_obj else {}
            res_obj = res_obj or {}
            results.append(
                {
                    **a,
                    "objective_earned": float(res_obj.get("objective_earned", 0)),
                    "objective_possible": float(res_obj.get("objective_possible", 0)),
                    "objective_percentage": float(res_obj.get("objective_percentage", 0)),
                    "subjective_count": int(res_obj.get("subjective_count", 0)),
                    "summary": res_obj.get("summary_json", {}),
                }
            )
        return results

    # --- Mastery & Evidence ---
    def add_mastery_evidence(
        self,
        actor_user_id: str,
        topic_id: str,
        source_type: str,
        source_id: str | None,
        difficulty: str,
        score_ratio: float,
        weight: float = 1.0,
        notes: str = "",
    ) -> None:
        c = self._client()
        safe_source_id: str | None = None
        if source_id:
            try:
                safe_source_id = str(uuid.UUID(str(source_id)))
            except ValueError:
                safe_source_id = None
        c.table("mastery_evidence").insert(
            {
                "id": str(uuid.uuid4()),
                "user_id": actor_user_id,
                "topic_id": topic_id,
                "source_type": source_type,
                "source_id": safe_source_id,
                "difficulty": difficulty,
                "score_ratio": max(0.0, min(1.0, float(score_ratio))),
                "weight": float(weight),
                "notes": notes,
                "recorded_at": _utc_now_iso(),
            }
        ).execute()

    def list_mastery_evidence(self, actor_user_id: str, topic_id: str | None = None) -> list[dict[str, Any]]:
        c = self._client()
        q = c.table("mastery_evidence").select("*").eq("user_id", actor_user_id)
        if topic_id:
            q = q.eq("topic_id", topic_id)
        return q.order("recorded_at", desc=True).execute().data or []

    def upsert_topic_mastery(self, actor_user_id: str, record: dict[str, Any]) -> None:
        c = self._client()
        c.table("topic_mastery").upsert(
            {
                "user_id": actor_user_id,
                "subject_id": record["subject_id"],
                "topic_id": record["topic_id"],
                "status": record["status"],
                "mastery_score": record["mastery_score"],
                "attempts_count": record["attempts_count"],
                "correct_count": record["correct_count"],
                "total_questions": record["total_questions"],
                "consistency_score": record["consistency_score"],
                "last_studied_at": record.get("last_studied_at", _utc_now_iso()),
                "recommended_next_action": record.get("recommended_next_action", ""),
                "updated_at": _utc_now_iso(),
            },
            on_conflict="user_id,topic_id",
        ).execute()

    def list_topic_mastery(self, actor_user_id: str, target_user_id: str | None = None) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Cannot access another learner's mastery records.")
        c = self._client()
        return c.table("topic_mastery").select("*").eq("user_id", uid).order("updated_at", desc=True).execute().data or []

    # --- Learning History & Bookmarks ---
    def record_history(
        self,
        actor_user_id: str,
        subject_id: str | None,
        topic_id: str | None,
        activity_type: str,
        learning_mode: str = "student_led",
        metadata: dict[str, Any] | None = None,
        curriculum_version: int = 1,
    ) -> None:
        c = self._client()
        c.table("learning_history").insert(
            {
                "id": str(uuid.uuid4()),
                "user_id": actor_user_id,
                "subject_id": subject_id,
                "topic_id": topic_id,
                "activity_type": activity_type,
                "learning_mode": learning_mode,
                "curriculum_version": curriculum_version,
                "metadata_json": metadata or {},
                "created_at": _utc_now_iso(),
            }
        ).execute()

    def list_history(self, actor_user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        c = self._client()
        rows = (
            c.table("learning_history")
            .select("*")
            .eq("user_id", actor_user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data
        ) or []
        return [{**r, "metadata": r.get("metadata_json", {})} for r in rows]

    def toggle_bookmark(self, actor_user_id: str, topic_id: str, note: str = "") -> bool:
        c = self._client()
        existing = (
            c.table("bookmarks")
            .select("id")
            .eq("user_id", actor_user_id)
            .eq("topic_id", topic_id)
            .execute()
            .data
        )
        if existing:
            c.table("bookmarks").delete().eq("id", existing[0]["id"]).execute()
            return False
        c.table("bookmarks").insert(
            {"id": str(uuid.uuid4()), "user_id": actor_user_id, "topic_id": topic_id, "note": note}
        ).execute()
        return True

    def upsert_bookmark(self, actor_user_id: str, topic_id: str, note: str = "") -> None:
        c = self._client()
        c.table("bookmarks").upsert(
            {
                "user_id": actor_user_id,
                "topic_id": topic_id,
                "note": note,
                "created_at": _utc_now_iso(),
            },
            on_conflict="user_id,topic_id",
        ).execute()

    def remove_bookmark(self, actor_user_id: str, topic_id: str) -> None:
        c = self._client()
        c.table("bookmarks").delete().eq("user_id", actor_user_id).eq("topic_id", topic_id).execute()

    # --- Accumulated Daily Study Sessions ---
    def upsert_study_session(
        self, actor_user_id: str, session_id: str, duration_seconds: int, learning_mode: str = "ai_led"
    ) -> None:
        now = _utc_now_iso()
        dur = max(0, int(duration_seconds))
        try:
            c = self._client()
            c.table("learning_sessions").upsert(
                {
                    "id": session_id,
                    "user_id": actor_user_id,
                    "learning_mode": learning_mode if learning_mode in ("student_led", "ai_led") else "ai_led",
                    "ended_at": now,
                    "duration_seconds": dur,
                },
                on_conflict="id",
            ).execute()
        except Exception:
            pass

    def get_today_study_seconds(
        self,
        actor_user_id: str,
        exclude_session_id: str | None = None,
        since_utc_iso: str | None = None,
    ) -> int:
        today_start = since_utc_iso or datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00+00:00")
        try:
            c = self._client()
            q = (
                c.table("learning_sessions")
                .select("id, duration_seconds")
                .eq("user_id", actor_user_id)
                .gte("started_at", today_start)
            )
            rows = q.execute().data or []
            return sum(
                int(r.get("duration_seconds") or 0)
                for r in rows
                if not exclude_session_id or r.get("id") != exclude_session_id
            )
        except Exception:
            return 0

    def list_bookmarks(self, actor_user_id: str) -> list[dict[str, Any]]:
        c = self._client()
        return c.table("bookmarks").select("*").eq("user_id", actor_user_id).order("created_at", desc=True).execute().data or []

    # --- AI Conversations & Mentor ---
    def _get_or_create_conversation(self, actor_user_id: str, subject_id: str | None, topic_id: str | None, language: str) -> str:
        c = self._client()
        q = c.table("ai_conversations").select("id").eq("user_id", actor_user_id).eq("conversation_type", "tutor")
        if topic_id:
            q = q.eq("topic_id", topic_id)
        else:
            q = q.is_("topic_id", "null")
        existing = q.order("updated_at", desc=True).limit(1).execute().data
        if existing:
            return existing[0]["id"]
        conv_id = str(uuid.uuid4())
        c.table("ai_conversations").insert(
            {
                "id": conv_id,
                "user_id": actor_user_id,
                "subject_id": subject_id,
                "topic_id": topic_id,
                "conversation_type": "tutor",
                "language": language,
            }
        ).execute()
        return conv_id

    def save_ai_message(
        self,
        actor_user_id: str,
        subject_id: str | None,
        topic_id: str | None,
        sender: str,
        content: str,
        language: str = "en",
        provider_used: str | None = None,
        model_used: str | None = None,
        retrieved_topic_ids: list[str] | None = None,
        conversation_type: str = "tutor",
    ) -> None:
        conv_id = self._get_or_create_conversation(actor_user_id, subject_id, topic_id, language)
        c = self._client()
        c.table("ai_messages").insert(
            {
                "id": str(uuid.uuid4()),
                "conversation_id": conv_id,
                "user_id": actor_user_id,
                "sender": sender,
                "content": content,
                "provider_used": provider_used,
                "model_used": model_used,
                "retrieved_topic_ids": retrieved_topic_ids or [],
            }
        ).execute()

    def list_ai_messages(
        self, actor_user_id: str, target_user_id: str | None = None, topic_id: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Private learner conversations cannot be accessed by another user.")
        c = self._client()
        if topic_id:
            convs = (
                c.table("ai_conversations")
                .select("id, language")
                .eq("user_id", uid)
                .eq("topic_id", topic_id)
                .execute()
                .data
            ) or []
            if not convs:
                return []
            conv_ids = [cv["id"] for cv in convs]
            rows = (
                c.table("ai_messages")
                .select("*")
                .eq("user_id", uid)
                .in_("conversation_id", conv_ids)
                .order("created_at", desc=False)
                .limit(limit)
                .execute()
                .data
            ) or []
            return rows
        return (
            c.table("ai_messages")
            .select("*")
            .eq("user_id", uid)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data
        ) or []

    def clear_ai_messages(self, actor_user_id: str, topic_id: str | None = None) -> int:
        c = self._client()
        if topic_id:
            convs = (
                c.table("ai_conversations")
                .select("id")
                .eq("user_id", actor_user_id)
                .eq("topic_id", topic_id)
                .execute()
                .data
            ) or []
            if not convs:
                return 0
            conv_ids = [cv["id"] for cv in convs]
            res = (
                c.table("ai_messages")
                .delete()
                .eq("user_id", actor_user_id)
                .in_("conversation_id", conv_ids)
                .execute()
            )
            return len(res.data or [])
        res = c.table("ai_messages").delete().eq("user_id", actor_user_id).execute()
        return len(res.data or [])

    def save_mentor_interaction(
        self,
        actor_user_id: str,
        language: str,
        evidence_snapshot: dict[str, Any],
        guidance_text: str,
        recommendations: list[str],
        provider_used: str = "deterministic",
    ) -> None:
        c = self._client()
        c.table("mentor_interactions").insert(
            {
                "id": str(uuid.uuid4()),
                "user_id": actor_user_id,
                "language": language,
                "evidence_snapshot_json": evidence_snapshot,
                "guidance_text": guidance_text,
                "recommendations_json": recommendations,
                "provider_used": provider_used,
            }
        ).execute()

    def list_mentor_interactions(self, actor_user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        c = self._client()
        rows = (
            c.table("mentor_interactions")
            .select("*")
            .eq("user_id", actor_user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data
        ) or []
        return [
            {
                **r,
                "recommendations": r.get("recommendations_json", []),
                "evidence_snapshot": r.get("evidence_snapshot_json", {}),
            }
            for r in rows
        ]

    # --- AI Usage Ledger ---
    def log_ai_usage(self, event: Any) -> None:
        if not self._access_token or not event.user_id or event.user_id == "guest_transient":
            return
        try:
            c = self._client()
            c.table("ai_usage_ledger").insert(
                {
                    "id": str(uuid.uuid4()),
                    "user_id": event.user_id,
                    "provider": event.provider,
                    "model": event.model,
                    "feature": event.feature,
                    "prompt_tokens": event.prompt_tokens,
                    "completion_tokens": event.completion_tokens,
                    "total_tokens": event.total_tokens,
                    "latency_ms": event.latency_ms,
                    "status": event.status,
                    "error_code": event.error_code,
                    "created_at": event.created_at.isoformat(),
                }
            ).execute()
        except Exception:
            pass

    def count_ai_usage_since(self, user_id: str, since: datetime) -> int:
        if not self._access_token or user_id == "guest_transient":
            return 0
        try:
            c = self._client()
            resp = (
                c.table("ai_usage_ledger")
                .select("id", count="exact")
                .eq("user_id", user_id)
                .eq("status", "success")
                .gte("created_at", since.isoformat())
                .execute()
            )
            return int(resp.count or 0)
        except Exception:
            return 0

    # --- Curriculum & Admin Governance ---
    _curriculum_overrides_cache: dict[str, Any] = {"ts": 0.0, "data": {}}

    def list_curriculum_overrides(self) -> dict[str, dict[str, Any]]:
        import time as _t

        now_ts = _t.time()
        # Cache overrides for 60 seconds to avoid a heavy Supabase JSONB fetch on every UI click
        if now_ts - float(self._curriculum_overrides_cache.get("ts", 0.0)) < 60.0:
            return dict(self._curriculum_overrides_cache.get("data") or {})
        try:
            c = self._client()
            rows = (
                c.table("curriculum_versions")
                .select("topic_id, version_number, status, snapshot_json")
                .order("version_number", desc=True)
                .limit(100)
                .execute()
                .data
            ) or []
            overrides: dict[str, dict[str, Any]] = {}
            for r in rows:
                tid = r.get("topic_id")
                snap = r.get("snapshot_json")
                if tid and tid not in overrides and isinstance(snap, dict):
                    overrides[tid] = {
                        **snap,
                        "status": r.get("status", snap.get("status", "published")),
                        "curriculum_version": int(r.get("version_number", snap.get("curriculum_version", 1))),
                    }
            self._curriculum_overrides_cache["ts"] = now_ts
            self._curriculum_overrides_cache["data"] = overrides
            return dict(overrides)
        except Exception:
            return {}

    def save_curriculum_topic_override(
        self,
        actor_user_id: str,
        actor_role: str,
        subject_id: str,
        chapter_id: str,
        topic_data: dict[str, Any],
        status: str,
        change_summary: str = "",
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        tid = topic_data["id"]
        now = _utc_now_iso()

        # 1. Ensure parent subject, chapter, and topic rows exist in Postgres (prevents FK 23503 errors)
        edu_level = str(topic_data.get("education_level_id") or "primary")
        try:
            c.table("education_levels").upsert(
                {"id": edu_level, "name_en": edu_level.title(), "name_ur": edu_level.title()},
                on_conflict="id",
            ).execute()
        except Exception:
            pass
        try:
            c.table("subjects").upsert(
                {
                    "id": subject_id,
                    "name_en": subject_id.replace("_", " ").title(),
                    "name_ur": subject_id.replace("_", " ").title(),
                    "description_en": "",
                    "description_ur": "",
                },
                on_conflict="id",
            ).execute()
        except Exception:
            pass
        try:
            c.table("chapters").upsert(
                {
                    "id": chapter_id,
                    "subject_id": subject_id,
                    "education_level_id": edu_level,
                    "title_en": chapter_id.replace("_", " ").title(),
                    "title_ur": chapter_id.replace("_", " ").title(),
                },
                on_conflict="id",
            ).execute()
        except Exception:
            pass

        # 2. Compute collision-safe next version_number from DB (prevents UNIQUE 23505 errors)
        existing_max = 0
        try:
            ver_rows = (
                c.table("curriculum_versions")
                .select("version_number")
                .eq("topic_id", tid)
                .order("version_number", desc=True)
                .limit(1)
                .execute()
                .data
            ) or []
            if ver_rows:
                existing_max = int(ver_rows[0].get("version_number") or 0)
        except Exception:
            pass
        next_ver = max(existing_max, int(topic_data.get("curriculum_version", 1))) + 1
        updated = {**topic_data, "status": status, "curriculum_version": next_ver}

        # 3. Upsert topic row so it always exists before inserting curriculum_versions
        difficulty = str(updated.get("difficulty") or "beginner")
        if difficulty not in ("beginner", "intermediate", "advanced"):
            difficulty = "beginner"
        est_min = max(5, min(120, int(updated.get("estimated_minutes") or 20)))
        c.table("topics").upsert(
            {
                "id": tid,
                "chapter_id": chapter_id,
                "subject_id": subject_id,
                "education_level_id": edu_level,
                "title_en": updated["title_en"],
                "title_ur": updated["title_ur"],
                "difficulty": difficulty,
                "estimated_minutes": est_min,
                "status": status,
                "curriculum_version": next_ver,
                "updated_at": now,
            },
            on_conflict="id",
        ).execute()

        # 4. Insert version snapshot
        c.table("curriculum_versions").insert(
            {
                "id": str(uuid.uuid4()),
                "topic_id": tid,
                "version_number": next_ver,
                "status": status,
                "snapshot_json": updated,
                "change_summary": change_summary,
                "authored_by": actor_user_id,
                "published_at": now if status == "published" else None,
            }
        ).execute()

        # 5. Insert curriculum audit log
        try:
            c.table("curriculum_audit_logs").insert(
                {
                    "id": str(uuid.uuid4()),
                    "actor_id": actor_user_id,
                    "entity_type": "topic",
                    "entity_id": tid,
                    "action": "publish" if status == "published" else ("archive" if status == "archived" else "update"),
                    "after_json": updated,
                }
            ).execute()
        except Exception:
            pass
        self.log_app_audit(
            actor_user_id,
            "curriculum_topic_update",
            tid,
            "allowed",
            {"status": status, "version": next_ver, "summary": change_summary},
        )
        # Invalidate cached overrides so the edit is reflected immediately
        self._curriculum_overrides_cache["ts"] = 0.0
        return updated

    def list_curriculum_audit_logs(self, actor_user_id: str, actor_role: str, limit: int = 30) -> list[dict[str, Any]]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        return c.table("curriculum_audit_logs").select("*").order("created_at", desc=True).limit(limit).execute().data or []

    def get_admin_aggregate_analytics(self, actor_user_id: str, actor_role: str) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        data = c.rpc("get_admin_aggregate_analytics", {}).execute().data or {}
        return {
            "total_students": data.get("total_students", 0),
            "onboarded_students": data.get("onboarded_students", 0),
            "total_assessments_taken": data.get("total_assessments_taken", 0),
            "total_ai_requests": data.get("total_ai_requests_24h", 0),
            "ai_quota_events": data.get("ai_quota_exhausted_24h", 0),
        }

    def get_provider_configs(self) -> list[dict[str, Any]]:
        c = self._client()
        return c.table("ai_provider_config").select("*").order("priority_order", desc=False).execute().data or []

    def log_app_audit(self, actor_id: str | None, action: str, resource: str, outcome: str, details: dict[str, Any]) -> None:
        if not self._access_token or not actor_id:
            return
        try:
            c = self._client()
            c.table("app_audit_logs").insert(
                {
                    "id": str(uuid.uuid4()),
                    "actor_id": actor_id,
                    "action": action,
                    "resource": resource,
                    "outcome": outcome,
                    "details_json": details,
                    "created_at": _utc_now_iso(),
                }
            ).execute()
        except Exception:
            pass

    def update_provider_config(
        self, actor_user_id: str, actor_role: str, provider_name: str, enabled: bool, priority_order: int, daily_limit: int, model_id: str
    ) -> None:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        c.table("ai_provider_config").update(
            {
                "enabled": enabled,
                "priority_order": int(priority_order),
                "daily_request_limit": int(daily_limit),
                "free_model_id": model_id.strip(),
                "allow_paid_fallback": False,
                "updated_by": actor_user_id,
                "updated_at": _utc_now_iso(),
            }
        ).eq("provider_name", provider_name).execute()
        self.log_app_audit(
            actor_user_id,
            "update_provider_config",
            provider_name,
            "allowed",
            {"model": model_id.strip(), "daily_limit": daily_limit, "enabled": enabled},
        )

    def list_app_audit_logs(self, actor_user_id: str, actor_role: str, limit: int = 50) -> list[dict[str, Any]]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        return c.table("app_audit_logs").select("*").order("created_at", desc=True).limit(limit).execute().data or []

    def list_users_overview(self, actor_user_id: str, actor_role: str) -> list[dict[str, Any]]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        try:
            return c.rpc("get_admin_users_overview", {}).execute().data or []
        except Exception:
            return []

    def list_recent_activities_admin(self, actor_user_id: str, actor_role: str, limit: int = 50) -> list[dict[str, Any]]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        try:
            return c.rpc("get_admin_recent_activities", {"max_rows": limit}).execute().data or []
        except Exception:
            return []

    def get_user_ai_quota(self, user_id: str) -> dict[str, Any]:
        try:
            c = self._client()
            row = c.table("user_ai_quotas").select("*").eq("user_id", user_id).maybe_single().execute().data
            if row:
                return row
        except Exception:
            pass
        return {"user_id": user_id, "ai_enabled": True, "daily_request_limit": 30, "daily_token_limit": 15000}

    def upsert_user_ai_quota(
        self,
        actor_user_id: str,
        actor_role: str,
        target_user_id: str,
        ai_enabled: bool,
        daily_request_limit: int,
        daily_token_limit: int,
    ) -> None:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        c.table("user_ai_quotas").upsert(
            {
                "user_id": target_user_id,
                "ai_enabled": ai_enabled,
                "daily_request_limit": int(daily_request_limit),
                "daily_token_limit": int(daily_token_limit),
                "updated_by": actor_user_id,
                "updated_at": _utc_now_iso(),
            }
        ).execute()
        self.log_app_audit(
            actor_user_id,
            "update_user_ai_quota",
            target_user_id,
            "allowed",
            {"ai_enabled": ai_enabled, "daily_request_limit": daily_request_limit, "daily_token_limit": daily_token_limit},
        )

    def get_nightly_job_config(self) -> dict[str, Any]:
        try:
            c = self._client()
            row = c.table("system_config").select("value_json").eq("key", "nightly_quiz_job").maybe_single().execute().data
            if row and row.get("value_json"):
                data = dict(row["value_json"])
                data.setdefault("email_approval_enabled", False)
                return data
        except Exception:
            pass
        return {
            "mode": "automatic",
            "run_hour_utc": 0,
            "questions_per_subject": 2,
            "email_approval_enabled": False,
            "last_run_at": None,
        }

    def update_nightly_job_config(
        self,
        actor_user_id: str | None,
        actor_role: str,
        mode: str,
        last_run_at: str | None = None,
        questions_per_subject: int | None = None,
        email_approval_enabled: bool | None = None,
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        current = self.get_nightly_job_config()
        updated = {
            **current,
            "mode": mode,
            "questions_per_subject": (
                max(1, min(10, int(questions_per_subject)))
                if questions_per_subject is not None
                else int(current.get("questions_per_subject", 2))
            ),
            "email_approval_enabled": (
                bool(email_approval_enabled)
                if email_approval_enabled is not None
                else bool(current.get("email_approval_enabled", False))
            ),
            "last_run_at": last_run_at if last_run_at is not None else current.get("last_run_at"),
        }
        c = self._client()
        c.table("system_config").upsert(
            {"key": "nightly_quiz_job", "value_json": updated, "updated_by": actor_user_id, "updated_at": _utc_now_iso()}
        ).execute()
        self.log_app_audit(actor_user_id, "update_nightly_job_config", "nightly_quiz_job", "allowed", {"mode": mode})
        return updated

    def get_home_chart_config(self) -> dict[str, Any]:
        default_cfg = {
            "enabled": True,
            "schedule_mode": "weekly",
            "fixed_chart_type": "bar",
            "weekly_schedule": {
                "monday": "bar",
                "tuesday": "radar",
                "wednesday": "column",
                "thursday": "donut",
                "friday": "polar_bar",
                "saturday": "lollipop",
                "sunday": "gauge",
            },
        }
        try:
            c = self._client()
            row = c.table("system_config").select("value_json").eq("key", "home_progress_chart_config").maybe_single().execute().data
            if row and row.get("value_json"):
                data = dict(row["value_json"])
                merged = {**default_cfg, **data}
                merged["weekly_schedule"] = {**default_cfg["weekly_schedule"], **(data.get("weekly_schedule") or {})}
                return merged
        except Exception:
            pass
        return default_cfg

    def update_home_chart_config(
        self,
        actor_user_id: str | None,
        actor_role: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        current = self.get_home_chart_config()
        valid_types = {"bar", "column", "radar", "donut", "gauge", "polar_bar", "lollipop"}
        sched_mode = config.get("schedule_mode", current["schedule_mode"])
        if sched_mode not in ("weekly", "fixed"):
            sched_mode = "weekly"
        fixed_type = config.get("fixed_chart_type", current["fixed_chart_type"])
        if fixed_type not in valid_types:
            fixed_type = "bar"
        weekly_in = config.get("weekly_schedule") or current["weekly_schedule"]
        weekly_clean = {
            day: (weekly_in.get(day) if weekly_in.get(day) in valid_types else current["weekly_schedule"].get(day, "bar"))
            for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        }
        updated = {
            "enabled": bool(config.get("enabled", current["enabled"])),
            "schedule_mode": sched_mode,
            "fixed_chart_type": fixed_type,
            "weekly_schedule": weekly_clean,
        }
        c = self._client()
        c.table("system_config").upsert(
            {"key": "home_progress_chart_config", "value_json": updated, "updated_by": actor_user_id, "updated_at": _utc_now_iso()}
        ).execute()
        self.log_app_audit(
            actor_user_id,
            "update_home_chart_config",
            "home_progress_chart_config",
            "allowed",
            {"schedule_mode": sched_mode, "enabled": updated["enabled"]},
        )
        return updated

    def list_subject_generation_policies(self) -> list[dict[str, Any]]:
        try:
            c = self._client()
            return c.table("subject_generation_policies").select("*").execute().data or []
        except Exception:
            return []

    def upsert_subject_generation_policy(
        self,
        actor_user_id: str,
        actor_role: str,
        subject_id: str,
        auto_generate_enabled: bool,
        require_admin_approval: bool,
    ) -> None:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        c = self._client()
        c.table("subject_generation_policies").upsert(
            {
                "subject_id": subject_id,
                "auto_generate_enabled": auto_generate_enabled,
                "require_admin_approval": require_admin_approval,
                "updated_by": actor_user_id,
                "updated_at": _utc_now_iso(),
            }
        ).execute()
        self.log_app_audit(
            actor_user_id,
            "update_subject_policy",
            subject_id,
            "allowed",
            {"auto_generate_enabled": auto_generate_enabled, "require_admin_approval": require_admin_approval},
        )

    def create_generated_quiz_batch(
        self,
        actor_user_id: str | None,
        actor_role: str,
        subject_id: str,
        topic_id: str,
        batch_type: str,
        trigger_mode: str,
        status: str,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        batch_id = str(uuid.uuid4())
        now = _utc_now_iso()
        c = self._client()
        c.table("generated_quiz_batches").insert(
            {
                "id": batch_id,
                "subject_id": subject_id,
                "topic_id": topic_id,
                "batch_type": batch_type,
                "trigger_mode": trigger_mode,
                "status": status,
                "questions_json": questions,
                "generated_by": actor_user_id or "nightly_job",
                "published_at": now if status == "published" else None,
            }
        ).execute()
        return {"id": batch_id, "subject_id": subject_id, "topic_id": topic_id, "batch_type": batch_type, "status": status, "questions": questions, "created_at": now}

    def list_generated_quiz_batches(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        try:
            c = self._client()
            q = c.table("generated_quiz_batches").select("*")
            if status:
                q = q.eq("status", status)
            rows = q.order("created_at", desc=True).limit(limit).execute().data or []
            return [{**r, "questions": r.get("questions_json", [])} for r in rows]
        except Exception:
            return []

    def review_generated_quiz_batch(
        self, actor_user_id: str, actor_role: str, batch_id: str, decision: str
    ) -> None:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        if decision not in ("published", "rejected"):
            raise ValueError("Decision must be 'published' or 'rejected'.")
        now = _utc_now_iso()
        payload: dict[str, Any] = {"status": decision, "reviewed_by": actor_user_id}
        if decision == "published":
            payload["published_at"] = now
        c = self._client()
        c.table("generated_quiz_batches").update(payload).eq("id", batch_id).execute()
        self.log_app_audit(actor_user_id, f"quiz_batch_{decision}", batch_id, "allowed", {"decision": decision})
        try:
            c.table("curriculum_audit_logs").insert(
                {
                    "id": str(uuid.uuid4()),
                    "actor_id": actor_user_id,
                    "entity_type": "generated_quiz_batch",
                    "entity_id": batch_id,
                    "action": "publish" if decision == "published" else "archive",
                    "after_json": {"status": decision},
                }
            ).execute()
        except Exception:
            pass

    # --- Diagnostic Retake Policy & Stopping Prior Plans ---
    def get_diagnostic_policy(self) -> dict[str, Any]:
        try:
            c = self._client()
            row = c.table("system_config").select("value_json").eq("key", "diagnostic_policy").maybe_single().execute().data
            if row and row.get("value_json"):
                return row["value_json"]
        except Exception:
            pass
        return {"max_attempts": 2, "window_days": 7}

    def update_diagnostic_policy(
        self, actor_user_id: str, actor_role: str, max_attempts: int, window_days: int
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        policy = {"max_attempts": max(1, int(max_attempts)), "window_days": max(1, int(window_days))}
        c = self._client()
        c.table("system_config").upsert(
            {"key": "diagnostic_policy", "value_json": policy, "updated_by": actor_user_id, "updated_at": _utc_now_iso()}
        ).execute()
        self.log_app_audit(actor_user_id, "update_diagnostic_policy", "diagnostic_policy", "allowed", policy)
        return policy

    def list_diagnostic_run_timestamps(self, actor_user_id: str, since_iso: str) -> list[str]:
        c = self._client()
        rows = (
            c.table("learning_history")
            .select("created_at, metadata_json")
            .eq("user_id", actor_user_id)
            .eq("activity_type", "diagnostic_completed")
            .gte("created_at", since_iso)
            .order("created_at", desc=False)
            .execute()
            .data
        ) or []
        seen_sessions: set[str] = set()
        timestamps: list[str] = []
        for r in rows:
            meta = r.get("metadata_json") or {}
            sid = meta.get("diagnostic_session_id") or str(r["created_at"])[:16]
            if sid not in seen_sessions:
                seen_sessions.add(sid)
                timestamps.append(r["created_at"])
        return timestamps

    def archive_all_active_plans(self, actor_user_id: str, reason_note: str) -> int:
        c = self._client()
        now = _utc_now_iso()
        plans = (
            c.table("learning_plans")
            .select("*")
            .eq("user_id", actor_user_id)
            .not_.in_("status", ["archived", "completed"])
            .execute()
            .data
        ) or []
        if not plans:
            return 0
        for plan in plans:
            next_ver = int(plan["active_version"]) + 1
            c.table("learning_plans").update(
                {"status": "archived", "active_version": next_ver, "updated_at": now}
            ).eq("id", plan["id"]).eq("user_id", actor_user_id).execute()
            c.table("learning_plan_versions").insert(
                {
                    "id": str(uuid.uuid4()),
                    "plan_id": plan["id"],
                    "user_id": actor_user_id,
                    "version_number": next_ver,
                    "status": "superseded",
                    "rationale_en": reason_note,
                    "rationale_ur": reason_note,
                    "plan_snapshot_json": [],
                    "learner_note": reason_note,
                    "created_at": now,
                }
            ).execute()
            c.table("learning_plan_activities").update(
                {"status": "skipped", "updated_at": now}
            ).eq("plan_id", plan["id"]).eq("user_id", actor_user_id).in_("status", ["pending", "in_progress"]).execute()
        return len(plans)

    # --- Plan Regeneration Limit Policy & Single-Subject Plan Stop ---
    def get_plan_regeneration_policy(self) -> dict[str, Any]:
        try:
            c = self._client()
            row = c.table("system_config").select("value_json").eq("key", "plan_regeneration_policy").maybe_single().execute().data
            if row and row.get("value_json"):
                return row["value_json"]
        except Exception:
            pass
        return {"max_attempts": 2, "window_days": 7}

    def update_plan_regeneration_policy(
        self, actor_user_id: str, actor_role: str, max_attempts: int, window_days: int
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        policy = {"max_attempts": max(1, int(max_attempts)), "window_days": max(1, int(window_days))}
        c = self._client()
        c.table("system_config").upsert(
            {"key": "plan_regeneration_policy", "value_json": policy, "updated_by": actor_user_id, "updated_at": _utc_now_iso()}
        ).execute()
        self.log_app_audit(actor_user_id, "update_plan_regen_policy", "plan_regeneration_policy", "allowed", policy)
        return policy

    def list_plan_regeneration_timestamps(self, actor_user_id: str, since_iso: str) -> list[str]:
        c = self._client()
        rows = (
            c.table("learning_history")
            .select("created_at, metadata_json")
            .eq("user_id", actor_user_id)
            .eq("activity_type", "plan_updated")
            .gte("created_at", since_iso)
            .order("created_at", desc=False)
            .execute()
            .data
        ) or []
        timestamps: list[str] = []
        for r in rows:
            meta = r.get("metadata_json") or {}
            if meta.get("action") == "regenerated":
                timestamps.append(r["created_at"])
        return timestamps

    def archive_subject_plan(self, actor_user_id: str, subject_id: str, reason_note: str) -> bool:
        c = self._client()
        now = _utc_now_iso()
        plans = (
            c.table("learning_plans")
            .select("*")
            .eq("user_id", actor_user_id)
            .eq("subject_id", subject_id)
            .not_.in_("status", ["archived", "completed"])
            .order("updated_at", desc=True)
            .limit(1)
            .execute()
            .data
        ) or []
        if not plans:
            return False
        plan = plans[0]
        next_ver = int(plan["active_version"]) + 1
        c.table("learning_plans").update(
            {"status": "archived", "active_version": next_ver, "updated_at": now}
        ).eq("id", plan["id"]).eq("user_id", actor_user_id).execute()
        c.table("learning_plan_versions").insert(
            {
                "id": str(uuid.uuid4()),
                "plan_id": plan["id"],
                "user_id": actor_user_id,
                "version_number": next_ver,
                "status": "superseded",
                "rationale_en": reason_note,
                "rationale_ur": reason_note,
                "plan_snapshot_json": [],
                "learner_note": reason_note,
                "created_at": now,
            }
        ).execute()
        c.table("learning_plan_activities").update(
            {"status": "skipped", "updated_at": now}
        ).eq("plan_id", plan["id"]).eq("user_id", actor_user_id).in_("status", ["pending", "in_progress"]).execute()
        return True

    # --- Surprise Test Intelligence Configuration & Assignments ---
    @staticmethod
    def _default_surprise_config() -> dict[str, Any]:
        return {
            "id": "default",
            "enabled": True,
            "eligible_age_ranges": ["6-9", "10-13", "14-17", "18-24", "25+"],
            "eligible_subject_ids": [],
            "min_learning_activities": 1,
            "generation_frequency_hours": 48,
            "questions_per_test": 5,
            "duration_minutes": 12,
            "difficulty_distribution": {"beginner": 0.4, "intermediate": 0.4, "advanced": 0.2},
            "max_pending_tests": 2,
            "min_interval_hours": 48,
            "availability_hours": 48,
            "first_reminder_hours": 24,
            "final_reminder_hours": 6,
            "max_generation_tokens": 1200,
            "max_evaluation_tokens": 600,
            "allow_reassignment": True,
            "max_generation_retries": 2,
            "quiet_hours": {},
        }

    _surprise_cfg_cache: dict[str, Any] = {"ts": 0.0, "data": None}

    def get_surprise_test_config(self) -> dict[str, Any]:
        now_ts = time.time()
        if self._surprise_cfg_cache.get("data") is not None and (now_ts - float(self._surprise_cfg_cache.get("ts", 0.0))) < 60.0:
            return dict(self._surprise_cfg_cache["data"])
        try:
            c = self._client()
            row = c.table("surprise_test_config").select("*").eq("id", "default").maybe_single().execute().data
            if row:
                cfg = {
                    "id": row.get("id", "default"),
                    "enabled": bool(row.get("enabled", True)),
                    "eligible_age_ranges": row.get("eligible_age_ranges_json") or ["6-9", "10-13", "14-17", "18-24", "25+"],
                    "eligible_subject_ids": row.get("eligible_subject_ids_json") or [],
                    "min_learning_activities": int(row.get("min_learning_activities", 1)),
                    "generation_frequency_hours": int(row.get("generation_frequency_hours", 48)),
                    "questions_per_test": int(row.get("questions_per_test", 5)),
                    "duration_minutes": int(row.get("duration_minutes", 12)),
                    "difficulty_distribution": row.get("difficulty_distribution_json") or {"beginner": 0.4, "intermediate": 0.4, "advanced": 0.2},
                    "max_pending_tests": int(row.get("max_pending_tests", 2)),
                    "min_interval_hours": int(row.get("min_interval_hours", 48)),
                    "availability_hours": int(row.get("availability_hours", 48)),
                    "first_reminder_hours": int(row.get("first_reminder_hours", 24)),
                    "final_reminder_hours": int(row.get("final_reminder_hours", 6)),
                    "max_generation_tokens": int(row.get("max_generation_tokens", 1200)),
                    "max_evaluation_tokens": int(row.get("max_evaluation_tokens", 600)),
                    "allow_reassignment": bool(row.get("allow_reassignment", True)),
                    "max_generation_retries": int(row.get("max_generation_retries", 2)),
                    "quiet_hours": row.get("quiet_hours_json") or {},
                    "updated_by": row.get("updated_by"),
                    "updated_at": row.get("updated_at"),
                }
                self._surprise_cfg_cache["ts"] = now_ts
                self._surprise_cfg_cache["data"] = cfg
                return dict(cfg)
        except Exception:
            pass
        return self._default_surprise_config()

    def update_surprise_test_config(
        self, actor_user_id: str, actor_role: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        current = self.get_surprise_test_config()
        merged = {**current, **updates}
        payload = {
            "id": "default",
            "enabled": bool(merged.get("enabled", True)),
            "eligible_age_ranges_json": merged.get("eligible_age_ranges", ["6-9", "10-13", "14-17", "18-24", "25+"]),
            "eligible_subject_ids_json": merged.get("eligible_subject_ids", []),
            "min_learning_activities": max(0, int(merged.get("min_learning_activities", 1))),
            "generation_frequency_hours": max(1, int(merged.get("generation_frequency_hours", 48))),
            "questions_per_test": max(1, min(20, int(merged.get("questions_per_test", 5)))),
            "duration_minutes": max(3, min(60, int(merged.get("duration_minutes", 12)))),
            "difficulty_distribution_json": merged.get("difficulty_distribution", {"beginner": 0.4, "intermediate": 0.4, "advanced": 0.2}),
            "max_pending_tests": max(1, min(10, int(merged.get("max_pending_tests", 2)))),
            "min_interval_hours": max(1, int(merged.get("min_interval_hours", 48))),
            "availability_hours": max(1, int(merged.get("availability_hours", 48))),
            "first_reminder_hours": max(1, int(merged.get("first_reminder_hours", 24))),
            "final_reminder_hours": max(1, int(merged.get("final_reminder_hours", 6))),
            "max_generation_tokens": max(100, int(merged.get("max_generation_tokens", 1200))),
            "max_evaluation_tokens": max(100, int(merged.get("max_evaluation_tokens", 600))),
            "allow_reassignment": bool(merged.get("allow_reassignment", True)),
            "max_generation_retries": max(0, min(5, int(merged.get("max_generation_retries", 2)))),
            "quiet_hours_json": merged.get("quiet_hours", {}),
            "updated_by": actor_user_id,
            "updated_at": _utc_now_iso(),
        }
        c = self._client()
        c.table("surprise_test_config").upsert(payload).execute()
        self._surprise_cfg_cache["ts"] = 0.0
        self.log_app_audit(actor_user_id, "update_surprise_test_config", "surprise_test_config", "allowed", updates)
        return self.get_surprise_test_config()

    @staticmethod
    def _normalize_surprise_row(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": r["id"],
            "user_id": r["user_id"],
            "subject_id": r["subject_id"],
            "topic_ids": r.get("topic_ids_json") or [],
            "test_format": r.get("test_format") or "mcq",
            "difficulty": r.get("difficulty") or "adaptive",
            "language": r.get("language") or "en",
            "curriculum_version": r.get("curriculum_version") or "v1",
            "questions": r.get("questions_json") or [],
            "passage": r.get("passage_json"),
            "question_count": int(r.get("question_count") or 0),
            "duration_minutes": int(r.get("duration_minutes") or 12),
            "status": r.get("status") or "pending",
            "assigned_at": r.get("assigned_at"),
            "available_from": r.get("available_from"),
            "expires_at": r.get("expires_at"),
            "started_at": r.get("started_at"),
            "submitted_at": r.get("submitted_at"),
            "expiry_reason": r.get("expiry_reason"),
            "status_history": r.get("status_history_json") or [],
            "draft_answers": r.get("draft_answers_json") or {},
            "answers": r.get("answers_json") or {},
            "submission_token": r.get("submission_token"),
            "marks_obtained": r.get("marks_obtained"),
            "max_marks": r.get("max_marks"),
            "percentage_score": r.get("percentage_score"),
            "correct_count": r.get("correct_count"),
            "incorrect_count": r.get("incorrect_count"),
            "unanswered_count": r.get("unanswered_count"),
            "scoring_method": r.get("scoring_method") or "deterministic",
            "rubric_version": r.get("rubric_version") or "v1",
            "result_summary": r.get("result_summary_json") or {},
            "ai_tokens_used": int(r.get("ai_tokens_used") or 0),
            "reassigned_from_id": r.get("reassigned_from_id"),
            "created_at": r.get("created_at"),
            "updated_at": r.get("updated_at"),
        }

    def create_surprise_assignment(
        self, actor_user_id: str, assignment: dict[str, Any]
    ) -> dict[str, Any]:
        target_user_id = assignment.get("user_id") or actor_user_id
        if target_user_id != actor_user_id:
            raise AuthorizationError("Cross-user surprise assignment creation is forbidden.")
        assignment_id = assignment.get("id") or str(uuid.uuid4())
        now = _utc_now_iso()
        assigned_at = assignment.get("assigned_at") or now
        questions = assignment.get("questions") or []
        status = assignment.get("status") or "pending"
        history = assignment.get("status_history") or [
            {"from": None, "to": status, "at": assigned_at, "reason": "assigned_by_ai_tutor"}
        ]
        payload = {
            "id": assignment_id,
            "user_id": target_user_id,
            "subject_id": assignment["subject_id"],
            "topic_ids_json": assignment.get("topic_ids") or [],
            "test_format": assignment.get("test_format") or "mcq",
            "difficulty": assignment.get("difficulty") or "adaptive",
            "language": assignment.get("language") or "en",
            "curriculum_version": assignment.get("curriculum_version") or "v1",
            "questions_json": questions,
            "passage_json": assignment.get("passage"),
            "question_count": int(assignment.get("question_count") or len(questions)),
            "duration_minutes": int(assignment.get("duration_minutes") or 12),
            "status": status,
            "assigned_at": assigned_at,
            "available_from": assignment.get("available_from") or assigned_at,
            "expires_at": assignment["expires_at"],
            "status_history_json": history,
            "ai_tokens_used": int(assignment.get("ai_tokens_used") or 0),
            "reassigned_from_id": assignment.get("reassigned_from_id"),
            "created_at": now,
            "updated_at": now,
        }
        c = self._client()
        res = c.table("surprise_test_assignments").insert(payload).execute()
        row = res.data[0] if res.data else payload
        return self._normalize_surprise_row(row)

    def list_surprise_assignments(
        self,
        actor_user_id: str,
        target_user_id: str | None = None,
        status: str | None = None,
        actor_role: str = "student",
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user surprise assignment access is forbidden.")
        try:
            c = self._client()
            q = c.table("surprise_test_assignments").select("*").eq("user_id", uid)
            if status:
                q = q.eq("status", status)
            rows = q.order("assigned_at", desc=True).execute().data or []
            return [self._normalize_surprise_row(r) for r in rows]
        except Exception:
            return []

    def get_surprise_assignment(
        self, actor_user_id: str, assignment_id: str, actor_role: str = "student"
    ) -> dict[str, Any] | None:
        try:
            c = self._client()
            row = c.table("surprise_test_assignments").select("*").eq("id", assignment_id).maybe_single().execute().data
        except Exception:
            return None
        if not row:
            return None
        if row["user_id"] != actor_user_id and actor_role != "admin":
            raise AuthorizationError("Cross-user surprise assignment access is forbidden.")
        return self._normalize_surprise_row(row)

    def update_surprise_assignment(
        self,
        actor_user_id: str,
        assignment_id: str,
        updates: dict[str, Any],
        actor_role: str = "student",
    ) -> dict[str, Any]:
        existing = self.get_surprise_assignment(actor_user_id, assignment_id, actor_role=actor_role)
        if not existing:
            raise RepositoryError("Surprise test assignment not found.")
        if existing["user_id"] != actor_user_id and actor_role != "admin":
            raise AuthorizationError("Cross-user surprise assignment update is forbidden.")

        key_map = {
            "status": "status",
            "started_at": "started_at",
            "submitted_at": "submitted_at",
            "expiry_reason": "expiry_reason",
            "status_history": "status_history_json",
            "draft_answers": "draft_answers_json",
            "answers": "answers_json",
            "submission_token": "submission_token",
            "marks_obtained": "marks_obtained",
            "max_marks": "max_marks",
            "percentage_score": "percentage_score",
            "correct_count": "correct_count",
            "incorrect_count": "incorrect_count",
            "unanswered_count": "unanswered_count",
            "scoring_method": "scoring_method",
            "rubric_version": "rubric_version",
            "result_summary": "result_summary_json",
            "ai_tokens_used": "ai_tokens_used",
            "expires_at": "expires_at",
        }
        payload = {key_map[k]: v for k, v in updates.items() if k in key_map}
        payload["updated_at"] = _utc_now_iso()
        c = self._client()
        try:
            res = c.table("surprise_test_assignments").update(payload).eq("id", assignment_id).execute()
            row = res.data[0] if res.data else {**existing, **updates}
            return self._normalize_surprise_row(row) if "questions_json" in row else row
        except Exception as exc:
            if "submission_token" in str(exc).lower() or "duplicate" in str(exc).lower() or "23505" in str(exc):
                raise DuplicateSubmissionError("This surprise test submission has already been recorded.") from exc
            raise RepositoryError(str(exc)) from exc

    def get_admin_surprise_test_analytics(
        self, actor_user_id: str, actor_role: str
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        try:
            c = self._client()
            res = c.rpc("get_admin_surprise_test_analytics", {}).execute()
            if res.data:
                return res.data
        except Exception:
            pass
        return {
            "total_assigned": 0,
            "total_attempted": 0,
            "total_skipped": 0,
            "total_pending": 0,
            "total_in_progress": 0,
            "total_expired": 0,
            "total_cancelled": 0,
            "total_interrupted": 0,
            "total_ai_tokens": 0,
            "by_subject": [],
        }

    # --- AI-Led Personalized Learning Policies, Recommendations, Completions & Decision Audit ---
    _ai_policy_cache: dict[str, Any] = {"ts": 0.0, "data": None}

    @staticmethod
    def _default_ai_learning_policy() -> dict[str, Any]:
        return {
            "id": "default",
            "name": "AI-Led Learning Policies",
            "description": "Administrator-controlled educational boundaries for the Next-Step Decision Engine.",
            "version": 1,
            "min_progression_score": 70.0,
            "min_progression_evidence": 2,
            "require_prerequisites": True,
            "max_difficulty_increase": 1,
            "require_mastery_confirmation": True,
            "min_mastery_activities": 2,
            "require_assessment_evidence": True,
            "require_multiple_activity_types": True,
            "revision_trigger_score": 55.0,
            "primary_recommendations_count": 1,
            "min_study_duration_min": 10,
            "max_study_duration_min": 30,
            "daily_suggested_minutes": 30,
            "max_consecutive_before_break": 3,
            "max_repeated_recommendations": 2,
            "allow_postponed_re_recommendation": True,
            "revision_enabled": True,
            "revision_interval_days": 7,
            "recurring_mistakes_trigger_revision": True,
            "prioritize_weak_prerequisites": True,
            "revision_before_major_assessment": True,
            "decision_authority": "ai_led_standard",
            "daily_ai_recommendation_limit": 20,
            "daily_ai_evaluation_limit": 20,
            "max_ai_retries": 1,
            "performance_bands": {"gap_below": 40, "developing_below": 60, "progressing_below": 80, "strong_below": 90},
            "updated_by": None,
            "updated_at": None,
        }

    def get_ai_learning_policy(self) -> dict[str, Any]:
        now_ts = time.time()
        if self._ai_policy_cache.get("data") is not None and (now_ts - float(self._ai_policy_cache.get("ts", 0.0))) < 60.0:
            return dict(self._ai_policy_cache["data"])
        try:
            c = self._client()
            row = c.table("ai_learning_policies").select("*").eq("id", "default").maybe_single().execute().data
            if row:
                data = {
                    **self._default_ai_learning_policy(),
                    **row,
                    "performance_bands": row.get("performance_bands_json") or {"gap_below": 40, "developing_below": 60, "progressing_below": 80, "strong_below": 90},
                }
                self._ai_policy_cache["ts"] = now_ts
                self._ai_policy_cache["data"] = data
                return dict(data)
        except Exception:
            pass
        return self._default_ai_learning_policy()

    def update_ai_learning_policy(
        self, actor_user_id: str, actor_role: str, updates: dict[str, Any], change_note: str = ""
    ) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        cur = self.get_ai_learning_policy()
        merged = {**cur, **updates}
        next_ver = int(cur.get("version", 1)) + 1
        now = _utc_now_iso()
        payload = {
            "id": "default",
            "version": next_ver,
            "min_progression_score": max(30.0, min(100.0, float(merged.get("min_progression_score", 70.0)))),
            "min_progression_evidence": max(1, min(10, int(merged.get("min_progression_evidence", 2)))),
            "require_prerequisites": bool(merged.get("require_prerequisites", True)),
            "max_difficulty_increase": max(0, min(2, int(merged.get("max_difficulty_increase", 1)))),
            "require_mastery_confirmation": bool(merged.get("require_mastery_confirmation", True)),
            "min_mastery_activities": max(2, min(10, int(merged.get("min_mastery_activities", 2)))),
            "require_assessment_evidence": bool(merged.get("require_assessment_evidence", True)),
            "require_multiple_activity_types": bool(merged.get("require_multiple_activity_types", True)),
            "revision_trigger_score": max(10.0, min(90.0, float(merged.get("revision_trigger_score", 55.0)))),
            "primary_recommendations_count": max(1, min(3, int(merged.get("primary_recommendations_count", 1)))),
            "min_study_duration_min": max(5, min(60, int(merged.get("min_study_duration_min", 10)))),
            "max_study_duration_min": max(10, min(120, int(merged.get("max_study_duration_min", 30)))),
            "daily_suggested_minutes": max(10, min(240, int(merged.get("daily_suggested_minutes", 30)))),
            "max_consecutive_before_break": max(1, min(10, int(merged.get("max_consecutive_before_break", 3)))),
            "max_repeated_recommendations": max(1, min(5, int(merged.get("max_repeated_recommendations", 2)))),
            "allow_postponed_re_recommendation": bool(merged.get("allow_postponed_re_recommendation", True)),
            "revision_enabled": bool(merged.get("revision_enabled", True)),
            "revision_interval_days": max(1, min(90, int(merged.get("revision_interval_days", 7)))),
            "recurring_mistakes_trigger_revision": bool(merged.get("recurring_mistakes_trigger_revision", True)),
            "prioritize_weak_prerequisites": bool(merged.get("prioritize_weak_prerequisites", True)),
            "revision_before_major_assessment": bool(merged.get("revision_before_major_assessment", True)),
            "decision_authority": str(merged.get("decision_authority", "ai_led_standard")),
            "daily_ai_recommendation_limit": max(1, min(500, int(merged.get("daily_ai_recommendation_limit", 20)))),
            "daily_ai_evaluation_limit": max(1, min(500, int(merged.get("daily_ai_evaluation_limit", 20)))),
            "max_ai_retries": max(0, min(3, int(merged.get("max_ai_retries", 1)))),
            "performance_bands_json": merged.get("performance_bands") or {"gap_below": 40, "developing_below": 60, "progressing_below": 80, "strong_below": 90},
            "updated_by": actor_user_id,
            "updated_at": now,
        }
        c = self._client()
        c.table("ai_learning_policies").upsert(payload).execute()
        self._ai_policy_cache["ts"] = 0.0
        try:
            c.table("ai_learning_policy_versions").insert(
                {"id": str(uuid.uuid4()), "policy_id": "default", "version": next_ver, "snapshot_json": payload, "updated_by": actor_user_id, "change_note": change_note}
            ).execute()
        except Exception:
            pass
        self.log_app_audit(actor_user_id, "update_ai_learning_policy", "ai_learning_policies", "allowed", {"version": next_ver, "note": change_note})
        return self.get_ai_learning_policy()

    def create_learning_recommendation(self, actor_user_id: str, rec: dict[str, Any]) -> dict[str, Any]:
        uid = rec.get("user_id") or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user recommendation creation is forbidden.")
        rec_id = rec.get("id") or str(uuid.uuid4())
        now = _utc_now_iso()
        payload = {
            "id": rec_id,
            "user_id": uid,
            "plan_id": rec.get("plan_id"),
            "plan_version": int(rec.get("plan_version") or 1),
            "subject_id": rec["subject_id"],
            "chapter_id": rec.get("chapter_id"),
            "topic_id": rec["topic_id"],
            "activity_type": rec["activity_type"],
            "target_page": rec.get("target_page", "subjects"),
            "difficulty": rec.get("difficulty", "beginner"),
            "estimated_minutes": int(rec.get("estimated_minutes") or 15),
            "learning_objective_en": rec.get("learning_objective_en", ""),
            "learning_objective_ur": rec.get("learning_objective_ur", ""),
            "reason_en": rec.get("reason_en", ""),
            "reason_ur": rec.get("reason_ur", ""),
            "guidance_json": rec.get("guidance") or {},
            "evidence_summary_json": rec.get("evidence_summary") or {},
            "policy_version": int(rec.get("policy_version") or 1),
            "validation_outcome": rec.get("validation_outcome", "valid"),
            "validation_notes": rec.get("validation_notes", ""),
            "decision_source": rec.get("decision_source", "deterministic_fallback"),
            "provider_used": rec.get("provider_used", "deterministic"),
            "model_used": rec.get("model_used", "rule_engine"),
            "status": rec.get("status", "pending_approval"),
            "student_action_note": rec.get("student_action_note", ""),
            "created_at": now,
            "updated_at": now,
        }
        try:
            c = self._client()
            res = c.table("learning_recommendations").insert(payload).execute()
            row = res.data[0] if res.data else payload
            return {**row, "guidance": row.get("guidance_json") or {}, "evidence_summary": row.get("evidence_summary_json") or {}}
        except Exception:
            return {**payload, "guidance": payload["guidance_json"], "evidence_summary": payload["evidence_summary_json"]}

    def list_learning_recommendations(
        self, actor_user_id: str, target_user_id: str | None = None, status: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user recommendation access is forbidden.")
        try:
            c = self._client()
            q = c.table("learning_recommendations").select("*").eq("user_id", uid)
            if status:
                q = q.eq("status", status)
            rows = q.order("created_at", desc=True).limit(limit).execute().data or []
            return [{**r, "guidance": r.get("guidance_json") or {}, "evidence_summary": r.get("evidence_summary_json") or {}} for r in rows]
        except Exception:
            return []

    def update_learning_recommendation(
        self, actor_user_id: str, rec_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        c = self._client()
        payload = {k: v for k, v in updates.items() if k in ("status", "student_action_note")}
        payload["updated_at"] = _utc_now_iso()
        try:
            res = c.table("learning_recommendations").update(payload).eq("id", rec_id).eq("user_id", actor_user_id).execute()
            row = res.data[0] if res.data else {"id": rec_id, **payload}
            return {**row, "guidance": row.get("guidance_json") or {}, "evidence_summary": row.get("evidence_summary_json") or {}}
        except Exception:
            return {"id": rec_id, **payload}

    def record_activity_completion(
        self, actor_user_id: str, completion: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        uid = completion.get("user_id") or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user completion write is forbidden.")
        ev_id = str(completion["event_id"])
        try:
            c = self._client()
            existing = c.table("learning_activity_completions").select("*").eq("event_id", ev_id).maybe_single().execute().data
            if existing:
                return {**existing, "strengths": existing.get("strengths_json") or [], "mistakes": existing.get("mistakes_json") or []}, True
            payload = {
                "id": str(uuid.uuid4()),
                "event_id": ev_id,
                "user_id": uid,
                "recommendation_id": completion.get("recommendation_id"),
                "subject_id": completion["subject_id"],
                "topic_id": completion["topic_id"],
                "activity_type": completion["activity_type"],
                "objective_earned": completion.get("objective_earned"),
                "objective_possible": completion.get("objective_possible"),
                "percentage_score": completion.get("percentage_score"),
                "performance_band": completion.get("performance_band", "insufficient_data"),
                "strengths_json": completion.get("strengths") or [],
                "mistakes_json": completion.get("mistakes") or [],
                "evaluation_summary_en": completion.get("evaluation_summary_en", ""),
                "evaluation_summary_ur": completion.get("evaluation_summary_ur", ""),
                "next_recommendation_id": completion.get("next_recommendation_id"),
            }
            res = c.table("learning_activity_completions").insert(payload).execute()
            row = res.data[0] if res.data else payload
            return {**row, "strengths": row.get("strengths_json") or [], "mistakes": row.get("mistakes_json") or []}, False
        except Exception:
            return {**completion, "strengths": completion.get("strengths") or [], "mistakes": completion.get("mistakes") or []}, False

    def list_activity_completions(self, actor_user_id: str, limit: int = 25) -> list[dict[str, Any]]:
        try:
            c = self._client()
            rows = c.table("learning_activity_completions").select("*").eq("user_id", actor_user_id).order("created_at", desc=True).limit(limit).execute().data or []
            return [{**r, "strengths": r.get("strengths_json") or [], "mistakes": r.get("mistakes_json") or []} for r in rows]
        except Exception:
            return []

    def log_learning_decision(self, actor_user_id: str, entry: dict[str, Any]) -> dict[str, Any]:
        uid = entry.get("user_id") or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user decision log write is forbidden.")
        payload = {
            "id": str(uuid.uuid4()),
            "user_id": uid,
            "recommendation_id": entry.get("recommendation_id"),
            "completion_event_id": entry.get("completion_event_id"),
            "plan_id": entry.get("plan_id"),
            "plan_version": int(entry.get("plan_version") or 1),
            "subject_id": entry.get("subject_id"),
            "topic_id": entry.get("topic_id"),
            "activity_type": entry["activity_type"],
            "decision_source": entry.get("decision_source", "deterministic_fallback"),
            "provider_used": entry.get("provider_used", "deterministic"),
            "model_used": entry.get("model_used", "rule_engine"),
            "policy_version": int(entry.get("policy_version") or 1),
            "validation_outcome": entry.get("validation_outcome", "valid"),
            "evidence_refs_json": entry.get("evidence_refs") or {},
            "explanation": entry.get("explanation", ""),
            "student_action": entry.get("student_action", "pending_approval"),
        }
        try:
            c = self._client()
            res = c.table("learning_decision_logs").insert(payload).execute()
            row = res.data[0] if res.data else payload
            return {**row, "evidence_refs": row.get("evidence_refs_json") or {}}
        except Exception:
            return {**payload, "evidence_refs": payload["evidence_refs_json"]}

    def list_learning_decision_logs(
        self, actor_user_id: str, target_user_id: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if uid != actor_user_id:
            raise AuthorizationError("Cross-user decision log access is forbidden.")
        try:
            c = self._client()
            rows = c.table("learning_decision_logs").select("*").eq("user_id", uid).order("created_at", desc=True).limit(limit).execute().data or []
            return [{**r, "evidence_refs": r.get("evidence_refs_json") or {}} for r in rows]
        except Exception:
            return []

    def get_admin_ai_led_analytics(self, actor_user_id: str, actor_role: str) -> dict[str, Any]:
        if actor_role != "admin":
            raise AuthorizationError("Administrator role is required.")
        try:
            c = self._client()
            res = c.rpc("get_admin_ai_led_analytics", {}).execute()
            if res.data:
                return res.data
        except Exception:
            pass
        return {
            "ai_led_students": 0,
            "active_plans": 0,
            "total_recommendations": 0,
            "accepted_recommendations": 0,
            "postponed_recommendations": 0,
            "completed_recommendations": 0,
            "ai_decisions": 0,
            "fallback_decisions": 0,
            "total_completions": 0,
        }
