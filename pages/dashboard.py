"""Student Dashboard — Genuine persisted metrics, mode switcher, and next lesson."""

from __future__ import annotations

import json
import time
import streamlit as st

from components.charts import (
    HOME_CHART_TYPES,
    WEEKDAYS,
    build_home_overall_progress_chart,
    resolve_active_home_chart_type,
)
from services.i18n import pick_lang, subject_content_lang, t


def render_dashboard(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    progress_svc = ctx["progress_service"]
    mastery_svc = ctx["mastery_service"]

    if not session:
        st.info(t("guest_banner", lang))
        st.session_state["current_page"] = "subjects"
        return

    bundle = repo.get_profile_bundle(session.user_id, session.user_id)
    current_mode = bundle["student_profile"].get("current_learning_mode", "ai_led")
    summary = progress_svc.get_dashboard_summary(session.user_id)

    # Load admin-configured Home Progress Chart settings (cached 120s to keep clicks snappy)
    _now_ts = time.time()
    _hc_cache = st.session_state.get("_home_chart_cfg_cache")
    if _hc_cache and (_now_ts - _hc_cache[0]) < 120:
        home_chart_cfg = _hc_cache[1]
    else:
        try:
            home_chart_cfg = repo.get_home_chart_config()
        except Exception:
            home_chart_cfg = {"enabled": True, "schedule_mode": "weekly", "fixed_chart_type": "bar", "weekly_schedule": {}}
        st.session_state["_home_chart_cfg_cache"] = (_now_ts, home_chart_cfg)

    show_home_chart = bool(home_chart_cfg.get("enabled", True))

    if show_home_chart:
        # Compute real subject-wise overall progress across all subjects selected by the learner
        curriculum = ctx["curriculum"]
        user_subjects = [
            s
            for s in curriculum.list_subjects_for_user(session.user_id)
            if s.get("content_readiness") == "populated"
        ]
        mastery_by_subj: dict[str, list[float]] = {}
        for m in summary.get("mastery_rows", []):
            sid = m.get("subject_id")
            if sid:
                mastery_by_subj.setdefault(sid, []).append(float(m.get("mastery_score", 0.0)))

        subject_scores: list[dict] = []
        for s in user_subjects:
            sid = s["id"]
            s_scores = mastery_by_subj.get(sid, [])
            avg_s = round(sum(s_scores) / len(s_scores), 1) if s_scores else 0.0
            subject_scores.append(
                {
                    "subject_id": sid,
                    "name": pick_lang(s, "name", subject_content_lang(sid, lang)),
                    "score": avg_s,
                }
            )

        active_ctype, _day_key = resolve_active_home_chart_type(home_chart_cfg)
        overall_pct = (
            round(sum(x["score"] for x in subject_scores) / len(subject_scores), 1)
            if subject_scores
            else 0.0
        )

        # One unified hero frame (welcome + graph). Frame height follows the graph height.
        st.markdown(
            """
            <style>
            .st-key-home_hero_frame {
                background: var(--hero-bg, linear-gradient(135deg, #E3F0EE 0%, #EEF6F1 55%, #F6EFE6 100%));
                border: 1px solid var(--hero-border, #CFE3E0);
                border-radius: 14px;
                padding: 0.6rem 1.1rem 0.3rem 1.35rem;
                margin-bottom: 0.55rem;
                box-shadow: 0 2px 8px rgba(79, 138, 139, 0.08);
            }
            .st-key-home_hero_frame .home-hero-text h1 {
                color: var(--hero-text, #1F3A3D);
                margin: 0 0 0.3rem 0;
                padding: 0;
                line-height: 1.15;
            }
            .st-key-home_hero_frame .home-hero-text p {
                color: #5A6B72;
                margin: 0 0 0.7rem 0;
            }
            .st-key-home_hero_frame [data-testid="stPlotlyChart"] {
                background: transparent !important;
                border: none !important;
                box-shadow: none !important;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )
        with st.container(key="home_hero_frame"):
            hero_col, chart_col = st.columns([1.0, 1.35], vertical_alignment="center")
            with hero_col:
                st.markdown(
                    f"""
                    <div class="home-hero-text">
                        <h1>{"خوش آمدید، " + session.display_name if lang == "ur" else f"Welcome back, {session.display_name}"}</h1>
                        <p>{t(current_mode, lang)}</p>
                        <span style="background:#3A6F70;color:#FFFFFF;padding:5px 12px;border-radius:999px;font-size:0.85rem;font-weight:600;display:inline-block;">
                            {"مجموعی پیشرفت" if lang == "ur" else "Overall Progress"}: {overall_pct:.0f}%
                        </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with chart_col:
                home_fig = build_home_overall_progress_chart(subject_scores, chart_type=active_ctype, lang=lang)
                home_fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(
                    home_fig,
                    use_container_width=True,
                    key="home_overall_progress_chart",
                    config={
                        "displaylogo": False,
                        "displayModeBar": "hover",
                        "toImageButtonOptions": {"format": "png", "filename": "overall_progress", "scale": 2},
                    },
                )
    else:
        st.markdown(
            f"""
            <div class="aitutor-hero">
                <h1>{"خوش آمدید، " + session.display_name if lang == "ur" else f"Welcome back, {session.display_name}"}</h1>
                <p>{t(current_mode, lang)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # AI Surprise Test Button — Student-only, hidden until first assignment, then permanently visible
    surp_assignments = ctx.get("surprise_assignments") or []
    if session.role == "student" and len(surp_assignments) >= 1:
        pending_cnt = sum(1 for a in surp_assignments if a.get("status") in ("pending", "in_progress"))
        st_col1, st_col2 = st.columns([2.2, 1.4], vertical_alignment="center")
        with st_col1:
            if pending_cnt > 0:
                st.success(
                    f"🔔 **{'نیا سرپرائز ٹیسٹ دستیاب ہے!' if lang == 'ur' else 'New AI Surprise Test Available!'}** "
                    + (f"آپ کے {pending_cnt} ٹیسٹ زیر التواء ہیں۔" if lang == "ur" else f"You have {pending_cnt} pending test(s) ready to take.")
                )
            else:
                st.caption(
                    "آپ اپنے مکمل شدہ سرپرائز ٹیسٹ کی تاریخ اور کارکردگی رپورٹ کسی بھی وقت دیکھ سکتے ہیں۔"
                    if lang == "ur"
                    else "All caught up! View your Surprise Test history and performance insights anytime."
                )
        with st_col2:
            dash_btn_label = (
                f"⚡ {'اے آئی سرپرائز ٹیسٹ' if lang == 'ur' else 'AI Surprise Test'}"
                + (f" — {pending_cnt} Pending" if pending_cnt > 0 else " — View Reports")
            )
            if st.button(
                dash_btn_label,
                key="dash_surprise_test_btn",
                type="primary" if pending_cnt > 0 else "secondary",
                use_container_width=True,
            ):
                st.session_state["current_page"] = "surprise_test"
                st.rerun()

    # Mode Switcher (preserves all history)
    col_m1, col_m2 = st.columns([2, 1])
    with col_m1:
        st.caption(
            "آپ کسی بھی وقت تعلیمی طریقہ بدل سکتے ہیں، آپ کا ریکارڈ محفوظ رہے گا۔"
            if lang == "ur"
            else "Switch between Student-Led and AI-Led modes anytime without losing learning history or mastery."
        )
    with col_m2:
        new_mode = st.selectbox(
            "تعلیمی طریقہ" if lang == "ur" else "Learning Mode",
            options=["ai_led", "student_led"],
            index=0 if current_mode == "ai_led" else 1,
            format_func=lambda m: t(m, lang),
            key="dashboard_mode_select",
        )
        if new_mode != current_mode:
            repo.update_learning_mode(session.user_id, new_mode)
            if new_mode == "ai_led" and ctx.get("next_step_engine"):
                # Reconcile any activities completed in Student-Led mode and refresh recommendation
                try:
                    ctx["next_step_engine"].get_or_generate_recommendation(
                        session.user_id, force_new=True, use_ai=False
                    )
                except Exception:
                    pass
            st.toast("Learning mode updated." if lang == "en" else "تعلیمی طریقہ تبدیل کر دیا گیا۔")
            st.rerun()

    # Dedicated AI-Led Learning Dashboard (Your Next Learning Activity, Journey, Guidance)
    if current_mode == "ai_led" and session.role == "student" and ctx.get("next_step_engine"):
        from components.ai_led_dashboard_panel import render_ai_led_dashboard_panel

        render_ai_led_dashboard_panel(ctx, session, summary)
        st.divider()

    # Genuine metrics (zero fabricated numbers)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("موضوعات کا مطالعہ" if lang == "ur" else "Topics Studied", summary["topics_studied"])
    m2.metric("مہارت حاصل" if lang == "ur" else "Topics Mastered", summary["mastered_count"])
    m3.metric("مکمل جائزے" if lang == "ur" else "Assessments Taken", summary["assessments_completed"])
    avg_disp = f"{summary['average_objective_pct']}%" if summary["average_objective_pct"] is not None else "—"
    m4.metric("معروضی اوسط" if lang == "ur" else "Avg Objective Score", avg_disp)

    st.divider()

    # Bookmarked Lessons & Paused Quizzes — Direct Resume ("Continue Where You Stopped")
    bookmarks = repo.list_bookmarks(session.user_id)
    if bookmarks:
        st.subheader("🔖 " + ("محفوظ شدہ اسباق اور سوالات (جہاں رکے تھے وہیں سے جاری رکھیں)" if lang == "ur" else "Bookmarked — Continue Where You Stopped"))
        curriculum = ctx["curriculum"]
        for bm in bookmarks:
            tid = bm["topic_id"]
            topic_obj = curriculum.get_topic(tid, include_unpublished=False)
            if not topic_obj:
                continue
            try:
                meta = json.loads(bm.get("note") or "{}") if isinstance(bm.get("note"), str) else (bm.get("note") or {})
            except Exception:
                meta = {}
            section = meta.get("section", "lesson")
            q_num = meta.get("question_number")
            t_lang = subject_content_lang(topic_obj["subject_id"], lang)
            t_title = pick_lang(topic_obj, "title", t_lang)
            place_label = (
                (f"Practice & Quiz — Question #{q_num}" if q_num else "Practice & Quiz")
                if section == "quiz"
                else ("Lesson" if lang == "en" else "سبق")
            )
            bc1, bc2, bc3 = st.columns([3.0, 1.2, 0.5])
            bc1.markdown(
                f"**{t_title}** (`{topic_obj['subject_id'].upper()}`) — *{place_label}*"
            )
            if bc2.button("▶️ " + ("جاری رکھیں" if lang == "ur" else "Continue Here"), key=f"dash_bm_go_{tid}", type="primary", use_container_width=True):
                st.session_state["selected_subject_id"] = topic_obj["subject_id"]
                st.session_state["selected_topic_id"] = tid
                st.session_state["resumed_bookmark"] = meta
                st.session_state["current_page"] = "assessments" if section == "quiz" else "subjects"
                st.rerun()
            if bc3.button("🗑️", key=f"dash_bm_del_{tid}", help="Remove bookmark", use_container_width=True):
                repo.remove_bookmark(session.user_id, tid)
                st.rerun()
        st.divider()

    # Recommended Next Lesson
    rec = mastery_svc.recommend_next_topic(session.user_id)
    if rec:
        topic = rec["topic"]
        st.subheader("🎯 " + ("اگلا تجویز کردہ سبق" if lang == "ur" else "Recommended Next Lesson"))
        st.markdown(
            f"""
            <div class="aitutor-card">
                <strong>{pick_lang(topic, 'title', lang)}</strong><br/>
                <small>{topic.get('chapter_title_ur' if lang == 'ur' else 'chapter_title_en', '')} • {topic['estimated_minutes']} min • {topic['difficulty']}</small>
            </div>
            """,
            unsafe_allow_html=True,
        )
        diag_elig = ctx["plan_service"].check_diagnostic_eligibility(session.user_id)
        diag_help = (
            None
            if diag_elig["allowed"]
            else (
                f"تشخیصی جائزے کی حد پوری ہو چکی ہے ({diag_elig['used']}/{diag_elig['max_attempts']})۔ دوبارہ کوشش: {diag_elig['next_allowed_at']}"
                if lang == "ur"
                else f"Diagnostic quota exhausted ({diag_elig['used']}/{diag_elig['max_attempts']}). Try again after {diag_elig['next_allowed_at']}."
            )
        )
        c1, c2, c3 = st.columns(3)
        if c1.button("📖 " + ("سبق کھولیں" if lang == "ur" else "Open Lesson"), type="primary", use_container_width=True):
            st.session_state["selected_subject_id"] = topic["subject_id"]
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "subjects"
            st.rerun()
        if c2.button(
            "📝 " + ("تشخیصی جائزہ" if lang == "ur" else "Take Diagnostic"),
            use_container_width=True,
            disabled=not diag_elig["allowed"],
            help=diag_help,
        ):
            st.session_state["current_page"] = "diagnostic"
            st.rerun()
        if c3.button("🗺️ " + ("مہارتوں کا نقشہ" if lang == "ur" else "Knowledge Map"), use_container_width=True):
            st.session_state["current_page"] = "progress_map"
            st.rerun()

    # Recent genuine activity
    st.subheader("🕒 " + ("حالیہ تعلیمی سرگرمیاں" if lang == "ur" else "Recent Learning Activity"))
    if not summary["recent_history"]:
        st.info(
            "ابھی تک کوئی سرگرمی ریکارڈ نہیں ہوئی۔ شروع کرنے کے لیے کوئی سبق کھولیں یا تشخیصی جائزہ لیں۔"
            if lang == "ur"
            else "No learning activity recorded yet. Open a lesson or take a diagnostic assessment to begin."
        )
    else:
        for h in summary["recent_history"][:6]:
            st.write(f"• `{h['activity_type']}` — {h.get('topic_id') or h.get('subject_id') or 'General'} ({h['created_at'][:16]})")
