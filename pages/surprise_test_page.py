"""Student Surprise Test Centre — Assigned Tests, Active Runner, History & Reports.

Exclusively for authenticated students. Guests and non-students cannot access
private student surprise test assignments, attempts, or reports.
"""

from __future__ import annotations

import uuid
from typing import Any

import streamlit as st

from components.surprise_performance_panel import render_surprise_performance_panel
from database.repository import DuplicateSubmissionError
from services.i18n import pick_lang, subject_content_lang
from services.scoring_service import ScoringService
from services.surprise_test_service import SurpriseTestService


def _render_active_test_runner(
    ctx: dict[str, Any],
    assignment: dict[str, Any],
    session: Any,
    lang: str,
    tz_name: str,
) -> None:
    """Render the active surprise test runner with draft saving, RTL support & no answer leakage."""
    surp_svc: SurpriseTestService = ctx["surprise_service"]
    curriculum = ctx["curriculum"]
    scoring_svc = ScoringService()
    mastery_svc = ctx["mastery_service"]
    orchestrator = ctx["ai_orchestrator"]

    aid = assignment["id"]
    sobj = curriculum.get_subject(assignment["subject_id"])
    s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else assignment["subject_id"].upper()
    c_lang = subject_content_lang(assignment["subject_id"], lang)
    is_rtl = c_lang == "ur"

    top1, top2 = st.columns([3, 1], vertical_alignment="center")
    with top1:
        st.subheader(f"⚡ {s_title} — " + ("سرپرائز ٹیسٹ" if lang == "ur" else "AI Surprise Test"))
        st.caption(
            f"Format: {str(assignment.get('test_format', 'mcq')).upper()} | "
            f"Questions: {assignment.get('question_count')} | "
            f"Duration: {assignment.get('duration_minutes')} min | "
            f"Available until: {SurpriseTestService.format_local_timestamp(assignment.get('expires_at'), tz_name)}"
        )
    with top2:
        if st.button("← " + ("واپس جائیں" if lang == "ur" else "Back to Centre"), key=f"back_centre_{aid}", use_container_width=True):
            st.session_state.pop("active_surprise_assignment_id", None)
            st.rerun()

    # Clear submission rules (age-appropriate & supportive)
    st.info(
        "📋 **Test Guidelines:** Take your time and answer thoughtfully. You can save your draft anytime if you need a short break. Correct answers and detailed feedback will appear right after you submit."
        if lang != "ur"
        else "📋 **ہدایات:** اطمینان سے سوچ کر جواب دیں۔ آپ کسی بھی وقت اپنے جوابات بطور ڈرافٹ محفوظ کر سکتے ہیں۔ درست جوابات اور تفصیلی فیڈ بیک جمع کرانے کے بعد نظر آئیں گے۔"
    )

    # Reading passage if reading test
    passage = assignment.get("passage")
    if isinstance(passage, dict) and (passage.get("body_en") or passage.get("body_ur")):
        p_title = pick_lang(passage, "title", c_lang)
        p_body = pick_lang(passage, "body", c_lang)
        dir_attr = 'dir="rtl" style="text-align:right;font-family:\'Noto Nastaliq Urdu\',serif;"' if is_rtl else ""
        with st.container(border=True):
            st.markdown(f"<div {dir_attr}><h4>📖 {p_title}</h4><p>{p_body}</p></div>", unsafe_allow_html=True)

    draft = dict(assignment.get("draft_answers") or {})
    questions = assignment.get("questions") or []
    answers: dict[str, Any] = {}

    for idx, q in enumerate(questions, 1):
        qid = q["id"]
        q_lang = subject_content_lang(q.get("subject_id", assignment["subject_id"]), lang)
        prompt = pick_lang(q, "prompt", q_lang)
        q_rtl = q_lang == "ur"

        with st.container(border=True):
            if q_rtl:
                st.markdown(
                    f'<div dir="rtl" style="text-align:right;font-weight:700;font-size:1.05rem;">سوال {idx}: {prompt}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(f"**Q{idx}.** {prompt}")

            prev_val = draft.get(qid)
            qtype = q.get("question_type")
            if qtype in ("mcq", "true_false"):
                opts = q.get("options") or []
                keys = [str(o["key"]) for o in opts]
                labels = {str(o["key"]): f"{o['key']}: {o.get('ur') if q_rtl else o.get('en')}" for o in opts}
                default_idx = keys.index(prev_val) if prev_val in keys else None
                choice = st.radio(
                    f"Answer Q{idx}",
                    options=keys,
                    index=default_idx,
                    format_func=lambda k, lm=labels: lm.get(k, k),
                    key=f"surp_ans_{aid}_{qid}",
                    label_visibility="collapsed",
                )
                if choice is not None:
                    answers[qid] = choice
            elif qtype == "fill_blank":
                val = st.text_input(
                    f"Your answer for Q{idx}",
                    value=str(prev_val or ""),
                    key=f"surp_ans_{aid}_{qid}",
                    label_visibility="collapsed",
                )
                if val.strip():
                    answers[qid] = val.strip()
            else:  # short_answer
                val = st.text_area(
                    f"Write your answer for Q{idx}",
                    value=str(prev_val or ""),
                    height=100,
                    key=f"surp_ans_{aid}_{qid}",
                    placeholder="Write your explanation here..." if not q_rtl else "اپنا جواب یہاں لکھیں...",
                    label_visibility="collapsed",
                )
                if val.strip():
                    answers[qid] = val.strip()

    answered_cnt = sum(1 for v in answers.values() if v is not None and str(v).strip() != "")
    st.progress(answered_cnt / max(1, len(questions)), text=f"Progress: {answered_cnt} / {len(questions)} answered")

    b1, b2, b3 = st.columns([1.4, 1.1, 1.3])
    with b1:
        if st.button("✅ " + ("ٹیسٹ جمع کرائیں" if lang == "ur" else "Submit Surprise Test"), key=f"submit_surp_{aid}", type="primary", use_container_width=True):
            sub_token = st.session_state.get(f"surp_token_{aid}") or str(uuid.uuid4())
            st.session_state[f"surp_token_{aid}"] = sub_token
            try:
                completed = surp_svc.submit_assignment(
                    actor_user_id=session.user_id,
                    assignment_id=aid,
                    answers=answers,
                    submission_token=sub_token,
                    scoring_service=scoring_svc,
                    mastery_service=mastery_svc,
                    orchestrator=orchestrator,
                    language=lang,
                )
                st.session_state.pop(f"surp_token_{aid}", None)
                st.session_state.pop("active_surprise_assignment_id", None)
                st.session_state["last_completed_surprise_assignment"] = completed
                st.rerun()
            except DuplicateSubmissionError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Could not submit test: {exc}")
    with b2:
        if st.button("💾 " + ("ڈرافٹ محفوظ کریں" if lang == "ur" else "Save Draft"), key=f"draft_surp_{aid}", use_container_width=True):
            try:
                surp_svc.save_draft_answers(session.user_id, aid, answers)
                st.toast("Draft saved safely!" if lang != "ur" else "ڈرافٹ محفوظ ہو گیا!")
            except Exception as exc:
                st.error(str(exc))
    with b3:
        if st.button("🛠️ " + ("تکنیکی مسئلہ رپورٹ کریں" if lang == "ur" else "Pause (Technical Issue)"), key=f"interrupt_surp_{aid}", use_container_width=True):
            try:
                surp_svc.save_draft_answers(session.user_id, aid, answers)
                surp_svc.mark_technical_interruption(session.user_id, aid, reason="student_reported_technical_interruption")
                st.session_state.pop("active_surprise_assignment_id", None)
                st.info("Your progress was saved and marked as Interrupted (not counted as Skipped). You can resume anytime.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))


def _render_post_submission_report(assignment: dict[str, Any], curriculum: Any, lang: str) -> None:
    """Display constructive post-submission feedback."""
    sobj = curriculum.get_subject(assignment["subject_id"])
    s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else assignment["subject_id"].upper()
    summ = assignment.get("result_summary") or {}

    with st.container(border=True):
        st.success(
            f"🎉 **{'سرپرائز ٹیسٹ مکمل ہو گیا!' if lang == 'ur' else 'Surprise Test Submitted!'}** — {s_title}"
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Marks Obtained", f"{assignment.get('marks_obtained')}/{assignment.get('max_marks')}")
        m2.metric("Percentage Score", f"{assignment.get('percentage_score')}%")
        m3.metric("Correct / Incorrect", f"{assignment.get('correct_count')} / {assignment.get('incorrect_count')}")
        m4.metric("Unanswered", assignment.get("unanswered_count", 0))

        if summ.get("strengths"):
            st.markdown("**🌟 Strengths:** " + ", ".join(summ["strengths"]))
        if summ.get("areas_to_improve"):
            st.markdown("**📘 Areas Requiring Revision:** " + ", ".join(summ["areas_to_improve"]))
        if summ.get("recommended_next_activity"):
            st.info(f"🌱 **Recommended Next Learning Activity:** Review **{summ['recommended_next_activity']}** in Subjects & Lessons.")

        with st.expander("🔍 View Question-by-Question Review", expanded=False):
            for idx, fb in enumerate(summ.get("item_feedback") or [], 1):
                icon = "✅" if fb.get("is_correct") else "📘"
                st.markdown(f"{icon} **Q{idx}:** {fb.get('earned')}/{fb.get('possible')} marks")
                if fb.get("correct_answer"):
                    st.caption(f"Correct Answer: {fb['correct_answer']}")
                if fb.get("explanation"):
                    st.caption(f"Explanation: {fb['explanation']}")
                if fb.get("feedback"):
                    st.caption(f"Feedback: {fb['feedback']}")

        if st.button("✓ Dismiss Summary", key="dismiss_last_surp_report"):
            st.session_state.pop("last_completed_surprise_assignment", None)
            st.rerun()


def render_surprise_test_page(ctx: dict[str, Any]) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    curriculum = ctx["curriculum"]
    surp_svc: SurpriseTestService = ctx["surprise_service"]
    tz_name = st.session_state.get("user_timezone") or "UTC"

    # Section 2C: Strict student-only access restriction
    if not session or session.role != "student":
        st.warning(
            "🔒 **Student-Only Feature:** AI Surprise Tests and personal performance reports are available exclusively to authenticated students."
            if lang != "ur"
            else "🔒 **صرف طلباء کے لیے:** اے آئی سرپرائز ٹیسٹ اور کارکردگی رپورٹس صرف لاگ ان طلباء کے لیے دستیاب ہیں۔"
        )
        return

    # Always reconcile expiries server-side before displaying
    assignments = surp_svc.reconcile_expiries(session.user_id)

    # If a test was just submitted, show the post-submission report
    last_completed = st.session_state.get("last_completed_surprise_assignment")
    if last_completed:
        _render_post_submission_report(last_completed, curriculum, lang)

    # If actively taking a test, render the runner
    active_aid = st.session_state.get("active_surprise_assignment_id")
    if active_aid:
        active_obj = next((a for a in assignments if a["id"] == active_aid), None)
        if active_obj and active_obj["status"] in ("in_progress", "interrupted", "pending"):
            _render_active_test_runner(ctx, active_obj, session, lang, tz_name)
            return
        st.session_state.pop("active_surprise_assignment_id", None)

    st.header("⚡ " + ("اے آئی سرپرائز ٹیسٹ سینٹر" if lang == "ur" else "AI Surprise Test Centre"))
    st.caption(
        "Automatically tailored check-ins based on the lessons you have studied — designed to support your learning and track your growth."
        if lang != "ur"
        else "آپ کے پڑھے ہوئے اسباق کی بنیاد پر خودکار ٹیسٹ — آپ کی تعلیمی بہتری اور رہنمائی کے لیے۔"
    )

    pending_list = [a for a in assignments if a["status"] == "pending"]
    inprog_list = [a for a in assignments if a["status"] in ("in_progress", "interrupted")]
    completed_list = [a for a in assignments if a["status"] == "attempted"]
    skipped_list = [a for a in assignments if a["status"] in ("skipped", "expired", "cancelled")]

    tabs = st.tabs([
        f"⏳ Pending ({len(pending_list)})",
        f"✍️ In Progress ({len(inprog_list)})",
        f"✅ Completed ({len(completed_list)})",
        f"🕒 Skipped & Expired ({len(skipped_list)})",
        "📊 Performance & Insights",
    ])

    def _topic_names(a: dict[str, Any]) -> str:
        names = []
        for tid in a.get("topic_ids") or []:
            tobj = curriculum.get_topic(tid)
            names.append((tobj["title_ur"] if lang == "ur" else tobj["title_en"]) if tobj else tid)
        return ", ".join(names) if names else a["subject_id"].upper()

    # Tab 1: Pending Tests
    with tabs[0]:
        if not pending_list:
            st.info("You have no pending surprise tests right now. Keep learning and the AI Tutor will assign your next check-in automatically!")
        for a in pending_list:
            sobj = curriculum.get_subject(a["subject_id"])
            s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else a["subject_id"].upper()
            rem = SurpriseTestService.format_remaining_time(a.get("expires_at"))
            with st.container(border=True):
                c1, c2 = st.columns([3, 1.1], vertical_alignment="center")
                with c1:
                    st.markdown(f"#### 📘 {s_title} — {_topic_names(a)}")
                    st.caption(
                        f"Questions: **{a.get('question_count')}** | Format: **{str(a.get('test_format')).upper()}** | "
                        f"Difficulty: **{a.get('difficulty')}** | Duration: **{a.get('duration_minutes')} min**"
                    )
                    st.caption(
                        f"Assigned: {SurpriseTestService.format_local_timestamp(a.get('assigned_at'), tz_name)} | "
                        f"Expires: {SurpriseTestService.format_local_timestamp(a.get('expires_at'), tz_name)} | "
                        f"⏳ Remaining: **{rem}**"
                    )
                with c2:
                    if st.button("▶️ Start Test", key=f"start_surp_{a['id']}", type="primary", use_container_width=True):
                        try:
                            surp_svc.start_assignment(session.user_id, a["id"])
                            st.session_state["active_surprise_assignment_id"] = a["id"]
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    # Tab 2: In-Progress & Interrupted Tests
    with tabs[1]:
        if not inprog_list:
            st.info("No in-progress or interrupted surprise tests.")
        for a in inprog_list:
            sobj = curriculum.get_subject(a["subject_id"])
            s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else a["subject_id"].upper()
            st_badge = "🛠️ Interrupted (Technical)" if a["status"] == "interrupted" else "✍️ In Progress"
            with st.container(border=True):
                c1, c2 = st.columns([3, 1.1], vertical_alignment="center")
                with c1:
                    st.markdown(f"#### {st_badge}: {s_title} — {_topic_names(a)}")
                    st.caption(
                        f"Started: {SurpriseTestService.format_local_timestamp(a.get('started_at'), tz_name)} | "
                        f"Saved Draft Answers: {len(a.get('draft_answers') or {})}/{a.get('question_count')}"
                    )
                with c2:
                    if st.button("▶️ Resume Test", key=f"resume_surp_{a['id']}", type="primary", use_container_width=True):
                        try:
                            surp_svc.start_assignment(session.user_id, a["id"])
                            st.session_state["active_surprise_assignment_id"] = a["id"]
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    # Tab 3: Completed Tests
    with tabs[2]:
        if not completed_list:
            st.info("No completed surprise tests yet.")
        for a in completed_list:
            sobj = curriculum.get_subject(a["subject_id"])
            s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else a["subject_id"].upper()
            with st.expander(
                f"✅ {SurpriseTestService.format_local_timestamp(a.get('submitted_at'), tz_name)} | "
                f"{s_title}: {_topic_names(a)[:45]} — **{a.get('percentage_score')}%**"
            ):
                st.markdown(
                    f"**Marks:** {a.get('marks_obtained')}/{a.get('max_marks')} ({a.get('percentage_score')}%) | "
                    f"**Correct:** {a.get('correct_count')} | **Incorrect:** {a.get('incorrect_count')} | "
                    f"**Unanswered:** {a.get('unanswered_count')}"
                )
                summ = a.get("result_summary") or {}
                if summ.get("strengths"):
                    st.success("Strengths: " + ", ".join(summ["strengths"]))
                if summ.get("areas_to_improve"):
                    st.info("Areas for Revision: " + ", ".join(summ["areas_to_improve"]))

    # Tab 4: Skipped & Expired Tests
    with tabs[3]:
        if not skipped_list:
            st.info("No skipped or expired surprise tests.")
        else:
            st.caption(
                "Skipped, expired, and cancelled tests are recorded in your history for continuity, and never reduce your academic score."
            )
            for a in skipped_list:
                sobj = curriculum.get_subject(a["subject_id"])
                s_title = (sobj["title_ur"] if lang == "ur" else sobj["title_en"]) if sobj else a["subject_id"].upper()
                st.markdown(
                    f"- **{str(a['status']).title()}** | {s_title} ({_topic_names(a)[:40]}) — "
                    f"Assigned {SurpriseTestService.format_local_timestamp(a.get('assigned_at'), tz_name)}, "
                    f"Closed {SurpriseTestService.format_local_timestamp(a.get('expires_at'), tz_name)}"
                )

    # Tab 5: Performance & Insights
    with tabs[4]:
        render_surprise_performance_panel(ctx, assignments, key_prefix="stc")
