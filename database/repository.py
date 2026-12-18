"""Unified Data Repository with Supabase PostgreSQL (RLS) and Local SQLite backends.

In production (AI_TUTOR_STORAGE_MODE=supabase), all authenticated reads/writes
execute through a per-user JWT-scoped Supabase client so PostgreSQL RLS enforces
row ownership and role rules natively.

In offline evaluation / automated tests (AI_TUTOR_STORAGE_MODE=local_sqlite),
a normalized SQLite store mirrors the exact schema, ownership checks, and
role-escalation guards.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import AppSettings
from database.supabase_client import create_anon_supabase_client, create_user_supabase_client


class RepositoryError(Exception):
    """Base repository error."""


class AuthorizationError(RepositoryError):
    """Raised when an operation violates role or ownership rules."""


class DuplicateSubmissionError(RepositoryError):
    """Raised when an idempotency submission_token is reused."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$", 1)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(actual, expected)


@dataclass
class AuthSession:
    user_id: str
    email: str
    display_name: str
    role: str
    access_token: str
    refresh_token: str = ""
    preferred_language: str = "en"
    onboarding_completed: bool = False


class LocalSQLiteRepository:
    """Offline SQLite repository mirroring Supabase tables and RLS ownership checks."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users_auth (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    reset_token TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    email TEXT,
                    display_name TEXT NOT NULL DEFAULT 'Learner',
                    role TEXT NOT NULL DEFAULT 'student',
                    preferred_language TEXT NOT NULL DEFAULT 'en',
                    onboarding_completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS student_profiles (
                    user_id TEXT PRIMARY KEY,
                    age_range TEXT,
                    education_background TEXT,
                    previous_schooling TEXT,
                    learning_goals TEXT,
                    learning_challenges TEXT,
                    current_learning_mode TEXT NOT NULL DEFAULT 'ai_led',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_preferences (
                    user_id TEXT PRIMARY KEY,
                    preferred_language TEXT NOT NULL DEFAULT 'en',
                    subjects_of_interest TEXT NOT NULL DEFAULT '[]',
                    daily_study_minutes INTEGER NOT NULL DEFAULT 30,
                    study_days_per_week INTEGER NOT NULL DEFAULT 5,
                    preferred_time_of_day TEXT NOT NULL DEFAULT 'afternoon',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS curriculum_overrides (
                    topic_id TEXT PRIMARY KEY,
                    subject_id TEXT NOT NULL,
                    chapter_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'published',
                    topic_json TEXT NOT NULL,
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS curriculum_versions (
                    id TEXT PRIMARY KEY,
                    topic_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    change_summary TEXT NOT NULL DEFAULT '',
                    authored_by TEXT,
                    reviewed_by TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_plans (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    active_version INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'proposed',
                    rationale_en TEXT NOT NULL DEFAULT '',
                    rationale_ur TEXT NOT NULL DEFAULT '',
                    plan_snapshot_json TEXT NOT NULL,
                    learner_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_plan_versions (
                    id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    plan_snapshot_json TEXT NOT NULL,
                    learner_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_plan_activities (
                    id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    sequence_order INTEGER NOT NULL,
                    recommended_date TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    completed_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_history (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    subject_id TEXT,
                    topic_id TEXT,
                    activity_type TEXT NOT NULL,
                    learning_mode TEXT NOT NULL DEFAULT 'student_led',
                    curriculum_version INTEGER NOT NULL DEFAULT 1,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    learning_mode TEXT NOT NULL DEFAULT 'ai_led',
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    duration_seconds INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS bookmarks (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(user_id, topic_id)
                );
                CREATE TABLE IF NOT EXISTS student_assessments (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    assessment_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    topic_id TEXT,
                    assessment_type TEXT NOT NULL,
                    submission_token TEXT NOT NULL,
                    curriculum_version INTEGER NOT NULL DEFAULT 1,
                    objective_earned REAL NOT NULL DEFAULT 0,
                    objective_possible REAL NOT NULL DEFAULT 0,
                    objective_percentage REAL NOT NULL DEFAULT 0,
                    subjective_count INTEGER NOT NULL DEFAULT 0,
                    answers_json TEXT NOT NULL DEFAULT '[]',
                    summary_json TEXT NOT NULL DEFAULT '{}',
                    submitted_at TEXT NOT NULL,
                    UNIQUE(user_id, submission_token)
                );
                CREATE TABLE IF NOT EXISTS topic_mastery (
                    user_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'not_started',
                    mastery_score REAL NOT NULL DEFAULT 0,
                    attempts_count INTEGER NOT NULL DEFAULT 0,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    total_questions INTEGER NOT NULL DEFAULT 0,
                    consistency_score REAL NOT NULL DEFAULT 0,
                    last_studied_at TEXT,
                    recommended_next_action TEXT DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, topic_id)
                );
                CREATE TABLE IF NOT EXISTS mastery_evidence (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_id TEXT,
                    difficulty TEXT NOT NULL DEFAULT 'beginner',
                    score_ratio REAL NOT NULL,
                    weight REAL NOT NULL DEFAULT 1.0,
                    notes TEXT DEFAULT '',
                    recorded_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_messages (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    subject_id TEXT,
                    topic_id TEXT,
                    conversation_type TEXT NOT NULL DEFAULT 'tutor',
                    language TEXT NOT NULL DEFAULT 'en',
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provider_used TEXT,
                    model_used TEXT,
                    retrieved_topic_ids TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mentor_interactions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'en',
                    evidence_snapshot_json TEXT NOT NULL DEFAULT '{}',
                    guidance_text TEXT NOT NULL,
                    recommendations_json TEXT NOT NULL DEFAULT '[]',
                    provider_used TEXT NOT NULL DEFAULT 'deterministic',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_usage_ledger (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    feature TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_provider_config (
                    provider_name TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    priority_order INTEGER NOT NULL DEFAULT 1,
                    free_model_id TEXT NOT NULL,
                    daily_request_limit INTEGER NOT NULL DEFAULT 500,
                    per_minute_request_limit INTEGER NOT NULL DEFAULT 15,
                    max_tokens_per_request INTEGER NOT NULL DEFAULT 800,
                    allow_paid_fallback INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS curriculum_audit_logs (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    before_json TEXT,
                    after_json TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS app_audit_logs (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_ai_quotas (
                    user_id TEXT PRIMARY KEY,
                    ai_enabled INTEGER NOT NULL DEFAULT 1,
                    daily_request_limit INTEGER NOT NULL DEFAULT 30,
                    daily_token_limit INTEGER NOT NULL DEFAULT 15000,
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS subject_generation_policies (
                    subject_id TEXT PRIMARY KEY,
                    auto_generate_enabled INTEGER NOT NULL DEFAULT 1,
                    require_admin_approval INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS generated_quiz_batches (
                    id TEXT PRIMARY KEY,
                    subject_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    batch_type TEXT NOT NULL,
                    trigger_mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    questions_json TEXT NOT NULL DEFAULT '[]',
                    generated_by TEXT NOT NULL DEFAULT 'nightly_job',
                    reviewed_by TEXT,
                    published_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS system_config (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS surprise_test_config (
                    id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    eligible_age_ranges_json TEXT NOT NULL DEFAULT '["6-9","10-13","14-17","18-24","25+"]',
                    eligible_subject_ids_json TEXT NOT NULL DEFAULT '[]',
                    min_learning_activities INTEGER NOT NULL DEFAULT 1,
                    generation_frequency_hours INTEGER NOT NULL DEFAULT 48,
                    questions_per_test INTEGER NOT NULL DEFAULT 5,
                    duration_minutes INTEGER NOT NULL DEFAULT 12,
                    difficulty_distribution_json TEXT NOT NULL DEFAULT '{"beginner":0.4,"intermediate":0.4,"advanced":0.2}',
                    max_pending_tests INTEGER NOT NULL DEFAULT 2,
                    min_interval_hours INTEGER NOT NULL DEFAULT 48,
                    availability_hours INTEGER NOT NULL DEFAULT 48,
                    first_reminder_hours INTEGER NOT NULL DEFAULT 24,
                    final_reminder_hours INTEGER NOT NULL DEFAULT 6,
                    max_generation_tokens INTEGER NOT NULL DEFAULT 1200,
                    max_evaluation_tokens INTEGER NOT NULL DEFAULT 600,
                    allow_reassignment INTEGER NOT NULL DEFAULT 1,
                    max_generation_retries INTEGER NOT NULL DEFAULT 2,
                    quiet_hours_json TEXT NOT NULL DEFAULT '{}',
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS surprise_test_assignments (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    topic_ids_json TEXT NOT NULL DEFAULT '[]',
                    test_format TEXT NOT NULL DEFAULT 'mcq',
                    difficulty TEXT NOT NULL DEFAULT 'adaptive',
                    language TEXT NOT NULL DEFAULT 'en',
                    curriculum_version TEXT NOT NULL DEFAULT 'v1',
                    questions_json TEXT NOT NULL DEFAULT '[]',
                    passage_json TEXT,
                    question_count INTEGER NOT NULL DEFAULT 5,
                    duration_minutes INTEGER NOT NULL DEFAULT 12,
                    status TEXT NOT NULL DEFAULT 'pending',
                    assigned_at TEXT NOT NULL,
                    available_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    started_at TEXT,
                    submitted_at TEXT,
                    expiry_reason TEXT,
                    status_history_json TEXT NOT NULL DEFAULT '[]',
                    draft_answers_json TEXT NOT NULL DEFAULT '{}',
                    answers_json TEXT NOT NULL DEFAULT '{}',
                    submission_token TEXT UNIQUE,
                    marks_obtained REAL,
                    max_marks REAL,
                    percentage_score REAL,
                    correct_count INTEGER,
                    incorrect_count INTEGER,
                    unanswered_count INTEGER,
                    scoring_method TEXT NOT NULL DEFAULT 'deterministic',
                    rubric_version TEXT NOT NULL DEFAULT 'v1',
                    result_summary_json TEXT NOT NULL DEFAULT '{}',
                    ai_tokens_used INTEGER NOT NULL DEFAULT 0,
                    reassigned_from_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sta_user_status ON surprise_test_assignments (user_id, status);
                CREATE INDEX IF NOT EXISTS idx_sta_user_assigned ON surprise_test_assignments (user_id, assigned_at DESC);
                CREATE TABLE IF NOT EXISTS ai_learning_policies (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT 'AI-Led Learning Policies',
                    description TEXT NOT NULL DEFAULT 'Administrator-controlled educational boundaries for the Next-Step Decision Engine.',
                    version INTEGER NOT NULL DEFAULT 1,
                    min_progression_score REAL NOT NULL DEFAULT 70.0,
                    min_progression_evidence INTEGER NOT NULL DEFAULT 2,
                    require_prerequisites INTEGER NOT NULL DEFAULT 1,
                    max_difficulty_increase INTEGER NOT NULL DEFAULT 1,
                    require_mastery_confirmation INTEGER NOT NULL DEFAULT 1,
                    min_mastery_activities INTEGER NOT NULL DEFAULT 2,
                    require_assessment_evidence INTEGER NOT NULL DEFAULT 1,
                    require_multiple_activity_types INTEGER NOT NULL DEFAULT 1,
                    revision_trigger_score REAL NOT NULL DEFAULT 55.0,
                    primary_recommendations_count INTEGER NOT NULL DEFAULT 1,
                    min_study_duration_min INTEGER NOT NULL DEFAULT 10,
                    max_study_duration_min INTEGER NOT NULL DEFAULT 30,
                    daily_suggested_minutes INTEGER NOT NULL DEFAULT 30,
                    max_consecutive_before_break INTEGER NOT NULL DEFAULT 3,
                    max_repeated_recommendations INTEGER NOT NULL DEFAULT 2,
                    allow_postponed_re_recommendation INTEGER NOT NULL DEFAULT 1,
                    revision_enabled INTEGER NOT NULL DEFAULT 1,
                    revision_interval_days INTEGER NOT NULL DEFAULT 7,
                    recurring_mistakes_trigger_revision INTEGER NOT NULL DEFAULT 1,
                    prioritize_weak_prerequisites INTEGER NOT NULL DEFAULT 1,
                    revision_before_major_assessment INTEGER NOT NULL DEFAULT 1,
                    decision_authority TEXT NOT NULL DEFAULT 'ai_led_standard',
                    daily_ai_recommendation_limit INTEGER NOT NULL DEFAULT 20,
                    daily_ai_evaluation_limit INTEGER NOT NULL DEFAULT 20,
                    max_ai_retries INTEGER NOT NULL DEFAULT 1,
                    performance_bands_json TEXT NOT NULL DEFAULT '{"gap_below":40,"developing_below":60,"progressing_below":80,"strong_below":90}',
                    updated_by TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_learning_policy_versions (
                    id TEXT PRIMARY KEY,
                    policy_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    updated_by TEXT,
                    change_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE (policy_id, version)
                );
                CREATE TABLE IF NOT EXISTS learning_recommendations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    plan_id TEXT,
                    plan_version INTEGER DEFAULT 1,
                    subject_id TEXT NOT NULL,
                    chapter_id TEXT,
                    topic_id TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    target_page TEXT NOT NULL DEFAULT 'subjects',
                    difficulty TEXT NOT NULL DEFAULT 'beginner',
                    estimated_minutes INTEGER NOT NULL DEFAULT 15,
                    learning_objective_en TEXT NOT NULL DEFAULT '',
                    learning_objective_ur TEXT NOT NULL DEFAULT '',
                    reason_en TEXT NOT NULL DEFAULT '',
                    reason_ur TEXT NOT NULL DEFAULT '',
                    guidance_json TEXT NOT NULL DEFAULT '{}',
                    evidence_summary_json TEXT NOT NULL DEFAULT '{}',
                    policy_version INTEGER NOT NULL DEFAULT 1,
                    validation_outcome TEXT NOT NULL DEFAULT 'valid',
                    validation_notes TEXT NOT NULL DEFAULT '',
                    decision_source TEXT NOT NULL DEFAULT 'deterministic_fallback',
                    provider_used TEXT NOT NULL DEFAULT 'deterministic',
                    model_used TEXT NOT NULL DEFAULT 'rule_engine',
                    status TEXT NOT NULL DEFAULT 'pending_approval',
                    student_action_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_activity_completions (
                    id TEXT PRIMARY KEY,
                    event_id TEXT UNIQUE NOT NULL,
                    user_id TEXT NOT NULL,
                    recommendation_id TEXT,
                    subject_id TEXT NOT NULL,
                    topic_id TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    objective_earned REAL,
                    objective_possible REAL,
                    percentage_score REAL,
                    performance_band TEXT NOT NULL DEFAULT 'insufficient_data',
                    strengths_json TEXT NOT NULL DEFAULT '[]',
                    mistakes_json TEXT NOT NULL DEFAULT '[]',
                    evaluation_summary_en TEXT NOT NULL DEFAULT '',
                    evaluation_summary_ur TEXT NOT NULL DEFAULT '',
                    next_recommendation_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learning_decision_logs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    recommendation_id TEXT,
                    completion_event_id TEXT,
                    plan_id TEXT,
                    plan_version INTEGER DEFAULT 1,
                    subject_id TEXT,
                    topic_id TEXT,
                    activity_type TEXT NOT NULL,
                    decision_source TEXT NOT NULL,
                    provider_used TEXT NOT NULL DEFAULT 'deterministic',
                    model_used TEXT NOT NULL DEFAULT 'rule_engine',
                    policy_version INTEGER NOT NULL DEFAULT 1,
                    validation_outcome TEXT NOT NULL DEFAULT 'valid',
                    evidence_refs_json TEXT NOT NULL DEFAULT '{}',
                    explanation TEXT NOT NULL DEFAULT '',
                    student_action TEXT NOT NULL DEFAULT 'pending_approval',
                    created_at TEXT NOT NULL
                );
                """
            )
            now = _utc_now_iso()
            conn.execute(
                """
                INSERT OR IGNORE INTO surprise_test_config (id, updated_at)
                VALUES ('default', ?)
                """,
                (now,),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO ai_learning_policies (id, updated_at)
                VALUES ('default', ?)
                """,
                (now,),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO system_config (key, value_json, updated_at)
                VALUES ('nightly_quiz_job', '{"mode": "automatic", "run_hour_utc": 0, "questions_per_subject": 2, "last_run_at": null}', ?)
                """,
                (now,),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO ai_provider_config
                (provider_name, enabled, priority_order, free_model_id, daily_request_limit, per_minute_request_limit, max_tokens_per_request, allow_paid_fallback, updated_at)
                VALUES ('groq', 1, 1, 'openai/gpt-oss-20b', 500, 15, 800, 0, ?),
                       ('gemini', 1, 2, 'gemini-3.5-flash-lite', 250, 10, 800, 0, ?)
                """,
                (now, now),
            )

    # --- Auth ---
    def signup(self, email: str, password: str, display_name: str, preferred_language: str = "en") -> AuthSession:
        email = email.strip().lower()
        if not email or "@" not in email:
            raise RepositoryError("Please enter a valid email address.")
        if len(password) < 8:
            raise RepositoryError("Password must be at least 8 characters long.")
        user_id = str(uuid.uuid4())
        now = _utc_now_iso()
        lang = "ur" if preferred_language == "ur" else "en"
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users_auth (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                    (user_id, email, _hash_password(password), now),
                )
                conn.execute(
                    "INSERT INTO profiles (id, email, display_name, role, preferred_language, onboarding_completed, created_at, updated_at) VALUES (?, ?, ?, 'student', ?, 0, ?, ?)",
                    (user_id, email, display_name.strip() or "Learner", lang, now, now),
                )
                conn.execute(
                    "INSERT INTO student_profiles (user_id, current_learning_mode, updated_at) VALUES (?, 'ai_led', ?)",
                    (user_id, now),
                )
                conn.execute(
                    "INSERT INTO learning_preferences (user_id, preferred_language, updated_at) VALUES (?, ?, ?)",
                    (user_id, lang, now),
                )
        except sqlite3.IntegrityError as exc:
            raise RepositoryError("An account with this email already exists.") from exc

        return AuthSession(
            user_id=user_id,
            email=email,
            display_name=display_name.strip() or "Learner",
            role="student",
            access_token=f"local-jwt-{user_id}",
            preferred_language=lang,
            onboarding_completed=False,
        )

    def login(self, email: str, password: str) -> AuthSession:
        email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users_auth WHERE email = ?", (email,)).fetchone()
            if not row or not _verify_password(password, row["password_hash"]):
                raise RepositoryError("Invalid email or password.")
            prof = conn.execute("SELECT * FROM profiles WHERE id = ?", (row["id"],)).fetchone()
            return AuthSession(
                user_id=prof["id"],
                email=prof["email"],
                display_name=prof["display_name"],
                role=prof["role"],
                access_token=f"local-jwt-{prof['id']}",
                preferred_language=prof["preferred_language"],
                onboarding_completed=bool(prof["onboarding_completed"]),
            )

    def request_password_reset(self, email: str) -> str:
        email = email.strip().lower()
        token = secrets.token_urlsafe(16)
        with self._connect() as conn:
            conn.execute("UPDATE users_auth SET reset_token = ? WHERE email = ?", (token, email))
        return "If an account exists for that email, password reset instructions have been issued."

    def complete_password_reset(
        self,
        new_password: str,
        auth_code: str | None = None,
        token_hash: str | None = None,
    ) -> str:
        if len(new_password) < 8:
            raise RepositoryError("Password must be at least 8 characters long.")
        token = auth_code or token_hash
        if not token:
            raise RepositoryError("Invalid or missing reset token.")
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM users_auth WHERE reset_token = ?", (token,)).fetchone()
            if not row:
                raise RepositoryError("Invalid or expired password reset link.")
            conn.execute(
                "UPDATE users_auth SET password_hash = ?, reset_token = NULL WHERE id = ?",
                (_hash_password(new_password), row["id"]),
            )
        return "Your password has been updated successfully! You can now log in with your new password."

    def provision_admin_trusted(self, email: str) -> bool:
        """Trusted administrative operation only (never exposed to student UI)."""
        email = email.strip().lower()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE profiles SET role = 'admin', updated_at = ? WHERE email = ?",
                (_utc_now_iso(), email),
            )
            return cur.rowcount > 0

    # --- Profile & Onboarding (strictly scoped to actor_user_id) ---
    def get_profile_bundle(self, actor_user_id: str, target_user_id: str) -> dict[str, Any]:
        if actor_user_id != target_user_id:
            raise AuthorizationError("Cross-user profile access is prohibited.")
        with self._connect() as conn:
            p = conn.execute("SELECT * FROM profiles WHERE id = ?", (target_user_id,)).fetchone()
            sp = conn.execute("SELECT * FROM student_profiles WHERE user_id = ?", (target_user_id,)).fetchone()
            lp = conn.execute("SELECT * FROM learning_preferences WHERE user_id = ?", (target_user_id,)).fetchone()
            if not p:
                raise RepositoryError("Profile not found.")
            return {
                "profile": dict(p),
                "student_profile": dict(sp) if sp else {},
                "preferences": {
                    **(dict(lp) if lp else {}),
                    "subjects_of_interest": json.loads(lp["subjects_of_interest"]) if lp else [],
                },
            }

    def update_profile_and_onboarding(
        self, actor_user_id: str, target_user_id: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        if actor_user_id != target_user_id:
            raise AuthorizationError("Cannot modify another learner's profile.")
        if "role" in data:
            raise AuthorizationError("Role self-modification is strictly prohibited.")
        now = _utc_now_iso()
        lang = "ur" if data.get("preferred_language") == "ur" else "en"
        mode = data.get("current_learning_mode", "ai_led")
        if mode not in ("student_led", "ai_led"):
            mode = "ai_led"
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE profiles
                SET display_name = COALESCE(?, display_name),
                    preferred_language = ?,
                    onboarding_completed = 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (data.get("display_name"), lang, now, target_user_id),
            )
            conn.execute(
                """
                INSERT INTO student_profiles
                (user_id, age_range, education_background, previous_schooling, learning_goals, learning_challenges, current_learning_mode, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    age_range=excluded.age_range,
                    education_background=excluded.education_background,
                    previous_schooling=excluded.previous_schooling,
                    learning_goals=excluded.learning_goals,
                    learning_challenges=excluded.learning_challenges,
                    current_learning_mode=excluded.current_learning_mode,
                    updated_at=excluded.updated_at
                """,
                (
                    target_user_id,
                    data.get("age_range", "10-13"),
                    data.get("education_background", ""),
                    data.get("previous_schooling", ""),
                    data.get("learning_goals", ""),
                    data.get("learning_challenges", ""),
                    mode,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO learning_preferences
                (user_id, preferred_language, subjects_of_interest, daily_study_minutes, study_days_per_week, preferred_time_of_day, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    preferred_language=excluded.preferred_language,
                    subjects_of_interest=excluded.subjects_of_interest,
                    daily_study_minutes=excluded.daily_study_minutes,
                    study_days_per_week=excluded.study_days_per_week,
                    preferred_time_of_day=excluded.preferred_time_of_day,
                    updated_at=excluded.updated_at
                """,
                (
                    target_user_id,
                    lang,
                    json.dumps(data.get("subjects_of_interest", ["math", "english", "urdu"])),
                    int(data.get("daily_study_minutes", 30)),
                    int(data.get("study_days_per_week", 5)),
                    data.get("preferred_time_of_day", "afternoon"),
                    now,
                ),
            )
        return self.get_profile_bundle(actor_user_id, target_user_id)

    def update_learning_mode(self, actor_user_id: str, mode: str) -> None:
        if mode not in ("student_led", "ai_led"):
            raise ValueError("Invalid learning mode.")
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                "UPDATE student_profiles SET current_learning_mode = ?, updated_at = ? WHERE user_id = ?",
                (mode, now, actor_user_id),
            )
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
        now = _utc_now_iso()
        with self._connect() as conn:
            if plan_id:
                existing = conn.execute(
                    "SELECT * FROM learning_plans WHERE id = ?", (plan_id,)
                ).fetchone()
                if not existing or existing["user_id"] != actor_user_id:
                    raise AuthorizationError("Cannot edit another learner's plan.")
                version = int(existing["active_version"]) + 1
                conn.execute(
                    """
                    UPDATE learning_plans
                    SET active_version = ?, status = ?, rationale_en = ?, rationale_ur = ?,
                        plan_snapshot_json = ?, learner_note = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        version,
                        status,
                        rationale_en,
                        rationale_ur,
                        json.dumps(activities),
                        learner_note,
                        now,
                        plan_id,
                        actor_user_id,
                    ),
                )
                conn.execute("DELETE FROM learning_plan_activities WHERE plan_id = ? AND user_id = ?", (plan_id, actor_user_id))
            else:
                plan_id = str(uuid.uuid4())
                version = 1
                conn.execute(
                    """
                    INSERT INTO learning_plans
                    (id, user_id, subject_id, active_version, status, rationale_en, rationale_ur, plan_snapshot_json, learner_note, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan_id,
                        actor_user_id,
                        subject_id,
                        version,
                        status,
                        rationale_en,
                        rationale_ur,
                        json.dumps(activities),
                        learner_note,
                        now,
                        now,
                    ),
                )

            conn.execute(
                """
                INSERT INTO learning_plan_versions
                (id, plan_id, user_id, version_number, status, plan_snapshot_json, learner_note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), plan_id, actor_user_id, version, status, json.dumps(activities), learner_note, now),
            )

            for idx, act in enumerate(activities, start=1):
                conn.execute(
                    """
                    INSERT INTO learning_plan_activities
                    (id, plan_id, user_id, topic_id, activity_type, sequence_order, recommended_date, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        act.get("id") or str(uuid.uuid4()),
                        plan_id,
                        actor_user_id,
                        act["topic_id"],
                        act.get("activity_type", "lesson"),
                        idx,
                        act.get("recommended_date"),
                        act.get("status", "pending"),
                        now,
                    ),
                )
        return self.get_learning_plan(actor_user_id, subject_id)  # type: ignore[return-value]

    def get_learning_plan(self, actor_user_id: str, subject_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            plan = conn.execute(
                "SELECT * FROM learning_plans WHERE user_id = ? AND subject_id = ? ORDER BY updated_at DESC LIMIT 1",
                (actor_user_id, subject_id),
            ).fetchone()
            if not plan:
                return None
            acts = conn.execute(
                "SELECT * FROM learning_plan_activities WHERE plan_id = ? AND user_id = ? ORDER BY sequence_order ASC",
                (plan["id"], actor_user_id),
            ).fetchall()
            versions = conn.execute(
                "SELECT version_number, status, learner_note, created_at FROM learning_plan_versions WHERE plan_id = ? AND user_id = ? ORDER BY version_number DESC",
                (plan["id"], actor_user_id),
            ).fetchall()
            return {
                **dict(plan),
                "activities": [dict(a) for a in acts],
                "versions": [dict(v) for v in versions],
            }

    def list_user_plans(self, actor_user_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT subject_id FROM learning_plans WHERE user_id = ?", (actor_user_id,)
            ).fetchall()
        plans = []
        for r in rows:
            p = self.get_learning_plan(actor_user_id, r["subject_id"])
            if p:
                plans.append(p)
        return plans

    def update_plan_activity_status(self, actor_user_id: str, activity_id: str, status: str) -> None:
        if status not in ("pending", "in_progress", "completed", "skipped", "revised"):
            raise ValueError("Invalid activity status.")
        now = _utc_now_iso()
        completed_at = now if status == "completed" else None
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE learning_plan_activities
                SET status = ?, completed_at = COALESCE(?, completed_at), updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (status, completed_at, now, activity_id, actor_user_id),
            )
            if cur.rowcount == 0:
                raise AuthorizationError("Activity not found or unauthorized.")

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
        attempt_id = str(uuid.uuid4())
        now = _utc_now_iso()
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO student_assessments
                    (id, user_id, assessment_id, subject_id, topic_id, assessment_type, submission_token,
                     curriculum_version, objective_earned, objective_possible, objective_percentage,
                     subjective_count, answers_json, summary_json, submitted_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        attempt_id,
                        actor_user_id,
                        assessment_id,
                        subject_id,
                        topic_id,
                        assessment_type,
                        submission_token,
                        curriculum_version,
                        objective_earned,
                        objective_possible,
                        objective_percentage,
                        subjective_count,
                        json.dumps(answers),
                        json.dumps(summary),
                        now,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateSubmissionError("This assessment submission was already recorded.") from exc
        return {"id": attempt_id, "submitted_at": now}

    def list_assessment_attempts(self, actor_user_id: str, target_user_id: str | None = None) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Cannot view another learner's assessment attempts.")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM student_assessments WHERE user_id = ? ORDER BY submitted_at DESC",
                (uid,),
            ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["answers"] = json.loads(d.pop("answers_json", "[]"))
            d["summary"] = json.loads(d.pop("summary_json", "{}"))
            results.append(d)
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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO mastery_evidence
                (id, user_id, topic_id, source_type, source_id, difficulty, score_ratio, weight, notes, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    topic_id,
                    source_type,
                    source_id,
                    difficulty,
                    max(0.0, min(1.0, float(score_ratio))),
                    float(weight),
                    notes,
                    _utc_now_iso(),
                ),
            )

    def list_mastery_evidence(self, actor_user_id: str, topic_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if topic_id:
                rows = conn.execute(
                    "SELECT * FROM mastery_evidence WHERE user_id = ? AND topic_id = ? ORDER BY recorded_at DESC",
                    (actor_user_id, topic_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM mastery_evidence WHERE user_id = ? ORDER BY recorded_at DESC",
                    (actor_user_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def upsert_topic_mastery(self, actor_user_id: str, record: dict[str, Any]) -> None:
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO topic_mastery
                (user_id, subject_id, topic_id, status, mastery_score, attempts_count, correct_count,
                 total_questions, consistency_score, last_studied_at, recommended_next_action, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, topic_id) DO UPDATE SET
                    status=excluded.status,
                    mastery_score=excluded.mastery_score,
                    attempts_count=excluded.attempts_count,
                    correct_count=excluded.correct_count,
                    total_questions=excluded.total_questions,
                    consistency_score=excluded.consistency_score,
                    last_studied_at=excluded.last_studied_at,
                    recommended_next_action=excluded.recommended_next_action,
                    updated_at=excluded.updated_at
                """,
                (
                    actor_user_id,
                    record["subject_id"],
                    record["topic_id"],
                    record["status"],
                    record["mastery_score"],
                    record["attempts_count"],
                    record["correct_count"],
                    record["total_questions"],
                    record["consistency_score"],
                    record.get("last_studied_at", now),
                    record.get("recommended_next_action", ""),
                    now,
                ),
            )

    def list_topic_mastery(self, actor_user_id: str, target_user_id: str | None = None) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Cannot access another learner's mastery records.")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM topic_mastery WHERE user_id = ? ORDER BY updated_at DESC", (uid,)
            ).fetchall()
        return [dict(r) for r in rows]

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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learning_history
                (id, user_id, subject_id, topic_id, activity_type, learning_mode, curriculum_version, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    subject_id,
                    topic_id,
                    activity_type,
                    learning_mode,
                    curriculum_version,
                    json.dumps(metadata or {}),
                    _utc_now_iso(),
                ),
            )

    def list_history(self, actor_user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM learning_history WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (actor_user_id, limit),
            ).fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json", "{}"))
            res.append(d)
        return res

    def toggle_bookmark(self, actor_user_id: str, topic_id: str, note: str = "") -> bool:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM bookmarks WHERE user_id = ? AND topic_id = ?", (actor_user_id, topic_id)
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
                return False
            conn.execute(
                "INSERT INTO bookmarks (id, user_id, topic_id, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), actor_user_id, topic_id, note, _utc_now_iso()),
            )
            return True

    def upsert_bookmark(self, actor_user_id: str, topic_id: str, note: str = "") -> None:
        """Create or update a bookmark with exact resume location (lesson/question/draft)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO bookmarks (id, user_id, topic_id, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, topic_id) DO UPDATE SET note=excluded.note, created_at=excluded.created_at
                """,
                (str(uuid.uuid4()), actor_user_id, topic_id, note, _utc_now_iso()),
            )

    def remove_bookmark(self, actor_user_id: str, topic_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM bookmarks WHERE user_id = ? AND topic_id = ?", (actor_user_id, topic_id))

    # --- Accumulated Daily Study Sessions ---
    def upsert_study_session(
        self, actor_user_id: str, session_id: str, duration_seconds: int, learning_mode: str = "ai_led"
    ) -> None:
        now = _utc_now_iso()
        dur = max(0, int(duration_seconds))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learning_sessions (id, user_id, learning_mode, started_at, ended_at, duration_seconds)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET ended_at=excluded.ended_at, duration_seconds=excluded.duration_seconds
                """,
                (session_id, actor_user_id, learning_mode, now, now, dur),
            )

    def get_today_study_seconds(
        self,
        actor_user_id: str,
        exclude_session_id: str | None = None,
        since_utc_iso: str | None = None,
    ) -> int:
        day_start = since_utc_iso or datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00+00:00")
        with self._connect() as conn:
            if exclude_session_id:
                row = conn.execute(
                    """
                    SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec
                    FROM learning_sessions
                    WHERE user_id = ? AND started_at >= ? AND id <> ?
                    """,
                    (actor_user_id, day_start, exclude_session_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec
                    FROM learning_sessions
                    WHERE user_id = ? AND started_at >= ?
                    """,
                    (actor_user_id, day_start),
                ).fetchone()
        return int(row["total_sec"]) if row else 0

    def list_bookmarks(self, actor_user_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM bookmarks WHERE user_id = ? ORDER BY created_at DESC", (actor_user_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # --- AI Conversations & Mentor ---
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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_messages
                (id, user_id, subject_id, topic_id, conversation_type, language, sender, content, provider_used, model_used, retrieved_topic_ids, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    subject_id,
                    topic_id,
                    conversation_type,
                    language,
                    sender,
                    content,
                    provider_used,
                    model_used,
                    json.dumps(retrieved_topic_ids or []),
                    _utc_now_iso(),
                ),
            )

    def clear_ai_messages(self, actor_user_id: str, topic_id: str | None = None) -> int:
        with self._connect() as conn:
            if topic_id:
                cur = conn.execute(
                    "DELETE FROM ai_messages WHERE user_id = ? AND topic_id = ?",
                    (actor_user_id, topic_id),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM ai_messages WHERE user_id = ?",
                    (actor_user_id,),
                )
            return int(cur.rowcount or 0)

    def list_ai_messages(
        self, actor_user_id: str, target_user_id: str | None = None, topic_id: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if actor_user_id != uid:
            raise AuthorizationError("Private learner conversations cannot be accessed by another user.")
        with self._connect() as conn:
            if topic_id:
                rows = conn.execute(
                    "SELECT * FROM ai_messages WHERE user_id = ? AND topic_id = ? ORDER BY created_at ASC LIMIT ?",
                    (uid, topic_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM ai_messages WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (uid, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def save_mentor_interaction(
        self,
        actor_user_id: str,
        language: str,
        evidence_snapshot: dict[str, Any],
        guidance_text: str,
        recommendations: list[str],
        provider_used: str = "deterministic",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO mentor_interactions
                (id, user_id, language, evidence_snapshot_json, guidance_text, recommendations_json, provider_used, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    language,
                    json.dumps(evidence_snapshot),
                    guidance_text,
                    json.dumps(recommendations),
                    provider_used,
                    _utc_now_iso(),
                ),
            )

    def list_mentor_interactions(self, actor_user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mentor_interactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (actor_user_id, limit),
            ).fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["recommendations"] = json.loads(d.pop("recommendations_json", "[]"))
            d["evidence_snapshot"] = json.loads(d.pop("evidence_snapshot_json", "{}"))
            res.append(d)
        return res

    # --- AI Usage Ledger ---
    def log_ai_usage(self, event: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_usage_ledger
                (id, user_id, provider, model, feature, prompt_tokens, completion_tokens, total_tokens, latency_ms, status, error_code, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    event.user_id,
                    event.provider,
                    event.model,
                    event.feature,
                    event.prompt_tokens,
                    event.completion_tokens,
                    event.total_tokens,
                    event.latency_ms,
                    event.status,
                    event.error_code,
                    event.created_at.isoformat(),
                ),
            )

    def count_ai_usage_since(self, user_id: str, since: datetime) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ai_usage_ledger WHERE user_id = ? AND status = 'success' AND created_at >= ?",
                (user_id, since.isoformat()),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    # --- Admin Curriculum Workflow & Governance ---
    def _require_admin(self, actor_role: str, actor_user_id: str, action: str, resource: str) -> None:
        if actor_role != "admin":
            self.log_app_audit(actor_user_id, action, resource, "denied", {"reason": "admin_required"})
            raise AuthorizationError("Administrator role is required for this action.")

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
        self._require_admin(actor_role, actor_user_id, f"curriculum_{status}", topic_data["id"])
        if status not in ("draft", "in_review", "published", "archived"):
            raise ValueError("Invalid publication status.")
        now = _utc_now_iso()
        topic_id = topic_data["id"]
        with self._connect() as conn:
            prev = conn.execute(
                "SELECT * FROM curriculum_overrides WHERE topic_id = ?", (topic_id,)
            ).fetchone()
            version_number = (int(prev["version_number"]) + 1) if prev else int(topic_data.get("curriculum_version", 1)) + 1
            updated_topic = {**topic_data, "status": status, "curriculum_version": version_number}
            conn.execute(
                """
                INSERT INTO curriculum_overrides (topic_id, subject_id, chapter_id, version_number, status, topic_json, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(topic_id) DO UPDATE SET
                    version_number=excluded.version_number,
                    status=excluded.status,
                    topic_json=excluded.topic_json,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (topic_id, subject_id, chapter_id, version_number, status, json.dumps(updated_topic), actor_user_id, now),
            )
            conn.execute(
                """
                INSERT INTO curriculum_versions (id, topic_id, version_number, status, snapshot_json, change_summary, authored_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), topic_id, version_number, status, json.dumps(updated_topic), change_summary, actor_user_id, now),
            )
            action = "publish" if status == "published" else ("archive" if status == "archived" else "update")
            conn.execute(
                """
                INSERT INTO curriculum_audit_logs (id, actor_id, entity_type, entity_id, action, before_json, after_json, created_at)
                VALUES (?, ?, 'topic', ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    topic_id,
                    action,
                    prev["topic_json"] if prev else None,
                    json.dumps(updated_topic),
                    now,
                ),
            )
        return updated_topic

    def list_curriculum_overrides(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM curriculum_overrides").fetchall()
        return {r["topic_id"]: json.loads(r["topic_json"]) for r in rows}

    def list_curriculum_audit_logs(self, actor_user_id: str, actor_role: str, limit: int = 30) -> list[dict[str, Any]]:
        self._require_admin(actor_role, actor_user_id, "read_curriculum_audit", "curriculum_audit_logs")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM curriculum_audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_admin_aggregate_analytics(self, actor_user_id: str, actor_role: str) -> dict[str, Any]:
        """Returns aggregate counts only — never private student conversations."""
        self._require_admin(actor_role, actor_user_id, "read_analytics", "aggregate_analytics")
        with self._connect() as conn:
            total_students = conn.execute("SELECT COUNT(*) FROM profiles WHERE role = 'student'").fetchone()[0]
            onboarded = conn.execute(
                "SELECT COUNT(*) FROM profiles WHERE role = 'student' AND onboarding_completed = 1"
            ).fetchone()[0]
            assessments = conn.execute("SELECT COUNT(*) FROM student_assessments").fetchone()[0]
            ai_reqs = conn.execute("SELECT COUNT(*) FROM ai_usage_ledger").fetchone()[0]
            ai_exhausted = conn.execute(
                "SELECT COUNT(*) FROM ai_usage_ledger WHERE status IN ('quota_exhausted', 'rate_limited')"
            ).fetchone()[0]
        return {
            "total_students": total_students,
            "onboarded_students": onboarded,
            "total_assessments_taken": assessments,
            "total_ai_requests": ai_reqs,
            "ai_quota_events": ai_exhausted,
        }

    def get_provider_configs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM ai_provider_config ORDER BY priority_order ASC").fetchall()
        return [dict(r) for r in rows]

    def update_provider_config(
        self, actor_user_id: str, actor_role: str, provider_name: str, enabled: bool, priority_order: int, daily_limit: int, model_id: str
    ) -> None:
        self._require_admin(actor_role, actor_user_id, "update_provider_config", provider_name)
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE ai_provider_config
                SET enabled = ?, priority_order = ?, daily_request_limit = ?, free_model_id = ?, allow_paid_fallback = 0, updated_at = ?
                WHERE provider_name = ?
                """,
                (1 if enabled else 0, int(priority_order), int(daily_limit), model_id.strip(), _utc_now_iso(), provider_name),
            )
        self.log_app_audit(actor_user_id, "update_provider_config", provider_name, "allowed", {"daily_limit": daily_limit})

    def log_app_audit(self, actor_id: str | None, action: str, resource: str, outcome: str, details: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO app_audit_logs (id, actor_id, action, resource, outcome, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), actor_id, action, resource, outcome, json.dumps(details), _utc_now_iso()),
            )

    def list_app_audit_logs(self, actor_user_id: str, actor_role: str, limit: int = 50) -> list[dict[str, Any]]:
        self._require_admin(actor_role, actor_user_id, "read_app_audit", "app_audit_logs")
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM app_audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def list_users_overview(self, actor_user_id: str, actor_role: str) -> list[dict[str, Any]]:
        self._require_admin(actor_role, actor_user_id, "read_users_overview", "profiles")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    p.id, p.email, p.display_name, p.role, p.preferred_language,
                    p.onboarding_completed, p.created_at,
                    sp.age_range, sp.current_learning_mode,
                    COALESCE(q.ai_enabled, 1) AS ai_enabled,
                    COALESCE(q.daily_request_limit, 30) AS daily_request_limit,
                    COALESCE(q.daily_token_limit, 15000) AS daily_token_limit,
                    (SELECT COUNT(*) FROM student_assessments sa WHERE sa.user_id = p.id) AS assessments_count,
                    (SELECT COALESCE(SUM(total_tokens), 0) FROM ai_usage_ledger u WHERE u.user_id = p.id) AS tokens_used_24h,
                    (SELECT COUNT(*) FROM ai_usage_ledger u WHERE u.user_id = p.id AND u.status = 'success') AS requests_used_24h
                FROM profiles p
                LEFT JOIN student_profiles sp ON sp.user_id = p.id
                LEFT JOIN user_ai_quotas q ON q.user_id = p.id
                ORDER BY p.created_at DESC
                """
            ).fetchall()
        return [{**dict(r), "ai_enabled": bool(r["ai_enabled"]), "onboarding_completed": bool(r["onboarding_completed"])} for r in rows]

    def list_recent_activities_admin(self, actor_user_id: str, actor_role: str, limit: int = 50) -> list[dict[str, Any]]:
        self._require_admin(actor_role, actor_user_id, "read_activities", "learning_history")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT h.id, p.display_name, p.email, h.subject_id, h.topic_id, h.activity_type, h.learning_mode, h.created_at
                FROM learning_history h
                LEFT JOIN profiles p ON p.id = h.user_id
                ORDER BY h.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_user_ai_quota(self, user_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM user_ai_quotas WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return {"user_id": user_id, "ai_enabled": True, "daily_request_limit": 30, "daily_token_limit": 15000}
        return {**dict(row), "ai_enabled": bool(row["ai_enabled"])}

    def upsert_user_ai_quota(
        self,
        actor_user_id: str,
        actor_role: str,
        target_user_id: str,
        ai_enabled: bool,
        daily_request_limit: int,
        daily_token_limit: int,
    ) -> None:
        self._require_admin(actor_role, actor_user_id, "update_user_ai_quota", target_user_id)
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_ai_quotas (user_id, ai_enabled, daily_request_limit, daily_token_limit, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    ai_enabled=excluded.ai_enabled,
                    daily_request_limit=excluded.daily_request_limit,
                    daily_token_limit=excluded.daily_token_limit,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (target_user_id, 1 if ai_enabled else 0, int(daily_request_limit), int(daily_token_limit), actor_user_id, now),
            )
        self.log_app_audit(
            actor_user_id,
            "update_user_ai_quota",
            target_user_id,
            "allowed",
            {"ai_enabled": ai_enabled, "daily_request_limit": daily_request_limit, "daily_token_limit": daily_token_limit},
        )

    def get_nightly_job_config(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM system_config WHERE key = 'nightly_quiz_job'").fetchone()
        if not row:
            return {
                "mode": "automatic",
                "run_hour_utc": 0,
                "questions_per_subject": 2,
                "email_approval_enabled": False,
                "last_run_at": None,
            }
        data = json.loads(row["value_json"])
        data.setdefault("email_approval_enabled", False)
        return data

    def update_nightly_job_config(
        self,
        actor_user_id: str | None,
        actor_role: str,
        mode: str,
        last_run_at: str | None = None,
        questions_per_subject: int | None = None,
        email_approval_enabled: bool | None = None,
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id or "system", "update_nightly_job_config", "nightly_quiz_job")
        if mode not in ("automatic", "manual"):
            raise ValueError("Mode must be 'automatic' or 'manual'.")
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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_config (key, value_json, updated_by, updated_at)
                VALUES ('nightly_quiz_job', ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_by=excluded.updated_by, updated_at=excluded.updated_at
                """,
                (json.dumps(updated), actor_user_id, _utc_now_iso()),
            )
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
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM system_config WHERE key = 'home_progress_chart_config'").fetchone()
        if not row:
            return default_cfg
        try:
            data = json.loads(row["value_json"])
            merged = {**default_cfg, **data}
            merged["weekly_schedule"] = {**default_cfg["weekly_schedule"], **(data.get("weekly_schedule") or {})}
            return merged
        except Exception:
            return default_cfg

    def update_home_chart_config(
        self,
        actor_user_id: str | None,
        actor_role: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id or "system", "update_home_chart_config", "home_progress_chart_config")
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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_config (key, value_json, updated_by, updated_at)
                VALUES ('home_progress_chart_config', ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_by=excluded.updated_by, updated_at=excluded.updated_at
                """,
                (json.dumps(updated), actor_user_id, _utc_now_iso()),
            )
        self.log_app_audit(
            actor_user_id,
            "update_home_chart_config",
            "home_progress_chart_config",
            "allowed",
            {"schedule_mode": sched_mode, "enabled": updated["enabled"]},
        )
        return updated

    def list_subject_generation_policies(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM subject_generation_policies").fetchall()
        return [
            {
                **dict(r),
                "auto_generate_enabled": bool(r["auto_generate_enabled"]),
                "require_admin_approval": bool(r["require_admin_approval"]),
            }
            for r in rows
        ]

    def upsert_subject_generation_policy(
        self,
        actor_user_id: str,
        actor_role: str,
        subject_id: str,
        auto_generate_enabled: bool,
        require_admin_approval: bool,
    ) -> None:
        self._require_admin(actor_role, actor_user_id, "update_subject_policy", subject_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO subject_generation_policies (subject_id, auto_generate_enabled, require_admin_approval, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(subject_id) DO UPDATE SET
                    auto_generate_enabled=excluded.auto_generate_enabled,
                    require_admin_approval=excluded.require_admin_approval,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (subject_id, 1 if auto_generate_enabled else 0, 1 if require_admin_approval else 0, actor_user_id, _utc_now_iso()),
            )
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
        self._require_admin(actor_role, actor_user_id or "nightly_job", "generate_quiz_batch", subject_id)
        batch_id = str(uuid.uuid4())
        now = _utc_now_iso()
        pub_at = now if status == "published" else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generated_quiz_batches
                (id, subject_id, topic_id, batch_type, trigger_mode, status, questions_json, generated_by, published_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (batch_id, subject_id, topic_id, batch_type, trigger_mode, status, json.dumps(questions), actor_user_id or "nightly_job", pub_at, now),
            )
        return {
            "id": batch_id,
            "subject_id": subject_id,
            "topic_id": topic_id,
            "batch_type": batch_type,
            "trigger_mode": trigger_mode,
            "status": status,
            "questions": questions,
            "created_at": now,
        }

    def list_generated_quiz_batches(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM generated_quiz_batches WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM generated_quiz_batches ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [{**dict(r), "questions": json.loads(r["questions_json"])} for r in rows]

    def review_generated_quiz_batch(
        self, actor_user_id: str, actor_role: str, batch_id: str, decision: str
    ) -> None:
        self._require_admin(actor_role, actor_user_id, f"quiz_batch_{decision}", batch_id)
        if decision not in ("published", "rejected"):
            raise ValueError("Decision must be 'published' or 'rejected'.")
        now = _utc_now_iso()
        pub_at = now if decision == "published" else None
        with self._connect() as conn:
            conn.execute(
                "UPDATE generated_quiz_batches SET status = ?, reviewed_by = ?, published_at = COALESCE(?, published_at) WHERE id = ?",
                (decision, actor_user_id, pub_at, batch_id),
            )
        self.log_app_audit(actor_user_id, f"quiz_batch_{decision}", batch_id, "allowed", {"decision": decision})

    # --- Diagnostic Retake Policy & Stopping Prior Plans ---
    def get_diagnostic_policy(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM system_config WHERE key = 'diagnostic_policy'").fetchone()
        if not row:
            return {"max_attempts": 2, "window_days": 7}
        return json.loads(row["value_json"])

    def update_diagnostic_policy(
        self, actor_user_id: str, actor_role: str, max_attempts: int, window_days: int
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id, "update_diagnostic_policy", "diagnostic_policy")
        policy = {"max_attempts": max(1, int(max_attempts)), "window_days": max(1, int(window_days))}
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_config (key, value_json, updated_by, updated_at)
                VALUES ('diagnostic_policy', ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_by=excluded.updated_by, updated_at=excluded.updated_at
                """,
                (json.dumps(policy), actor_user_id, _utc_now_iso()),
            )
        self.log_app_audit(actor_user_id, "update_diagnostic_policy", "diagnostic_policy", "allowed", policy)
        return policy

    def list_diagnostic_run_timestamps(self, actor_user_id: str, since_iso: str) -> list[str]:
        """Return timestamps of distinct diagnostic sessions taken by the user since `since_iso`."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT created_at, metadata_json
                FROM learning_history
                WHERE user_id = ? AND activity_type = 'diagnostic_completed' AND created_at >= ?
                ORDER BY created_at ASC
                """,
                (actor_user_id, since_iso),
            ).fetchall()
        seen_sessions: set[str] = set()
        timestamps: list[str] = []
        for r in rows:
            meta = json.loads(r["metadata_json"] or "{}")
            sid = meta.get("diagnostic_session_id") or r["created_at"][:16]
            if sid not in seen_sessions:
                seen_sessions.add(sid)
                timestamps.append(r["created_at"])
        return timestamps

    def archive_all_active_plans(self, actor_user_id: str, reason_note: str) -> int:
        """Stop all existing non-archived plans for a learner when they retake the diagnostic."""
        now = _utc_now_iso()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM learning_plans WHERE user_id = ? AND status NOT IN ('archived', 'completed')",
                (actor_user_id,),
            ).fetchall()
            if not rows:
                return 0
            for plan in rows:
                next_ver = int(plan["active_version"]) + 1
                conn.execute(
                    """
                    UPDATE learning_plans
                    SET status = 'archived', active_version = ?, learner_note = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (next_ver, reason_note, now, plan["id"], actor_user_id),
                )
                conn.execute(
                    """
                    INSERT INTO learning_plan_versions
                    (id, plan_id, user_id, version_number, status, plan_snapshot_json, learner_note, created_at)
                    VALUES (?, ?, ?, ?, 'superseded', ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), plan["id"], actor_user_id, next_ver, plan["plan_snapshot_json"], reason_note, now),
                )
                conn.execute(
                    """
                    UPDATE learning_plan_activities
                    SET status = 'skipped', updated_at = ?
                    WHERE plan_id = ? AND user_id = ? AND status IN ('pending', 'in_progress')
                    """,
                    (now, plan["id"], actor_user_id),
                )
        return len(rows)

    # --- Plan Regeneration Limit Policy & Single-Subject Plan Stop ---
    def get_plan_regeneration_policy(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM system_config WHERE key = 'plan_regeneration_policy'").fetchone()
        if not row:
            return {"max_attempts": 2, "window_days": 7}
        return json.loads(row["value_json"])

    def update_plan_regeneration_policy(
        self, actor_user_id: str, actor_role: str, max_attempts: int, window_days: int
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id, "update_plan_regen_policy", "plan_regeneration_policy")
        policy = {"max_attempts": max(1, int(max_attempts)), "window_days": max(1, int(window_days))}
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_config (key, value_json, updated_by, updated_at)
                VALUES ('plan_regeneration_policy', ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_by=excluded.updated_by, updated_at=excluded.updated_at
                """,
                (json.dumps(policy), actor_user_id, _utc_now_iso()),
            )
        self.log_app_audit(actor_user_id, "update_plan_regen_policy", "plan_regeneration_policy", "allowed", policy)
        return policy

    def list_plan_regeneration_timestamps(self, actor_user_id: str, since_iso: str) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT created_at, metadata_json
                FROM learning_history
                WHERE user_id = ? AND activity_type = 'plan_updated' AND created_at >= ?
                ORDER BY created_at ASC
                """,
                (actor_user_id, since_iso),
            ).fetchall()
        timestamps: list[str] = []
        for r in rows:
            meta = json.loads(r["metadata_json"] or "{}")
            if meta.get("action") == "regenerated":
                timestamps.append(r["created_at"])
        return timestamps

    def archive_subject_plan(self, actor_user_id: str, subject_id: str, reason_note: str) -> bool:
        """Stop/archive the active plan for a single subject with an explicit stop date note."""
        now = _utc_now_iso()
        with self._connect() as conn:
            plan = conn.execute(
                """
                SELECT * FROM learning_plans
                WHERE user_id = ? AND subject_id = ? AND status NOT IN ('archived', 'completed')
                ORDER BY updated_at DESC LIMIT 1
                """,
                (actor_user_id, subject_id),
            ).fetchone()
            if not plan:
                return False
            next_ver = int(plan["active_version"]) + 1
            conn.execute(
                """
                UPDATE learning_plans
                SET status = 'archived', active_version = ?, learner_note = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (next_ver, reason_note, now, plan["id"], actor_user_id),
            )
            conn.execute(
                """
                INSERT INTO learning_plan_versions
                (id, plan_id, user_id, version_number, status, plan_snapshot_json, learner_note, created_at)
                VALUES (?, ?, ?, ?, 'superseded', ?, ?, ?)
                """,
                (str(uuid.uuid4()), plan["id"], actor_user_id, next_ver, plan["plan_snapshot_json"], reason_note, now),
            )
            conn.execute(
                """
                UPDATE learning_plan_activities
                SET status = 'skipped', updated_at = ?
                WHERE plan_id = ? AND user_id = ? AND status IN ('pending', 'in_progress')
                """,
                (now, plan["id"], actor_user_id),
            )
        return True

    # --- Surprise Test Intelligence Configuration & Assignments ---
    def _require_ownership(self, actor_user_id: str, owner_user_id: str, resource: str) -> None:
        if actor_user_id != owner_user_id:
            self.log_app_audit(actor_user_id, "ownership_denied", resource, "denied", {"owner_id": owner_user_id})
            raise AuthorizationError("Cross-user access to private learner records is forbidden.")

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

    def get_surprise_test_config(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM surprise_test_config WHERE id = 'default'").fetchone()
        if not row:
            return self._default_surprise_config()
        r = dict(row)
        return {
            "id": r["id"],
            "enabled": bool(r["enabled"]),
            "eligible_age_ranges": json.loads(r.get("eligible_age_ranges_json") or '["6-9","10-13","14-17","18-24","25+"]'),
            "eligible_subject_ids": json.loads(r.get("eligible_subject_ids_json") or "[]"),
            "min_learning_activities": int(r["min_learning_activities"]),
            "generation_frequency_hours": int(r["generation_frequency_hours"]),
            "questions_per_test": int(r["questions_per_test"]),
            "duration_minutes": int(r["duration_minutes"]),
            "difficulty_distribution": json.loads(r.get("difficulty_distribution_json") or '{"beginner":0.4,"intermediate":0.4,"advanced":0.2}'),
            "max_pending_tests": int(r["max_pending_tests"]),
            "min_interval_hours": int(r["min_interval_hours"]),
            "availability_hours": int(r["availability_hours"]),
            "first_reminder_hours": int(r["first_reminder_hours"]),
            "final_reminder_hours": int(r["final_reminder_hours"]),
            "max_generation_tokens": int(r["max_generation_tokens"]),
            "max_evaluation_tokens": int(r["max_evaluation_tokens"]),
            "allow_reassignment": bool(r["allow_reassignment"]),
            "max_generation_retries": int(r["max_generation_retries"]),
            "quiet_hours": json.loads(r.get("quiet_hours_json") or "{}"),
            "updated_by": r.get("updated_by"),
            "updated_at": r.get("updated_at"),
        }

    def update_surprise_test_config(
        self, actor_user_id: str, actor_role: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id, "update_surprise_test_config", "surprise_test_config")
        current = self.get_surprise_test_config()
        merged = {**current, **updates}
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO surprise_test_config (
                    id, enabled, eligible_age_ranges_json, eligible_subject_ids_json,
                    min_learning_activities, generation_frequency_hours, questions_per_test,
                    duration_minutes, difficulty_distribution_json, max_pending_tests,
                    min_interval_hours, availability_hours, first_reminder_hours,
                    final_reminder_hours, max_generation_tokens, max_evaluation_tokens,
                    allow_reassignment, max_generation_retries, quiet_hours_json,
                    updated_by, updated_at
                ) VALUES ('default', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    enabled=excluded.enabled,
                    eligible_age_ranges_json=excluded.eligible_age_ranges_json,
                    eligible_subject_ids_json=excluded.eligible_subject_ids_json,
                    min_learning_activities=excluded.min_learning_activities,
                    generation_frequency_hours=excluded.generation_frequency_hours,
                    questions_per_test=excluded.questions_per_test,
                    duration_minutes=excluded.duration_minutes,
                    difficulty_distribution_json=excluded.difficulty_distribution_json,
                    max_pending_tests=excluded.max_pending_tests,
                    min_interval_hours=excluded.min_interval_hours,
                    availability_hours=excluded.availability_hours,
                    first_reminder_hours=excluded.first_reminder_hours,
                    final_reminder_hours=excluded.final_reminder_hours,
                    max_generation_tokens=excluded.max_generation_tokens,
                    max_evaluation_tokens=excluded.max_evaluation_tokens,
                    allow_reassignment=excluded.allow_reassignment,
                    max_generation_retries=excluded.max_generation_retries,
                    quiet_hours_json=excluded.quiet_hours_json,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (
                    1 if merged.get("enabled", True) else 0,
                    json.dumps(merged.get("eligible_age_ranges", ["6-9", "10-13", "14-17", "18-24", "25+"])),
                    json.dumps(merged.get("eligible_subject_ids", [])),
                    max(0, int(merged.get("min_learning_activities", 1))),
                    max(1, int(merged.get("generation_frequency_hours", 48))),
                    max(1, min(20, int(merged.get("questions_per_test", 5)))),
                    max(3, min(60, int(merged.get("duration_minutes", 12)))),
                    json.dumps(merged.get("difficulty_distribution", {"beginner": 0.4, "intermediate": 0.4, "advanced": 0.2})),
                    max(1, min(10, int(merged.get("max_pending_tests", 2)))),
                    max(1, int(merged.get("min_interval_hours", 48))),
                    max(1, int(merged.get("availability_hours", 48))),
                    max(1, int(merged.get("first_reminder_hours", 24))),
                    max(1, int(merged.get("final_reminder_hours", 6))),
                    max(100, int(merged.get("max_generation_tokens", 1200))),
                    max(100, int(merged.get("max_evaluation_tokens", 600))),
                    1 if merged.get("allow_reassignment", True) else 0,
                    max(0, min(5, int(merged.get("max_generation_retries", 2)))),
                    json.dumps(merged.get("quiet_hours", {})),
                    actor_user_id,
                    now,
                ),
            )
        self.log_app_audit(actor_user_id, "update_surprise_test_config", "surprise_test_config", "allowed", updates)
        return self.get_surprise_test_config()

    @staticmethod
    def _deserialize_surprise_assignment(row: Any) -> dict[str, Any]:
        r = dict(row)
        return {
            "id": r["id"],
            "user_id": r["user_id"],
            "subject_id": r["subject_id"],
            "topic_ids": json.loads(r.get("topic_ids_json") or "[]"),
            "test_format": r["test_format"],
            "difficulty": r["difficulty"],
            "language": r["language"],
            "curriculum_version": r.get("curriculum_version") or "v1",
            "questions": json.loads(r.get("questions_json") or "[]"),
            "passage": json.loads(r["passage_json"]) if r.get("passage_json") else None,
            "question_count": int(r.get("question_count") or 0),
            "duration_minutes": int(r.get("duration_minutes") or 12),
            "status": r["status"],
            "assigned_at": r["assigned_at"],
            "available_from": r["available_from"],
            "expires_at": r["expires_at"],
            "started_at": r.get("started_at"),
            "submitted_at": r.get("submitted_at"),
            "expiry_reason": r.get("expiry_reason"),
            "status_history": json.loads(r.get("status_history_json") or "[]"),
            "draft_answers": json.loads(r.get("draft_answers_json") or "{}"),
            "answers": json.loads(r.get("answers_json") or "{}"),
            "submission_token": r.get("submission_token"),
            "marks_obtained": r.get("marks_obtained"),
            "max_marks": r.get("max_marks"),
            "percentage_score": r.get("percentage_score"),
            "correct_count": r.get("correct_count"),
            "incorrect_count": r.get("incorrect_count"),
            "unanswered_count": r.get("unanswered_count"),
            "scoring_method": r.get("scoring_method") or "deterministic",
            "rubric_version": r.get("rubric_version") or "v1",
            "result_summary": json.loads(r.get("result_summary_json") or "{}"),
            "ai_tokens_used": int(r.get("ai_tokens_used") or 0),
            "reassigned_from_id": r.get("reassigned_from_id"),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }

    def create_surprise_assignment(
        self, actor_user_id: str, assignment: dict[str, Any]
    ) -> dict[str, Any]:
        target_user_id = assignment.get("user_id") or actor_user_id
        if target_user_id != actor_user_id:
            self._require_ownership(actor_user_id, target_user_id, "create_surprise_assignment")
        assignment_id = assignment.get("id") or str(uuid.uuid4())
        now = _utc_now_iso()
        assigned_at = assignment.get("assigned_at") or now
        available_from = assignment.get("available_from") or assigned_at
        expires_at = assignment["expires_at"]
        questions = assignment.get("questions") or []
        status = assignment.get("status") or "pending"
        history = assignment.get("status_history") or [
            {"from": None, "to": status, "at": assigned_at, "reason": "assigned_by_ai_tutor"}
        ]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO surprise_test_assignments (
                    id, user_id, subject_id, topic_ids_json, test_format, difficulty, language,
                    curriculum_version, questions_json, passage_json, question_count, duration_minutes,
                    status, assigned_at, available_from, expires_at, status_history_json,
                    ai_tokens_used, reassigned_from_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id,
                    target_user_id,
                    assignment["subject_id"],
                    json.dumps(assignment.get("topic_ids") or []),
                    assignment.get("test_format") or "mcq",
                    assignment.get("difficulty") or "adaptive",
                    assignment.get("language") or "en",
                    assignment.get("curriculum_version") or "v1",
                    json.dumps(questions),
                    json.dumps(assignment["passage"]) if assignment.get("passage") else None,
                    int(assignment.get("question_count") or len(questions)),
                    int(assignment.get("duration_minutes") or 12),
                    status,
                    assigned_at,
                    available_from,
                    expires_at,
                    json.dumps(history),
                    int(assignment.get("ai_tokens_used") or 0),
                    assignment.get("reassigned_from_id"),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM surprise_test_assignments WHERE id = ?", (assignment_id,)).fetchone()
        return self._deserialize_surprise_assignment(row)

    def list_surprise_assignments(
        self,
        actor_user_id: str,
        target_user_id: str | None = None,
        status: str | None = None,
        actor_role: str = "student",
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        if uid != actor_user_id:
            self._require_ownership(actor_user_id, uid, "list_surprise_assignments")
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    """
                    SELECT * FROM surprise_test_assignments
                    WHERE user_id = ? AND status = ?
                    ORDER BY assigned_at DESC
                    """,
                    (uid, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM surprise_test_assignments
                    WHERE user_id = ?
                    ORDER BY assigned_at DESC
                    """,
                    (uid,),
                ).fetchall()
        return [self._deserialize_surprise_assignment(r) for r in rows]

    def get_surprise_assignment(
        self, actor_user_id: str, assignment_id: str, actor_role: str = "student"
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM surprise_test_assignments WHERE id = ?", (assignment_id,)
            ).fetchone()
        if not row:
            return None
        if row["user_id"] != actor_user_id and actor_role != "admin":
            self._require_ownership(actor_user_id, row["user_id"], f"surprise_assignment:{assignment_id}")
        return self._deserialize_surprise_assignment(row)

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
            self._require_ownership(actor_user_id, existing["user_id"], f"update_surprise_assignment:{assignment_id}")

        col_map = {
            "status": ("status", lambda v: v),
            "started_at": ("started_at", lambda v: v),
            "submitted_at": ("submitted_at", lambda v: v),
            "expiry_reason": ("expiry_reason", lambda v: v),
            "status_history": ("status_history_json", json.dumps),
            "draft_answers": ("draft_answers_json", json.dumps),
            "answers": ("answers_json", json.dumps),
            "submission_token": ("submission_token", lambda v: v),
            "marks_obtained": ("marks_obtained", lambda v: v),
            "max_marks": ("max_marks", lambda v: v),
            "percentage_score": ("percentage_score", lambda v: v),
            "correct_count": ("correct_count", lambda v: v),
            "incorrect_count": ("incorrect_count", lambda v: v),
            "unanswered_count": ("unanswered_count", lambda v: v),
            "scoring_method": ("scoring_method", lambda v: v),
            "rubric_version": ("rubric_version", lambda v: v),
            "result_summary": ("result_summary_json", json.dumps),
            "ai_tokens_used": ("ai_tokens_used", lambda v: int(v)),
            "expires_at": ("expires_at", lambda v: v),
        }
        set_clauses: list[str] = []
        values: list[Any] = []
        for k, v in updates.items():
            if k in col_map:
                col_name, serializer = col_map[k]
                set_clauses.append(f"{col_name} = ?")
                values.append(serializer(v) if v is not None else None)
        set_clauses.append("updated_at = ?")
        values.append(_utc_now_iso())
        values.append(assignment_id)

        try:
            with self._connect() as conn:
                conn.execute(
                    f"UPDATE surprise_test_assignments SET {', '.join(set_clauses)} WHERE id = ?",
                    tuple(values),
                )
                row = conn.execute("SELECT * FROM surprise_test_assignments WHERE id = ?", (assignment_id,)).fetchone()
        except sqlite3.IntegrityError as exc:
            if "submission_token" in str(exc).lower() or "unique" in str(exc).lower():
                raise DuplicateSubmissionError("This surprise test submission has already been recorded.") from exc
            raise RepositoryError(str(exc)) from exc
        return self._deserialize_surprise_assignment(row)

    def get_admin_surprise_test_analytics(
        self, actor_user_id: str, actor_role: str
    ) -> dict[str, Any]:
        """Returns aggregate-only Surprise Test metrics — never exposes private student responses."""
        self._require_admin(actor_role, actor_user_id, "read_surprise_test_analytics", "surprise_test_assignments")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT subject_id, status, marks_obtained, max_marks, ai_tokens_used
                FROM surprise_test_assignments
                """
            ).fetchall()
        total_assigned = len(rows)
        counts = {"pending": 0, "in_progress": 0, "attempted": 0, "skipped": 0, "expired": 0, "cancelled": 0, "interrupted": 0}
        total_tokens = 0
        by_subject: dict[str, dict[str, Any]] = {}
        for r in rows:
            st = r["status"]
            if st in counts:
                counts[st] += 1
            total_tokens += int(r["ai_tokens_used"] or 0)
            sid = r["subject_id"]
            if sid not in by_subject:
                by_subject[sid] = {"subject_id": sid, "assigned": 0, "attempted": 0, "skipped": 0, "marks_obtained": 0.0, "max_marks": 0.0}
            by_subject[sid]["assigned"] += 1
            if st == "attempted":
                by_subject[sid]["attempted"] += 1
                by_subject[sid]["marks_obtained"] += float(r["marks_obtained"] or 0.0)
                by_subject[sid]["max_marks"] += float(r["max_marks"] or 0.0)
            elif st == "skipped":
                by_subject[sid]["skipped"] += 1

        subject_summary = []
        for sid, sdata in sorted(by_subject.items()):
            avg_pct = round((sdata["marks_obtained"] / sdata["max_marks"]) * 100.0, 1) if sdata["max_marks"] > 0 else None
            subject_summary.append({
                "subject_id": sid,
                "assigned": sdata["assigned"],
                "attempted": sdata["attempted"],
                "skipped": sdata["skipped"],
                "avg_score_pct": avg_pct,
            })

        return {
            "total_assigned": total_assigned,
            "total_attempted": counts["attempted"],
            "total_skipped": counts["skipped"],
            "total_pending": counts["pending"],
            "total_in_progress": counts["in_progress"],
            "total_expired": counts["expired"],
            "total_cancelled": counts["cancelled"],
            "total_interrupted": counts["interrupted"],
            "total_ai_tokens": total_tokens,
            "by_subject": subject_summary,
        }

    # --- AI-Led Personalized Learning Policies, Recommendations, Completions & Decision Audit ---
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
            "performance_bands": {
                "gap_below": 40,
                "developing_below": 60,
                "progressing_below": 80,
                "strong_below": 90,
            },
            "updated_by": None,
            "updated_at": None,
        }

    def get_ai_learning_policy(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM ai_learning_policies WHERE id = 'default'").fetchone()
        if not row:
            return self._default_ai_learning_policy()
        r = dict(row)
        return {
            "id": r["id"],
            "name": r["name"],
            "description": r["description"],
            "version": int(r["version"]),
            "min_progression_score": float(r["min_progression_score"]),
            "min_progression_evidence": int(r["min_progression_evidence"]),
            "require_prerequisites": bool(r["require_prerequisites"]),
            "max_difficulty_increase": int(r["max_difficulty_increase"]),
            "require_mastery_confirmation": bool(r["require_mastery_confirmation"]),
            "min_mastery_activities": int(r["min_mastery_activities"]),
            "require_assessment_evidence": bool(r["require_assessment_evidence"]),
            "require_multiple_activity_types": bool(r["require_multiple_activity_types"]),
            "revision_trigger_score": float(r["revision_trigger_score"]),
            "primary_recommendations_count": int(r["primary_recommendations_count"]),
            "min_study_duration_min": int(r["min_study_duration_min"]),
            "max_study_duration_min": int(r["max_study_duration_min"]),
            "daily_suggested_minutes": int(r["daily_suggested_minutes"]),
            "max_consecutive_before_break": int(r["max_consecutive_before_break"]),
            "max_repeated_recommendations": int(r["max_repeated_recommendations"]),
            "allow_postponed_re_recommendation": bool(r["allow_postponed_re_recommendation"]),
            "revision_enabled": bool(r["revision_enabled"]),
            "revision_interval_days": int(r["revision_interval_days"]),
            "recurring_mistakes_trigger_revision": bool(r["recurring_mistakes_trigger_revision"]),
            "prioritize_weak_prerequisites": bool(r["prioritize_weak_prerequisites"]),
            "revision_before_major_assessment": bool(r["revision_before_major_assessment"]),
            "decision_authority": r["decision_authority"],
            "daily_ai_recommendation_limit": int(r["daily_ai_recommendation_limit"]),
            "daily_ai_evaluation_limit": int(r["daily_ai_evaluation_limit"]),
            "max_ai_retries": int(r["max_ai_retries"]),
            "performance_bands": json.loads(r.get("performance_bands_json") or '{"gap_below":40,"developing_below":60,"progressing_below":80,"strong_below":90}'),
            "updated_by": r.get("updated_by"),
            "updated_at": r.get("updated_at"),
        }

    def update_ai_learning_policy(
        self,
        actor_user_id: str,
        actor_role: str,
        updates: dict[str, Any],
        change_note: str = "",
    ) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id, "update_ai_learning_policy", "ai_learning_policies")
        cur = self.get_ai_learning_policy()
        merged = {**cur, **updates}
        next_ver = int(cur.get("version", 1)) + 1
        auth_val = str(merged.get("decision_authority", "ai_led_standard"))
        if auth_val not in ("guided", "ai_led_standard", "ai_led_strict"):
            raise ValueError("Invalid decision_authority.")
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_learning_policies (
                    id, version, min_progression_score, min_progression_evidence, require_prerequisites,
                    max_difficulty_increase, require_mastery_confirmation, min_mastery_activities,
                    require_assessment_evidence, require_multiple_activity_types, revision_trigger_score,
                    primary_recommendations_count, min_study_duration_min, max_study_duration_min,
                    daily_suggested_minutes, max_consecutive_before_break, max_repeated_recommendations,
                    allow_postponed_re_recommendation, revision_enabled, revision_interval_days,
                    recurring_mistakes_trigger_revision, prioritize_weak_prerequisites,
                    revision_before_major_assessment, decision_authority, daily_ai_recommendation_limit,
                    daily_ai_evaluation_limit, max_ai_retries, performance_bands_json, updated_by, updated_at
                ) VALUES ('default', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    version=excluded.version,
                    min_progression_score=excluded.min_progression_score,
                    min_progression_evidence=excluded.min_progression_evidence,
                    require_prerequisites=excluded.require_prerequisites,
                    max_difficulty_increase=excluded.max_difficulty_increase,
                    require_mastery_confirmation=excluded.require_mastery_confirmation,
                    min_mastery_activities=excluded.min_mastery_activities,
                    require_assessment_evidence=excluded.require_assessment_evidence,
                    require_multiple_activity_types=excluded.require_multiple_activity_types,
                    revision_trigger_score=excluded.revision_trigger_score,
                    primary_recommendations_count=excluded.primary_recommendations_count,
                    min_study_duration_min=excluded.min_study_duration_min,
                    max_study_duration_min=excluded.max_study_duration_min,
                    daily_suggested_minutes=excluded.daily_suggested_minutes,
                    max_consecutive_before_break=excluded.max_consecutive_before_break,
                    max_repeated_recommendations=excluded.max_repeated_recommendations,
                    allow_postponed_re_recommendation=excluded.allow_postponed_re_recommendation,
                    revision_enabled=excluded.revision_enabled,
                    revision_interval_days=excluded.revision_interval_days,
                    recurring_mistakes_trigger_revision=excluded.recurring_mistakes_trigger_revision,
                    prioritize_weak_prerequisites=excluded.prioritize_weak_prerequisites,
                    revision_before_major_assessment=excluded.revision_before_major_assessment,
                    decision_authority=excluded.decision_authority,
                    daily_ai_recommendation_limit=excluded.daily_ai_recommendation_limit,
                    daily_ai_evaluation_limit=excluded.daily_ai_evaluation_limit,
                    max_ai_retries=excluded.max_ai_retries,
                    performance_bands_json=excluded.performance_bands_json,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (
                    next_ver,
                    max(30.0, min(100.0, float(merged.get("min_progression_score", 70.0)))),
                    max(1, min(10, int(merged.get("min_progression_evidence", 2)))),
                    1 if merged.get("require_prerequisites", True) else 0,
                    max(0, min(2, int(merged.get("max_difficulty_increase", 1)))),
                    1 if merged.get("require_mastery_confirmation", True) else 0,
                    max(2, min(10, int(merged.get("min_mastery_activities", 2)))),
                    1 if merged.get("require_assessment_evidence", True) else 0,
                    1 if merged.get("require_multiple_activity_types", True) else 0,
                    max(10.0, min(90.0, float(merged.get("revision_trigger_score", 55.0)))),
                    max(1, min(3, int(merged.get("primary_recommendations_count", 1)))),
                    max(5, min(60, int(merged.get("min_study_duration_min", 10)))),
                    max(10, min(120, int(merged.get("max_study_duration_min", 30)))),
                    max(10, min(240, int(merged.get("daily_suggested_minutes", 30)))),
                    max(1, min(10, int(merged.get("max_consecutive_before_break", 3)))),
                    max(1, min(5, int(merged.get("max_repeated_recommendations", 2)))),
                    1 if merged.get("allow_postponed_re_recommendation", True) else 0,
                    1 if merged.get("revision_enabled", True) else 0,
                    max(1, min(90, int(merged.get("revision_interval_days", 7)))),
                    1 if merged.get("recurring_mistakes_trigger_revision", True) else 0,
                    1 if merged.get("prioritize_weak_prerequisites", True) else 0,
                    1 if merged.get("revision_before_major_assessment", True) else 0,
                    auth_val,
                    max(1, min(500, int(merged.get("daily_ai_recommendation_limit", 20)))),
                    max(1, min(500, int(merged.get("daily_ai_evaluation_limit", 20)))),
                    max(0, min(3, int(merged.get("max_ai_retries", 1)))),
                    json.dumps(merged.get("performance_bands") or {"gap_below": 40, "developing_below": 60, "progressing_below": 80, "strong_below": 90}),
                    actor_user_id,
                    now,
                ),
            )
            row_after = conn.execute("SELECT * FROM ai_learning_policies WHERE id = 'default'").fetchone()
            saved_snap = dict(row_after) if row_after else {}
            conn.execute(
                """
                INSERT INTO ai_learning_policy_versions (id, policy_id, version, snapshot_json, updated_by, change_note, created_at)
                VALUES (?, 'default', ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), next_ver, json.dumps(saved_snap), actor_user_id, change_note, now),
            )
        saved = self.get_ai_learning_policy()
        self.log_app_audit(actor_user_id, "update_ai_learning_policy", "ai_learning_policies", "allowed", {"version": next_ver, "note": change_note})
        return saved

    @staticmethod
    def _deserialize_recommendation(row: Any) -> dict[str, Any]:
        r = dict(row)
        return {
            **r,
            "guidance": json.loads(r.get("guidance_json") or "{}"),
            "evidence_summary": json.loads(r.get("evidence_summary_json") or "{}"),
        }

    def create_learning_recommendation(self, actor_user_id: str, rec: dict[str, Any]) -> dict[str, Any]:
        uid = rec.get("user_id") or actor_user_id
        self._require_ownership(actor_user_id, uid, "create_learning_recommendation")
        rec_id = rec.get("id") or str(uuid.uuid4())
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learning_recommendations (
                    id, user_id, plan_id, plan_version, subject_id, chapter_id, topic_id,
                    activity_type, target_page, difficulty, estimated_minutes,
                    learning_objective_en, learning_objective_ur, reason_en, reason_ur,
                    guidance_json, evidence_summary_json, policy_version, validation_outcome,
                    validation_notes, decision_source, provider_used, model_used,
                    status, student_action_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id, uid, rec.get("plan_id"), int(rec.get("plan_version") or 1),
                    rec["subject_id"], rec.get("chapter_id"), rec["topic_id"],
                    rec["activity_type"], rec.get("target_page", "subjects"),
                    rec.get("difficulty", "beginner"), int(rec.get("estimated_minutes") or 15),
                    rec.get("learning_objective_en", ""), rec.get("learning_objective_ur", ""),
                    rec.get("reason_en", ""), rec.get("reason_ur", ""),
                    json.dumps(rec.get("guidance") or {}),
                    json.dumps(rec.get("evidence_summary") or {}),
                    int(rec.get("policy_version") or 1),
                    rec.get("validation_outcome", "valid"),
                    rec.get("validation_notes", ""),
                    rec.get("decision_source", "deterministic_fallback"),
                    rec.get("provider_used", "deterministic"),
                    rec.get("model_used", "rule_engine"),
                    rec.get("status", "pending_approval"),
                    rec.get("student_action_note", ""),
                    now, now,
                ),
            )
            row = conn.execute("SELECT * FROM learning_recommendations WHERE id = ?", (rec_id,)).fetchone()
        return self._deserialize_recommendation(row)

    def list_learning_recommendations(
        self, actor_user_id: str, target_user_id: str | None = None, status: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        self._require_ownership(actor_user_id, uid, "list_learning_recommendations")
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM learning_recommendations WHERE user_id = ? AND status = ? ORDER BY created_at DESC LIMIT ?",
                    (uid, status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM learning_recommendations WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (uid, limit),
                ).fetchall()
        return [self._deserialize_recommendation(r) for r in rows]

    def update_learning_recommendation(
        self, actor_user_id: str, rec_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM learning_recommendations WHERE id = ?", (rec_id,)).fetchone()
            if not row:
                raise RepositoryError("Learning recommendation not found.")
            self._require_ownership(actor_user_id, row["user_id"], f"update_learning_recommendation:{rec_id}")
            allowed = {"status", "student_action_note"}
            clauses = [f"{k} = ?" for k in updates if k in allowed]
            vals = [updates[k] for k in updates if k in allowed]
            clauses.append("updated_at = ?")
            vals.append(_utc_now_iso())
            vals.append(rec_id)
            conn.execute(f"UPDATE learning_recommendations SET {', '.join(clauses)} WHERE id = ?", tuple(vals))
            updated = conn.execute("SELECT * FROM learning_recommendations WHERE id = ?", (rec_id,)).fetchone()
        return self._deserialize_recommendation(updated)

    def record_activity_completion(
        self, actor_user_id: str, completion: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        """Idempotently persist an activity completion by event_id. Returns (record, is_duplicate)."""
        uid = completion.get("user_id") or actor_user_id
        self._require_ownership(actor_user_id, uid, "record_activity_completion")
        ev_id = str(completion["event_id"])
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM learning_activity_completions WHERE event_id = ?", (ev_id,)
            ).fetchone()
            if existing:
                r = dict(existing)
                r["strengths"] = json.loads(r.get("strengths_json") or "[]")
                r["mistakes"] = json.loads(r.get("mistakes_json") or "[]")
                return r, True
            cid = str(uuid.uuid4())
            now = _utc_now_iso()
            conn.execute(
                """
                INSERT INTO learning_activity_completions (
                    id, event_id, user_id, recommendation_id, subject_id, topic_id, activity_type,
                    objective_earned, objective_possible, percentage_score, performance_band,
                    strengths_json, mistakes_json, evaluation_summary_en, evaluation_summary_ur,
                    next_recommendation_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid, ev_id, uid, completion.get("recommendation_id"),
                    completion["subject_id"], completion["topic_id"], completion["activity_type"],
                    completion.get("objective_earned"), completion.get("objective_possible"),
                    completion.get("percentage_score"), completion.get("performance_band", "insufficient_data"),
                    json.dumps(completion.get("strengths") or []),
                    json.dumps(completion.get("mistakes") or []),
                    completion.get("evaluation_summary_en", ""),
                    completion.get("evaluation_summary_ur", ""),
                    completion.get("next_recommendation_id"),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM learning_activity_completions WHERE id = ?", (cid,)).fetchone()
        r = dict(row)
        r["strengths"] = json.loads(r.get("strengths_json") or "[]")
        r["mistakes"] = json.loads(r.get("mistakes_json") or "[]")
        return r, False

    def list_activity_completions(self, actor_user_id: str, limit: int = 25) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM learning_activity_completions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (actor_user_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["strengths"] = json.loads(d.get("strengths_json") or "[]")
            d["mistakes"] = json.loads(d.get("mistakes_json") or "[]")
            out.append(d)
        return out

    def log_learning_decision(self, actor_user_id: str, entry: dict[str, Any]) -> dict[str, Any]:
        uid = entry.get("user_id") or actor_user_id
        self._require_ownership(actor_user_id, uid, "log_learning_decision")
        did = str(uuid.uuid4())
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learning_decision_logs (
                    id, user_id, recommendation_id, completion_event_id, plan_id, plan_version,
                    subject_id, topic_id, activity_type, decision_source, provider_used, model_used,
                    policy_version, validation_outcome, evidence_refs_json, explanation, student_action, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    did, uid, entry.get("recommendation_id"), entry.get("completion_event_id"),
                    entry.get("plan_id"), int(entry.get("plan_version") or 1),
                    entry.get("subject_id"), entry.get("topic_id"), entry["activity_type"],
                    entry.get("decision_source", "deterministic_fallback"),
                    entry.get("provider_used", "deterministic"),
                    entry.get("model_used", "rule_engine"),
                    int(entry.get("policy_version") or 1),
                    entry.get("validation_outcome", "valid"),
                    json.dumps(entry.get("evidence_refs") or {}),
                    entry.get("explanation", ""),
                    entry.get("student_action", "pending_approval"),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM learning_decision_logs WHERE id = ?", (did,)).fetchone()
        d = dict(row)
        d["evidence_refs"] = json.loads(d.get("evidence_refs_json") or "{}")
        return d

    def list_learning_decision_logs(
        self, actor_user_id: str, target_user_id: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        uid = target_user_id or actor_user_id
        self._require_ownership(actor_user_id, uid, "list_learning_decision_logs")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM learning_decision_logs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (uid, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["evidence_refs"] = json.loads(d.get("evidence_refs_json") or "{}")
            out.append(d)
        return out

    def get_admin_ai_led_analytics(self, actor_user_id: str, actor_role: str) -> dict[str, Any]:
        self._require_admin(actor_role, actor_user_id, "read_ai_led_analytics", "learning_recommendations")
        with self._connect() as conn:
            ai_led_students = conn.execute("SELECT COUNT(*) FROM student_profiles WHERE current_learning_mode = 'ai_led'").fetchone()[0]
            active_plans = conn.execute("SELECT COUNT(*) FROM learning_plans WHERE status IN ('approved', 'proposed')").fetchone()[0]
            total_recs = conn.execute("SELECT COUNT(*) FROM learning_recommendations").fetchone()[0]
            accepted = conn.execute("SELECT COUNT(*) FROM learning_recommendations WHERE status IN ('accepted', 'completed')").fetchone()[0]
            postponed = conn.execute("SELECT COUNT(*) FROM learning_recommendations WHERE status = 'postponed'").fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM learning_recommendations WHERE status = 'completed'").fetchone()[0]
            ai_dec = conn.execute("SELECT COUNT(*) FROM learning_recommendations WHERE decision_source = 'ai'").fetchone()[0]
            fb_dec = conn.execute("SELECT COUNT(*) FROM learning_recommendations WHERE decision_source = 'deterministic_fallback'").fetchone()[0]
            total_comp = conn.execute("SELECT COUNT(*) FROM learning_activity_completions").fetchone()[0]
        return {
            "ai_led_students": ai_led_students,
            "active_plans": active_plans,
            "total_recommendations": total_recs,
            "accepted_recommendations": accepted,
            "postponed_recommendations": postponed,
            "completed_recommendations": completed,
            "ai_decisions": ai_dec,
            "fallback_decisions": fb_dec,
            "total_completions": total_comp,
        }


def get_repository(settings: AppSettings, access_token: str = "") -> Any:
    """Return the active repository instance for application services.

    - Uses SupabaseRepository (real Supabase Auth + PostgreSQL with per-user JWT RLS)
      whenever AI_TUTOR_STORAGE_MODE=supabase and credentials are configured.
    - Uses LocalSQLiteRepository for offline local evaluation and automated tests.
    """
    if settings.effective_storage_mode() == "supabase":
        from database.supabase_repository import SupabaseRepository

        return SupabaseRepository(settings=settings, access_token=access_token)
    return LocalSQLiteRepository(settings.local_sqlite_path)
