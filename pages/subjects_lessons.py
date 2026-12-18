"""Subjects & Lessons — Clean Searchable Cascading Selectors (Subject -> Chapter -> Topic)."""

from __future__ import annotations

import json
import time
import streamlit as st

from components.interactive_graph_demo import get_graphical_demo_type, render_interactive_graphical_demo
from components.math_solver_widget import render_math_solver_frame
from components.simulation_studio import render_simulation_studio
from services.effort_service import evaluate_lesson_effort
from services.i18n import is_rtl_subject, pick_lang, subject_content_lang, t


def render_subjects_lessons(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session:
        st.info(t("guest_banner", lang))

    hdr_c1, hdr_c2 = st.columns([2.6, 1.2], vertical_alignment="center")
    with hdr_c1:
        st.header("📚 " + t("nav_subjects", lang))
    with hdr_c2:
        if st.session_state.get("selected_subject_id") == "math":
            if st.button(
                "🧮 " + ("ریاضی سوال حل کنندہ" if lang == "ur" else "Mathematics Question Solver"),
                key="btn_jump_math_solver",
                type="secondary",
                use_container_width=True,
            ):
                st.session_state["scroll_to_math_solver"] = True
                st.rerun()

    # Show resumed bookmark or top pending plan confirmation
    resumed = st.session_state.pop("resumed_bookmark", None)
    if resumed and resumed.get("section") == "lesson":
        st.success(
            "🔖 آپ اپنے محفوظ شدہ سبق پر واپس آ گئے ہیں۔"
            if lang == "ur"
            else "🔖 Resumed directly at your bookmarked lesson!"
        )
    auto_plan_msg = st.session_state.pop("auto_resume_plan_msg", None)
    if auto_plan_msg:
        st.info(auto_plan_msg)

    # Quick Bookmarks bar
    if session:
        user_bookmarks = repo.list_bookmarks(session.user_id)
        if user_bookmarks:
            with st.expander(
                "🔖 " + (f"آپ کے محفوظ شدہ اسباق ({len(user_bookmarks)})" if lang == "ur" else f"Your Bookmarks ({len(user_bookmarks)}) — Jump Directly"),
                expanded=False,
            ):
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

    subjects = curriculum.list_subjects_for_user(session.user_id if session else None)
    if session and len(subjects) < len(curriculum.list_subjects()):
        st.caption(
            f"آپ کے منتخب کردہ {len(subjects)} مضامین دکھائے جا رہے ہیں (آپ تعارف اور پروفائل میں کسی بھی وقت مضامین تبدیل کر سکتے ہیں)۔"
            if lang == "ur"
            else f"Showing your {len(subjects)} selected subject(s) from Onboarding & Profile (you can add or change subjects there anytime)."
        )
    subj_ids = [s["id"] for s in subjects]
    subj_labels = {
        s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', subject_content_lang(s['id'], lang))}"
        for s in subjects
    }

    # Apply any deferred Prev/Next/Post-Completion navigation BEFORE selectboxes are instantiated
    nav_sid = st.session_state.pop("_lesson_nav_target_sid", None)
    nav_cid = st.session_state.pop("_lesson_nav_target_cid", None)
    nav_tid = st.session_state.pop("_lesson_nav_target_tid", None)
    if nav_sid:
        st.session_state["selected_subject_id"] = nav_sid
        st.session_state["lesson_subject_select"] = nav_sid
    if nav_cid:
        st.session_state["selected_chapter_id"] = nav_cid
        st.session_state["lesson_chapter_select"] = nav_cid
    if nav_tid:
        st.session_state["selected_topic_id"] = nav_tid
        st.session_state["lesson_topic_select"] = nav_tid

    # Ensure widget state stays synchronized with selected_subject_id / selected_chapter_id / selected_topic_id
    current_sid = st.session_state.get("selected_subject_id")
    if current_sid not in subj_ids:
        current_sid = subj_ids[0]
        st.session_state["selected_subject_id"] = current_sid
    if st.session_state.get("lesson_subject_select") not in subj_ids:
        st.session_state["lesson_subject_select"] = current_sid

    # --- Cascading Searchable Dropdowns: 1. Subject -> 2. Chapter -> 3. Topic ---
    col_s, col_c, col_t = st.columns([1.15, 1.25, 1.4])

    with col_s:
        selected_sid = st.selectbox(
            "1. " + ("مضمون تلاش / منتخب کریں" if lang == "ur" else "Select Subject (searchable)"),
            options=subj_ids,
            index=subj_ids.index(current_sid),
            format_func=lambda sid: subj_labels[sid],
            key="lesson_subject_select",
        )

    if selected_sid != st.session_state.get("selected_subject_id"):
        st.session_state["selected_subject_id"] = selected_sid
        st.session_state["selected_chapter_id"] = None
        st.session_state["selected_topic_id"] = None

    c_lang = subject_content_lang(selected_sid, lang)
    rtl = is_rtl_subject(selected_sid, lang)
    rtl_cls = " rtl-urdu-block" if rtl else ""

    chapters = curriculum.get_chapters_for_subject(selected_sid, include_unpublished=False)
    if not chapters:
        st.info("No published chapters found for this subject yet.")
        return

    chapter_ids = [ch["id"] for ch in chapters]
    chapter_map = {ch["id"]: ch for ch in chapters}
    chapter_labels = {ch["id"]: pick_lang(ch, "title", c_lang) for ch in chapters}

    # If a specific topic was pre-selected (e.g. from Dashboard, Plan, or Bookmark), sync its chapter automatically
    pre_tid = st.session_state.get("selected_topic_id")
    if pre_tid:
        for ch in chapters:
            if any(t_item["id"] == pre_tid for t_item in ch.get("topics", [])):
                st.session_state["selected_chapter_id"] = ch["id"]
                break

    current_cid = st.session_state.get("selected_chapter_id")
    if current_cid not in chapter_ids:
        current_cid = chapter_ids[0]
        st.session_state["selected_chapter_id"] = current_cid
    if st.session_state.get("lesson_chapter_select") not in chapter_ids:
        st.session_state["lesson_chapter_select"] = current_cid

    with col_c:
        selected_cid = st.selectbox(
            "2. " + ("باب منتخب کریں" if c_lang == "ur" else "Select Chapter (searchable)"),
            options=chapter_ids,
            index=chapter_ids.index(current_cid),
            format_func=lambda cid: chapter_labels[cid],
            key="lesson_chapter_select",
        )

    if selected_cid != st.session_state.get("selected_chapter_id"):
        st.session_state["selected_chapter_id"] = selected_cid
        st.session_state["selected_topic_id"] = None

    chapter_topics = chapter_map[selected_cid].get("topics", [])
    if not chapter_topics:
        st.info("No published topics in this chapter.")
        return

    topic_ids = [t_item["id"] for t_item in chapter_topics]
    topic_labels = {t_item["id"]: pick_lang(t_item, "title", c_lang) for t_item in chapter_topics}

    current_tid = st.session_state.get("selected_topic_id")
    if current_tid not in topic_ids:
        current_tid = topic_ids[0]
        st.session_state["selected_topic_id"] = current_tid
    if st.session_state.get("lesson_topic_select") not in topic_ids:
        st.session_state["lesson_topic_select"] = current_tid

    with col_t:
        selected_tid = st.selectbox(
            "3. " + ("سبق / موضوع منتخب کریں" if c_lang == "ur" else "Select Topic (filtered by chapter)"),
            options=topic_ids,
            index=topic_ids.index(current_tid),
            format_func=lambda tid: topic_labels[tid],
            key="lesson_topic_select",
        )

    if selected_tid != st.session_state.get("selected_topic_id"):
        st.session_state["selected_topic_id"] = selected_tid
        if session:
            repo.record_history(session.user_id, selected_sid, selected_tid, "lesson_viewed", "student_led")

    st.divider()

    # --- Full-Width Bilingual Lesson Display ---
    active_subj = curriculum.get_subject(selected_sid)
    topic = curriculum.get_topic(selected_tid, include_unpublished=False)
    if not topic or not active_subj:
        return

    topic_idx = topic_ids.index(selected_tid)
    has_graph_demo = get_graphical_demo_type(selected_sid, topic) is not None
    graph_expanded = bool(st.session_state.get(f"igd_expanded_{topic['id']}", False))

    def _render_lesson_header_and_explanation() -> None:
        st.markdown(
            f'<div class="{rtl_cls}">'
            f'<small style="color:var(--text-muted);">{active_subj.get("icon", "📘")} {pick_lang(active_subj, "name", c_lang)} › {chapter_labels[selected_cid]} ({topic_idx + 1}/{len(topic_ids)})</small>'
            f'<h2 style="margin-top:0.2rem;">{pick_lang(topic, "title", c_lang)}</h2>'
            f'</div>',
            unsafe_allow_html=True,
        )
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
            f'<div class="{rtl_cls}" style="margin-top:0.45rem;"><strong>{"وضاحت" if c_lang == "ur" else "Explanation"}</strong></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="aitutor-card{rtl_cls}">{pick_lang(topic, "explanation", c_lang)}</div>',
            unsafe_allow_html=True,
        )

    if has_graph_demo and not graph_expanded:
        col_lesson_txt, col_lesson_graph = st.columns([1.15, 1.0], vertical_alignment="top")
        with col_lesson_txt:
            _render_lesson_header_and_explanation()
        with col_lesson_graph:
            render_interactive_graphical_demo(
                topic=topic,
                subject=active_subj,
                ui_lang=lang,
                compact=True,
            )
    else:
        _render_lesson_header_and_explanation()
        if has_graph_demo:
            render_interactive_graphical_demo(
                topic=topic,
                subject=active_subj,
                ui_lang=lang,
                compact=False,
            )

    # Worked Examples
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

    # Plan task effort tracking & completion banner
    plan_svc = ctx.get("plan_service")
    active_plan_act = (
        plan_svc.get_open_activity_for_topic(session.user_id, selected_sid, topic["id"], ("lesson", "revision"))
        if (session and plan_svc)
        else None
    )

    # If learner switched away from a previously tracked lesson to a DIFFERENT topic, evaluate their effort on the old lesson!
    prev_tracked = st.session_state.get("tracked_lesson_effort")
    if session and prev_tracked and prev_tracked.get("topic_id") != topic["id"]:
        if prev_tracked.get("activity_id"):
            prev_elapsed = max(0, int((time.time() * 1000 - int(prev_tracked.get("opened_at_ms", 0))) / 1000))
            prev_ev = evaluate_lesson_effort(
                elapsed_seconds=prev_elapsed,
                estimated_minutes=int(prev_tracked.get("estimated_minutes", 15)),
                used_simulation=bool(prev_tracked.get("used_simulation")),
                used_graph_demo=bool(prev_tracked.get("used_graph_demo")),
                asked_tutor=bool(prev_tracked.get("asked_tutor")),
                bookmarked=bool(prev_tracked.get("bookmarked")),
            )
            try:
                repo.update_plan_activity_status(session.user_id, prev_tracked["activity_id"], prev_ev.recommended_status)
            except Exception:
                pass
        st.session_state.pop("tracked_lesson_effort", None)

    if active_plan_act:
        cur_tracked = st.session_state.get("tracked_lesson_effort")
        if not cur_tracked or cur_tracked.get("topic_id") != topic["id"]:
            st.session_state["tracked_lesson_effort"] = {
                "activity_id": active_plan_act["id"],
                "subject_id": selected_sid,
                "topic_id": topic["id"],
                "opened_at_ms": int(time.time() * 1000),
                "estimated_minutes": int(topic.get("estimated_minutes") or 15),
                "used_simulation": False,
                "used_graph_demo": False,
                "asked_tutor": False,
                "bookmarked": False,
            }
        cur_tracked = st.session_state["tracked_lesson_effort"]
        elapsed_now = max(0, int((time.time() * 1000 - int(cur_tracked["opened_at_ms"])) / 1000))

        pc1, pc2 = st.columns([2.2, 1.2])
        pc1.info(
            "⏳ یہ سبق آپ کے تعلیمی منصوبے میں **جاری (In Progress)** ہے۔ پڑھنے کے بعد مکمل کریں پر کلک کریں۔"
            if lang == "ur"
            else f"⏳ This lesson is **In Progress** in your Learning Plan (studied {elapsed_now}s). Finish reading or try the Simulation/Quiz, then mark completed!"
        )
        if pc2.button(
            "✅ " + ("سبق مکمل کریں" if lang == "ur" else "Mark Lesson Completed"),
            key=f"complete_plan_lesson_{active_plan_act['id']}",
            type="primary",
            use_container_width=True,
        ):
            ev = evaluate_lesson_effort(
                elapsed_seconds=elapsed_now,
                estimated_minutes=int(topic.get("estimated_minutes") or 15),
                used_simulation=bool(cur_tracked.get("used_simulation")),
                used_graph_demo=bool(cur_tracked.get("used_graph_demo")),
                asked_tutor=bool(cur_tracked.get("asked_tutor")),
                bookmarked=bool(cur_tracked.get("bookmarked")),
                explicit_complete=True,
            )
            if ev.verdict == "genuine_effort":
                st.session_state["_lesson_quiz_prompt"] = {
                    "subject_id": selected_sid,
                    "chapter_id": selected_cid,
                    "topic_id": topic["id"],
                    "topic_title": pick_lang(topic, "title", c_lang),
                    "plan_activity_id": active_plan_act["id"],
                }
                st.rerun()
            else:
                st.session_state[f"effort_warn_{active_plan_act['id']}"] = elapsed_now

        warn_sec = st.session_state.get(f"effort_warn_{active_plan_act['id']}")
        if warn_sec is not None:
            wc1, wc2 = st.columns([2.3, 1.1])
            wc1.warning(
                f"⏱️ آپ نے یہ سبق صرف {warn_sec} سیکنڈ پہلے کھولا ہے۔ براہِ کرم کم از کم 30 سیکنڈ مطالعہ کریں یا سیمولیشن دیکھیں۔"
                if lang == "ur"
                else f"⏱️ You opened this lesson only {warn_sec}s ago. Please spend at least 30s reading or exploring the Simulation/Quiz—or confirm below if you already know this topic."
            )
            if wc2.button(
                "✔️ " + ("میں یہ جانتا ہوں — مکمل کریں" if lang == "ur" else "I Already Know This — Complete"),
                key=f"force_complete_{active_plan_act['id']}",
                use_container_width=True,
            ):
                st.session_state["_lesson_quiz_prompt"] = {
                    "subject_id": selected_sid,
                    "chapter_id": selected_cid,
                    "topic_id": topic["id"],
                    "topic_title": pick_lang(topic, "title", c_lang),
                    "plan_activity_id": active_plan_act["id"],
                }
                st.rerun()

    # Smart Bookmark Prompt: if lesson is bookmarked and completion is unclear, ask user whether to Keep or Clear
    is_bookmarked = False
    if session:
        bookmarks = {b["topic_id"] for b in repo.list_bookmarks(session.user_id)}
        is_bookmarked = topic["id"] in bookmarks
        if is_bookmarked and not st.session_state.get(f"bm_kept_{topic['id']}", False):
            with st.container(border=True):
                bm_p1, bm_p2, bm_p3 = st.columns([2.4, 1.1, 1.0], vertical_alignment="center")
                bm_p1.markdown(
                    "🔖 **آپ نے یہ سبق بک مارک کیا ہوا ہے۔** کیا آپ اسے پڑھ چکے ہیں؟"
                    if lang == "ur"
                    else "🔖 **This lesson is bookmarked.** Are you done reading it, or would you like to keep the bookmark?"
                )
                if bm_p2.button(
                    "✅ " + ("مکمل — بک مارک ہٹائیں" if lang == "ur" else "Done — Clear Bookmark"),
                    key=f"bm_ask_clear_{topic['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    repo.remove_bookmark(session.user_id, topic["id"])
                    st.session_state.pop(f"bm_kept_{topic['id']}", None)
                    st.toast("Bookmark cleared!" if lang == "en" else "بک مارک ہٹا دیا گیا!")
                    st.rerun()
                if bm_p3.button(
                    "🔖 " + ("محفوظ رکھیں" if lang == "ur" else "Keep Bookmark"),
                    key=f"bm_ask_keep_{topic['id']}",
                    use_container_width=True,
                ):
                    st.session_state[f"bm_kept_{topic['id']}"] = True
                    st.toast("Bookmark kept for later." if lang == "en" else "بک مارک محفوظ رکھا گیا۔")
                    st.rerun()

    # Action bar + Previous/Next Topic within Chapter
    b1, b2, b3, b4, b5 = st.columns([1.3, 1.2, 1.3, 0.9, 0.9])
    if b1.button("📝 " + ("مشق اور کوئز" if c_lang == "ur" else "Practice & Quiz"), type="primary", use_container_width=True):
        if session and session.role == "student" and active_plan_act is not None:
            # Lesson is still open/uncompleted in plan: ask confirmation ("I already know this lesson") before opening quiz
            st.session_state["_confirm_know_for_quiz"] = {
                "subject_id": selected_sid,
                "topic_id": topic["id"],
                "topic_title": pick_lang(topic, "title", c_lang),
                "plan_activity_id": active_plan_act["id"],
            }
            st.rerun()
        else:
            if session:
                st.session_state.setdefault("confirmed_known_lessons", set()).add(topic["id"])
                if plan_svc:
                    plan_svc.mark_matching_activity_completed(session.user_id, selected_sid, topic["id"], ("lesson", "revision"))
                if is_bookmarked:
                    try:
                        repo.remove_bookmark(session.user_id, topic["id"])
                    except Exception:
                        pass
            st.session_state["selected_subject_id"] = selected_sid
            st.session_state["selected_topic_id"] = topic["id"]
            st.session_state["current_page"] = "assessments"
            st.rerun()

    # Confirmation dialog when student clicks Practice & Quiz before completing the lesson
    know_quiz_req = st.session_state.get("_confirm_know_for_quiz")
    if session and know_quiz_req and know_quiz_req.get("topic_id") == topic["id"]:
        @st.dialog("📚 " + ("سبق کی تصدیق" if lang == "ur" else "Confirm Before Moving to Practice & Quiz"))
        def _confirm_know_dialog() -> None:
            kq = know_quiz_req
            st.warning(
                (
                    f"آپ نے ابھی سبق **'{kq['topic_title']}'** مکمل نہیں کیا۔ "
                    "کوئز اور مشق پر جانے کے لیے تصدیق کریں کہ آپ یہ سبق جانتے ہیں، یا پہلے سبق مکمل کریں۔"
                )
                if lang == "ur"
                else (
                    f"You have not completed the lesson **'{kq['topic_title']}'** yet. "
                    "Please confirm that you already know this lesson to proceed to Practice & Quiz, or stay and finish reading first."
                )
            )
            if st.button(
                "✔️ " + ("میں یہ سبق جانتا ہوں — کوئز پر جائیں" if lang == "ur" else "I Already Know This Lesson — Go to Practice & Quiz"),
                key=f"dlg_know_go_quiz_{kq['topic_id']}",
                type="primary",
                use_container_width=True,
            ):
                st.session_state.setdefault("confirmed_known_lessons", set()).add(kq["topic_id"])
                if kq.get("plan_activity_id"):
                    repo.update_plan_activity_status(session.user_id, kq["plan_activity_id"], "completed")
                try:
                    repo.remove_bookmark(session.user_id, kq["topic_id"])
                except Exception:
                    pass
                st.session_state.pop("tracked_lesson_effort", None)
                st.session_state.pop("_confirm_know_for_quiz", None)
                st.session_state["selected_subject_id"] = kq["subject_id"]
                st.session_state["selected_topic_id"] = kq["topic_id"]
                st.session_state["current_page"] = "assessments"
                st.rerun()
            if st.button(
                "✖️ " + ("منسوخ — سبق پر رہیں (مکمل نہیں)" if lang == "ur" else "Cancel — Stay on Lesson (Do Not Complete)"),
                key=f"dlg_stay_lesson_{kq['topic_id']}",
                use_container_width=True,
            ):
                st.session_state.pop("_confirm_know_for_quiz", None)
                st.rerun()

        _confirm_know_dialog()
    if b2.button("🤖 " + ("اے آئی استاد" if c_lang == "ur" else "Ask AI Tutor"), use_container_width=True):
        st.session_state["selected_topic_id"] = topic["id"]
        st.session_state["tutor_subject_id"] = topic["subject_id"]
        st.session_state[f"tutor_topic_for_{topic['subject_id']}"] = topic["id"]
        st.session_state["current_page"] = "tutor"
        st.rerun()
    if session:
        bm_label = (
            ("🗑️ بک مارک ہٹائیں" if c_lang == "ur" else "🗑️ Clear Bookmark")
            if is_bookmarked
            else ("🔖 محفوظ کریں" if c_lang == "ur" else "🔖 Bookmark")
        )
        if b3.button(bm_label, use_container_width=True):
            if is_bookmarked:
                repo.remove_bookmark(session.user_id, topic["id"])
                st.session_state.pop(f"bm_kept_{topic['id']}", None)
                st.toast("Bookmark removed." if lang == "en" else "بک مارک ہٹا دیا گیا۔")
            else:
                note_payload = json.dumps(
                    {"section": "lesson", "subject_id": selected_sid, "topic_id": topic["id"]}
                )
                repo.upsert_bookmark(session.user_id, topic["id"], note=note_payload)
                st.session_state[f"bm_kept_{topic['id']}"] = True
                st.toast("Lesson bookmarked!" if lang == "en" else "سبق محفوظ کر لیا گیا!")
            st.rerun()

    # Compute previous and next topic across chapters of this subject
    ch_idx = chapter_ids.index(selected_cid)
    prev_target: tuple[str, str] | None = None
    next_target: tuple[str, str] | None = None
    if topic_idx > 0:
        prev_target = (selected_cid, topic_ids[topic_idx - 1])
    elif ch_idx > 0:
        prev_ch = chapter_map[chapter_ids[ch_idx - 1]]
        if prev_ch.get("topics"):
            prev_target = (prev_ch["id"], prev_ch["topics"][-1]["id"])

    if topic_idx < len(topic_ids) - 1:
        next_target = (selected_cid, topic_ids[topic_idx + 1])
    elif ch_idx < len(chapter_ids) - 1:
        next_ch = chapter_map[chapter_ids[ch_idx + 1]]
        if next_ch.get("topics"):
            next_target = (next_ch["id"], next_ch["topics"][0]["id"])

    if b4.button("← Prev", disabled=(prev_target is None), use_container_width=True):
        if prev_target:
            st.session_state["_lesson_nav_target_cid"] = prev_target[0]
            st.session_state["_lesson_nav_target_tid"] = prev_target[1]
            st.rerun()
    if b5.button("Next →", disabled=(next_target is None and not session), use_container_width=True):
        if session:
            # Prompt user to take quiz/practice test for this topic, or skip & move to next task
            st.session_state["_lesson_quiz_prompt"] = {
                "subject_id": selected_sid,
                "chapter_id": selected_cid,
                "topic_id": topic["id"],
                "topic_title": pick_lang(topic, "title", c_lang),
                "plan_activity_id": active_plan_act["id"] if active_plan_act else None,
                "next_cid": next_target[0] if next_target else None,
                "next_tid": next_target[1] if next_target else None,
            }
            st.rerun()
        elif next_target:
            st.session_state["_lesson_nav_target_cid"] = next_target[0]
            st.session_state["_lesson_nav_target_tid"] = next_target[1]
            st.rerun()

    # Post-lesson Quiz/Practice Prompt Modal Dialog
    quiz_prompt = st.session_state.get("_lesson_quiz_prompt")
    if session and quiz_prompt and quiz_prompt.get("topic_id") == topic["id"]:
        @st.dialog("📝 " + ("سبق مکمل! کوئز یا مشق کریں؟" if lang == "ur" else "Lesson Complete — Take Practice / Quiz?"))
        def _lesson_complete_prompt() -> None:
            qp = quiz_prompt
            st.markdown(
                (
                    f"آپ نے **{qp['topic_title']}** کا مطالعہ مکمل کیا۔ کیا آپ آگے بڑھنے سے پہلے اس موضوع کا مختصر کوئز / مشق کرنا چاہتے ہیں؟"
                    if lang == "ur"
                    else f"You finished reading **{qp['topic_title']}**. Would you like to take a quick Practice Test / Quiz on this topic before moving on?"
                )
            )
            c_q1, c_q2 = st.columns([1.2, 1.3])
            if c_q1.button(
                "📝 " + ("کوئز / مشق شروع کریں" if lang == "ur" else "Take Practice / Quiz"),
                key=f"dlg_take_quiz_{qp['topic_id']}",
                type="primary",
                use_container_width=True,
            ):
                if qp.get("plan_activity_id"):
                    repo.update_plan_activity_status(session.user_id, qp["plan_activity_id"], "completed")
                elif plan_svc:
                    plan_svc.mark_matching_activity_completed(session.user_id, qp["subject_id"], qp["topic_id"], ("lesson", "revision"))
                try:
                    repo.remove_bookmark(session.user_id, qp["topic_id"])
                except Exception:
                    pass
                st.session_state.pop("tracked_lesson_effort", None)
                st.session_state.pop("_lesson_quiz_prompt", None)
                st.session_state["selected_subject_id"] = qp["subject_id"]
                st.session_state["selected_topic_id"] = qp["topic_id"]
                st.session_state["current_page"] = "assessments"
                st.rerun()

            if c_q2.button(
                "⏭️ " + ("چھوڑیں اور اگلے سبق پر جائیں" if lang == "ur" else "Skip Quiz & Move to Next Task"),
                key=f"dlg_skip_quiz_{qp['topic_id']}",
                use_container_width=True,
            ):
                if qp.get("plan_activity_id"):
                    repo.update_plan_activity_status(session.user_id, qp["plan_activity_id"], "completed")
                elif plan_svc:
                    plan_svc.mark_matching_activity_completed(session.user_id, qp["subject_id"], qp["topic_id"], ("lesson", "revision"))
                try:
                    repo.remove_bookmark(session.user_id, qp["topic_id"])
                except Exception:
                    pass
                st.session_state.pop("tracked_lesson_effort", None)
                st.session_state.pop("_lesson_quiz_prompt", None)

                # If AI-Led engine is active for student, evaluate completion and advance to next recommended task
                moved_by_ai = False
                if ctx.get("next_step_engine") and session.role == "student":
                    try:
                        active_rec = st.session_state.get("active_ai_led_recommendation") or {}
                        rec_id = active_rec.get("id") if active_rec.get("topic_id") == qp["topic_id"] else None
                        ev_res = ctx["next_step_engine"].complete_and_evaluate_activity(
                            actor_user_id=session.user_id,
                            event_id=f"lesson:{qp['topic_id']}:{int(time.time())}",
                            subject_id=qp["subject_id"],
                            topic_id=qp["topic_id"],
                            activity_type="start_lesson",
                            recommendation_id=rec_id,
                            use_ai_next=False,
                        )
                        if rec_id:
                            st.session_state.pop("active_ai_led_recommendation", None)
                        nxt = ev_res.get("next_recommendation")
                        if nxt and nxt.get("topic_id") and nxt["topic_id"] != qp["topic_id"]:
                            st.session_state["active_ai_led_recommendation"] = nxt
                            st.session_state["_lesson_nav_target_sid"] = nxt["subject_id"]
                            if nxt.get("chapter_id"):
                                st.session_state["_lesson_nav_target_cid"] = nxt["chapter_id"]
                            st.session_state["_lesson_nav_target_tid"] = nxt["topic_id"]
                            st.session_state["selected_subject_id"] = nxt["subject_id"]
                            st.session_state["selected_topic_id"] = nxt["topic_id"]
                            if nxt.get("target_page") and nxt["target_page"] != "subjects":
                                st.session_state["current_page"] = nxt["target_page"]
                            moved_by_ai = True
                    except Exception:
                        pass

                if not moved_by_ai and qp.get("next_tid"):
                    st.session_state["_lesson_nav_target_cid"] = qp.get("next_cid")
                    st.session_state["_lesson_nav_target_tid"] = qp["next_tid"]
                st.rerun()

            if st.button(
                "✖️ " + ("منسوخ — سبق پر رہیں (مکمل نہیں)" if lang == "ur" else "Cancel — Stay on Lesson (Do Not Complete)"),
                key=f"dlg_cancel_stay_{qp['topic_id']}",
                use_container_width=True,
            ):
                st.session_state.pop("_lesson_quiz_prompt", None)
                st.rerun()

        _lesson_complete_prompt()

    st.divider()
    render_simulation_studio(
        topic=topic,
        subject=active_subj,
        chapter=chapter_map.get(selected_cid),
        ui_lang=lang,
    )

    if selected_sid == "math":
        st.divider()
        render_math_solver_frame(settings=ctx["settings"], lang=lang)
    else:
        _, top_col = st.columns([2.6, 1.0])
        if top_col.button("⬆️ " + ("اوپر جائیں" if lang == "ur" else "Back to Top"), key="lesson_bottom_top_btn", use_container_width=True):
            st.session_state["scroll_to_lesson_top"] = True
            st.rerun()
        if st.session_state.pop("scroll_to_lesson_top", False):
            import streamlit.components.v1 as components

            components.html(
                """
                <script>
                    try {
                        const mainEl = window.parent.document.querySelector('section[data-testid="stMain"]');
                        if (mainEl) mainEl.scrollTo({ top: 0, behavior: 'smooth' });
                        window.parent.scrollTo({ top: 0, behavior: 'smooth' });
                    } catch (e) {}
                </script>
                """,
                height=0,
            )
