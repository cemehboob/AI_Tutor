"""Practice & Quizzes — Deterministic Objective Scoring + Advisory Subjective Feedback."""

from __future__ import annotations

import uuid
import streamlit as st

from database.repository import DuplicateSubmissionError, RepositoryError
from services.i18n import is_rtl_subject, pick_lang, subject_content_lang, t
from services.scoring_service import ScoringService


def render_assessments_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    mastery_svc = ctx["mastery_service"]
    orchestrator = ctx["ai_orchestrator"]

    if not session:
        st.info(t("guest_banner", lang))

    st.header("📝 " + t("nav_assessments", lang))

    topics = curriculum.list_all_topics(include_unpublished=False)
    topic_options = {
        t_item["id"]: f"[{t_item['subject_id'].upper()}] {pick_lang(t_item, 'title', subject_content_lang(t_item['subject_id'], lang))}"
        for t_item in topics
    }
    selected_tid = st.session_state.get("selected_topic_id")
    if selected_tid not in topic_options and topics:
        selected_tid = topics[0]["id"]

    active_tid = st.selectbox(
        "موضوع منتخب کریں" if lang == "ur" else "Select Topic for Practice / Quiz",
        options=list(topic_options.keys()),
        index=list(topic_options.keys()).index(selected_tid) if selected_tid in topic_options else 0,
        format_func=lambda tid: topic_options[tid],
    )
    st.session_state["selected_topic_id"] = active_tid
    topic = curriculum.get_topic(active_tid, include_unpublished=False)
    if not topic:
        return

    questions = [{**q, "topic_id": topic["id"]} for q in topic.get("questions", [])]
    if not questions:
        st.info("No questions found for this topic.")
        return

    token_key = f"quiz_token_{active_tid}"
    if token_key not in st.session_state:
        st.session_state[token_key] = str(uuid.uuid4())

    c_lang = subject_content_lang(topic["subject_id"], lang)
    rtl_cls = "rtl-urdu-block" if is_rtl_subject(topic["subject_id"], lang) else ""

    with st.form(f"quiz_form_{active_tid}"):
        submitted_answers: dict[str, str] = {}
        for idx, q in enumerate(questions, start=1):
            st.markdown(
                f'<div class="{rtl_cls}"><strong>Q{idx}. {pick_lang(q, "prompt", c_lang)}</strong> <em>(Difficulty: {q["difficulty"]})</em></div>',
                unsafe_allow_html=True,
            )
            if q["question_type"] in ("mcq", "true_false"):
                opts = q.get("options", [])
                opt_keys = [o["key"] for o in opts]
                opt_labels = {o["key"]: (o["ur"] if c_lang == "ur" else o["en"]) for o in opts}
                ans = st.radio(
                    f"quiz_q_{q['id']}",
                    options=opt_keys,
                    format_func=lambda k, m=opt_labels: f"{k}: {m[k]}",
                    label_visibility="collapsed",
                    key=f"quiz_input_{active_tid}_{q['id']}",
                )
                submitted_answers[q["id"]] = ans or ""
            else:
                st.caption(t("advisory_warning", c_lang))
                ans = st.text_area(
                    "اپنا جواب لکھیں" if c_lang == "ur" else "Write your answer",
                    key=f"quiz_input_{active_tid}_{q['id']}",
                    height=90,
                )
                submitted_answers[q["id"]] = ans or ""
            st.divider()

        submit_btn = st.form_submit_button(
            "جوابات جمع کروائیں اور نتیجہ دیکھیں" if lang == "ur" else "Submit Answers & Check Results",
            type="primary",
            use_container_width=True,
        )

    if submit_btn:
        user_id = session.user_id if session else "guest_transient"

        def _subj_eval(q_item: dict, text_ans: str, language: str) -> dict:
            return orchestrator.evaluate_subjective_answer(user_id, q_item, text_ans, language=language)

        summary = ScoringService.score_assessment(
            questions,
            submitted_answers,
            subjective_evaluator=_subj_eval if session else None,
            language=lang,
        )

        if session:
            try:
                attempt = repo.save_assessment_attempt(
                    actor_user_id=session.user_id,
                    assessment_id=f"quiz_{topic['id']}",
                    subject_id=topic["subject_id"],
                    topic_id=topic["id"],
                    assessment_type="quiz",
                    submission_token=st.session_state[token_key],
                    curriculum_version=int(topic.get("curriculum_version", 1)),
                    objective_earned=summary.objective_earned,
                    objective_possible=summary.objective_possible,
                    objective_percentage=summary.objective_percentage,
                    subjective_count=summary.subjective_count,
                    answers=[ga.__dict__ for ga in summary.graded_answers],
                    summary={"per_topic_scores": summary.per_topic_scores},
                )
                tscore = summary.per_topic_scores.get(topic["id"])
                if tscore and tscore["possible"] > 0:
                    mastery_svc.record_evidence_and_recompute(
                        actor_user_id=session.user_id,
                        topic_id=topic["id"],
                        source_type="quiz",
                        source_id=attempt["id"],
                        score_ratio=tscore["earned"] / tscore["possible"],
                        correct_delta=int(tscore["correct"]),
                        total_delta=int(tscore["total"]),
                        notes="Topic quiz attempt",
                    )
                repo.record_history(
                    session.user_id,
                    topic["subject_id"],
                    topic["id"],
                    "quiz_completed",
                    "student_led",
                    {"percentage": summary.objective_percentage},
                    curriculum_version=int(topic.get("curriculum_version", 1)),
                )
                st.session_state[token_key] = str(uuid.uuid4())
            except DuplicateSubmissionError:
                st.warning("Duplicate submission prevented — this attempt was already saved.")
                return
            except RepositoryError as exc:
                st.warning(
                    "Quiz scored below, but could not persist to Supabase. Please run "
                    "`database/migrations/004_seed_curriculum.sql` in Supabase SQL Editor. "
                    f"(Detail: {exc})"
                )

        st.success(
            f"Objective Score (Deterministic): {summary.objective_earned} / {summary.objective_possible} ({summary.objective_percentage}%)"
        )

        for idx, ga in enumerate(summary.graded_answers, start=1):
            if not ga.is_advisory_only:
                icon = "✅" if ga.is_correct else "❌"
                st.markdown(f"**Q{idx} {icon}** — Score: `{ga.objective_score}/{ga.max_score}`")
                st.markdown(
                    f'<div class="{rtl_cls}"><small>{ga.explanation_ur if c_lang == "ur" else ga.explanation_en}</small></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(f"**Q{idx} (Open-Ended — Advisory Feedback Only)**")
                st.warning(t("advisory_warning", lang))
                fb = ga.advisory_feedback or {}
                st.write(fb.get("feedback_text", ""))
                if fb.get("strengths"):
                    st.write("**Strengths:** " + "; ".join(fb["strengths"]))
                if fb.get("improvements"):
                    st.write("**Suggestions:** " + "; ".join(fb["improvements"]))
                st.caption(f"Model Explanation: {ga.explanation_ur if lang == 'ur' else ga.explanation_en}")
                st.caption(fb.get("confidence_note", ""))
