"""Conversational Onboarding & Learning Preferences page."""

from __future__ import annotations

import streamlit as st

from services.i18n import pick_lang, t


def render_onboarding(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session:
        st.warning("Please log in or sign up to save your onboarding profile.")
        return

    bundle = repo.get_profile_bundle(session.user_id, session.user_id)
    prof = bundle["profile"]
    sp = bundle["student_profile"]
    prefs = bundle["preferences"]

    st.header("👋 " + ("تعارف اور تعلیمی ترجیحات" if lang == "ur" else "Welcome! Let's Personalize Your Learning"))
    st.caption(t("privacy_notice", lang))

    subjects = curriculum.list_subjects()
    subj_options = {s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', lang)}" for s in subjects}

    with st.form("onboarding_form"):
        display_name = st.text_input(
            "آپ کو کس نام سے پکارا جائے؟" if lang == "ur" else "What should we call you?",
            value=prof.get("display_name", ""),
        )
        col1, col2 = st.columns(2)
        with col1:
            age_options = ["6-9", "10-13", "14-17", "18+", "prefer_not_to_say"]
            current_age = sp.get("age_range") if sp.get("age_range") in age_options else "10-13"
            age_range = st.selectbox(
                "عمر کی حد" if lang == "ur" else "Age Range",
                options=age_options,
                index=age_options.index(current_age),
            )
            pref_lang = st.selectbox(
                "پسندیدہ زبان" if lang == "ur" else "Preferred Language",
                options=["en", "ur"],
                format_func=lambda x: "English" if x == "en" else "اردو (Urdu)",
                index=1 if lang == "ur" else 0,
            )
        with col2:
            mode_options = ["ai_led", "student_led"]
            current_mode = sp.get("current_learning_mode") if sp.get("current_learning_mode") in mode_options else "ai_led"
            learning_mode = st.selectbox(
                "تعلیمی طریقہ" if lang == "ur" else "Learning Mode",
                options=mode_options,
                format_func=lambda m: t(m, lang),
                index=mode_options.index(current_mode),
            )
            time_options = ["morning", "afternoon", "evening", "flexible"]
            cur_time = prefs.get("preferred_time_of_day") if prefs.get("preferred_time_of_day") in time_options else "afternoon"
            preferred_time = st.selectbox(
                "مطالعے کا پسندیدہ وقت" if lang == "ur" else "Preferred Study Time",
                options=time_options,
                index=time_options.index(cur_time),
            )

        edu_bg = st.text_input(
            "تعلیمی پس منظر (مثلاً پرائمری، گھر پر تعلیم)" if lang == "ur" else "Educational Background (e.g., Primary, Self-taught, Returning learner)",
            value=sp.get("education_background") or "",
        )
        prev_school = st.text_input(
            "سابقہ اسکول یا سیکھنے کا تجربہ" if lang == "ur" else "Previous Schooling / Learning Experience",
            value=sp.get("previous_schooling") or "",
        )
        default_subjs = set(prefs.get("subjects_of_interest") or ["math", "english", "urdu"])
        st.markdown("**" + ("دلچسپی کے مضامین (جتنے چاہیں منتخب کریں)" if lang == "ur" else "Subjects of Interest (tick all that apply)") + "**")
        selected_subjects: list[str] = []
        subj_cols = st.columns(3)
        for idx, (sid, label) in enumerate(subj_options.items()):
            with subj_cols[idx % 3]:
                if st.checkbox(label, value=(sid in default_subjs), key=f"onb_subj_{sid}"):
                    selected_subjects.append(sid)
        goals = st.text_area(
            "آپ کے تعلیمی اہداف کیا ہیں؟" if lang == "ur" else "What are your learning goals?",
            value=sp.get("learning_goals") or "",
            height=80,
        )
        challenges = st.text_area(
            "آپ کو کن چیزوں میں مدد کی ضرورت ہے؟" if lang == "ur" else "Learning challenges or areas where you need extra help",
            value=sp.get("learning_challenges") or "",
            height=80,
        )
        c3, c4 = st.columns(2)
        with c3:
            daily_mins = st.slider(
                "روزانہ مطالعہ کا وقت (منٹ)" if lang == "ur" else "Available Daily Study Time (minutes)",
                min_value=10,
                max_value=120,
                value=int(prefs.get("daily_study_minutes") or 30),
                step=5,
            )
        with c4:
            days_week = st.slider(
                "ہفتے میں کتنے دن مطالعہ کریں گے؟" if lang == "ur" else "Study Days per Week",
                min_value=1,
                max_value=7,
                value=int(prefs.get("study_days_per_week") or 5),
            )

        submitted = st.form_submit_button(
            "محفوظ کریں اور جاری رکھیں" if lang == "ur" else "Save Preferences & Continue",
            type="primary",
            use_container_width=True,
        )
        if submitted:
            final_subjects = selected_subjects or ["math"]
            repo.update_profile_and_onboarding(
                session.user_id,
                session.user_id,
                {
                    "display_name": display_name.strip() or session.display_name,
                    "age_range": age_range,
                    "education_background": edu_bg.strip(),
                    "previous_schooling": prev_school.strip(),
                    "subjects_of_interest": final_subjects,
                    "learning_goals": goals.strip(),
                    "learning_challenges": challenges.strip(),
                    "preferred_language": pref_lang,
                    "current_learning_mode": learning_mode,
                    "daily_study_minutes": daily_mins,
                    "study_days_per_week": days_week,
                    "preferred_time_of_day": preferred_time,
                },
            )
            # Automatically close/archive any open plans & pending/in_progress tasks for removed subjects
            plan_svc = ctx.get("plan_service")
            closed_info = (
                plan_svc.close_plans_for_removed_subjects(session.user_id, final_subjects)
                if plan_svc
                else {"closed_subjects": [], "closed_tasks_count": 0}
            )
            if closed_info["closed_subjects"]:
                tracked = st.session_state.get("tracked_lesson_effort")
                if tracked and tracked.get("subject_id") in closed_info["closed_subjects"]:
                    st.session_state.pop("tracked_lesson_effort", None)
                st.toast(
                    f"Archived {len(closed_info['closed_subjects'])} plan(s) and closed {closed_info['closed_tasks_count']} open task(s) for removed subjects."
                    if pref_lang == "en"
                    else f"ہٹائے گئے مضامین کے {len(closed_info['closed_subjects'])} منصوبے اور {closed_info['closed_tasks_count']} باقی کام خودکار طور پر بند کر دیے گئے۔"
                )
            session.display_name = display_name.strip() or session.display_name
            session.preferred_language = pref_lang
            session.onboarding_completed = True
            st.session_state["lang"] = pref_lang
            st.session_state["current_page"] = "diagnostic" if learning_mode == "ai_led" else "dashboard"
            st.success("Preferences saved!" if pref_lang == "en" else "ترجیحات محفوظ ہو گئیں!")
            st.rerun()

    # Section 8: Student Profile — Surprise Test Performance (Student-only)
    if session.role == "student":
        st.divider()
        from components.surprise_performance_panel import render_surprise_performance_panel

        surp_assignments = ctx.get("surprise_assignments")
        if surp_assignments is None:
            try:
                surp_assignments = repo.list_surprise_assignments(session.user_id)
            except Exception:
                surp_assignments = []
        render_surprise_performance_panel(ctx, surp_assignments, key_prefix="prof_surp")
