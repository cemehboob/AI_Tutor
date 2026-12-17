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


def build_knowledge_map_chart(map_data: dict[str, Any], lang: str = "en") -> go.Figure:
    """Visual directed prerequisite graph for the Knowledge and Skills Map."""
    nodes = map_data.get("nodes", [])
    edges = map_data.get("edges", [])

    pos: dict[str, tuple[float, float]] = {}
    for idx, node in enumerate(nodes):
        # Arrange left-to-right (or stepped) along prerequisite progression
        x = float(idx)
        y = float((idx % 2) * 0.35)
        pos[node["id"]] = (x, y)

    fig = go.Figure()

    # Draw prerequisite edges
    for src, dst in edges:
        if src in pos and dst in pos:
            x0, y0 = pos[src]
            x1, y1 = pos[dst]
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[y0, y1],
                    mode="lines",
                    line=dict(color="#94A3B8", width=2),
                    hoverinfo="none",
                    showlegend=False,
                )
            )

    # Draw topic nodes
    xs, ys, texts, hovers, colors = [], [], [], [], []
    for node in nodes:
        x, y = pos[node["id"]]
        xs.append(x)
        ys.append(y)
        title = node["title_ur"] if lang == "ur" else node["title_en"]
        texts.append(title)
        colors.append(STATUS_COLORS.get(node["status"], "#94A3B8"))
        hovers.append(
            f"<b>{title}</b><br>"
            f"Status: {node['status']}<br>"
            f"Mastery: {node['mastery_score']:.0f}%<br>"
            f"Attempts: {node['attempts_count']}<br>"
            f"Next: {node['recommended_next_action']}"
        )

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            marker=dict(size=34, color=colors, line=dict(width=2, color="#FFFFFF")),
            text=texts,
            textposition="bottom center",
            hovertext=hovers,
            hoverinfo="text",
            showlegend=False,
        )
    )

    fig.update_layout(
        title="علم اور مہارتوں کا نقشہ" if lang == "ur" else "Knowledge & Skills Progression Map",
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.6, max(1.0, len(nodes) - 0.4)]),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.6, 0.9]),
        height=320,
        margin=dict(l=20, r=20, t=50, b=30),
        plot_bgcolor="#F8FAFC",
    )
    return fig
