"""AI Surprise Test Page — Adaptive Check-Up with Result & Improvement Graph."""

from __future__ import annotations

import uuid
import streamlit as st

from components.charts import build_improvement_graph
from database.repository import DuplicateSubmissionError, RepositoryError
from services.i18n import is_rtl_subject, pick_lang, subject_content_lang
from services.scoring_service import ScoringService
from services.surprise_test_service import SurpriseTestService


def render_surprise_test_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    mastery_svc = ctx["mastery_service"]

    st.header("⚡ " + ("اے آئی اچانک ٹیسٹ (AI Surprise Test)" if lang == "ur" else "AI Surprise Test"))

    if not session:
        st.info(
            "اے آئی اچانک ٹیسٹ آپ کی عمر، مضامین اور مہارت کے مطابق تیار کیا جاتا ہے۔ براہِ کرم لاگ ان کریں۔"
            if lang == "ur"
            else "AI Surprise Tests adapt to your age group, selected subjects, and mastery progress. Please log in to take one."
        )
        return

    surprise_svc = SurpriseTestService(repo=repo, curriculum_service=curriculum)

    # Always show latest improvement summary & graph if the learner has previous attempts
    attempts = repo.list_assessment_attempts(session.user_id)
    imp = surprise_svc.compute_improvement_stats(attempts)

    if imp["total_assessments"] > 0:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Surprise Tests", imp["surprise_tests_count"])
        m2.metric("Latest Score", f"{imp['latest_pct']}%" if imp["latest_pct"] is not None else "—")
        m3.metric("Average Score", f"{imp['average_pct']}%" if imp["average_pct"] is not None else "—")
        delta_str = f"{imp['improvement_delta']:+.1f}%" if imp["improvement_delta"] is not None else "0.0%"
        m4.metric("Improvement", delta_str, delta=delta_str)
        st.plotly_chart(build_improvement_graph(attempts, lang=lang), use_container_width=True)
        st.divider()

    # Build a fresh adaptive surprise test anchored to session nonce
    if "surprise_nonce" not in st.session_state:
        st.session_state["surprise_nonce"] = str(uuid.uuid4())
    if "surprise_token" not in st.session_state:
        st.session_state["surprise_token"] = str(uuid.uuid4())

    test_pack = surprise_svc.build_surprise_test(
        actor_user_id=session.user_id,
        count=5,
        attempt_nonce=st.session_state["surprise_nonce"],
    )
    questions = test_pack["questions"]

    if not questions:
        st.warning("No questions available for your selected subjects yet.")
        return

    st.caption(
        (
            f"عمر کی حد: **{test_pack['age_range']}** | شامل مضامین: **{', '.join(s.upper() for s in test_pack['subjects_covered'])}** | "
            "سوالات آپ کی حالیہ کارکردگی اور عمر کے مطابق منتخب کیے گئے ہیں۔"
        )
        if lang == "ur"
        else f"Tailored to Age Group: **{test_pack['age_range']}** | Subjects: **{', '.join(s.upper() for s in test_pack['subjects_covered'])}** | Prioritizes areas needing revision & growth."
    )

    with st.form("ai_surprise_test_form"):
        answers: dict[str, str] = {}
        for idx, q in enumerate(questions, start=1):
            s_lang = subject_content_lang(q["subject_id"], lang)
            s_rtl = "rtl-urdu-block" if is_rtl_subject(q["subject_id"], lang) else ""
            st.markdown(
                f'<div class="{s_rtl}"><strong>Q{idx}. [{q["subject_id"].upper()}] {pick_lang(q, "prompt", s_lang)}</strong> '
                f'<em>({q["difficulty"]})</em></div>',
                unsafe_allow_html=True,
            )
            opts = q.get("options", [])
            opt_keys = [o["key"] for o in opts]
            opt_labels = {o["key"]: (o["ur"] if s_lang == "ur" else o["en"]) for o in opts}
            chosen = st.radio(
                f"surp_q_{q['id']}",
                options=opt_keys,
                format_func=lambda k, m=opt_labels: f"{k}: {m[k]}",
                label_visibility="collapsed",
                key=f"surp_ans_{st.session_state['surprise_nonce']}_{q['id']}",
            )
            answers[q["id"]] = chosen or ""
            st.divider()

        submitted = st.form_submit_button(
            "⚡ " + ("اچانک ٹیسٹ جمع کروائیں اور نتیجہ دیکھیں" if lang == "ur" else "Submit Surprise Test & View Improvement"),
            type="primary",
            use_container_width=True,
        )

    if submitted:
        summary = ScoringService.score_assessment(questions, answers, language=lang)
        primary_sid = questions[0]["subject_id"]
        try:
            attempt = repo.save_assessment_attempt(
                actor_user_id=session.user_id,
                assessment_id=f"surprise_{primary_sid}",
                subject_id=primary_sid,
                topic_id=None,
                assessment_type="test",
                submission_token=st.session_state["surprise_token"],
                curriculum_version=1,
                objective_earned=summary.objective_earned,
                objective_possible=summary.objective_possible,
                objective_percentage=summary.objective_percentage,
                subjective_count=0,
                answers=[ga.__dict__ for ga in summary.graded_answers],
                summary={"per_topic_scores": summary.per_topic_scores, "age_range": test_pack["age_range"], "surprise": True},
            )
            for tid, tscore in summary.per_topic_scores.items():
                ratio = (tscore["earned"] / tscore["possible"]) if tscore["possible"] > 0 else 0.0
                mastery_svc.record_evidence_and_recompute(
                    actor_user_id=session.user_id,
                    topic_id=tid,
                    source_type="test",
                    source_id=attempt["id"],
                    score_ratio=ratio,
                    correct_delta=int(tscore["correct"]),
                    total_delta=int(tscore["total"]),
                    notes="AI Surprise Test",
                )
            repo.record_history(
                session.user_id,
                primary_sid,
                None,
                "quiz_completed",
                "ai_led",
                {"type": "surprise_test", "percentage": summary.objective_percentage},
            )
            st.session_state["surprise_token"] = str(uuid.uuid4())
            st.session_state["surprise_nonce"] = str(uuid.uuid4())
            st.session_state["surprise_prompt_dismissed"] = True
        except DuplicateSubmissionError:
            st.warning("This surprise test submission was already recorded.")
        except RepositoryError as exc:
            st.warning(f"Scored locally, but could not save to Supabase (ensure Migration 004 is run): {exc}")

        st.success(
            f"⚡ Surprise Test Result: **{summary.objective_earned} / {summary.objective_possible} ({summary.objective_percentage}%)**"
        )
        for idx, ga in enumerate(summary.graded_answers, start=1):
            icon = "✅" if ga.is_correct else "❌"
            st.markdown(f"**Q{idx} {icon}** — Score: `{ga.objective_score}/{ga.max_score}`")
            st.caption(ga.explanation_ur if lang == "ur" else ga.explanation_en)

        # Immediately show updated improvement graph
        updated_attempts = repo.list_assessment_attempts(session.user_id)
        if updated_attempts:
            st.plotly_chart(build_improvement_graph(updated_attempts, lang=lang), use_container_width=True)
