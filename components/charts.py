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
