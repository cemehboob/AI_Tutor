"""Progress Dashboard (Plotly) & Knowledge and Skills Map (Visual + Accessible Text)."""

from __future__ import annotations

import streamlit as st

from components.charts import (
    build_assessment_trend_chart,
    build_improvement_graph,
    build_knowledge_map_chart,
    build_mastery_bar_chart,
)
from services.i18n import pick_lang, t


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
        populated = [s for s in curriculum.list_subjects() if s.get("content_readiness") == "populated"]
        subj_map = {s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', lang)}" for s in populated}
        selected_sid = st.selectbox(
            "مضمون منتخب کریں" if lang == "ur" else "Select Subject for Knowledge Map",
            options=list(subj_map.keys()),
            format_func=lambda sid: subj_map[sid],
            key="kmap_subject_select",
        )

        map_data = progress_svc.build_knowledge_map(session.user_id if session else None, selected_sid)
        if not map_data["nodes"]:
            st.info("No published topics available for this subject.")
        else:
            fig = build_knowledge_map_chart(map_data, lang=lang)
            st.plotly_chart(fig, use_container_width=True)

            st.subheader("♿ " + ("قابلِ رسائی فہرست (Accessible Topic List)" if lang == "ur" else "Accessible Topic & Prerequisite List"))
            for node in map_data["nodes"]:
                title = node["title_ur"] if lang == "ur" else node["title_en"]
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
            st.plotly_chart(build_mastery_bar_chart(summary["mastery_rows"], titles, lang=lang), use_container_width=True)
        else:
            st.info(
                "ابھی مہارت کا کوئی ریکارڈ نہیں۔ چارٹ دیکھنے کے لیے کم از کم ایک کوئز یا تشخیصی جائزہ مکمل کریں۔"
                if lang == "ur"
                else "No mastery evidence recorded yet. Complete a diagnostic or topic quiz to see your real progress chart."
            )

        if summary["attempts"]:
            st.plotly_chart(build_improvement_graph(summary["attempts"], lang=lang), use_container_width=True)
            st.subheader("🗂️ " + ("گزشتہ جائزے" if lang == "ur" else "Assessment Attempt History"))
            for a in summary["attempts"]:
                st.write(
                    f"• **{a['assessment_id']}** (`{a['assessment_type']}`) — "
                    f"Objective: **{a['objective_earned']}/{a['objective_possible']} ({a['objective_percentage']}%)** "
                    f"— v{a['curriculum_version']} — {a['submitted_at'][:16]}"
                )
