"""Progress Dashboard (Plotly) & Knowledge and Skills Map (Visual + Accessible Text + PNG/JPG Export)."""

from __future__ import annotations

import streamlit as st

from components.charts import (
    build_improvement_chart_variant,
    build_knowledge_map_variant,
    build_mastery_chart_variant,
)
from services.chart_export_service import (
    export_improvement_graph_image,
    export_knowledge_map_image,
    export_mastery_progress_image,
)
from services.i18n import pick_lang, subject_content_lang, t

_PLOTLY_IMG_CONFIG = {
    "displaylogo": False,
    "toImageButtonOptions": {"format": "png", "filename": "ai_tutor_progress_chart", "scale": 2},
}


def render_progress_and_map(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    curriculum = ctx["curriculum"]
    progress_svc = ctx["progress_service"]
    repo = ctx["repo"]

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
        c_sel1, c_sel2, c_sel3 = st.columns([1.2, 1.2, 1.1])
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
            active_plan = repo.get_learning_plan(session.user_id, selected_sid)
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

        kmap_chart_options = {
            "map": "🗺️ " + ("پیشرفت کا نقشہ (Map)" if lang == "ur" else "Progression Map"),
            "bar": "📊 " + ("افقی بار چارٹ (Bar)" if lang == "ur" else "Horizontal Bar Chart"),
            "column": "📈 " + ("کالم چارٹ (Column)" if lang == "ur" else "Vertical Column Chart"),
            "radar": "🕸️ " + ("ریڈار چارٹ (Radar)" if lang == "ur" else "Radar / Spider Chart"),
            "donut": "🍩 " + ("ڈونٹ چارٹ (Donut)" if lang == "ur" else "Status Donut Chart"),
        }
        with c_sel3:
            kmap_style = st.selectbox(
                "چارٹ کی قسم" if lang == "ur" else "Chart Type",
                options=list(kmap_chart_options.keys()),
                format_func=lambda k: kmap_chart_options[k],
                key="kmap_chart_style",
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
            fig = build_knowledge_map_variant(display_map, chart_type=kmap_style, lang=c_lang)
            st.plotly_chart(fig, use_container_width=True, key="kmap_progression_chart", config=_PLOTLY_IMG_CONFIG)

            # Export Knowledge Map chart as PNG or JPG
            subj_plain = subj_map.get(selected_sid, selected_sid)
            ex1, ex2, _ex_sp = st.columns([1, 1, 2])
            with ex1:
                st.download_button(
                    "🖼️ " + ("PNG تصویر محفوظ کریں" if lang == "ur" else "Export Chart as PNG"),
                    data=export_knowledge_map_image(
                        display_map, chart_type=kmap_style, lang=c_lang, fmt="PNG", subject_name=subj_plain
                    ),
                    file_name=f"knowledge_map_{selected_sid}_{kmap_style}.png",
                    mime="image/png",
                    use_container_width=True,
                    key=f"dl_kmap_png_{selected_sid}_{kmap_style}",
                )
            with ex2:
                st.download_button(
                    "📷 " + ("JPG تصویر محفوظ کریں" if lang == "ur" else "Export Chart as JPG"),
                    data=export_knowledge_map_image(
                        display_map, chart_type=kmap_style, lang=c_lang, fmt="JPG", subject_name=subj_plain
                    ),
                    file_name=f"knowledge_map_{selected_sid}_{kmap_style}.jpg",
                    mime="image/jpeg",
                    use_container_width=True,
                    key=f"dl_kmap_jpg_{selected_sid}_{kmap_style}",
                )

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
            m_chart_options = {
                "bar": "📊 " + ("افقی بار چارٹ (Horizontal Bar)" if lang == "ur" else "Horizontal Bar Chart"),
                "column": "📈 " + ("کالم چارٹ (Column)" if lang == "ur" else "Vertical Column Chart"),
                "radar": "🕸️ " + ("ریڈار چارٹ (Radar)" if lang == "ur" else "Radar / Spider Chart"),
                "donut": "🍩 " + ("ڈونٹ چارٹ (Donut)" if lang == "ur" else "Status Donut Chart"),
                "lollipop": "🎯 " + ("لالی پاپ چارٹ (Milestones)" if lang == "ur" else "Milestone Lollipop Chart"),
            }
            mc_sel, mc_png, mc_jpg = st.columns([1.8, 1, 1])
            with mc_sel:
                mastery_style = st.selectbox(
                    "مہارت چارٹ کی قسم منتخب کریں" if lang == "ur" else "Topic Mastery Chart Style",
                    options=list(m_chart_options.keys()),
                    format_func=lambda k: m_chart_options[k],
                    key="prog_mastery_chart_style",
                )
            with mc_png:
                st.write("")
                st.download_button(
                    "🖼️ " + ("PNG محفوظ کریں" if lang == "ur" else "Export PNG"),
                    data=export_mastery_progress_image(
                        summary["mastery_rows"], titles, chart_type=mastery_style, lang=lang, fmt="PNG"
                    ),
                    file_name=f"topic_mastery_{mastery_style}.png",
                    mime="image/png",
                    use_container_width=True,
                    key=f"dl_mastery_png_{mastery_style}",
                )
            with mc_jpg:
                st.write("")
                st.download_button(
                    "📷 " + ("JPG محفوظ کریں" if lang == "ur" else "Export JPG"),
                    data=export_mastery_progress_image(
                        summary["mastery_rows"], titles, chart_type=mastery_style, lang=lang, fmt="JPG"
                    ),
                    file_name=f"topic_mastery_{mastery_style}.jpg",
                    mime="image/jpeg",
                    use_container_width=True,
                    key=f"dl_mastery_jpg_{mastery_style}",
                )

            st.plotly_chart(
                build_mastery_chart_variant(summary["mastery_rows"], titles, chart_type=mastery_style, lang=lang),
                use_container_width=True,
                key="prog_mastery_bar",
                config=_PLOTLY_IMG_CONFIG,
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
            imp_options = {
                "area": "📈 " + ("ایریا اور لائن رجحان (Area & Line)" if lang == "ur" else "Area & Line Trend"),
                "bar": "📊 " + ("بار چارٹ (Bar Chart)" if lang == "ur" else "Assessment Bar Chart"),
                "moving_avg": "🎯 " + ("اسکیٹر + اوسط رجحان (Moving Avg)" if lang == "ur" else "Scatter + Moving Average"),
            }
            ic_sel, ic_png, ic_jpg = st.columns([1.8, 1, 1])
            with ic_sel:
                imp_style = st.selectbox(
                    "کارکردگی گراف کی قسم منتخب کریں" if lang == "ur" else "Improvement Graph Style",
                    options=list(imp_options.keys()),
                    format_func=lambda k: imp_options[k],
                    key="prog_imp_chart_style",
                )
            with ic_png:
                st.write("")
                st.download_button(
                    "🖼️ " + ("PNG محفوظ کریں" if lang == "ur" else "Export PNG"),
                    data=export_improvement_graph_image(
                        summary["attempts"], chart_type=imp_style, lang=lang, fmt="PNG"
                    ),
                    file_name=f"improvement_graph_{imp_style}.png",
                    mime="image/png",
                    use_container_width=True,
                    key=f"dl_imp_png_{imp_style}",
                )
            with ic_jpg:
                st.write("")
                st.download_button(
                    "📷 " + ("JPG محفوظ کریں" if lang == "ur" else "Export JPG"),
                    data=export_improvement_graph_image(
                        summary["attempts"], chart_type=imp_style, lang=lang, fmt="JPG"
                    ),
                    file_name=f"improvement_graph_{imp_style}.jpg",
                    mime="image/jpeg",
                    use_container_width=True,
                    key=f"dl_imp_jpg_{imp_style}",
                )

            st.plotly_chart(
                build_improvement_chart_variant(summary["attempts"], chart_type=imp_style, lang=lang),
                use_container_width=True,
                key="prog_improvement_graph",
                config=_PLOTLY_IMG_CONFIG,
            )
            st.subheader("🗂️ " + ("گزشتہ جائزے" if lang == "ur" else "Assessment Attempt History"))
            for a in summary["attempts"]:
                st.write(
                    f"• **{a['assessment_id']}** (`{a['assessment_type']}`) — "
                    f"Objective: **{a['objective_earned']}/{a['objective_possible']} ({a['objective_percentage']}%)** "
                    f"— v{a['curriculum_version']} — {a['submitted_at'][:16]}"
                )
