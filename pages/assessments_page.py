"""Practice & Quizzes — Deterministic Objective Scoring + Advisory Subjective Feedback."""

from __future__ import annotations

import json
import uuid
import streamlit as st
import streamlit.components.v1 as components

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

    subjects = curriculum.list_subjects_for_user(session.user_id if session else None)
    if not subjects:
        st.info("No subjects available.")
        return

    subj_ids = [s["id"] for s in subjects]
    subj_labels = {
        s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', subject_content_lang(s['id'], lang))}"
        for s in subjects
    }

    # Resolve pre-selected topic (from Dashboard bookmark, Learning Plan, or Subjects & Lessons)
    pre_tid = st.session_state.get("selected_topic_id")
    pre_topic = curriculum.get_topic(pre_tid, include_unpublished=False) if pre_tid else None
    default_sid = (
        pre_topic["subject_id"]
        if (pre_topic and pre_topic["subject_id"] in subj_ids)
        else (
            st.session_state.get("selected_subject_id")
            if st.session_state.get("selected_subject_id") in subj_ids
            else subj_ids[0]
        )
    )

    col_s, col_c, col_t = st.columns([1.15, 1.35, 1.5])
    with col_s:
        subject_id = st.selectbox(
            "1. مضمون منتخب کریں" if lang == "ur" else "1. Select Subject (searchable)",
            options=subj_ids,
            index=subj_ids.index(default_sid),
            format_func=lambda sid: subj_labels[sid],
            key="assess_subject_select",
        )
    st.session_state["selected_subject_id"] = subject_id

    chapters = curriculum.get_chapters_for_subject(subject_id, include_unpublished=False)
    chapters = [ch for ch in chapters if ch.get("topics")]
    if not chapters:
        st.info("No published chapters or topics found for this subject yet.")
        return

    c_lang_nav = subject_content_lang(subject_id, lang)
    ch_ids = [ch["id"] for ch in chapters]
    ch_map = {ch["id"]: ch for ch in chapters}
    ch_labels = {ch["id"]: pick_lang(ch, "title", c_lang_nav) for ch in chapters}

    default_cid = (
        pre_topic["chapter_id"]
        if (pre_topic and pre_topic["subject_id"] == subject_id and pre_topic.get("chapter_id") in ch_ids)
        else ch_ids[0]
    )

    with col_c:
        chapter_id = st.selectbox(
            "2. باب منتخب کریں" if lang == "ur" else "2. Select Chapter (searchable)",
            options=ch_ids,
            index=ch_ids.index(default_cid),
            format_func=lambda cid: ch_labels[cid],
            key=f"assess_chapter_select_{subject_id}",
        )

    chapter_topics = ch_map[chapter_id].get("topics", [])
    topic_ids = [t_item["id"] for t_item in chapter_topics]
    topic_labels = {t_item["id"]: pick_lang(t_item, "title", c_lang_nav) for t_item in chapter_topics}
    default_tid = pre_tid if pre_tid in topic_ids else topic_ids[0]

    with col_t:
        active_tid = st.selectbox(
            "3. موضوع منتخب کریں" if lang == "ur" else "3. Select Topic (filtered by chapter)",
            options=topic_ids,
            index=topic_ids.index(default_tid),
            format_func=lambda tid: topic_labels[tid],
            key=f"assess_topic_select_{chapter_id}",
        )

    st.session_state["selected_topic_id"] = active_tid
    topic = curriculum.get_topic(active_tid, include_unpublished=False)
    if not topic:
        return

    st.caption(f"{subj_labels[subject_id]} › {ch_labels[chapter_id]} › **{topic_labels[active_tid]}**")

    # Lesson-Completion Gate for Students: must complete the lesson OR confirm "I already know this lesson"
    if session and session.role == "student":
        confirmed_known: set[str] = st.session_state.setdefault("confirmed_known_lessons", set())
        plan_svc = ctx.get("plan_service")
        open_lesson_act = (
            plan_svc.get_open_activity_for_topic(session.user_id, topic["subject_id"], topic["id"], ("lesson", "revision"))
            if plan_svc
            else None
        )
        # Check if student has already completed or studied this lesson (mastery / completion / confirmed)
        has_lesson_done = (
            topic["id"] in confirmed_known
            or (
                open_lesson_act is None
                and any(
                    h.get("topic_id") == topic["id"] and h.get("activity_type") in ("lesson_viewed", "quiz_completed")
                    for h in repo.list_history(session.user_id, limit=80)
                )
            )
        )
        if not has_lesson_done:
            topic_title_disp = topic_labels[active_tid]
            subj_title_disp = subj_labels[subject_id]
            ch_title_disp = ch_labels[chapter_id]
            objs_preview = [
                (o["ur"] if lang == "ur" else o["en"]) for o in (topic.get("objectives") or [])[:2]
            ]

            def _go_to_lesson() -> None:
                st.session_state["_lesson_nav_target_sid"] = topic["subject_id"]
                st.session_state["_lesson_nav_target_cid"] = topic.get("chapter_id")
                st.session_state["_lesson_nav_target_tid"] = topic["id"]
                st.session_state["current_page"] = "subjects"
                st.rerun()

            def _mark_known_and_unlock() -> None:
                confirmed_known.add(topic["id"])
                if open_lesson_act:
                    repo.update_plan_activity_status(session.user_id, open_lesson_act["id"], "completed")
                elif plan_svc:
                    plan_svc.mark_matching_activity_completed(
                        session.user_id, topic["subject_id"], topic["id"], ("lesson", "revision")
                    )
                repo.record_history(
                    session.user_id,
                    topic["subject_id"],
                    topic["id"],
                    "lesson_viewed",
                    "student_led",
                    {"confirmed_already_known": True},
                )
                try:
                    repo.remove_bookmark(session.user_id, topic["id"])
                except Exception:
                    pass
                st.toast("Lesson marked known — Practice & Quiz unlocked!" if lang == "en" else "سبق مکمل نشان زد — کوئز کھل گیا!")
                st.rerun()

            @st.dialog("📚 " + ("پہلے سبق مکمل کریں" if lang == "ur" else "Complete Lesson Before Practice & Quiz"))
            def _force_lesson_popup() -> None:
                st.warning(
                    (
                        f"آپ نے ابھی **{topic_title_disp}** ({subj_title_disp} › {ch_title_disp}) کا سبق مکمل نہیں کیا۔ "
                        "کوئز اور مشق شروع کرنے سے پہلے براہِ کرم سبق کے صفحے پر جائیں اور سبق پڑھیں۔"
                    )
                    if lang == "ur"
                    else (
                        f"You have not completed the lesson **{topic_title_disp}** ({subj_title_disp} › {ch_title_disp}) yet. "
                        "Please go to the Lesson page first so you can learn the concept before taking its Practice & Quiz."
                    )
                )
                if objs_preview:
                    st.markdown("**" + ("اس سبق میں آپ سیکھیں گے:" if lang == "ur" else "What this lesson covers:") + "**")
                    for ob in objs_preview:
                        st.markdown(f"- ✅ {ob}")
                if st.button(
                    "📖 " + (f"سبق کے صفحے پر جائیں — {topic_title_disp}" if lang == "ur" else f"Go to Lesson Page — {topic_title_disp}"),
                    key=f"dlg_force_lesson_{active_tid}",
                    type="primary",
                    use_container_width=True,
                ):
                    _go_to_lesson()
                if st.button(
                    "✔️ " + ("میں یہ سبق پہلے سے جانتا ہوں — کوئز کھولیں" if lang == "ur" else "I Already Know This Lesson — Unlock Practice & Quiz"),
                    key=f"dlg_force_know_{active_tid}",
                    use_container_width=True,
                ):
                    _mark_known_and_unlock()

            _force_lesson_popup()

            # Fallback inline card if user dismisses the popup via X
            with st.container(border=True):
                st.info(
                    f"📚 **{topic_title_disp}** — "
                    + (
                        "کوئز کھولنے کے لیے پہلے سبق مکمل کریں۔"
                        if lang == "ur"
                        else "Complete this lesson first to unlock Practice & Quiz."
                    )
                )
                if st.button(
                    "📖 " + ("سبق کے صفحے پر جائیں" if lang == "ur" else f"Go to Lesson Page — {topic_title_disp}"),
                    key=f"gate_open_lesson_{active_tid}",
                    type="primary",
                    use_container_width=True,
                ):
                    _go_to_lesson()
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

    # Check if arriving from a saved quiz-question bookmark and restore draft answers
    resumed_bm = st.session_state.pop("resumed_bookmark", None)
    bookmarked_q_id: str | None = None
    saved_drafts: dict[str, str] = {}
    if resumed_bm and resumed_bm.get("section") == "quiz" and resumed_bm.get("topic_id") == active_tid:
        bookmarked_q_id = resumed_bm.get("question_id")
        saved_drafts = resumed_bm.get("draft_answers") or {}
        q_num_res = resumed_bm.get("question_number")
        st.success(
            (f"🔖 آپ اپنے محفوظ شدہ سوال (#{q_num_res}) پر واپس آ گئے ہیں؛ پہلے سے منتخب جوابات بحال کر دیے گئے ہیں۔")
            if lang == "ur"
            else f"🔖 Resumed directly at your bookmarked quiz question (#{q_num_res})! Any saved answers have been restored."
        )
    elif session:
        # Also auto-load any saved draft bookmark for this topic if present
        for bm in repo.list_bookmarks(session.user_id):
            if bm["topic_id"] == active_tid and bm.get("note"):
                try:
                    m = json.loads(bm["note"])
                    if m.get("section") == "quiz":
                        bookmarked_q_id = m.get("question_id")
                        saved_drafts = m.get("draft_answers") or {}
                except Exception:
                    pass

    with st.form(f"quiz_form_{active_tid}"):
        submitted_answers: dict[str, str] = {}
        for idx, q in enumerate(questions, start=1):
            bm_tag = " 🔖 *(Bookmarked Here)*" if bookmarked_q_id and q["id"] == bookmarked_q_id else ""
            st.markdown(
                f'<div class="{rtl_cls}"><strong>Q{idx}. {pick_lang(q, "prompt", c_lang)}</strong> <em>(Difficulty: {q["difficulty"]})</em>{bm_tag}</div>',
                unsafe_allow_html=True,
            )
            if q["question_type"] in ("mcq", "true_false"):
                opts = q.get("options", [])
                opt_keys = [o["key"] for o in opts]
                opt_labels = {o["key"]: (o["ur"] if c_lang == "ur" else o["en"]) for o in opts}
                default_idx = 0
                if q["id"] in saved_drafts and saved_drafts[q["id"]] in opt_keys:
                    default_idx = opt_keys.index(saved_drafts[q["id"]])
                ans = st.radio(
                    f"quiz_q_{q['id']}",
                    options=opt_keys,
                    index=default_idx,
                    format_func=lambda k, m=opt_labels: f"{k}: {m[k]}",
                    label_visibility="collapsed",
                    key=f"quiz_input_{active_tid}_{q['id']}",
                )
                submitted_answers[q["id"]] = ans or ""
            else:
                st.caption(t("advisory_warning", c_lang))
                ans = st.text_area(
                    "اپنا جواب لکھیں" if c_lang == "ur" else "Write your answer",
                    value=saved_drafts.get(q["id"], ""),
                    key=f"quiz_input_{active_tid}_{q['id']}",
                    height=90,
                )
                submitted_answers[q["id"]] = ans or ""
            st.divider()

        if session:
            bm_q_options = {q["id"]: f"Q{i + 1}" for i, q in enumerate(questions)}
            bm_q_id = st.selectbox(
                "🔖 " + ("کس سوال پر بک مارک محفوظ کریں؟" if lang == "ur" else "Bookmark at Question (to stop & resume later)"),
                options=list(bm_q_options.keys()),
                format_func=lambda qid: bm_q_options[qid],
                key=f"bm_q_select_{active_tid}",
            )
            c_sub, c_bm = st.columns([2, 1.2])
            submit_btn = c_sub.form_submit_button(
                "جوابات جمع کروائیں اور نتیجہ دیکھیں" if lang == "ur" else "Submit Answers & Check Results",
                type="primary",
                use_container_width=True,
            )
            bookmark_quiz_btn = c_bm.form_submit_button(
                "🔖 " + ("یہاں رکیں اور بک مارک کریں" if lang == "ur" else "Bookmark & Pause Here"),
                use_container_width=True,
            )
        else:
            submit_btn = st.form_submit_button(
                "جوابات جمع کروائیں اور نتیجہ دیکھیں" if lang == "ur" else "Submit Answers & Check Results",
                type="primary",
                use_container_width=True,
            )
            bookmark_quiz_btn = False
            bm_q_id = None

    if session and bookmark_quiz_btn and bm_q_id:
        q_idx_num = next((i + 1 for i, q in enumerate(questions) if q["id"] == bm_q_id), 1)
        note_payload = json.dumps(
            {
                "section": "quiz",
                "subject_id": topic["subject_id"],
                "topic_id": topic["id"],
                "question_id": bm_q_id,
                "question_number": q_idx_num,
                "draft_answers": submitted_answers,
            }
        )
        repo.upsert_bookmark(session.user_id, topic["id"], note=note_payload)
        st.success(
            (f"🔖 سوال #{q_idx_num} اور آپ کے منتخب جوابات محفوظ کر لیے گئے ہیں! آپ ڈیش بورڈ سے براہِ راست یہیں سے جاری رکھ سکتے ہیں۔")
            if lang == "ur"
            else f"🔖 Bookmarked at Question #{q_idx_num} with your current answers saved! Click 'Continue Here' on your Dashboard anytime to resume right at this question."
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
                # Automatically mark any matching quiz/practice plan activity as completed
                plan_svc = ctx.get("plan_service")
                if plan_svc:
                    plan_svc.mark_matching_activity_completed(
                        session.user_id,
                        topic["subject_id"],
                        topic["id"],
                        ("quiz", "practice"),
                    )
                # Idempotent AI-Led completion & next-step evaluation hook
                if ctx.get("next_step_engine") and session.role == "student":
                    active_rec = st.session_state.get("active_ai_led_recommendation") or {}
                    rec_id = active_rec.get("id") if active_rec.get("topic_id") == topic["id"] else None
                    mistakes = [
                        ga.question_id for ga in summary.graded_answers if ga.is_correct is False
                    ]
                    eval_res = ctx["next_step_engine"].complete_and_evaluate_activity(
                        actor_user_id=session.user_id,
                        event_id=f"quiz:{st.session_state[token_key]}",
                        subject_id=topic["subject_id"],
                        topic_id=topic["id"],
                        activity_type="short_quiz",
                        objective_earned=summary.objective_earned,
                        objective_possible=summary.objective_possible,
                        mistakes=mistakes,
                        recommendation_id=rec_id,
                        use_ai_next=False,
                        record_mastery=False,
                    )
                    if rec_id:
                        st.session_state.pop("active_ai_led_recommendation", None)
                    nxt = eval_res.get("next_recommendation")
                    if nxt:
                        highlights: list[str] = []
                        for h_idx, ga in enumerate(summary.graded_answers, start=1):
                            if not ga.is_advisory_only:
                                icon = "✅" if ga.is_correct else "❌"
                                exp = ga.explanation_ur if c_lang == "ur" else ga.explanation_en
                                highlights.append(f"**Q{h_idx} {icon}** ({ga.objective_score}/{ga.max_score}) — {exp}")
                            else:
                                fb_txt = (ga.advisory_feedback or {}).get("feedback_text", "")
                                highlights.append(f"**Q{h_idx} (Written)** — {fb_txt}")
                        st.session_state["_show_ai_next_popup"] = {
                            "rec": nxt,
                            "banner": (
                                f"🎉 اسکور: {summary.objective_earned}/{summary.objective_possible} ({summary.objective_percentage}%)"
                                if lang == "ur"
                                else f"🎉 Quiz Completed! Score: {summary.objective_earned}/{summary.objective_possible} ({summary.objective_percentage}%)"
                            ),
                            "highlights": highlights,
                        }
                # Automatically clear any bookmark for this topic once practice/quiz is completed
                try:
                    existing_bms = {b["topic_id"] for b in repo.list_bookmarks(session.user_id)}
                    if topic["id"] in existing_bms:
                        repo.remove_bookmark(session.user_id, topic["id"])
                        st.info(
                            "🔖 مشق/کوئز مکمل ہونے پر آپ کا محفوظ شدہ بک مارک خودکار طور پر ہٹا دیا گیا ہے۔"
                            if lang == "ur"
                            else "🔖 Bookmark cleared automatically because you completed this practice/quiz!"
                        )
                except Exception:
                    pass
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

        st.markdown('<div id="quiz-results-anchor"></div>', unsafe_allow_html=True)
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

        # Automatically scroll smoothly down to the graded results so the student sees their answers immediately
        components.html(
            """
            <script>
                setTimeout(function() {
                    try {
                        const anchor = window.parent.document.getElementById('quiz-results-anchor');
                        if (anchor) {
                            anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        }
                    } catch (e) {}
                }, 120);
            </script>
            """,
            height=0,
        )

    # Open AI-Led Next-Step Modal Popup when a recommendation is ready
    popup_data = st.session_state.get("_show_ai_next_popup")
    if session and session.role == "student" and popup_data and ctx.get("next_step_engine"):
        from components.ai_led_dashboard_panel import show_next_ai_step_popup

        show_next_ai_step_popup(
            ctx=ctx,
            session=session,
            rec=popup_data["rec"],
            completion_banner=popup_data.get("banner", ""),
            lang=lang,
            answer_highlights=popup_data.get("highlights"),
        )
