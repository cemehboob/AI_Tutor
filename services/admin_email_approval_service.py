"""Admin Email Approval Service — Free SMTP Notification + HMAC-Signed One-Click Approval Links.

Sends a richly formatted HTML email containing every pending quiz/practice batch's
questions (English & Urdu), options, correct answer, and explanations, plus
HMAC-SHA256 signed one-click "Approve & Publish All" and "Reject All" links.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any
from urllib.parse import urlencode

from config import AppSettings


def _effective_secret(settings: AppSettings) -> str:
    """Derive a stable HMAC signing secret without ever using SUPABASE_SERVICE_ROLE_KEY."""
    if settings.admin_approval_secret:
        return settings.admin_approval_secret
    # Fallback deterministic secret derived from app config when ADMIN_APPROVAL_SECRET is unset
    seed = f"aitutor-approval:{settings.supabase_url}:{settings.smtp_username}:v1"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def build_signed_approval_token(
    batch_ids: list[str],
    decision: str,
    secret: str,
    expires_in_hours: int = 72,
    now_epoch: int | None = None,
) -> tuple[str, str]:
    """Return (payload_b64, hmac_sig_hex) for a tamper-proof, expiring approval action."""
    if decision not in ("published", "rejected"):
        raise ValueError("Decision must be 'published' or 'rejected'.")
    if not batch_ids:
        raise ValueError("At least one batch_id is required.")
    now = int(now_epoch if now_epoch is not None else time.time())
    payload_obj = {
        "ids": list(batch_ids),
        "dec": decision,
        "exp": now + int(expires_in_hours) * 3600,
    }
    raw = json.dumps(payload_obj, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return payload_b64, sig


def verify_signed_approval_token(
    payload_b64: str,
    sig: str,
    secret: str,
    now_epoch: int | None = None,
) -> dict[str, Any]:
    """Verify HMAC signature and expiry, returning {'batch_ids': [...], 'decision': ...}."""
    expected_sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, str(sig or "")):
        raise ValueError("Invalid or tampered approval signature.")
    padded = payload_b64 + "=" * (-len(payload_b64) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Malformed approval payload.") from exc

    now = int(now_epoch if now_epoch is not None else time.time())
    if int(data.get("exp", 0)) < now:
        raise ValueError("This approval link has expired. Please review the batches in the Admin Panel.")
    decision = data.get("dec")
    if decision not in ("published", "rejected"):
        raise ValueError("Unsupported approval decision.")
    batch_ids = [str(x) for x in (data.get("ids") or []) if x]
    if not batch_ids:
        raise ValueError("No batch IDs found in approval link.")
    return {"batch_ids": batch_ids, "decision": decision, "exp": int(data["exp"])}


def build_approval_url(base_url: str, payload_b64: str, sig: str) -> str:
    qs = urlencode({"approve_batches": payload_b64, "sig": sig})
    return f"{base_url.rstrip('/')}/?{qs}"


def build_approval_email_html(
    batches: list[dict[str, Any]],
    approve_all_url: str,
    reject_all_url: str,
    per_batch_approve_urls: dict[str, str] | None = None,
) -> str:
    """Build a clean, readable HTML email showing all questions, options, answers & one-click buttons."""
    per_batch = per_batch_approve_urls or {}
    cards_html: list[str] = []

    for idx, b in enumerate(batches, 1):
        bid = str(b.get("id", ""))
        subj = html.escape(str(b.get("subject_id", "")).upper())
        btype = html.escape(str(b.get("batch_type", "quiz")).title())
        tid = html.escape(str(b.get("topic_id", "")))

        q_blocks: list[str] = []
        for q_i, q in enumerate(b.get("questions") or [], 1):
            p_en = html.escape(str(q.get("prompt_en", "")))
            p_ur = html.escape(str(q.get("prompt_ur", "")))
            corr = str(q.get("correct_answer") or "").strip().upper()
            opts_html: list[str] = []
            for o in q.get("options") or []:
                okey = str(o.get("key", "")).strip().upper()
                oen = html.escape(str(o.get("en", "")))
                our = html.escape(str(o.get("ur", "")))
                is_right = okey == corr
                bg = "#ECFDF5" if is_right else "#F8FAFC"
                border = "#10B981" if is_right else "#E2E8F0"
                badge = " ✅ <strong>(Correct Answer)</strong>" if is_right else ""
                opts_html.append(
                    f'<li style="margin:4px 0;padding:6px 10px;background:{bg};border:1px solid {border};border-radius:6px;">'
                    f'<strong>{html.escape(okey)}:</strong> {oen} | <span dir="rtl">{our}</span>{badge}</li>'
                )
            exp_en = html.escape(str(q.get("explanation_en", "")))
            exp_ur = html.escape(str(q.get("explanation_ur", "")))
            q_blocks.append(
                f"""
                <div style="margin:10px 0;padding:10px;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;">
                    <div style="font-weight:700;color:#0F172A;">Q{q_i} (EN): {p_en}</div>
                    <div dir="rtl" style="font-weight:600;color:#1E293B;margin-top:4px;">سوال {q_i} (UR): {p_ur}</div>
                    <ul style="list-style:none;padding-left:0;margin:8px 0;">{''.join(opts_html)}</ul>
                    <div style="font-size:12.5px;color:#065F46;background:#ECFDF5;padding:6px 10px;border-radius:6px;">
                        <strong>Correct Answer:</strong> {html.escape(corr)}<br/>
                        <strong>Explanation (EN):</strong> {exp_en}<br/>
                        <span dir="rtl"><strong>وضاحت (UR):</strong> {exp_ur}</span>
                    </div>
                </div>
                """
            )

        single_btn = ""
        if bid in per_batch:
            single_btn = (
                f'<div style="margin-top:8px;">'
                f'<a href="{html.escape(per_batch[bid])}" style="display:inline-block;padding:6px 14px;'
                f'background:#0F766E;color:#FFFFFF;text-decoration:none;border-radius:6px;font-size:13px;font-weight:600;">'
                f'✅ Approve Only This Batch</a></div>'
            )

        cards_html.append(
            f"""
            <div style="margin:16px 0;padding:14px;background:#F8FAFC;border:1px solid #CBD5E1;border-radius:10px;">
                <div style="font-size:15px;font-weight:700;color:#0F172A;">
                    #{idx} [{subj}] {btype} — Topic: <code>{tid}</code>
                </div>
                {''.join(q_blocks)}
                {single_btn}
            </div>
            """
        )

    return f"""
    <html>
    <body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1E293B;max-width:760px;margin:0 auto;padding:16px;">
        <div style="background:#0F766E;color:#FFFFFF;padding:18px 20px;border-radius:12px;">
            <h2 style="margin:0;">🎓 AI Tutor — Pending Quiz & Practice Approval ({len(batches)} Batch(es))</h2>
            <p style="margin:6px 0 0 0;opacity:0.92;font-size:14px;">
                Review the generated bilingual questions, options, and answers below. Click the button to approve & publish all batches in one click.
            </p>
        </div>

        <div style="margin:18px 0;text-align:center;">
            <a href="{html.escape(approve_all_url)}"
               style="display:inline-block;padding:12px 24px;background:#16A34A;color:#FFFFFF;text-decoration:none;border-radius:8px;font-weight:700;font-size:15px;margin-right:10px;">
               ✅ Approve & Publish All ({len(batches)} Batches)
            </a>
            <a href="{html.escape(reject_all_url)}"
               style="display:inline-block;padding:12px 20px;background:#DC2626;color:#FFFFFF;text-decoration:none;border-radius:8px;font-weight:700;font-size:14px;">
               ❌ Reject All
            </a>
        </div>

        {''.join(cards_html)}

        <hr style="border:none;border-top:1px solid #E2E8F0;margin:20px 0;" />
        <p style="font-size:12px;color:#64748B;">
            This approval link is HMAC-SHA256 signed and valid for 72 hours. Sent automatically by AI Tutor Admin Governance.
        </p>
    </body>
    </html>
    """


def send_approval_email(settings: AppSettings, batches: list[dict[str, Any]]) -> dict[str, Any]:
    """Send the pending batches approval email via free SMTP (Gmail App Password / Brevo / etc.)."""
    if not batches:
        return {"sent": False, "reason": "No pending batches to email."}

    secret = _effective_secret(settings)
    batch_ids = [str(b["id"]) for b in batches if b.get("id")]
    pub_payload, pub_sig = build_signed_approval_token(batch_ids, "published", secret)
    rej_payload, rej_sig = build_signed_approval_token(batch_ids, "rejected", secret)

    approve_all_url = build_approval_url(settings.app_base_url, pub_payload, pub_sig)
    reject_all_url = build_approval_url(settings.app_base_url, rej_payload, rej_sig)
    per_batch_urls: dict[str, str] = {}
    for bid in batch_ids:
        bp, bs = build_signed_approval_token([bid], "published", secret)
        per_batch_urls[bid] = build_approval_url(settings.app_base_url, bp, bs)

    if not settings.is_smtp_configured():
        return {
            "sent": False,
            "reason": "SMTP is not configured yet (set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, ADMIN_NOTIFICATION_EMAIL in Streamlit secrets).",
            "approve_all_url": approve_all_url,
            "reject_all_url": reject_all_url,
        }

    html_body = build_approval_email_html(batches, approve_all_url, reject_all_url, per_batch_urls)
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[AI Tutor] {len(batches)} Pending Quiz/Practice Batch(es) Ready for Approval"
    msg["From"] = settings.smtp_from_email or settings.smtp_username
    msg["To"] = settings.admin_notification_email
    msg.attach(MIMEText(f"You have {len(batches)} pending quiz/practice batches. Approve all: {approve_all_url}", "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        if int(settings.smtp_port) == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, int(settings.smtp_port), timeout=15) as server:
                server.login(settings.smtp_username, settings.smtp_password)
                server.sendmail(msg["From"], [settings.admin_notification_email], msg.as_string())
        else:
            with smtplib.SMTP(settings.smtp_host, int(settings.smtp_port), timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.login(settings.smtp_username, settings.smtp_password)
                server.sendmail(msg["From"], [settings.admin_notification_email], msg.as_string())
        return {
            "sent": True,
            "reason": f"Approval email sent to {settings.admin_notification_email}.",
            "approve_all_url": approve_all_url,
        }
    except Exception as exc:
        return {
            "sent": False,
            "reason": f"SMTP send failed: {exc}",
            "approve_all_url": approve_all_url,
        }
