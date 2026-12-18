"""Reusable Student Surprise Test Performance, History Log & Engagement Intelligence UI."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from services.surprise_test_service import SurpriseTestService


def render_surprise_performance_panel(
    ctx: dict[str, Any],
    assignments: list[dict[str, Any]],
    key_prefix: str = "sp",
) -> None:
    """Render Summary Cards, Filterable/Paginated Test History Log, Charts & AI Insights."""
    lang = ctx["language"]
    curriculum = ctx["curriculum_service"]
    tz_name = st.session_state.get("user_timezone") or "UTC"
    analytics = SurpriseTestService.compute_performance_analytics(assignments)
    counts = analytics["counts"]

    st.subheader("📊 " + ("سرپرائز ٹیسٹ کارکردگی اور تجزیہ" if lang == "ur" else "Surprise Test Performance & Engagement"))

    if counts["total_assigned"] == 0:
        st.info(
            "Not enough assessment data yet. Once the AI Tutor assigns your first surprise test based on your studied lessons, your performance summary, history log, and engagement insights will appear here."
            if lang != "ur"
            else "ابھی کافی ٹیسٹ ڈیٹا موجود نہیں ہے۔ جیسے ہی AI ٹیوٹر آپ کے پڑھے ہوئے اسباق کی بنیاد پر پہلا سرپرائز ٹیسٹ تفویض کرے گا، آپ کی کارکردگی اور رپورٹس یہاں نظر آئیں گی۔"
        )
        return

    # --- 1. Summary Cards (2 rows of 4 metrics) ---
    r1 = st.columns(4)
    r1[0].metric("Assigned" if lang != "ur" else "تفویض کردہ", counts["total_assigned"])
    r1[1].metric("Attempted" if lang != "ur" else "مکمل کیے", counts["attempted"])
    r1[2].metric("Skipped" if lang != "ur" else "چھوڑے گئے", counts["skipped"])
    r1[3].metric("Pending" if lang != "ur" else "زیر التواء", counts["pending"] + counts["in_progress"])

    r2 = st.columns(4)
    r2[0].metric("Expired" if lang != "ur" else "میعاد ختم", counts["expired"])
    r2[1].metric(
        "Average Score" if lang != "ur" else "اوسط اسکور",
        f"{analytics['average_score']}%" if analytics["average_score"] is not None else "—",
    )
    r2[2].metric(
        "Overall Performance" if lang != "ur" else "مجموعی کارکردگی",
        f"{analytics['overall_score']}%" if analytics["overall_score"] is not None else "—",
    )
    r2[3].metric(
        "Participation Rate" if lang != "ur" else "شرکت کی شرح",
        f"{analytics['participation_rate']}%" if analytics["participation_rate"] is not None else "—",
    )
    st.caption(
        "Academic scores are calculated only from completed tests — pending, skipped, expired, cancelled, and interrupted tests never count as 0%."
        if lang != "ur"
        else "تعلیمی اسکور صرف مکمل کیے گئے ٹیسٹوں سے شمار ہوتے ہیں — زیر التواء، چھوڑے گئے، منسوخ یا تکنیکی رکاوٹ والے ٹیسٹ کبھی صفر شمار نہیں ہوتے۔"
    )

    # --- 2. AI Learning Engagement Intelligence ---
    insights = SurpriseTestService.generate_engagement_insights(analytics, language=lang)
    with st.container(border=True):
        st.markdown("#### 🧠 " + ("AI تعلیمی مشاہدات اور رہنمائی" if lang == "ur" else "AI Learning Engagement Intelligence"))
        ic1, ic2 = st.columns(2)
        with ic1:
            st.markdown("**📘 Academic Understanding**" if lang != "ur" else "**📘 تعلیمی فہم**")
            for line in insights["academic_understanding"]:
                st.markdown(f"- {line}")
            st.markdown("**🧠 Knowledge Retention**" if lang != "ur" else "**🧠 یادداشت اور پختگی**")
            for line in insights["knowledge_retention"]:
                st.markdown(f"- {line}")
        with ic2:
            st.markdown("**🎯 Learning Participation**" if lang != "ur" else "**🎯 تعلیمی شرکت**")
            for line in insights["learning_participation"]:
                st.markdown(f"- {line}")
            st.markdown("**🌱 Recommended Next Steps**" if lang != "ur" else "**🌱 تجویز کردہ اگلے اقدامات**")
            for line in insights["recommendations"]:
                st.markdown(f"- {line}")

    # --- 3. Visual Analytics Charts ---
    st.markdown("### 📈 " + ("کارکردگی اور شرکت کے گراف" if lang == "ur" else "Performance & Participation Analytics"))
    ch1, ch2 = st.columns(2)

    with ch1:
        # Chart A: Attempted vs Skipped / Pending / Expired / Cancelled
        labels = ["Attempted", "Skipped", "Pending", "Expired"]
        values = [counts["attempted"], counts["skipped"], counts["pending"] + counts["in_progress"], counts["expired"]]
        colors = ["#22C55E", "#F59E0B", "#3B82F6", "#94A3B8"]
        if counts["cancelled"] > 0:
            labels.append("Cancelled")
            values.append(counts["cancelled"])
            colors.append("#CBD5E1")
        if counts["interrupted"] > 0:
            labels.append("Interrupted")
            values.append(counts["interrupted"])
            colors.append("#A855F7")

        fig_part = go.Figure(
            data=[go.Bar(x=labels, y=values, marker_color=colors, text=values, textposition="auto")]
        )
        fig_part.update_layout(
            title="Test Participation Breakdown",
            height=290,
            margin=dict(l=20, r=20, t=42, b=30),
            yaxis=dict(dtick=1, title="Tests"),
        )
        st.plotly_chart(fig_part, use_container_width=True, key=f"{key_prefix}_part_chart")

    with ch2:
        # Chart B: Subject-Wise Academic Performance
        subj_perf = analytics["subject_performance"]
        if subj_perf:
            s_names = []
            s_scores = []
            for sp in subj_perf:
                sobj = curriculum.get_subject(sp["subject_id"])
                s_names.append(sobj["title_en"] if sobj else sp["subject_id"].upper())
                s_scores.append(sp["score_pct"] or 0.0)
            fig_subj = go.Figure(
                data=[
                    go.Bar(
                        x=s_names,
                        y=s_scores,
                        marker_color="#0F766E",
                        text=[f"{v}%" for v in s_scores],
                        textposition="auto",
                    )
                ]
            )
            fig_subj.update_layout(
                title="Subject-Wise Academic Performance (%)",
                height=290,
                margin=dict(l=20, r=20, t=42, b=30),
                yaxis=dict(range=[0, 105], title="Score %"),
            )
            st.plotly_chart(fig_subj, use_container_width=True, key=f"{key_prefix}_subj_chart")
        else:
            st.info("Not enough assessment data yet for subject-wise scores.")

    ch3, ch4 = st.columns(2)
    with ch3:
        # Chart C: Performance Over Time
        timeline = analytics["timeline"]
        if timeline:
            x_dates = [SurpriseTestService.format_local_timestamp(t["date"], tz_name) for t in timeline]
            y_pcts = [t["percentage_score"] for t in timeline]
            fig_time = go.Figure(
                data=[
                    go.Scatter(
                        x=x_dates,
                        y=y_pcts,
                        mode="lines+markers+text",
                        text=[f"{v}%" for v in y_pcts],
                        textposition="top center",
                        line=dict(color="#2563EB", width=3),
                        marker=dict(size=9),
                    )
                ]
            )
            fig_time.update_layout(
                title="Academic Performance Over Time",
                height=290,
                margin=dict(l=20, r=20, t=42, b=40),
                yaxis=dict(range=[0, 108], title="Score %"),
            )
            st.plotly_chart(fig_time, use_container_width=True, key=f"{key_prefix}_time_chart")
        else:
            st.info("Complete at least one surprise test to view performance over time.")

    with ch4:
        # Chart D: Topic-Level Performance
        topic_perf = analytics["topic_performance"]
        if topic_perf:
            top_slice = topic_perf[:10]
            fig_topic = go.Figure(
                data=[
                    go.Bar(
                        y=[t["title"][:28] for t in top_slice],
                        x=[t["score_pct"] or 0.0 for t in top_slice],
                        orientation="h",
                        marker_color="#6366F1",
                        text=[f"{t['score_pct']}%" for t in top_slice],
                        textposition="auto",
                    )
                ]
            )
            fig_topic.update_layout(
                title="Topic-Level Performance (%)",
                height=290,
                margin=dict(l=20, r=20, t=42, b=30),
                xaxis=dict(range=[0, 108], title="Score %"),
            )
            st.plotly_chart(fig_topic, use_container_width=True, key=f"{key_prefix}_topic_chart")
        else:
            st.info("Not enough topic-level evidence yet.")

    # --- 4. Chronological Test History Log (Filterable + Paginated) ---
    st.markdown("### 🗂️ " + ("ٹیسٹ ہسٹری لاگ" if lang == "ur" else "Test History Log"))
    f1, f2, f3, f4 = st.columns([1.2, 1.1, 1.3, 1.2])
    all_subjects = sorted({a["subject_id"] for a in assignments})
    subj_filter = f1.selectbox(
        "Subject",
        ["All"] + all_subjects,
        format_func=lambda s: "All Subjects" if s == "All" else (curriculum.get_subject(s)["title_en"] if curriculum.get_subject(s) else s.upper()),
        key=f"{key_prefix}_filter_subj",
    )
    status_filter = f2.selectbox(
        "Status",
        ["All", "attempted", "skipped", "pending", "in_progress", "expired", "interrupted", "cancelled"],
        format_func=lambda s: "All Statuses" if s == "All" else s.replace("_", " ").title(),
        key=f"{key_prefix}_filter_status",
    )
    date_window = f3.selectbox(
        "Date Range",
        ["All Time", "Last 7 Days", "Last 30 Days", "Last 90 Days"],
        key=f"{key_prefix}_filter_dates",
    )
    search_q = f4.text_input("Search topic", placeholder="e.g., Fractions", key=f"{key_prefix}_filter_search").strip().lower()

    cutoff_iso = None
    if date_window == "Last 7 Days":
        cutoff_iso = (date.today() - timedelta(days=7)).isoformat()
    elif date_window == "Last 30 Days":
        cutoff_iso = (date.today() - timedelta(days=30)).isoformat()
    elif date_window == "Last 90 Days":
        cutoff_iso = (date.today() - timedelta(days=90)).isoformat()

    filtered: list[dict[str, Any]] = []
    for a in assignments:
        if subj_filter != "All" and a["subject_id"] != subj_filter:
            continue
        if status_filter != "All" and a["status"] != status_filter:
            continue
        if cutoff_iso and str(a.get("assigned_at") or "")[:10] < cutoff_iso:
            continue
        topic_titles = []
        for tid in a.get("topic_ids") or []:
            tobj = curriculum.get_topic(tid)
            topic_titles.append(tobj["title_en"] if tobj else tid)
        topic_label = ", ".join(topic_titles) if topic_titles else a["subject_id"].upper()
        if search_q and search_q not in topic_label.lower() and search_q not in a["subject_id"].lower():
            continue
        filtered.append({**a, "_topic_label": topic_label})

    if not filtered:
        st.info("No surprise test records match the current filters.")
        return

    page_size = 8
    total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
    page_num = st.number_input(
        f"Page (1–{total_pages}, {len(filtered)} records)",
        min_value=1,
        max_value=total_pages,
        value=1,
        step=1,
        key=f"{key_prefix}_hist_page",
    )
    start_idx = (int(page_num) - 1) * page_size
    page_rows = filtered[start_idx : start_idx + page_size]

    table_data = []
    for a in page_rows:
        sobj = curriculum.get_subject(a["subject_id"])
        s_title = sobj["title_en"] if sobj else a["subject_id"].upper()
        score_str = f"{a['percentage_score']}%" if a["status"] == "attempted" and a.get("percentage_score") is not None else "—"
        table_data.append({
            "Date": SurpriseTestService.format_local_timestamp(a.get("assigned_at"), tz_name),
            "Subject": s_title,
            "Topic": a["_topic_label"][:50],
            "Format": str(a.get("test_format") or "mcq").upper(),
            "Score": score_str,
            "Status": str(a.get("status") or "").replace("_", " ").title(),
        })
    st.dataframe(table_data, use_container_width=True, hide_index=True)

    # Expandable record detail inspector (only for student's own records)
    for a in page_rows:
        sobj = curriculum.get_subject(a["subject_id"])
        s_title = sobj["title_en"] if sobj else a["subject_id"].upper()
        st_lbl = str(a["status"]).replace("_", " ").title()
        score_lbl = f" — {a['percentage_score']}%" if a["status"] == "attempted" and a.get("percentage_score") is not None else ""
        with st.expander(f"📄 {SurpriseTestService.format_local_timestamp(a.get('assigned_at'), tz_name)} | {s_title}: {a['_topic_label'][:40]} ({st_lbl}{score_lbl})"):
            st.caption(
                f"Assigned: {SurpriseTestService.format_local_timestamp(a.get('assigned_at'), tz_name)} | "
                f"Expires: {SurpriseTestService.format_local_timestamp(a.get('expires_at'), tz_name)} | "
                f"Questions: {a.get('question_count')} | Duration: {a.get('duration_minutes')} min"
            )
            if a["status"] == "attempted":
                st.markdown(
                    f"**Marks:** {a.get('marks_obtained')}/{a.get('max_marks')} ({a.get('percentage_score')}%) | "
                    f"**Correct:** {a.get('correct_count')} | **Incorrect:** {a.get('incorrect_count')} | "
                    f"**Unanswered:** {a.get('unanswered_count')}"
                )
                summ = a.get("result_summary") or {}
                if summ.get("strengths"):
                    st.success("Strengths: " + ", ".join(summ["strengths"]))
                if summ.get("areas_to_improve"):
                    st.info("Recommended Revision: " + ", ".join(summ["areas_to_improve"]))
            elif a["status"] == "skipped":
                st.caption("This test was not submitted before its availability window closed. It does not reduce your academic score.")
            elif a["status"] == "interrupted":
                st.caption("Marked as interrupted due to a technical issue. Excluded from skipped statistics.")
