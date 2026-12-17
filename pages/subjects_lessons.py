"""Subjects Library (all 11 subjects) and Bilingual Lesson Viewer."""

from __future__ import annotations

import json
import streamlit as st

from services.i18n import is_rtl_subject, pick_lang, subject_content_lang, t


def render_subjects_lessons(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session:
        st.info(t("guest_banner", lang))

    st.header("📚 " + t("nav_subjects", lang))

    # Show resumed bookmark confirmation if arriving from a lesson bookmark
    resumed = st.session_state.pop("resumed_bookmark", None)
    if resumed and resumed.get("section") == "lesson":
        st.success(
            "🔖 آپ اپنے محفوظ شدہ سبق پر واپس آ گئے ہیں۔"
            if lang == "ur"
            else "🔖 Resumed directly at your bookmarked lesson!"
        )

    # Quick Bookmarks bar on Subjects & Lessons page
    if session:
        user_bookmarks = repo.list_bookmarks(session.user_id)
        if user_bookmarks:
            with st.expander("🔖 " + (f"آپ کے محفوظ شدہ اسباق ({len(user_bookmarks)})" if lang == "ur" else f"Your Bookmarks ({len(user_bookmarks)}) — Jump Directly"), expanded=False):
                for bm in user_bookmarks:
                    b_tid = bm["topic_id"]
                    b_topic = curriculum.get_topic(b_tid, include_unpublished=False)
                    if not b_topic:
                        continue
                    try:
                        b_meta = json.loads(bm.get("note") or "{}") if isinstance(bm.get("note"), str) else {}
                    except Exception:
                        b_meta = {}
                    b_sec = b_meta.get("section", "lesson")
                    b_qnum = b_meta.get("question_number")
                    b_lang = subject_content_lang(b_topic["subject_id"], lang)
                    b_title = pick_lang(b_topic, "title", b_lang)
                    b_place = f"Quiz Q#{b_qnum}" if (b_sec == "quiz" and b_qnum) else ("Quiz" if b_sec == "quiz" else "Lesson")
                    c_bm1, c_bm2, c_bm3 = st.columns([3, 1.2, 0.5])
                    c_bm1.write(f"**{b_title}** (`{b_topic['subject_id'].upper()}`) — *{b_place}*")
                    if c_bm2.button("▶️ Open", key=f"subj_bm_go_{b_tid}", type="primary", use_container_width=True):
                        st.session_state["selected_subject_id"] = b_topic["subject_id"]
                        st.session_state["selected_topic_id"] = b_tid
                        st.session_state["resumed_bookmark"] = b_meta
                        st.session_state["current_page"] = "assessments" if b_sec == "quiz" else "subjects"
                        st.rerun()
                    if c_bm3.button("🗑️", key=f"subj_bm_del_{b_tid}", use_container_width=True):
                        repo.remove_bookmark(session.user_id, b_tid)
                        st.rerun()

    subjects = curriculum.list_subjects()
    selected_sid = st.session_state.get("selected_subject_id") or "math"

    # Subject selector grid (Urdu, Pakistan Studies, Islamiat show Urdu script title)
    cols = st.columns(4)
    for idx, subj in enumerate(subjects):
        with cols[idx % 4]:
            s_lang = subject_content_lang(subj["id"], lang)
            label = f"{subj.get('icon', '📘')} {pick_lang(subj, 'name', s_lang)}"
            btn_type = "primary" if subj["id"] == selected_sid else "secondary"
            if st.button(label, key=f"subj_btn_{subj['id']}", type=btn_type, use_container_width=True):
                st.session_state["selected_subject_id"] = subj["id"]
                st.session_state["selected_topic_id"] = None
                st.rerun()

    st.divider()
    active_subj = curriculum.get_subject(selected_sid)
    if not active_subj:
        return

    c_lang = subject_content_lang(selected_sid, lang)
    rtl = is_rtl_subject(selected_sid, lang)
    rtl_cls = " rtl-urdu-block" if rtl else ""

    if rtl:
        st.markdown(
            f'<div class="rtl-urdu-block">'
            f'<h3>{active_subj.get("icon", "📘")} {pick_lang(active_subj, "name", c_lang)}</h3>'
            f'<p>{pick_lang(active_subj, "description", c_lang)}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.subheader(f"{active_subj.get('icon', '📘')} {pick_lang(active_subj, 'name', c_lang)}")
        st.write(pick_lang(active_subj, "description", c_lang))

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
        st.markdown(
            f'<div class="{rtl_cls}"><strong>{"ابواب اور اسباق" if c_lang == "ur" else "Chapters & Topics"}</strong></div>',
            unsafe_allow_html=True,
        )
        for ch in chapters:
            st.markdown(f'<div class="{rtl_cls}"><em>{pick_lang(ch, "title", c_lang)}</em></div>', unsafe_allow_html=True)
            for topic in ch.get("topics", []):
                is_active = topic["id"] == selected_tid
                prefix = "👉 " if is_active else "• "
                if st.button(
                    f"{prefix}{pick_lang(topic, 'title', c_lang)}",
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
        st.markdown(f'<div class="{rtl_cls}"><h3>{pick_lang(topic, "title", c_lang)}</h3></div>', unsafe_allow_html=True)
        st.caption(
            f"Difficulty: {topic['difficulty']} | Est. {topic['estimated_minutes']} min | Version v{topic.get('curriculum_version', 1)}"
        )

        # Objectives
        st.markdown(
            f'<div class="{rtl_cls}"><strong>{"تعلیمی مقاصد" if c_lang == "ur" else "Learning Objectives"}</strong></div>',
            unsafe_allow_html=True,
        )
        for obj in topic.get("objectives", []):
            obj_txt = obj["ur"] if c_lang == "ur" else obj["en"]
            st.markdown(f'<div class="{rtl_cls}">✅ {obj_txt}</div>', unsafe_allow_html=True)

        # Explanation
        st.markdown(
            f'<div class="{rtl_cls}" style="margin-top:0.6rem;"><strong>{"وضاحت" if c_lang == "ur" else "Explanation"}</strong></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="aitutor-card{rtl_cls}">{pick_lang(topic, "explanation", c_lang)}</div>',
            unsafe_allow_html=True,
        )

        # Examples
        st.markdown(
            f'<div class="{rtl_cls}"><strong>{"مثالیں" if c_lang == "ur" else "Worked Examples"}</strong></div>',
            unsafe_allow_html=True,
        )
        for ex in topic.get("examples", []):
            with st.expander(pick_lang(ex, "title", c_lang), expanded=True):
                st.markdown(
                    f'<div class="{rtl_cls}">{pick_lang(ex, "content", c_lang)}</div>',
                    unsafe_allow_html=True,
                )

        # Action bar
        b1, b2, b3 = st.columns(3)
        if b1.button("📝 " + ("مشق اور کوئز" if c_lang == "ur" else "Practice & Quiz"), type="primary", use_container_width=True):
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "assessments"
            st.rerun()
        if b2.button("🤖 " + ("اے آئی استاد سے پوچھیں" if c_lang == "ur" else "Ask AI Tutor"), use_container_width=True):
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "tutor"
            st.rerun()
        if session:
            bookmarks = {b["topic_id"] for b in repo.list_bookmarks(session.user_id)}
            is_bookmarked = topic["id"] in bookmarks
            bm_label = (
                ("🔖 محفوظ شدہ (ہٹائیں)" if c_lang == "ur" else "🔖 Bookmarked (Remove)")
                if is_bookmarked
                else ("🔖 سبق محفوظ کریں" if c_lang == "ur" else "🔖 Bookmark Lesson")
            )
            if b3.button(bm_label, use_container_width=True):
                if is_bookmarked:
                    repo.remove_bookmark(session.user_id, topic["id"])
                    st.toast("Bookmark removed." if lang == "en" else "بک مارک ہٹا دیا گیا۔")
                else:
                    note_payload = json.dumps(
                        {"section": "lesson", "subject_id": selected_sid, "topic_id": topic["id"]}
                    )
                    repo.upsert_bookmark(session.user_id, topic["id"], note=note_payload)
                    st.toast("Lesson bookmarked! Resume anytime from Dashboard." if lang == "en" else "سبق محفوظ کر لیا گیا!")
                st.rerun()
