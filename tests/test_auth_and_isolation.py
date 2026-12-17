"""Tests for authentication, role escalation prevention, cross-user isolation, and RLS SQL policies."""

from __future__ import annotations

from pathlib import Path
import pytest

from database.repository import AuthorizationError, LocalSQLiteRepository, RepositoryError


def test_signup_login_invalid_credentials_and_reset(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "auth.db")
    s1 = repo.signup("bilal@example.com", "SecretPass123", "Bilal", preferred_language="ur")
    assert s1.role == "student"
    assert s1.preferred_language == "ur"

    # Duplicate email rejected
    with pytest.raises(RepositoryError):
        repo.signup("bilal@example.com", "AnotherPass123", "Bilal 2")

    # Wrong password rejected
    with pytest.raises(RepositoryError):
        repo.login("bilal@example.com", "WrongPass")

    # Valid login succeeds
    logged = repo.login("bilal@example.com", "SecretPass123")
    assert logged.user_id == s1.user_id
    assert logged.role == "student"

    # Password reset returns non-enumerating message
    msg = repo.request_password_reset("bilal@example.com")
    assert "reset" in msg.lower()


def test_role_escalation_prevention_and_cross_user_isolation(tmp_path):
    repo = LocalSQLiteRepository(tmp_path / "iso.db")
    u1 = repo.signup("learner1@example.com", "Password123!", "Learner One")
    u2 = repo.signup("learner2@example.com", "Password123!", "Learner Two")

    # Role self-escalation blocked
    with pytest.raises(AuthorizationError):
        repo.update_profile_and_onboarding(u1.user_id, u1.user_id, {"role": "admin", "display_name": "Hacker"})

    # Cross-user profile read & write blocked
    with pytest.raises(AuthorizationError):
        repo.get_profile_bundle(u2.user_id, u1.user_id)
    with pytest.raises(AuthorizationError):
        repo.update_profile_and_onboarding(u2.user_id, u1.user_id, {"display_name": "Tampered"})

    # Save private data for u1 and ensure u2 cannot read it
    repo.save_ai_message(u1.user_id, "math", "math_mult", "learner", "My private question")
    with pytest.raises(AuthorizationError):
        repo.list_ai_messages(u2.user_id, target_user_id=u1.user_id)
    with pytest.raises(AuthorizationError):
        repo.list_assessment_attempts(u2.user_id, target_user_id=u1.user_id)
    with pytest.raises(AuthorizationError):
        repo.list_topic_mastery(u2.user_id, target_user_id=u1.user_id)

    # Even an admin cannot read aggregate analytics as student
    with pytest.raises(AuthorizationError):
        repo.get_admin_aggregate_analytics(u1.user_id, u1.role)


def test_sql_migrations_enable_rls_and_block_role_escalation():
    migrations_dir = Path(__file__).resolve().parent.parent / "database" / "migrations"
    schema_sql = (migrations_dir / "001_initial_schema.sql").read_text(encoding="utf-8")
    rls_sql = (migrations_dir / "002_rls_policies.sql").read_text(encoding="utf-8")

    assert "prevent_role_self_escalation" in schema_sql
    assert "allow_paid_fallback BOOLEAN NOT NULL DEFAULT FALSE CHECK (allow_paid_fallback = FALSE)" in schema_sql
    assert "ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;" in rls_sql
    assert "ALTER TABLE public.ai_messages ENABLE ROW LEVEL SECURITY;" in rls_sql
    assert "ALTER TABLE public.student_assessments ENABLE ROW LEVEL SECURITY;" in rls_sql
    assert "get_admin_aggregate_analytics" in rls_sql
