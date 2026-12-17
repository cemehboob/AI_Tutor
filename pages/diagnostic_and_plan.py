"""Diagnostic Assessment & Personalized Learning Plan (Approve / Edit / Reject + Versioning)."""

from __future__ import annotations

import uuid
import streamlit as st

from database.repository import DuplicateSubmissionError
from services.i18n import pick_lang
from services.scoring_service import ScoringService


def render_diagnostic_and_plan(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    mastery_svc = ctx["mastery_service"]
    plan_svc = ctx["plan_service"]

    if not session:
        st.warning(
            "تشخیصی جائزے اور ذاتی تعلیمی منصوبے کے لیے براہِ کرم لاگ ان یا رجسٹر کریں۔"
            if lang == "ur"
            else "Please log in or sign up to take a persisted diagnostic assessment and save a personalized learning plan."
        )
        return

    st.header("🧭 " + ("تشخیصی جائزہ اور تعلیمی منصوبہ" if lang == "ur" else "Diagnostic Assessment & Learning Plan"))

    populated_subjects = [s for s in curriculum.list_subjects() if s.get("content_readiness") == "populated"]
    subj_map = {s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', lang)}" for s in populated_subjects}
    default_sid = st.session_state.get("selected_subject_id")
    if default_sid not in subj_map:
        default_sid = "math"

    subject_id = st.selectbox(
        "مضمون منتخب کریں" if lang == "ur" else "Select Subject",
        options=list(subj_map.keys()),
        index=list(subj_map.keys()).index(default_sid),
        format_func=lambda sid: subj_map[sid],
    )
    st.session_state["selected_subject_id"] = subject_id

    # Controlled two-step navigation so submitting the diagnostic auto-switches directly to the Plan view
    if "diag_active_view" not in st.session_state:
        st.session_state["diag_active_view"] = "diagnostic"

    view_col1, view_col2 = st.columns(2)
    diag_label = "📝 " + ("1. تشخیصی جائزہ" if lang == "ur" else "1. Diagnostic Assessment")
    plan_label = "📋 " + ("2. ذاتی تعلیمی منصوبہ" if lang == "ur" else "2. Personalized Learning Plan")

    if view_col1.button(
        diag_label,
        type="primary" if st.session_state["diag_active_view"] == "diagnostic" else "secondary",
        use_container_width=True,
        key="btn_view_diagnostic",
    ):
        st.session_state["diag_active_view"] = "diagnostic"
        st.rerun()

    if view_col2.button(
        plan_label,
        type="primary" if st.session_state["diag_active_view"] == "plan" else "secondary",
        use_container_width=True,
        key="btn_view_plan",
    ):
        st.session_state["diag_active_view"] = "plan"
        st.rerun()

    st.divider()

    # Show any just-completed diagnostic banner at the top of the plan view
    just_completed = st.session_state.pop("diag_just_completed_msg", None)
    if just_completed:
        st.success(just_completed)

    if st.session_state["diag_active_view"] == "diagnostic":
        questions = curriculum.get_diagnostic_questions(subject_id)
        if not questions:
            st.info("No diagnostic questions available for this subject yet.")
        else:
            token_key = f"diag_token_{subject_id}"
            if token_key not in st.session_state:
                st.session_state[token_key] = str(uuid.uuid4())

            with st.form(f"diagnostic_form_{subject_id}"):
                answers: dict[str, str] = {}
                for idx, q in enumerate(questions, start=1):
                    st.markdown(f"**Q{idx}. {pick_lang(q, 'prompt', lang)}**")
                    opts = q.get("options", [])
                    opt_keys = [o["key"] for o in opts]
                    opt_labels = {o["key"]: (o["ur"] if lang == "ur" else o["en"]) for o in opts}
                    chosen = st.radio(
                        label=f"q_diag_{q['id']}",
                        options=opt_keys,
                        format_func=lambda k, m=opt_labels: f"{k}: {m[k]}",
                        label_visibility="collapsed",
                        key=f"diag_ans_{subject_id}_{q['id']}",
                    )
                    answers[q["id"]] = chosen or ""
                    st.divider()

                submitted = st.form_submit_button(
                    "تشخیصی جائزہ جمع کروائیں اور منصوبہ دیکھیں"
                    if lang == "ur"
                    else "Submit Diagnostic & View Personalized Plan",
                    type="primary",
                    use_container_width=True,
                )

            if submitted:
                summary = ScoringService.score_assessment(questions, answers, language=lang)
                try:
                    attempt = repo.save_assessment_attempt(
                        actor_user_id=session.user_id,
                        assessment_id=f"diagnostic_{subject_id}",
                        subject_id=subject_id,
                        topic_id=None,
                        assessment_type="diagnostic",
                        submission_token=st.session_state[token_key],
                        curriculum_version=1,
                        objective_earned=summary.objective_earned,
                        objective_possible=summary.objective_possible,
                        objective_percentage=summary.objective_percentage,
                        subjective_count=0,
                        answers=[ga.__dict__ for ga in summary.graded_answers],
                        summary={"per_topic_scores": summary.per_topic_scores},
                    )
                    for tid, tscore in summary.per_topic_scores.items():
                        ratio = (tscore["earned"] / tscore["possible"]) if tscore["possible"] > 0 else 0.0
                        mastery_svc.record_evidence_and_recompute(
                            actor_user_id=session.user_id,
                            topic_id=tid,
                            source_type="diagnostic",
                            source_id=attempt["id"],
                            score_ratio=ratio,
                            correct_delta=int(tscore["correct"]),
                            total_delta=int(tscore["total"]),
                            notes="Diagnostic assessment",
                        )
                    repo.record_history(
                        session.user_id,
                        subject_id,
                        None,
                        "diagnostic_completed",
                        "ai_led",
                        {"percentage": summary.objective_percentage},
                    )
                    bundle = repo.get_profile_bundle(session.user_id, session.user_id)
                    days = int(bundle["preferences"].get("study_days_per_week", 5))
                    plan_svc.propose_plan_from_diagnostic(
                        actor_user_id=session.user_id,
                        subject_id=subject_id,
                        per_topic_scores=summary.per_topic_scores,
                        study_days_per_week=days,
                    )
                    # Rotate idempotency token and auto-open the Personalized Learning Plan view
                    st.session_state[token_key] = str(uuid.uuid4())
                    st.session_state["diag_just_completed_msg"] = (
                        f"تشخیصی اسکور: {summary.objective_earned}/{summary.objective_possible} ({summary.objective_percentage}%) — آپ کا ذاتی تعلیمی منصوبہ نیچے تیار ہے۔"
                        if lang == "ur"
                        else f"Diagnostic Score: {summary.objective_earned}/{summary.objective_possible} ({summary.objective_percentage}%) — Your personalized learning plan is ready below."
                    )
                    st.session_state["diag_active_view"] = "plan"
                    st.rerun()
                except DuplicateSubmissionError:
                    st.warning("This diagnostic submission was already recorded.")
        return

    # --- View 2: Personalized Learning Plan ---
    plan = repo.get_learning_plan(session.user_id, subject_id)
    if not plan:
        st.info(
            "ابھی کوئی تعلیمی منصوبہ نہیں بنا۔ پہلے تشخیصی جائزہ مکمل کریں یا نیا منصوبہ بنائیں۔"
            if lang == "ur"
            else "No learning plan exists yet for this subject. Complete the diagnostic assessment or generate an initial plan."
        )
        c_gen1, c_gen2 = st.columns(2)
        if c_gen1.button("📝 " + ("تشخیصی جائزہ لیں" if lang == "ur" else "Take Diagnostic First"), use_container_width=True):
            st.session_state["diag_active_view"] = "diagnostic"
            st.rerun()
        if c_gen2.button("✨ " + ("ابتدائی منصوبہ بنائیں" if lang == "ur" else "Generate Initial Plan"), type="primary", use_container_width=True):
            plan_svc.propose_plan_from_diagnostic(session.user_id, subject_id)
            st.rerun()
        return

    st.markdown(f"**Status:** `{plan['status']}` | **Version:** `v{plan['active_version']}`")
    st.info(plan["rationale_ur"] if lang == "ur" else plan["rationale_en"])

    # Learner Approval / Edit / Reject controls
    c1, c2, c3 = st.columns(3)
    if c1.button("✅ " + ("منظور کریں" if lang == "ur" else "Approve Plan"), type="primary", use_container_width=True):
        plan_svc.decide_plan(session.user_id, subject_id, "approved", learner_note="Approved by learner.")
        st.success("Learning plan approved!")
        st.rerun()
    if c2.button("❌ " + ("مسترد کریں" if lang == "ur" else "Reject Plan"), use_container_width=True):
        plan_svc.decide_plan(session.user_id, subject_id, "rejected", learner_note="Rejected by learner.")
        st.warning("Learning plan marked as rejected. You can still learn in Student-Led mode or generate a new plan.")
        st.rerun()
    if c3.button("🔄 " + ("نیا منصوبہ تجویز کریں" if lang == "ur" else "Re-Generate Plan"), use_container_width=True):
        plan_svc.propose_plan_from_diagnostic(session.user_id, subject_id)
        st.rerun()

    st.subheader("📅 " + ("منصوبے کی سرگرمیاں" if lang == "ur" else "Scheduled Activities"))
    topic_lookup = {t_item["id"]: t_item for t_item in curriculum.list_all_topics(subject_id=subject_id)}

    for act in plan.get("activities", []):
        t_obj = topic_lookup.get(act["topic_id"], {})
        t_title = pick_lang(t_obj, "title", lang) if t_obj else act["topic_id"]
        col_a, col_b, col_c = st.columns([2.5, 1.2, 1.3])
        col_a.write(
            f"**{act['sequence_order']}. {t_title}** (`{act['activity_type']}`) — Target: `{act.get('recommended_date') or 'Flexible'}`"
        )
        new_status = col_b.selectbox(
            f"status_{act['id']}",
            options=["pending", "in_progress", "completed", "skipped", "revised"],
            index=["pending", "in_progress", "completed", "skipped", "revised"].index(act["status"]),
            label_visibility="collapsed",
            key=f"act_st_{act['id']}",
        )
        if new_status != act["status"]:
            repo.update_plan_activity_status(session.user_id, act["id"], new_status)
            st.rerun()
        if col_c.button("📖 " + ("کھولیں" if lang == "ur" else "Open"), key=f"open_act_{act['id']}", use_container_width=True):
            st.session_state["selected_topic_id"] = act["topic_id"]
            st.session_state["current_page"] = "assessments" if act["activity_type"] == "quiz" else "subjects"
            st.rerun()

    # Plan Version History
    with st.expander("📜 " + ("منصوبے کے ورژن" if lang == "ur" else "Plan Version History")):
        for v in plan.get("versions", []):
            st.write(f"• **v{v['version_number']}** — `{v['status']}` ({v['created_at'][:16]}) — {v.get('learner_note', '')}")
