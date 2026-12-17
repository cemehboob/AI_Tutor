"""Subjects Library (all 11 subjects) and Bilingual Lesson Viewer."""

from __future__ import annotations

import streamlit as st

from services.i18n import pick_lang, t


def render_subjects_lessons(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session:
        st.info(t("guest_banner", lang))

    st.header("📚 " + t("nav_subjects", lang))

    subjects = curriculum.list_subjects()
    selected_sid = st.session_state.get("selected_subject_id") or "math"

    # Subject selector grid
    cols = st.columns(4)
    for idx, subj in enumerate(subjects):
        with cols[idx % 4]:
            readiness = subj.get("content_readiness", "structure_only")
            badge = (
                ("تیار" if lang == "ur" else "MVP Populated")
                if readiness == "populated"
                else ("ڈھانچہ تیار" if lang == "ur" else "Structure Only")
            )
            label = f"{subj.get('icon', '📘')} {pick_lang(subj, 'name', lang)}"
            if st.button(f"{label}\n[{badge}]", key=f"subj_btn_{subj['id']}", use_container_width=True):
                st.session_state["selected_subject_id"] = subj["id"]
                st.session_state["selected_topic_id"] = None
                st.rerun()

    st.divider()
    active_subj = curriculum.get_subject(selected_sid)
    if not active_subj:
        return

    st.subheader(f"{active_subj.get('icon', '📘')} {pick_lang(active_subj, 'name', lang)}")
    st.write(pick_lang(active_subj, "description", lang))

    if active_subj.get("content_readiness") != "populated":
        st.warning(
            "اس مضمون کا نصابی ڈھانچہ تیار ہے، تاہم مکمل دو لسانی اسباق اگلے مرحلے میں شامل کیے جائیں گے۔ "
            "فی الحال بنیادی ریاضی، انگریزی اور اردو مکمل طور پر دستیاب ہیں۔"
            if lang == "ur"
            else "Curriculum structure is established for this subject, and full bilingual lessons are scheduled for a future phase. "
            "Populated MVP lessons are currently available in Foundational Mathematics, English, and Urdu."
        )
        planned = active_subj.get("planned_chapters", [])
        if planned:
            st.markdown("**" + ("مجوزہ ابواب:" if lang == "ur" else "Planned Chapters:") + "**")
            for ch in planned:
                st.write(f"• {ch['ur'] if lang == 'ur' else ch['en']}")
        return

    chapters = curriculum.get_chapters_for_subject(selected_sid, include_unpublished=False)
    all_topics = [topic for ch in chapters for topic in ch.get("topics", [])]
    if not all_topics:
        st.info("No published lessons found for this subject yet.")
        return

    selected_tid = st.session_state.get("selected_topic_id")
    if selected_tid not in {t_item["id"] for t_item in all_topics}:
        selected_tid = all_topics[0]["id"]
        st.session_state["selected_topic_id"] = selected_tid

    left, right = st.columns([1, 2.2], gap="large")
    with left:
        st.markdown("**" + ("ابواب اور اسباق" if lang == "ur" else "Chapters & Topics") + "**")
        for ch in chapters:
            st.markdown(f"*{pick_lang(ch, 'title', lang)}*")
            for topic in ch.get("topics", []):
                is_active = topic["id"] == selected_tid
                prefix = "👉 " if is_active else "• "
                if st.button(
                    f"{prefix}{pick_lang(topic, 'title', lang)}",
                    key=f"topic_btn_{topic['id']}",
                    use_container_width=True,
                ):
                    st.session_state["selected_topic_id"] = topic["id"]
                    if session:
                        repo.record_history(
                            session.user_id, selected_sid, topic["id"], "lesson_viewed", "student_led"
                        )
                    st.rerun()

    with right:
        topic = curriculum.get_topic(selected_tid, include_unpublished=False)
        if not topic:
            return
        st.markdown(f"### {pick_lang(topic, 'title', lang)}")
        st.caption(
            f"Difficulty: {topic['difficulty']} | Est. {topic['estimated_minutes']} min | Version v{topic.get('curriculum_version', 1)}"
        )

        # Objectives
        st.markdown("**" + ("تعلیمی مقاصد" if lang == "ur" else "Learning Objectives") + "**")
        for obj in topic.get("objectives", []):
            st.write(f"✅ {obj['ur'] if lang == 'ur' else obj['en']}")

        # Explanation
        st.markdown("**" + ("وضاحت" if lang == "ur" else "Explanation") + "**")
        st.markdown(f'<div class="aitutor-card">{pick_lang(topic, "explanation", lang)}</div>', unsafe_allow_html=True)

        # Examples
        st.markdown("**" + ("مثالیں" if lang == "ur" else "Worked Examples") + "**")
        for ex in topic.get("examples", []):
            with st.expander(pick_lang(ex, "title", lang), expanded=True):
                st.write(pick_lang(ex, "content", lang))

        # Action bar
        b1, b2, b3 = st.columns(3)
        if b1.button("📝 " + ("مشق اور کوئز" if lang == "ur" else "Practice & Quiz"), type="primary", use_container_width=True):
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "assessments"
            st.rerun()
        if b2.button("🤖 " + ("اے آئی استاد سے پوچھیں" if lang == "ur" else "Ask AI Tutor"), use_container_width=True):
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "tutor"
            st.rerun()
        if session:
            bookmarks = {b["topic_id"] for b in repo.list_bookmarks(session.user_id)}
            bm_label = (
                ("🔖 محفوظ شدہ" if lang == "ur" else "🔖 Bookmarked")
                if topic["id"] in bookmarks
                else ("🔖 محفوظ کریں" if lang == "ur" else "🔖 Bookmark")
            )
            if b3.button(bm_label, use_container_width=True):
                repo.toggle_bookmark(session.user_id, topic["id"])
                st.rerun()
