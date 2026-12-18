"""Student AI-Led Learning Dashboard Component.

Renders:
  1. Your Next Learning Activity (one clear primary recommendation + student approval controls)
  2. My Learning Journey (approved plan progress, completed/current/upcoming topics)
  3. AI Tutor Guidance (encouraging observations, strengths & focus areas)
  4. Decision Transparency & Recent Evaluations (audit-backed explanation)

Never auto-launches an activity without explicit student approval.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from services.i18n import is_rtl_subject, pick_lang, subject_content_lang
from services.learning_policy_service import ACTIVITY_TYPE_LABELS


def render_ai_led_dashboard_panel(
    ctx: dict[str, Any],
    session: Any,
    summary: dict[str, Any],
) -> None:
    lang = st.session_state["lang"]
    engine = ctx["next_step_engine"]
    curriculum = ctx["curriculum"]
    repo = ctx["repo"]

    # Reuse existing pending_approval recommendation (0 AI calls on page refresh!)
    # If none exists yet, generate via instant deterministic fallback (<5ms); student can also click "Refresh with AI"
    rec = engine.get_or_generate_recommendation(
        session.user_id, force_new=False, use_ai=False
    )

    topic = curriculum.get_topic(rec["topic_id"], include_unpublished=False)
    subj = curriculum.get_subject(rec["subject_id"])
    c_lang = subject_content_lang(rec["subject_id"], lang)
    rtl_cls = "rtl-urdu-block" if is_rtl_subject(rec["subject_id"], lang) else ""

    subj_title = (
        f"{subj.get('icon', '📘')} {pick_lang(subj, 'name', c_lang)}"
        if subj
        else rec["subject_id"].upper()
    )
    topic_title = pick_lang(topic, "title", c_lang) if topic else rec["topic_id"]
    chapter_title = (
        (topic.get("chapter_title_ur") if c_lang == "ur" else topic.get("chapter_title_en"))
        if topic
        else (rec.get("chapter_id") or "")
    )
    act_en, act_ur = ACTIVITY_TYPE_LABELS.get(rec["activity_type"], (rec["activity_type"].replace("_", " ").title(), rec["activity_type"]))
    act_label = act_ur if lang == "ur" else act_en
    reason_text = rec.get("reason_ur") if lang == "ur" else rec.get("reason_en")
    obj_text = rec.get("learning_objective_ur") if lang == "ur" else rec.get("learning_objective_en")
    src_badge = "🤖 AI-Guided" if rec.get("decision_source") == "ai" else "🧭 Curriculum Policy Engine"

    # --- 1. Your Next Learning Activity ---
    st.subheader("🎯 " + ("آپ کی اگلی تجویز کردہ تعلیمی سرگرمی" if lang == "ur" else "Your Next Learning Activity"))
    with st.container(border=True):
        h1, h2 = st.columns([3.0, 1.1], vertical_alignment="center")
        with h1:
            st.markdown(
                f'<div class="{rtl_cls}">'
                f'<div style="font-size:0.88rem;opacity:0.8;">{subj_title}'
                + (f' › {chapter_title}' if chapter_title else "")
                + f'</div>'
                f'<h3 style="margin:0.2rem 0;">{topic_title}</h3>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with h2:
            st.caption(f"**{src_badge}**")
            st.caption(f"Policy v{rec.get('policy_version', 1)} | `{rec.get('validation_outcome', 'valid')}`")

        m1, m2, m3 = st.columns(3)
        m1.markdown(f"**{'سرگرمی' if lang == 'ur' else 'Activity Type'}:** {act_label}")
        m2.markdown(f"**{'سطح' if lang == 'ur' else 'Difficulty'}:** `{rec.get('difficulty', 'beginner').title()}`")
        m3.markdown(f"**{'تخمینی وقت' if lang == 'ur' else 'Est. Duration'}:** ~{rec.get('estimated_minutes', 15)} min")

        if obj_text:
            st.markdown(
                f'<div class="{rtl_cls}"><strong>{"تعلیمی مقصد" if lang == "ur" else "Learning Objective"}:</strong> {obj_text}</div>',
                unsafe_allow_html=True,
            )
        if reason_text:
            st.info(f"💡 **{'یہ کیوں تجویز کیا گیا؟' if lang == 'ur' else 'Why AI Tutor recommends this'}:** {reason_text}")

        # Primary Approval Button + Control Actions (Student MUST approve before activity opens)
        b1, b2, b3 = st.columns([1.6, 1.2, 1.2])
        with b1:
            if st.button(
                "▶️ " + ("سیکھنا شروع کریں" if lang == "ur" else "Start Learning"),
                key=f"ailed_start_{rec['id']}",
                type="primary",
                use_container_width=True,
            ):
                engine.handle_student_action(session.user_id, rec["id"], "accept")
                st.session_state["active_ai_led_recommendation"] = rec
                st.session_state["selected_subject_id"] = rec["subject_id"]
                st.session_state["selected_topic_id"] = rec["topic_id"]
                target_pg = rec.get("target_page", "subjects")
                if target_pg == "dashboard":
                    st.toast("Take a short 5–10 minute rest! Click 'Suggest Another Activity' when ready.")
                else:
                    st.session_state["current_page"] = target_pg
                    st.rerun()

        with b2:
            if st.button(
                "🔄 " + ("دوسری سرگرمی تجویز کریں" if lang == "ur" else "Suggest Another Activity"),
                key=f"ailed_alt_{rec['id']}",
                use_container_width=True,
            ):
                engine.handle_student_action(session.user_id, rec["id"], "alternative", use_ai=False)
                st.rerun()

        with b3:
            if st.button(
                "⏰ " + ("بعد میں پڑھوں گا" if lang == "ur" else "Study Later"),
                key=f"ailed_postpone_{rec['id']}",
                use_container_width=True,
            ):
                engine.handle_student_action(session.user_id, rec["id"], "postpone", note="Student postponed for later")
                st.info(
                    "No problem! Your activity is postponed without any penalty. Whenever you're ready, we'll pick up smoothly."
                    if lang != "ur"
                    else "کوئی مسئلہ نہیں! یہ سرگرمی بعد کے لیے محفوظ کر دی گئی ہے۔"
                )
                st.rerun()

        s1, s2, s3 = st.columns(3)
        with s1:
            if st.button("❓ " + ("AI ٹیوٹر سے وجہ پوچھیں" if lang == "ur" else "Ask AI Tutor Why?"), key=f"ailed_why_{rec['id']}", use_container_width=True):
                st.session_state["selected_subject_id"] = rec["subject_id"]
                st.session_state["selected_topic_id"] = rec["topic_id"]
                st.session_state["current_page"] = "tutor"
                st.rerun()
        with s2:
            if st.button("📋 " + ("تعلیمی منصوبہ بدلیں" if lang == "ur" else "Change Learning Plan"), key=f"ailed_plan_{rec['id']}", use_container_width=True):
                st.session_state["diag_active_view"] = "plan"
                st.session_state["current_page"] = "diagnostic"
                st.rerun()
        with s3:
            if st.button("✨ " + ("AI سے تازہ تجویز لیں" if lang == "ur" else "Refresh with AI"), key=f"ailed_ai_{rec['id']}", use_container_width=True):
                with st.spinner("Analyzing your learning evidence with AI Tutor..."):
                    engine.get_or_generate_recommendation(session.user_id, force_new=True, use_ai=True)
                st.rerun()

        with st.expander("🔍 " + ("تفصیلات اور فیصلہ کا ریکارڈ دیکھیں" if lang == "ur" else "Show Details & Evidence Behind This Decision"), expanded=False):
            ev = rec.get("evidence_summary") or {}
            st.markdown(
                f"- **Decision Source:** `{rec.get('decision_source')}` (`{rec.get('provider_used')}` / `{rec.get('model_used')}`)\n"
                f"- **Policy Version:** `v{rec.get('policy_version', 1)}` | **Authority:** `{ev.get('decision_authority', 'ai_led_standard')}`\n"
                f"- **Validation Outcome:** `{rec.get('validation_outcome', 'valid')}` — {rec.get('validation_notes', '')}\n"
                f"- **Evidence Snapshot:** Topics studied: `{ev.get('topics_with_evidence', 0)}` | "
                f"Diagnostic completed: `{ev.get('has_diagnostic', False)}` | "
                f"Trend: `{ev.get('performance_trend', 'insufficient_data')}`"
            )

    # --- 2. My Learning Journey & AI Tutor Guidance ---
    j_col, g_col = st.columns([1.3, 1.1])
    with j_col:
        st.subheader("🗺️ " + ("میرا تعلیمی سفر" if lang == "ur" else "My Learning Journey"))
        plans = repo.list_user_plans(session.user_id)
        active_plans = [p for p in plans if p.get("status") in ("approved", "proposed")]
        if not active_plans:
            st.info(
                "Take the initial Diagnostic Assessment to generate your personalized multi-subject learning plan."
                if lang != "ur"
                else "اپنا ذاتی تعلیمی منصوبہ بنانے کے لیے ابتدائی تشخیصی جائزہ مکمل کریں۔"
            )
        else:
            for plan in active_plans[:3]:
                acts = plan.get("activities") or []
                done_cnt = sum(1 for a in acts if a.get("status") == "completed")
                total_cnt = max(1, len(acts))
                psubj = curriculum.get_subject(plan["subject_id"])
                ptitle = pick_lang(psubj, "name", lang) if psubj else plan["subject_id"].upper()
                st.markdown(f"**{ptitle}** (`{plan['status']}` · v{plan.get('active_version', 1)}) — {done_cnt}/{len(acts)} completed")
                st.progress(done_cnt / total_cnt)

    with g_col:
        st.subheader("🌱 " + ("AI ٹیوٹر کی رہنمائی" if lang == "ur" else "AI Tutor Guidance"))
        guidance = rec.get("guidance") or {}
        enc = guidance.get("encouragement_ur") if lang == "ur" else guidance.get("encouragement_en")
        if enc:
            st.success(enc)
        mastery_rows = summary.get("mastery_rows") or []
        strong = [m["topic_id"] for m in mastery_rows if m["status"] == "mastered"]
        rev_needed = [m["topic_id"] for m in mastery_rows if m["status"] == "needs_revision"]
        if strong:
            st.markdown(f"**🌟 Strengths:** {len(strong)} mastered topic(s)")
        if rev_needed:
            st.markdown(f"**📘 Focus Areas:** {len(rev_needed)} topic(s) ready for revision")
        if not strong and not rev_needed:
            st.caption("Complete your next recommended activity to build personalized strengths and mastery insights.")

    # --- 3. Recent Evaluations & Decision History ---
    completions = repo.list_activity_completions(session.user_id, limit=5)
    if completions:
        with st.expander("📜 " + ("حالیہ جائزے اور پیشرفت" if lang == "ur" else "Recent Activity Evaluations"), expanded=False):
            for c in completions:
                summ_txt = c.get("evaluation_summary_ur") if lang == "ur" else c.get("evaluation_summary_en")
                score_part = f" ({c['percentage_score']}%)" if c.get("percentage_score") is not None else ""
                st.markdown(f"- `{str(c.get('created_at', ''))[:16]}` | **{c['subject_id'].upper()}** — {summ_txt}{score_part}")


def show_next_ai_step_popup(
    ctx: dict[str, Any],
    session: Any,
    rec: dict[str, Any],
    completion_banner: str = "",
    lang: str = "en",
    answer_highlights: list[str] | None = None,
) -> None:
    """Open a clean modal popup letting the student review results and click Next to launch the AI-recommended interface."""
    engine = ctx["next_step_engine"]
    curriculum = ctx["curriculum"]

    @st.dialog("🎯 " + ("نتیجہ اور اگلی AI تجویز" if lang == "ur" else "Results & Next AI-Led Learning Step"))
    def _popup() -> None:
        cur_rec = st.session_state.get("_popup_ai_rec") or rec
        topic = curriculum.get_topic(cur_rec["topic_id"], include_unpublished=False)
        subj = curriculum.get_subject(cur_rec["subject_id"])
        c_lang = subject_content_lang(cur_rec["subject_id"], lang)
        rtl_cls = "rtl-urdu-block" if is_rtl_subject(cur_rec["subject_id"], lang) else ""

        subj_title = (
            f"{subj.get('icon', '📘')} {pick_lang(subj, 'name', c_lang)}"
            if subj
            else cur_rec["subject_id"].upper()
        )
        topic_title = pick_lang(topic, "title", c_lang) if topic else cur_rec["topic_id"]
        act_en, act_ur = ACTIVITY_TYPE_LABELS.get(
            cur_rec["activity_type"], (cur_rec["activity_type"].replace("_", " ").title(), cur_rec["activity_type"])
        )
        act_label = act_ur if lang == "ur" else act_en
        reason_txt = cur_rec.get("reason_ur") if lang == "ur" else cur_rec.get("reason_en")

        if completion_banner:
            st.success(completion_banner)

        if answer_highlights:
            with st.container(border=True):
                st.markdown("**" + ("آپ کے جوابات کا خلاصہ" if lang == "ur" else "Your Answer Review") + "**")
                for line in answer_highlights:
                    st.markdown(f"- {line}")

        st.markdown("---")
        st.markdown("**" + ("اگلی تجویز کردہ سرگرمی" if lang == "ur" else "Recommended Next Activity") + "**")
        st.markdown(
            f'<div class="{rtl_cls}">'
            f'<div style="font-size:0.88rem;opacity:0.8;">{subj_title}</div>'
            f'<h4 style="margin:0.2rem 0 0.4rem 0;">{topic_title}</h4>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            f"**{'سرگرمی' if lang == 'ur' else 'Activity'}:** {act_label} · "
            f"**{'سطح' if lang == 'ur' else 'Difficulty'}:** {cur_rec.get('difficulty', 'beginner').title()} · "
            f"**{'وقت' if lang == 'ur' else 'Est.'}:** ~{cur_rec.get('estimated_minutes', 15)} min"
        )
        if reason_txt:
            st.info(f"💡 {reason_txt}")

        p1, p2 = st.columns([1.5, 1.0])
        if p1.button(
            "▶️ " + ("اگلا — شروع کریں" if lang == "ur" else "Next — Open Activity"),
            key=f"popup_next_open_{cur_rec['id']}",
            type="primary",
            use_container_width=True,
        ):
            engine.handle_student_action(session.user_id, cur_rec["id"], "accept")
            st.session_state["active_ai_led_recommendation"] = cur_rec
            st.session_state["selected_subject_id"] = cur_rec["subject_id"]
            st.session_state["selected_topic_id"] = cur_rec["topic_id"]
            st.session_state.pop("_popup_ai_rec", None)
            st.session_state.pop("_show_ai_next_popup", None)
            target_pg = cur_rec.get("target_page", "subjects")
            st.session_state["current_page"] = target_pg
            st.rerun()

        if p2.button(
            "✖️ " + ("یہیں رکیں" if lang == "ur" else "Stay Here"),
            key=f"popup_stay_{cur_rec['id']}",
            use_container_width=True,
        ):
            st.session_state.pop("_popup_ai_rec", None)
            st.session_state.pop("_show_ai_next_popup", None)
            st.rerun()

    st.session_state["_popup_ai_rec"] = rec
    _popup()
