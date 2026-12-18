"""Tests for HMAC-signed one-click Admin Email Approval links & HTML email generation."""

from __future__ import annotations

import pytest

from services.admin_email_approval_service import (
    build_approval_email_html,
    build_approval_url,
    build_signed_approval_token,
    verify_signed_approval_token,
)


def test_signed_approval_token_roundtrip_tamper_and_expiry():
    secret = "test-admin-approval-secret-123"
    now = 1_800_000_000
    payload, sig = build_signed_approval_token(
        ["batch-1", "batch-2"], "published", secret, expires_in_hours=72, now_epoch=now
    )

    verified = verify_signed_approval_token(payload, sig, secret, now_epoch=now + 60)
    assert verified["batch_ids"] == ["batch-1", "batch-2"]
    assert verified["decision"] == "published"

    # Tampered signature must fail
    with pytest.raises(ValueError, match="Invalid or tampered"):
        verify_signed_approval_token(payload, sig[:-4] + "0000", secret, now_epoch=now + 60)

    # Expired token must fail
    with pytest.raises(ValueError, match="expired"):
        verify_signed_approval_token(payload, sig, secret, now_epoch=now + 73 * 3600)


def test_approval_email_html_contains_questions_options_answer_and_links():
    secret = "test-secret"
    payload, sig = build_signed_approval_token(["b1"], "published", secret)
    approve_url = build_approval_url("https://ai-tutor2.streamlit.app", payload, sig)
    r_payload, r_sig = build_signed_approval_token(["b1"], "rejected", secret)
    reject_url = build_approval_url("https://ai-tutor2.streamlit.app", r_payload, r_sig)

    batches = [
        {
            "id": "b1",
            "subject_id": "math",
            "batch_type": "quiz",
            "topic_id": "math_fractions",
            "questions": [
                {
                    "prompt_en": "What is 1/2 + 1/2?",
                    "prompt_ur": "1/2 + 1/2 کتنا ہوتا ہے؟",
                    "options": [
                        {"key": "A", "en": "1", "ur": "1"},
                        {"key": "B", "en": "2", "ur": "2"},
                    ],
                    "correct_answer": "A",
                    "explanation_en": "Two halves make one whole.",
                    "explanation_ur": "دو نصف مل کر ایک پورا بنتے ہیں۔",
                }
            ],
        }
    ]
    html_out = build_approval_email_html(batches, approve_url, reject_url, {"b1": approve_url})
    assert "What is 1/2 + 1/2?" in html_out
    assert "1/2 + 1/2 کتنا ہوتا ہے؟" in html_out
    assert "Correct Answer" in html_out
    assert "Approve & Publish All (1 Batches)" in html_out
    assert "approve_batches=" in html_out
    assert "sig=" in html_out
