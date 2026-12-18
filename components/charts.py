"""Plotly charts for genuine learner progress and Knowledge & Skills Map."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go

STATUS_COLORS = {
    "mastered": "#52A475",
    "developing": "#D99B52",
    "needs_revision": "#D46A6A",
    "current": "#5B8EC9",
    "not_started": "#A3B1B8",
}


def build_mastery_bar_chart(mastery_rows: list[dict[str, Any]], topic_titles: dict[str, str], lang: str = "en") -> go.Figure:
    labels = [topic_titles.get(m["topic_id"], m["topic_id"]) for m in mastery_rows]
    scores = [float(m["mastery_score"]) for m in mastery_rows]
    colors = [STATUS_COLORS.get(m["status"], "#64748B") for m in mastery_rows]

    fig = go.Figure(
        go.Bar(
            x=scores,
            y=labels,
            orientation="h",
            marker_color=colors,
            text=[f"{s:.0f}%" for s in scores],
            textposition="auto",
        )
    )
    fig.update_layout(
        title="موضوع کے لحاظ سے مہارت" if lang == "ur" else "Evidence-Based Topic Mastery (%)",
        xaxis=dict(range=[0, 105], title="%" if lang == "ur" else "Mastery Score (%)"),
        yaxis=dict(autorange="reversed"),
        height=max(260, 55 * len(labels) + 90),
        margin=dict(l=20, r=20, t=50, b=40),
        plot_bgcolor="#FFFFFF",
    )
    return fig


def build_assessment_trend_chart(attempts: list[dict[str, Any]], lang: str = "en") -> go.Figure:
    ordered = list(reversed(attempts))
    x_vals = [f"#{i + 1} ({a['assessment_type']})" for i, a in enumerate(ordered)]
    y_vals = [float(a["objective_percentage"]) for a in ordered]

    fig = go.Figure(
        go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="lines+markers",
            line=dict(color="#4F8A8B", width=3),
            marker=dict(size=10, color="#4F8A8B"),
        )
    )
    fig.update_layout(
        title="جائزہ اسکور کا ریکارڈ" if lang == "ur" else "Objective Assessment Score History",
        yaxis=dict(range=[0, 105], title="%"),
        xaxis=dict(title="Attempt" if lang == "en" else "کوشش"),
        height=300,
        margin=dict(l=20, r=20, t=50, b=40),
        plot_bgcolor="#FFFFFF",
    )
    return fig


def build_improvement_graph(attempts: list[dict[str, Any]], lang: str = "en") -> go.Figure:
    """Plot score trajectory & improvement across Surprise Tests, Quizzes, and Diagnostics."""
    ordered = [a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0]
    x_vals = [f"#{i + 1} ({a['assessment_type']})" for i, a in enumerate(ordered)]
    y_vals = [float(a["objective_percentage"]) for a in ordered]
    colors = [
        "#D99B52" if a.get("assessment_type") == "test" else "#4F8A8B"
        for a in ordered
    ]
    symbols = [
        "star" if a.get("assessment_type") == "test" else "circle"
        for a in ordered
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="lines+markers+text",
            text=[f"{v:.0f}%" for v in y_vals],
            textposition="top center",
            line=dict(color="#4F8A8B", width=3),
            marker=dict(size=12, color=colors, symbol=symbols, line=dict(width=1.5, color="#FFFFFF")),
            name="Score (%)",
        )
    )
    fig.update_layout(
        title=(
            "طالب علم کی کارکردگی اور بہتری کا گراف (⭐ = اچانک ٹیسٹ)"
            if lang == "ur"
            else "Student Performance & Improvement Graph (⭐ = AI Surprise Test)"
        ),
        yaxis=dict(range=[0, 112], title="%"),
        xaxis=dict(title="Attempt Timeline" if lang == "en" else "جائزوں کی ترتیب"),
        height=320,
        margin=dict(l=20, r=20, t=55, b=40),
        plot_bgcolor="#FFFFFF",
        showlegend=False,
    )
    return fig


def _wrap_label(text: str, max_len: int = 16) -> str:
    words = (text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_len:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        lines = lines[:2]
        lines[1] = lines[1][: max(4, max_len - 1)] + "…"
    return "<br>".join(lines)


def build_knowledge_map_chart(map_data: dict[str, Any], lang: str = "en") -> go.Figure:
    """Clean chapter-grouped grid progression map (max 5 nodes per row, zero overlapping labels)."""
    nodes = map_data.get("nodes", [])
    edges = map_data.get("edges", [])

    # Group nodes into rows by chapter (fallback: chunks of 5)
    chapter_order: list[str] = []
    chapter_groups: dict[str, list[dict[str, Any]]] = {}
    for idx, node in enumerate(nodes):
        ch_key = (node.get("chapter_ur") if lang == "ur" else node.get("chapter_en")) or f"Group {(idx // 5) + 1}"
        if ch_key not in chapter_groups:
            chapter_order.append(ch_key)
            chapter_groups[ch_key] = []
        chapter_groups[ch_key].append(node)

    num_rows = max(1, len(chapter_order))
    max_cols = max((len(g) for g in chapter_groups.values()), default=1)

    pos: dict[str, tuple[float, float]] = {}
    row_labels: list[tuple[float, str]] = []
    for r_idx, ch_key in enumerate(chapter_order):
        y = float((num_rows - 1 - r_idx) * 1.6)
        short_ch = ch_key.split(":")[0].strip() if ":" in ch_key else ch_key[:14]
        row_labels.append((y, short_ch))
        for c_idx, node in enumerate(chapter_groups[ch_key]):
            pos[node["id"]] = (float(c_idx * 1.8), y)

    fig = go.Figure()

    # Draw prerequisite edges (subtle curved/straight connectors)
    for src, dst in edges:
        if src in pos and dst in pos:
            x0, y0 = pos[src]
            x1, y1 = pos[dst]
            same_row = abs(y0 - y1) < 0.01
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[y0, y1],
                    mode="lines",
                    line=dict(
                        color="#B8C7CC" if same_row else "#D5E0E3",
                        width=2 if same_row else 1.3,
                        dash="solid" if same_row else "dot",
                    ),
                    hoverinfo="none",
                    showlegend=False,
                )
            )

    # Group nodes by status so Plotly renders a clean interactive legend
    status_labels = {
        "mastered": "Mastered" if lang == "en" else "مہارت حاصل",
        "developing": "Developing" if lang == "en" else "بہتری کی طرف",
        "current": "Current / In Plan" if lang == "en" else "جاری",
        "needs_revision": "Needs Revision" if lang == "en" else "دہرائی کی ضرورت",
        "not_started": "Not Started" if lang == "en" else "شروع نہیں کیا",
    }

    by_status: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        by_status.setdefault(node["status"], []).append(node)

    for st_key in ("mastered", "developing", "current", "needs_revision", "not_started"):
        group = by_status.get(st_key, [])
        if not group:
            continue
        xs, ys, texts, hovers = [], [], [], []
        for node in group:
            x, y = pos[node["id"]]
            xs.append(x)
            ys.append(y)
            raw_title = node["title_ur"] if lang == "ur" else node["title_en"]
            texts.append(_wrap_label(raw_title, max_len=16))
            hovers.append(
                f"<b>{raw_title}</b><br>"
                f"Chapter: {node.get('chapter_ur' if lang == 'ur' else 'chapter_en', '')}<br>"
                f"Status: {status_labels.get(st_key, st_key)}<br>"
                f"Mastery: {node['mastery_score']:.0f}% | Attempts: {node['attempts_count']}<br>"
                f"Next: {node['recommended_next_action']}"
            )
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers+text",
                name=status_labels.get(st_key, st_key),
                marker=dict(
                    size=28,
                    color=STATUS_COLORS.get(st_key, "#A3B1B8"),
                    line=dict(width=2.5, color="#FFFFFF"),
                ),
                text=texts,
                textposition="bottom center",
                textfont=dict(size=11, color="#24343B"),
                hovertext=hovers,
                hoverinfo="text",
            )
        )

    # Add chapter row annotations on the left
    annotations = [
        dict(
            x=-1.15,
            y=y,
            text=f"<b>{lbl}</b>",
            showarrow=False,
            xanchor="right",
            font=dict(size=11.5, color="#4F8A8B"),
        )
        for y, lbl in row_labels
    ]

    fig.update_layout(
        title="علم اور مہارتوں کا نقشہ" if lang == "ur" else "Knowledge & Skills Progression Map (by Chapter)",
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            range=[-2.1, max(1.0, (max_cols - 1) * 1.8 + 0.9)],
        ),
        yaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            range=[-0.95, (num_rows - 1) * 1.6 + 0.7],
        ),
        annotations=annotations,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="center", x=0.5),
        height=max(320, num_rows * 135 + 90),
        margin=dict(l=20, r=20, t=75, b=20),
        plot_bgcolor="#F7F9F7",
        paper_bgcolor="#FFFFFF",
    )
    return fig


def build_knowledge_map_variant(
    map_data: dict[str, Any],
    chart_type: str = "map",
    lang: str = "en",
) -> go.Figure:
    """Render Knowledge & Skills Map in multiple visual styles: map, bar, column, radar, donut."""
    if chart_type == "map":
        return build_knowledge_map_chart(map_data, lang=lang)

    nodes = map_data.get("nodes", [])
    labels = [(n["title_ur"] if lang == "ur" else n["title_en"]) for n in nodes]
    scores = [float(n.get("mastery_score", 0.0)) for n in nodes]
    colors = [STATUS_COLORS.get(n.get("status", "not_started"), "#A3B1B8") for n in nodes]

    if chart_type == "bar":
        fig = go.Figure(
            go.Bar(
                x=scores,
                y=labels,
                orientation="h",
                marker_color=colors,
                text=[f"{s:.0f}%" for s in scores],
                textposition="outside",
            )
        )
        fig.update_layout(
            title="موضوع کے لحاظ سے مہارت (بار چارٹ)" if lang == "ur" else "Topic Mastery Progress (Horizontal Bar)",
            xaxis=dict(range=[0, 112], title="Mastery (%)"),
            yaxis=dict(autorange="reversed"),
            height=max(300, 44 * len(labels) + 90),
            margin=dict(l=20, r=30, t=55, b=40),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        return fig

    if chart_type == "column":
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=scores,
                marker_color=colors,
                text=[f"{s:.0f}%" for s in scores],
                textposition="outside",
            )
        )
        fig.update_layout(
            title="موضوع کے لحاظ سے مہارت (کالم چارٹ)" if lang == "ur" else "Topic Mastery Progress (Column Chart)",
            yaxis=dict(range=[0, 114], title="Mastery (%)"),
            xaxis=dict(tickangle=-25),
            height=390,
            margin=dict(l=20, r=20, t=55, b=80),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        return fig

    if chart_type == "radar":
        r_labels = labels[:12]
        r_scores = scores[:12]
        if len(r_labels) >= 3:
            r_labels_closed = r_labels + [r_labels[0]]
            r_scores_closed = r_scores + [r_scores[0]]
        else:
            r_labels_closed = r_labels
            r_scores_closed = r_scores
        fig = go.Figure(
            go.Scatterpolar(
                r=r_scores_closed,
                theta=r_labels_closed,
                fill="toself",
                fillcolor="rgba(79, 138, 139, 0.24)",
                line=dict(color="#3A6F70", width=2.5),
                marker=dict(size=8, color="#3A6F70"),
                name="Mastery %",
            )
        )
        fig.update_layout(
            title="مہارت کا ریڈار چارٹ" if lang == "ur" else "Skills Mastery Radar Chart",
            polar=dict(radialaxis=dict(visible=True, range=[0, 100], ticksuffix="%")),
            showlegend=False,
            height=430,
            margin=dict(l=40, r=40, t=60, b=40),
            paper_bgcolor="#FFFFFF",
        )
        return fig

    # Donut breakdown by mastery status
    status_labels = {
        "mastered": "Mastered" if lang == "en" else "مہارت حاصل",
        "developing": "Developing" if lang == "en" else "بہتری کی طرف",
        "current": "Current / In Plan" if lang == "en" else "جاری",
        "needs_revision": "Needs Revision" if lang == "en" else "دہرائی کی ضرورت",
        "not_started": "Not Started" if lang == "en" else "شروع نہیں کیا",
    }
    counts: dict[str, int] = {}
    for n in nodes:
        st = n.get("status", "not_started")
        counts[st] = counts.get(st, 0) + 1
    pie_labels, pie_vals, pie_colors = [], [], []
    for st_key in ("mastered", "developing", "current", "needs_revision", "not_started"):
        if counts.get(st_key, 0) > 0:
            pie_labels.append(status_labels[st_key])
            pie_vals.append(counts[st_key])
            pie_colors.append(STATUS_COLORS[st_key])
    fig = go.Figure(
        go.Pie(
            labels=pie_labels,
            values=pie_vals,
            hole=0.52,
            marker=dict(colors=pie_colors, line=dict(color="#FFFFFF", width=2)),
            textinfo="label+percent",
        )
    )
    fig.update_layout(
        title="موضوعات کی حیثیت (ڈونٹ چارٹ)" if lang == "ur" else "Topic Progress Status Breakdown (Donut)",
        height=390,
        margin=dict(l=20, r=20, t=55, b=25),
        paper_bgcolor="#FFFFFF",
    )
    return fig


def build_mastery_chart_variant(
    mastery_rows: list[dict[str, Any]],
    topic_titles: dict[str, str],
    chart_type: str = "bar",
    lang: str = "en",
) -> go.Figure:
    """Render Topic Mastery Progress in multiple styles: bar, column, radar, donut, lollipop."""
    if chart_type == "bar":
        return build_mastery_bar_chart(mastery_rows, topic_titles, lang=lang)

    labels = [topic_titles.get(m["topic_id"], m["topic_id"]) for m in mastery_rows]
    scores = [float(m["mastery_score"]) for m in mastery_rows]
    colors = [STATUS_COLORS.get(m["status"], "#64748B") for m in mastery_rows]

    if chart_type == "column":
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=scores,
                marker_color=colors,
                text=[f"{s:.0f}%" for s in scores],
                textposition="outside",
            )
        )
        fig.update_layout(
            title="موضوع کے لحاظ سے مہارت (کالم)" if lang == "ur" else "Evidence-Based Topic Mastery (Column Chart)",
            yaxis=dict(range=[0, 114], title="Mastery (%)"),
            xaxis=dict(tickangle=-25),
            height=360,
            margin=dict(l=20, r=20, t=50, b=80),
            plot_bgcolor="#FFFFFF",
        )
        return fig

    if chart_type == "radar":
        r_labels = labels[:12]
        r_scores = scores[:12]
        if len(r_labels) >= 3:
            r_labels_c = r_labels + [r_labels[0]]
            r_scores_c = r_scores + [r_scores[0]]
        else:
            r_labels_c, r_scores_c = r_labels, r_scores
        fig = go.Figure(
            go.Scatterpolar(
                r=r_scores_c,
                theta=r_labels_c,
                fill="toself",
                fillcolor="rgba(82, 164, 117, 0.24)",
                line=dict(color="#3A6F70", width=2.5),
                marker=dict(size=8, color="#3A6F70"),
            )
        )
        fig.update_layout(
            title="مہارت کا ریڈار چارٹ" if lang == "ur" else "Topic Mastery Radar Chart",
            polar=dict(radialaxis=dict(visible=True, range=[0, 100], ticksuffix="%")),
            height=410,
            margin=dict(l=40, r=40, t=55, b=35),
        )
        return fig

    if chart_type == "donut":
        status_labels = {
            "mastered": "Mastered" if lang == "en" else "مہارت حاصل",
            "developing": "Developing" if lang == "en" else "بہتری کی طرف",
            "needs_revision": "Needs Revision" if lang == "en" else "دہرائی کی ضرورت",
            "current": "Current" if lang == "en" else "جاری",
            "not_started": "Not Started" if lang == "en" else "شروع نہیں کیا",
        }
        counts: dict[str, int] = {}
        for m in mastery_rows:
            st = m.get("status", "not_started")
            counts[st] = counts.get(st, 0) + 1
        p_lbls = [status_labels.get(k, k) for k in counts]
        p_vals = list(counts.values())
        p_cols = [STATUS_COLORS.get(k, "#A3B1B8") for k in counts]
        fig = go.Figure(
            go.Pie(
                labels=p_lbls,
                values=p_vals,
                hole=0.52,
                marker=dict(colors=p_cols, line=dict(color="#FFFFFF", width=2)),
                textinfo="label+percent",
            )
        )
        fig.update_layout(
            title="مہارت کی تقسیم (ڈونٹ چارٹ)" if lang == "ur" else "Mastery Status Distribution (Donut Chart)",
            height=360,
            margin=dict(l=20, r=20, t=50, b=20),
        )
        return fig

    # Lollipop / Milestone chart
    fig = go.Figure()
    for lbl, sc, col in zip(labels, scores, colors):
        fig.add_trace(
            go.Scatter(
                x=[0, sc],
                y=[lbl, lbl],
                mode="lines",
                line=dict(color=col, width=4),
                showlegend=False,
                hoverinfo="skip",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=scores,
            y=labels,
            mode="markers+text",
            marker=dict(size=16, color=colors, line=dict(color="#FFFFFF", width=2)),
            text=[f" {s:.0f}%" for s in scores],
            textposition="middle right",
            showlegend=False,
        )
    )
    fig.update_layout(
        title="موضوع کے لحاظ سے مہارت (لالی پاپ چارٹ)" if lang == "ur" else "Topic Mastery Milestones (Lollipop Chart)",
        xaxis=dict(range=[0, 114], title="Mastery (%)"),
        yaxis=dict(autorange="reversed"),
        height=max(280, 48 * len(labels) + 90),
        margin=dict(l=20, r=30, t=50, b=40),
        plot_bgcolor="#FFFFFF",
    )
    return fig


def build_improvement_chart_variant(
    attempts: list[dict[str, Any]],
    chart_type: str = "area",
    lang: str = "en",
) -> go.Figure:
    """Render Student Performance & Improvement in multiple styles: area, bar, moving_avg."""
    ordered = [a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0]
    x_vals = [f"#{i + 1} ({a['assessment_type']})" for i, a in enumerate(ordered)]
    y_vals = [float(a["objective_percentage"]) for a in ordered]
    colors = ["#D99B52" if a.get("assessment_type") == "test" else "#4F8A8B" for a in ordered]
    symbols = ["star" if a.get("assessment_type") == "test" else "circle" for a in ordered]

    if chart_type == "bar":
        fig = go.Figure(
            go.Bar(
                x=x_vals,
                y=y_vals,
                marker_color=colors,
                text=[f"{v:.0f}%" for v in y_vals],
                textposition="outside",
            )
        )
        fig.update_layout(
            title="جائزہ اسکور (بار چارٹ)" if lang == "ur" else "Assessment Performance (Bar Chart)",
            yaxis=dict(range=[0, 114], title="%"),
            xaxis=dict(title="Attempt Timeline" if lang == "en" else "جائزوں کی ترتیب"),
            height=330,
            margin=dict(l=20, r=20, t=55, b=45),
            plot_bgcolor="#FFFFFF",
        )
        return fig

    if chart_type == "moving_avg":
        avg_vals = [
            round(sum(y_vals[max(0, i - 2) : i + 1]) / len(y_vals[max(0, i - 2) : i + 1]), 1)
            for i in range(len(y_vals))
        ]
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                mode="markers+text",
                text=[f"{v:.0f}%" for v in y_vals],
                textposition="top center",
                marker=dict(size=12, color=colors, symbol=symbols, line=dict(width=1.5, color="#FFFFFF")),
                name="Attempt Score",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=avg_vals,
                mode="lines",
                line=dict(color="#52A475", width=3, dash="dash"),
                name="3-Attempt Trend",
            )
        )
        fig.update_layout(
            title="کارکردگی اور اوسط رجحان" if lang == "ur" else "Score Trajectory & Moving-Average Trend",
            yaxis=dict(range=[0, 114], title="%"),
            xaxis=dict(title="Attempt Timeline" if lang == "en" else "جائزوں کی ترتیب"),
            height=330,
            margin=dict(l=20, r=20, t=55, b=45),
            plot_bgcolor="#FFFFFF",
            legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
        )
        return fig

    # Default: smooth Area & Line Trend
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="lines+markers+text",
            fill="tozeroy",
            fillcolor="rgba(79, 138, 139, 0.16)",
            text=[f"{v:.0f}%" for v in y_vals],
            textposition="top center",
            line=dict(color="#4F8A8B", width=3),
            marker=dict(size=12, color=colors, symbol=symbols, line=dict(width=1.5, color="#FFFFFF")),
            name="Score (%)",
        )
    )
    fig.update_layout(
        title=(
            "طالب علم کی کارکردگی اور بہتری کا گراف (⭐ = اچانک ٹیسٹ)"
            if lang == "ur"
            else "Student Performance & Improvement Graph (⭐ = AI Surprise Test)"
        ),
        yaxis=dict(range=[0, 114], title="%"),
        xaxis=dict(title="Attempt Timeline" if lang == "en" else "جائزوں کی ترتیب"),
        height=330,
        margin=dict(l=20, r=20, t=55, b=45),
        plot_bgcolor="#FFFFFF",
        showlegend=False,
    )
    return fig


HOME_CHART_TYPES: dict[str, tuple[str, str]] = {
    "bar": ("📊 Horizontal Progress Bars", "📊 افقی بار چارٹ"),
    "column": ("📈 Vertical Column Chart", "📈 کالم چارٹ"),
    "radar": ("🕸️ Radar / Spider Chart", "🕸️ ریڈار چارٹ"),
    "donut": ("🍩 Overall Progress Donut", "🍩 ڈونٹ چارٹ"),
    "gauge": ("⏱️ Mastery Speedometer Gauge", "⏱️ گیج میٹر"),
    "polar_bar": ("🌸 Polar Rose Chart", "🌸 پولر روز چارٹ"),
    "lollipop": ("🎯 Milestone Lollipop Chart", "🎯 لالی پاپ چارٹ"),
}

WEEKDAYS: list[tuple[str, str, str]] = [
    ("monday", "Monday", "پیر"),
    ("tuesday", "Tuesday", "منگل"),
    ("wednesday", "Wednesday", "بدھ"),
    ("thursday", "Thursday", "جمعرات"),
    ("friday", "Friday", "جمعہ"),
    ("saturday", "Saturday", "ہفتہ"),
    ("sunday", "Sunday", "اتوار"),
]

_SUBJECT_PALETTE = [
    "#3A6F70",
    "#52A475",
    "#5B8EC9",
    "#D99B52",
    "#8E6BBF",
    "#D46A6A",
    "#3F9AAE",
    "#7A9E5F",
]


def resolve_active_home_chart_type(cfg: dict[str, Any], weekday_idx: int | None = None) -> tuple[str, str]:
    """Return (chart_type, weekday_key) based on admin config and current weekday (0=Monday..6=Sunday)."""
    from datetime import datetime, timezone

    idx = datetime.now(timezone.utc).weekday() if weekday_idx is None else (weekday_idx % 7)
    day_key = WEEKDAYS[idx][0]
    if cfg.get("schedule_mode", "weekly") == "fixed":
        ctype = cfg.get("fixed_chart_type", "bar")
    else:
        ctype = (cfg.get("weekly_schedule") or {}).get(day_key, "bar")
    if ctype not in HOME_CHART_TYPES:
        ctype = "bar"
    return ctype, day_key


def build_home_overall_progress_chart(
    subject_scores: list[dict[str, Any]],
    chart_type: str = "bar",
    lang: str = "en",
) -> go.Figure:
    """Compact, high-clarity overall progress chart across all subjects for the Home page right side."""
    items = subject_scores or [{"name": "No Subjects", "score": 0.0}]
    names = [str(s["name"]) for s in items]
    short_names = [n if len(n) <= 18 else n[:17] + "…" for n in names]
    scores = [round(float(s.get("score", 0.0)), 1) for s in items]
    colors = [_SUBJECT_PALETTE[i % len(_SUBJECT_PALETTE)] for i in range(len(items))]
    overall_avg = round(sum(scores) / len(scores), 1) if scores else 0.0

    title_str = (
        f"مجموعی مضامین کی پیشرفت ({overall_avg:.0f}%)"
        if lang == "ur"
        else f"Overall Subject Progress ({overall_avg:.0f}%)"
    )

    if chart_type == "gauge":
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=overall_avg,
                number={"suffix": "%", "font": {"size": 30, "color": "#1F3A3D"}},
                gauge={
                    "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#94A3B8"},
                    "bar": {"color": "#3A6F70", "thickness": 0.72},
                    "bgcolor": "#EDF2F1",
                    "borderwidth": 0,
                    "steps": [
                        {"range": [0, 40], "color": "#FCECEC"},
                        {"range": [40, 75], "color": "#FDF4E6"},
                        {"range": [75, 100], "color": "#E9F6EF"},
                    ],
                    "threshold": {"line": {"color": "#52A475", "width": 3}, "thickness": 0.8, "value": 80},
                },
            )
        )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.5, xanchor="center"),
            height=225,
            margin=dict(l=20, r=20, t=42, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    if chart_type == "donut":
        # Show positive slices if any subject has progress, otherwise show overall remaining ring
        if sum(scores) > 0:
            fig = go.Figure(
                go.Pie(
                    labels=short_names,
                    values=[max(s, 0.1) for s in scores],
                    hole=0.58,
                    marker=dict(colors=colors, line=dict(color="#FFFFFF", width=2)),
                    textinfo="percent",
                    hovertemplate="<b>%{label}</b><br>Mastery: %{value:.0f}%<extra></extra>",
                )
            )
        else:
            fig = go.Figure(
                go.Pie(
                    labels=["Not Started Yet"],
                    values=[100],
                    hole=0.58,
                    marker=dict(colors=["#DCE5E1"], line=dict(color="#FFFFFF", width=2)),
                    textinfo="none",
                )
            )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
            annotations=[
                dict(
                    text=f"<b>{overall_avg:.0f}%</b>",
                    x=0.5,
                    y=0.5,
                    font=dict(size=20, color="#1F3A3D"),
                    showarrow=False,
                )
            ],
            legend=dict(orientation="v", yanchor="middle", y=0.5, x=1.02, font=dict(size=10.5)),
            height=225,
            margin=dict(l=8, r=10, t=38, b=8),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    if chart_type == "radar":
        r_names = short_names[:8]
        r_scores = scores[:8]
        if len(r_names) >= 3:
            r_names_c = r_names + [r_names[0]]
            r_scores_c = r_scores + [r_scores[0]]
        else:
            r_names_c, r_scores_c = r_names, r_scores
        fig = go.Figure(
            go.Scatterpolar(
                r=r_scores_c,
                theta=r_names_c,
                fill="toself",
                fillcolor="rgba(58, 111, 112, 0.24)",
                line=dict(color="#3A6F70", width=2.2),
                marker=dict(size=6, color="#3A6F70"),
                hovertemplate="<b>%{theta}</b>: %{r:.0f}%<extra></extra>",
            )
        )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
            polar=dict(
                bgcolor="#F7F9F7",
                radialaxis=dict(visible=True, range=[0, 100], tickfont=dict(size=9), ticksuffix="%"),
                angularaxis=dict(tickfont=dict(size=10)),
            ),
            showlegend=False,
            height=235,
            margin=dict(l=32, r=32, t=42, b=20),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    if chart_type == "polar_bar":
        fig = go.Figure(
            go.Barpolar(
                r=scores[:8],
                theta=short_names[:8],
                marker=dict(color=colors[:8], line=dict(color="#FFFFFF", width=1.5)),
                hovertemplate="<b>%{theta}</b>: %{r:.0f}%<extra></extra>",
            )
        )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
            polar=dict(
                bgcolor="#F7F9F7",
                radialaxis=dict(visible=True, range=[0, 100], tickfont=dict(size=9)),
                angularaxis=dict(tickfont=dict(size=10)),
            ),
            showlegend=False,
            height=235,
            margin=dict(l=28, r=28, t=42, b=18),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    if chart_type == "column":
        fig = go.Figure(
            go.Bar(
                x=short_names,
                y=scores,
                marker_color=colors,
                text=[f"{s:.0f}%" for s in scores],
                textposition="outside",
                textfont=dict(size=10.5),
            )
        )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
            yaxis=dict(range=[0, 118], showgrid=True, gridcolor="#EDF2F1", tickfont=dict(size=10)),
            xaxis=dict(tickangle=-18, tickfont=dict(size=10)),
            height=235,
            margin=dict(l=28, r=14, t=40, b=46),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    if chart_type == "lollipop":
        fig = go.Figure()
        for nm, sc, col in zip(short_names, scores, colors):
            fig.add_trace(
                go.Scatter(
                    x=[0, sc],
                    y=[nm, nm],
                    mode="lines",
                    line=dict(color=col, width=3.5),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        fig.add_trace(
            go.Scatter(
                x=scores,
                y=short_names,
                mode="markers+text",
                marker=dict(size=12, color=colors, line=dict(color="#FFFFFF", width=1.5)),
                text=[f" {s:.0f}%" for s in scores],
                textposition="middle right",
                textfont=dict(size=10.5),
                showlegend=False,
            )
        )
        fig.update_layout(
            title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
            xaxis=dict(range=[0, 118], showgrid=True, gridcolor="#EDF2F1", tickfont=dict(size=10)),
            yaxis=dict(autorange="reversed", tickfont=dict(size=10.5)),
            height=max(220, 32 * len(short_names) + 65),
            margin=dict(l=12, r=22, t=38, b=22),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        return fig

    # Default: "bar" (Horizontal Progress Bars)
    fig = go.Figure(
        go.Bar(
            x=scores,
            y=short_names,
            orientation="h",
            marker_color=colors,
            text=[f"{s:.0f}%" for s in scores],
            textposition="outside",
            textfont=dict(size=10.5),
        )
    )
    fig.update_layout(
        title=dict(text=title_str, font=dict(size=13.5, color="#1F3A3D"), x=0.02),
        xaxis=dict(range=[0, 118], showgrid=True, gridcolor="#EDF2F1", tickfont=dict(size=10)),
        yaxis=dict(autorange="reversed", tickfont=dict(size=10.5)),
        height=max(220, 32 * len(short_names) + 65),
        margin=dict(l=12, r=24, t=38, b=22),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig
