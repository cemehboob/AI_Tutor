"""Progress Dashboard (Plotly) & Knowledge and Skills Map (Visual + Accessible Text)."""

from __future__ import annotations

import streamlit as st

from components.charts import (
    build_assessment_trend_chart,
    build_improvement_graph,
    build_knowledge_map_chart,
    build_mastery_bar_chart,
)
from services.i18n import pick_lang, subject_content_lang, t


def render_progress_and_map(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    curriculum = ctx["curriculum"]
    progress_svc = ctx["progress_service"]

    st.header("📊 " + ("پیشرفت اور علم و مہارتوں کا نقشہ" if lang == "ur" else "Progress, History & Knowledge Map"))

    tab_map, tab_prog = st.tabs(
        [
            "🗺️ " + t("nav_knowledge_map", lang),
            "📈 " + t("nav_progress", lang),
        ]
    )

    with tab_map:
        populated = [
            s
            for s in curriculum.list_subjects_for_user(session.user_id if session else None)
            if s.get("content_readiness") == "populated"
        ]
        subj_map = {
            s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', subject_content_lang(s['id'], lang))}"
            for s in populated
        }
        c_sel1, c_sel2 = st.columns([1.4, 1.4])
        with c_sel1:
            selected_sid = st.selectbox(
                "مضمون منتخب کریں" if lang == "ur" else "Select Subject for Knowledge Map",
                options=list(subj_map.keys()),
                format_func=lambda sid: subj_map[sid],
                key="kmap_subject_select",
            )

        c_lang = subject_content_lang(selected_sid, lang)
        map_data = progress_svc.build_knowledge_map(session.user_id if session else None, selected_sid)

        # Mark the first pending/in-progress topic from the learner's active plan as 'current' if not yet started
        if session:
            active_plan = ctx["repo"].get_learning_plan(session.user_id, selected_sid)
            if active_plan and active_plan.get("status") in ("proposed", "approved", "edited"):
                plan_next_tid = next(
                    (a["topic_id"] for a in active_plan.get("activities", []) if a.get("status") in ("pending", "in_progress")),
                    None,
                )
                if plan_next_tid:
                    for n in map_data["nodes"]:
                        if n["id"] == plan_next_tid and n["status"] == "not_started":
                            n["status"] = "current"
                            n["recommended_next_action"] = "Next scheduled in your Learning Plan!"

        chapters_in_map = []
        for n in map_data["nodes"]:
            ch_lbl = n["chapter_ur"] if c_lang == "ur" else n["chapter_en"]
            if ch_lbl and ch_lbl not in chapters_in_map:
                chapters_in_map.append(ch_lbl)

        all_opt = "تمام ابواب" if lang == "ur" else "All Chapters (4-Row Overview)"
        with c_sel2:
            chosen_ch = st.selectbox(
                "باب فلٹر کریں" if lang == "ur" else "Filter by Chapter",
                options=[all_opt] + chapters_in_map,
                key="kmap_chapter_filter",
            )

        filtered_nodes = (
            map_data["nodes"]
            if chosen_ch == all_opt
            else [n for n in map_data["nodes"] if (n["chapter_ur"] if c_lang == "ur" else n["chapter_en"]) == chosen_ch]
        )
        filtered_ids = {n["id"] for n in filtered_nodes}
        filtered_edges = [(s, d) for s, d in map_data["edges"] if s in filtered_ids and d in filtered_ids]
        display_map = {"subject_id": selected_sid, "nodes": filtered_nodes, "edges": filtered_edges}

        if not filtered_nodes:
            st.info("No published topics available for this subject.")
        else:
            fig = build_knowledge_map_chart(display_map, lang=c_lang)
            st.plotly_chart(fig, use_container_width=True, key="kmap_progression_chart")

            st.subheader("♿ " + ("قابلِ رسائی فہرست (Accessible Topic List)" if lang == "ur" else "Accessible Topic & Prerequisite List"))
            for node in filtered_nodes:
                title = node["title_ur"] if c_lang == "ur" else node["title_en"]
                status_label = t(f"status_{node['status']}", lang)
                prereqs_str = ", ".join(node["prerequisites"]) if node["prerequisites"] else ("None" if lang == "en" else "کوئی نہیں")
                last_dt = (node["last_studied_at"] or "—")[:10]
                st.markdown(
                    f"""
                    <div class="aitutor-card">
                        <span class="status-pill status-{node['status']}">{status_label}</span>
                        <strong> {title}</strong> ({node['difficulty']})<br/>
                        <small>
                            Mastery: <b>{node['mastery_score']:.0f}%</b> |
                            Attempts: <b>{node['attempts_count']}</b> |
                            Last Studied: <b>{last_dt}</b> |
                            Prerequisites: <b>{prereqs_str}</b><br/>
                            Recommended Next Action: {node['recommended_next_action']}
                        </small>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    with tab_prog:
        if not session:
            st.info(t("guest_banner", lang))
            return

        summary = progress_svc.get_dashboard_summary(session.user_id)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Studied", summary["topics_studied"])
        c2.metric("Mastered", summary["mastered_count"])
        c3.metric("Developing", summary["developing_count"])
        c4.metric("Needs Revision", summary["needs_revision_count"])

        all_topics = curriculum.list_all_topics(include_unpublished=True)
        titles = {t_item["id"]: pick_lang(t_item, "title", lang) for t_item in all_topics}

        if summary["mastery_rows"]:
            st.plotly_chart(
                build_mastery_bar_chart(summary["mastery_rows"], titles, lang=lang),
                use_container_width=True,
                key="prog_mastery_bar",
            )
        else:
            st.info(
                "ابھی مہارت کا کوئی ریکارڈ نہیں۔ چارٹ دیکھنے کے لیے کم از کم ایک کوئز یا تشخیصی جائزہ مکمل کریں۔"
                if lang == "ur"
                else "No mastery evidence recorded yet. Complete a diagnostic or topic quiz to see your real progress chart."
            )

        # Evidence Source Breakdown (Lessons, Practice, Formal Assessments, Surprise Tests)
        try:
            ev_rows = repo.list_mastery_evidence(session.user_id)
        except Exception:
            ev_rows = []
        if ev_rows:
            src_counts = {"lesson": 0, "practice": 0, "formal": 0, "surprise_test": 0}
            for ev in ev_rows:
                st_type = str(ev.get("source_type") or "")
                if st_type == "lesson":
                    src_counts["lesson"] += 1
                elif st_type == "practice":
                    src_counts["practice"] += 1
                elif st_type == "test":
                    src_counts["surprise_test"] += 1
                else:
                    src_counts["formal"] += 1
            st.markdown("#### 🧾 " + ("مہارت کے شواہد کا ماخذ" if lang == "ur" else "Mastery Evidence by Source"))
            ec1, ec2, ec3, ec4 = st.columns(4)
            ec1.metric("Completed Lessons", src_counts["lesson"])
            ec2.metric("Practice Activities", src_counts["practice"])
            ec3.metric("Formal Assessments", src_counts["formal"])
            ec4.metric("Surprise Tests", src_counts["surprise_test"])
            st.caption("Surprise test results combine with lessons, practice, and formal assessments — a single surprise test never independently declares or revokes mastery.")

        if summary["attempts"]:
            st.plotly_chart(
                build_improvement_graph(summary["attempts"], lang=lang),
                use_container_width=True,
                key="prog_improvement_graph",
            )
            st.subheader("🗂️ " + ("گزشتہ جائزے" if lang == "ur" else "Assessment Attempt History"))
            for a in summary["attempts"]:
                st.write(
                    f"• **{a['assessment_id']}** (`{a['assessment_type']}`) — "
                    f"Objective: **{a['objective_earned']}/{a['objective_possible']} ({a['objective_percentage']}%)** "
                    f"— v{a['curriculum_version']} — {a['submitted_at'][:16]}"
                )
