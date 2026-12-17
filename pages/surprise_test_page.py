"""AI Surprise Test Page — Quiz, Written Test, or Reading Test with Improvement Graph."""

from __future__ import annotations

import uuid
import streamlit as st

from components.charts import build_improvement_graph
from database.repository import DuplicateSubmissionError, RepositoryError
from services.i18n import is_rtl_subject, pick_lang, subject_content_lang, t
from services.scoring_service import ScoringService
from services.surprise_test_service import SurpriseTestService


def render_surprise_test_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    mastery_svc = ctx["mastery_service"]
    orchestrator = ctx["ai_orchestrator"]

    st.header("⚡ " + ("اے آئی اچانک ٹیسٹ (AI Surprise Test)" if lang == "ur" else "AI Surprise Test"))

    if not session:
        st.info(
            "اے آئی اچانک ٹیسٹ آپ کی عمر، آج کے مطالعہ اور مہارت کے مطابق تیار کیا جاتا ہے۔ براہِ کرم لاگ ان کریں۔"
            if lang == "ur"
            else "AI Surprise Tests adapt to your age group, today's study, and mastery progress. Please log in to take one."
        )
        return

    surprise_svc = SurpriseTestService(
        repo=repo,
        curriculum_service=curriculum,
        provider_manager=ctx.get("provider_manager"),
    )

    # Show improvement metrics & graph at top (unique chart key prevents DuplicateElementId)
    attempts = repo.list_assessment_attempts(session.user_id)
    imp = surprise_svc.compute_improvement_stats(attempts)

    if imp["total_assessments"] > 0:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Surprise Tests", imp["surprise_tests_count"])
        m2.metric("Latest Score", f"{imp['latest_pct']}%" if imp["latest_pct"] is not None else "—")
        m3.metric("Average Score", f"{imp['average_pct']}%" if imp["average_pct"] is not None else "—")
        delta_str = f"{imp['improvement_delta']:+.1f}%" if imp["improvement_delta"] is not None else "0.0%"
        m4.metric("Improvement", delta_str, delta=delta_str)
        st.plotly_chart(
            build_improvement_graph(attempts, lang=lang),
            use_container_width=True,
            key="surprise_improvement_chart_top",
        )
        st.divider()

    if "surprise_nonce" not in st.session_state:
        st.session_state["surprise_nonce"] = str(uuid.uuid4())
    if "surprise_token" not in st.session_state:
        st.session_state["surprise_token"] = str(uuid.uuid4())

    # Surprise test format & questions are ALWAYS AI-picked/generated (cached per nonce so form reruns stay stable)
    pack_key = f"{session.user_id}:{st.session_state['surprise_nonce']}"
    cached_pack = st.session_state.get("active_surprise_pack")
    if not cached_pack or cached_pack.get("_cache_key") != pack_key:
        with st.spinner("Generating fresh AI Surprise Test..." if lang == "en" else "نیا اے آئی اچانک ٹیسٹ تیار کیا جا رہا ہے..."):
            test_pack = surprise_svc.build_surprise_test(
                actor_user_id=session.user_id,
                count=5,
                attempt_nonce=st.session_state["surprise_nonce"],
                test_format="auto",
            )
        test_pack["_cache_key"] = pack_key
        st.session_state["active_surprise_pack"] = test_pack
    else:
        test_pack = cached_pack
    questions = test_pack["questions"]
    actual_fmt = test_pack["test_format"]

    if not questions:
        st.warning("No questions available for your selected subjects yet.")
        return

    fmt_labels = {
        "mcq": "MCQ" if lang == "en" else "کثیر الانتخابی (MCQ)",
        "quiz": "Quiz" if lang == "en" else "کوئز (Quiz)",
        "reading": "Reading Test" if lang == "en" else "مطالعہ و تفہیم (Reading)",
        "written": "Written Test" if lang == "en" else "تحریری ٹیسٹ (Written)",
    }
    today_note = (
        " | Grounded in today's studied topics" if test_pack.get("based_on_today_study") else ""
    )
    st.caption(
        f"🤖 {'اے آئی کا منتخب کردہ ٹیسٹ:' if lang == 'ur' else 'AI Selected Format:'} **{fmt_labels.get(actual_fmt, actual_fmt.title())}** | "
        f"Age Group: **{test_pack['age_range']}** | "
        f"Subjects: **{', '.join(s.upper() for s in test_pack['subjects_covered'])}**{today_note}"
    )

    # Reading passage card for Reading Test format
    passage = test_pack.get("reading_passage")
    if actual_fmt == "reading" and passage:
        p_lang = subject_content_lang(passage["subject_id"], lang)
        p_rtl = " rtl-urdu-block" if is_rtl_subject(passage["subject_id"], lang) else ""
        st.markdown(
            f'<div class="aitutor-card{p_rtl}">'
            f'<strong>📖 {"مطالعہ کی عبارت:" if p_lang == "ur" else "Reading Passage:"} {passage["title_ur"] if p_lang == "ur" else passage["title_en"]}</strong><br/><br/>'
            f'{passage["body_ur"] if p_lang == "ur" else passage["body_en"]}'
            f'</div>',
            unsafe_allow_html=True,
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
            if q["question_type"] in ("mcq", "true_false"):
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
            else:
                st.caption(t("advisory_warning", s_lang))
                written_ans = st.text_area(
                    "اپنا تحریری جواب لکھیں" if s_lang == "ur" else "Write your answer",
                    key=f"surp_ans_{st.session_state['surprise_nonce']}_{q['id']}",
                    height=100,
                )
                answers[q["id"]] = written_ans or ""
            st.divider()

        submitted = st.form_submit_button(
            "⚡ " + ("اچانک ٹیسٹ جمع کروائیں اور نتیجہ دیکھیں" if lang == "ur" else "Submit Surprise Test & View Improvement"),
            type="primary",
            use_container_width=True,
        )

    if submitted:
        def _subj_eval(q_item: dict, text_ans: str, language: str) -> dict:
            return orchestrator.evaluate_subjective_answer(session.user_id, q_item, text_ans, language=language)

        summary = ScoringService.score_assessment(
            questions,
            answers,
            subjective_evaluator=_subj_eval if actual_fmt == "written" else None,
            language=lang,
        )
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
                subjective_count=summary.subjective_count,
                answers=[ga.__dict__ for ga in summary.graded_answers],
                summary={
                    "per_topic_scores": summary.per_topic_scores,
                    "age_range": test_pack["age_range"],
                    "format": actual_fmt,
                    "question_ids": [q["id"] for q in questions],
                    "prompts": [q.get("prompt_en", "") for q in questions],
                },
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
                    notes=f"AI Surprise Test ({actual_fmt})",
                )
            repo.record_history(
                session.user_id,
                primary_sid,
                None,
                "quiz_completed",
                "ai_led",
                {"type": f"surprise_{actual_fmt}", "percentage": summary.objective_percentage},
            )
            st.session_state["surprise_token"] = str(uuid.uuid4())
            st.session_state["surprise_nonce"] = str(uuid.uuid4())
            st.session_state.pop("active_surprise_pack", None)
            st.session_state["surprise_prompt_dismissed"] = True
        except DuplicateSubmissionError:
            st.warning("This surprise test submission was already recorded.")
        except RepositoryError as exc:
            st.warning(f"Scored locally, but could not save to Supabase (ensure Migration 004 is run): {exc}")

        if summary.objective_possible > 0:
            st.success(
                f"⚡ Surprise {actual_fmt.title()} Result: **{summary.objective_earned} / {summary.objective_possible} ({summary.objective_percentage}%)**"
            )
        else:
            st.success(f"⚡ Surprise Written Test Submitted! Review your advisory feedback below.")

        for idx, ga in enumerate(summary.graded_answers, start=1):
            if not ga.is_advisory_only:
                icon = "✅" if ga.is_correct else "❌"
                st.markdown(f"**Q{idx} {icon}** — Score: `{ga.objective_score}/{ga.max_score}`")
                st.caption(ga.explanation_ur if lang == "ur" else ga.explanation_en)
            else:
                st.markdown(f"**Q{idx} (Written Response — Advisory Feedback)**")
                fb = ga.advisory_feedback or {}
                st.write(fb.get("feedback_text", ""))
                st.caption(f"Model Explanation: {ga.explanation_ur if lang == 'ur' else ga.explanation_en}")

        # Unique chart key prevents StreamlitDuplicateElementId!
        updated_attempts = repo.list_assessment_attempts(session.user_id)
        if updated_attempts:
            st.plotly_chart(
                build_improvement_graph(updated_attempts, lang=lang),
                use_container_width=True,
                key="surprise_improvement_chart_result",
            )
