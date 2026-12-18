"""Interactive Graphical Demonstration component (displayed above Simulation Studio where applicable).

Shows live sliders + Plotly charts ONLY for topics where interactive quantitative,
geometric, or scientific graphing genuinely deepens student understanding.
"""

from __future__ import annotations

import re
import statistics
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def _has_word(text: str, words: tuple[str, ...]) -> bool:
    t = (text or "").lower()
    return any(re.search(rf"\b{re.escape(w)}\b", t) for w in words)


def get_graphical_demo_type(subject_id: str, topic: dict[str, Any]) -> str | None:
    """Return the applicable interactive graphical demo key, or None if not applicable."""
    sid = (subject_id or "").lower()
    title = (topic.get("title_en") or "").lower()

    if sid == "math":
        if _has_word(title, ("fraction", "fractions", "decimal", "decimals", "ratio", "ratios")):
            return "fractions"
        if _has_word(title, ("percent", "percentages")):
            return "percentages"
        if _has_word(title, ("multiplication", "division", "factors", "multiples")):
            return "multiplication"
        if _has_word(title, ("place value", "addition", "subtraction", "rounding")):
            return "place_value"
        if _has_word(title, ("perimeter", "area", "angles", "triangles", "shapes", "geometry")):
            return "geometry"
        if _has_word(title, ("mean", "median", "mode")):
            return "statistics"
        if _has_word(title, ("variables", "equations", "expressions", "algebra")):
            return "algebra"
        return None

    if sid == "physics":
        if _has_word(title, ("speed", "motion", "force", "forces", "gravity", "mass", "energy", "kinetic", "work", "friction")):
            return "physics_motion"
        return None

    if sid == "chemistry":
        if _has_word(title, ("acid", "acids", "base", "bases", "neutralization", "ph")):
            return "chemistry_ph"
        return None

    if sid == "general_science":
        if _has_word(title, ("states of matter", "water cycle", "temperature", "matter")):
            return "states_of_matter"
        return None

    if sid == "biology":
        if _has_word(title, ("photosynthesis",)):
            return "photosynthesis"
        return None

    if sid == "computer_fundamentals":
        if _has_word(title, ("spreadsheet", "spreadsheets", "table", "tables")):
            return "statistics"
        return None

    return None


def render_interactive_graphical_demo(
    topic: dict[str, Any],
    subject: dict[str, Any],
    ui_lang: str = "en",
    compact: bool = False,
) -> bool:
    """Render the Interactive Graphical Demonstration card if applicable. Returns True if shown."""
    sid = subject.get("id") or topic.get("subject_id", "")
    tid = topic.get("id", "topic")
    demo_type = get_graphical_demo_type(sid, topic)
    if not demo_type:
        return False

    is_ur = ui_lang == "ur"
    exp_key = f"igd_expanded_{tid}"
    is_expanded = bool(st.session_state.get(exp_key, False))
    chart_h = 215 if (compact and not is_expanded) else 300

    with st.container(border=True):
        hc1, hc2 = st.columns([3.0, 1.0], vertical_alignment="center")
        with hc1:
            hdr_tag = "#### " if (compact and not is_expanded) else "### "
            st.markdown(
                hdr_tag + "📊 " + ("انٹرایکٹو گرافیکل مظاہرہ" if is_ur else "Interactive Graphical Demonstration")
            )
        with hc2:
            btn_lbl = (
                ("↙ چھوٹا" if is_ur else "↙ Compact")
                if is_expanded
                else ("🔍 بڑا" if is_ur else "🔍 Expand")
            )
            if st.button(btn_lbl, key=f"igd_toggle_size_{tid}", use_container_width=True):
                st.session_state[exp_key] = not is_expanded
                st.rerun()

        if demo_type == "fractions":
            c1, c2 = st.columns(2)
            denom = c1.slider(
                "برابر حصے (Denominator)" if is_ur else "Equal Parts (Denominator)",
                min_value=2,
                max_value=12,
                value=6,
                key=f"igd_frac_d_{tid}",
            )
            num = c2.slider(
                "منتخب حصے (Numerator)" if is_ur else "Selected Parts (Numerator)",
                min_value=0,
                max_value=denom,
                value=min(2, denom),
                key=f"igd_frac_n_{tid}",
            )
            rem = denom - num
            dec = num / denom
            pct = dec * 100.0
            st.caption(
                f"{'کسر:' if is_ur else 'Fraction:'} **{num}/{denom}** = **{dec:.2f}** ({pct:.1f}%)"
            )
            fig = go.Figure(
                data=[
                    go.Pie(
                        labels=[f"Selected ({num}/{denom})", f"Remaining ({rem}/{denom})"],
                        values=[num, rem],
                        hole=0.42,
                        marker=dict(colors=["#117063", "#d4dce6"]),
                        textinfo="percent",
                        sort=False,
                    )
                ]
            )
            fig.update_layout(
                height=chart_h,
                margin=dict(l=10, r=10, t=8, b=8),
                paper_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5) if (compact and not is_expanded) else {},
            )
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_frac_{tid}")

        elif demo_type == "percentages":
            c1, c2 = st.columns(2)
            pct = c1.slider("فیصد (%)" if is_ur else "Percentage (%)", 0, 100, 25, key=f"igd_pct_p_{tid}")
            total = c2.slider("کل رقم / مقدار" if is_ur else "Total Amount", 10, 1000, 200, step=10, key=f"igd_pct_t_{tid}")
            val = (pct / 100.0) * total
            st.caption(f"**{pct}%** of **{total}** = **{val:.1f}** (Remaining: {total - val:.1f})")
            fig = go.Figure(
                data=[
                    go.Pie(
                        labels=[f"Selected ({pct}% = {val:.1f})", f"Remaining ({100 - pct}% = {total - val:.1f})"],
                        values=[val, max(0.0, total - val)],
                        hole=0.42,
                        marker=dict(colors=["#117063", "#d4dce6"]),
                        sort=False,
                    )
                ]
            )
            fig.update_layout(height=chart_h, margin=dict(l=20, r=20, t=10, b=10), paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_pct_{tid}")

        elif demo_type == "multiplication":
            c1, c2 = st.columns(2)
            groups = c1.slider("گروپس کی تعداد" if is_ur else "Number of Groups", 1, 10, 4, key=f"igd_mul_g_{tid}")
            per_grp = c2.slider("ہر گروپ میں اشیاء" if is_ur else "Items per Group", 1, 10, 3, key=f"igd_mul_i_{tid}")
            total = groups * per_grp
            st.caption(f"**{groups} × {per_grp} = {total}**  |  **{total} ÷ {groups} = {per_grp}**")
            xs, ys, colors = [], [], []
            palette = ["#117063", "#2563eb", "#d97706", "#7c3aed", "#dc2626", "#059669", "#0891b2", "#4f46e5", "#b45309", "#be123c"]
            for g in range(groups):
                for item in range(per_grp):
                    xs.append(item + 1)
                    ys.append(groups - g)
                    colors.append(palette[g % len(palette)])
            fig = go.Figure(
                data=[go.Scatter(x=xs, y=ys, mode="markers", marker=dict(size=18, color=colors))]
            )
            fig.update_layout(
                height=260,
                xaxis=dict(title="Items in Each Group", dtick=1, range=[0.3, per_grp + 0.7]),
                yaxis=dict(title="Groups", dtick=1, range=[0.3, groups + 0.7]),
                margin=dict(l=30, r=20, t=10, b=30),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
            )
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_mul_{tid}")

        elif demo_type == "place_value":
            c1, c2, c3 = st.columns(3)
            h = c1.slider("Hundreds (100s)", 0, 9, 2, key=f"igd_pv_h_{tid}")
            tens = c2.slider("Tens (10s)", 0, 9, 4, key=f"igd_pv_t_{tid}")
            ones = c3.slider("Ones (1s)", 0, 9, 5, key=f"igd_pv_o_{tid}")
            num = h * 100 + tens * 10 + ones
            st.caption(f"**{h * 100} + {tens * 10} + {ones} = {num}**")
            fig = go.Figure(
                data=[
                    go.Bar(
                        x=["Hundreds (100s)", "Tens (10s)", "Ones (1s)"],
                        y=[h * 100, tens * 10, ones],
                        marker_color=["#7c3aed", "#2563eb", "#117063"],
                        text=[str(h * 100), str(tens * 10), str(ones)],
                        textposition="outside",
                    )
                ]
            )
            fig.update_layout(height=270, margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_pv_{tid}")

        elif demo_type == "geometry":
            c1, c2 = st.columns(2)
            l_val = c1.slider("Length (l)", 1, 20, 8, key=f"igd_geo_l_{tid}")
            w_val = c2.slider("Width (w)", 1, 20, 5, key=f"igd_geo_w_{tid}")
            area = l_val * w_val
            perim = 2 * (l_val + w_val)
            st.caption(f"**Area = {area} sq units**  |  **Perimeter = {perim} units**")
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=[0, l_val, l_val, 0, 0],
                    y=[0, 0, w_val, w_val, 0],
                    fill="toself",
                    fillcolor="rgba(17, 112, 99, 0.25)",
                    line=dict(color="#117063", width=3),
                    showlegend=False,
                )
            )
            fig.add_annotation(x=l_val / 2, y=w_val / 2, text=f"<b>Area = {area}</b><br>P = {perim}", showarrow=False, font=dict(size=14, color="#117063"))
            fig.update_layout(height=chart_h, yaxis=dict(scaleanchor="x"), margin=dict(l=20, r=20, t=10, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_geo_{tid}")

        elif demo_type == "algebra":
            c1, c2 = st.columns(2)
            m = c1.slider("Slope (m)", -5.0, 5.0, 2.0, 0.5, key=f"igd_alg_m_{tid}")
            b = c2.slider("Intercept (b)", -10.0, 10.0, 1.0, 0.5, key=f"igd_alg_b_{tid}")
            st.caption(f"Equation: **y = {m:.1f}x + ({b:.1f})**")
            xs = [-8 + i * 16 / 64 for i in range(65)]
            ys = [m * x + b for x in xs]
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=f"y = {m:.1f}x + {b:.1f}", line=dict(color="#117063", width=3)))
            fig.add_hline(y=0, line_color="#94a3b8", line_width=1)
            fig.add_vline(x=0, line_color="#94a3b8", line_width=1)
            fig.update_layout(height=chart_h, margin=dict(l=20, r=20, t=10, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_alg_{tid}")

        elif demo_type == "statistics":
            c1, c2, c3, c4 = st.columns(4)
            v1 = c1.slider("Value 1", 0, 100, 60, key=f"igd_st_1_{tid}")
            v2 = c2.slider("Value 2", 0, 100, 80, key=f"igd_st_2_{tid}")
            v3 = c3.slider("Value 3", 0, 100, 70, key=f"igd_st_3_{tid}")
            v4 = c4.slider("Value 4", 0, 100, 90, key=f"igd_st_4_{tid}")
            vals = [v1, v2, v3, v4]
            mean_v = statistics.mean(vals)
            med_v = statistics.median(vals)
            st.caption(f"**Sum = {sum(vals)}**  |  **Mean (Average) = {mean_v:.1f}**  |  **Median = {med_v:.1f}**")
            fig = go.Figure(
                data=[go.Bar(x=["Item 1", "Item 2", "Item 3", "Item 4"], y=vals, marker_color="#117063", text=[str(v) for v in vals], textposition="outside")]
            )
            fig.add_hline(y=mean_v, line_dash="dash", line_color="#d97706", annotation_text=f"Mean = {mean_v:.1f}")
            fig.update_layout(height=270, yaxis=dict(range=[0, 115]), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_stat_{tid}")

        elif demo_type == "physics_motion":
            c1, c2 = st.columns(2)
            mass = c1.slider("Mass (kg)", 1.0, 20.0, 5.0, 1.0, key=f"igd_phy_m_{tid}")
            vel = c2.slider("Speed (m/s)", 0.0, 20.0, 6.0, 1.0, key=f"igd_phy_v_{tid}")
            ke = 0.5 * mass * vel * vel
            wt = mass * 9.8
            st.caption(f"**Kinetic Energy (½mv²) = {ke:.1f} J**  |  **Weight on Earth (mg) = {wt:.1f} N**")
            vs = list(range(0, 21))
            kes = [0.5 * mass * v * v for v in vs]
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=vs, y=kes, mode="lines", name="KE = ½mv²", line=dict(color="#117063", width=3)))
            fig.add_trace(go.Scatter(x=[vel], y=[ke], mode="markers", name="Current Speed", marker=dict(size=12, color="#dc2626")))
            fig.update_layout(height=270, xaxis_title="Speed (m/s)", yaxis_title="Kinetic Energy (J)", margin=dict(l=20, r=20, t=15, b=25), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_phy_{tid}")

        elif demo_type == "chemistry_ph":
            ph = st.slider("Solution pH Level (0 = Strong Acid · 7 = Neutral · 14 = Strong Base)", 0.0, 14.0, 7.0, 0.5, key=f"igd_ph_{tid}")
            kind = "Acidic (e.g., Lemon Juice / Vinegar)" if ph < 6.5 else ("Neutral (Pure Water)" if ph <= 7.5 else "Basic / Alkaline (e.g., Soap / Baking Soda)")
            st.caption(f"**pH = {ph:.1f}** → **{kind}**")
            ph_cols = ["#e53e3e","#dd6b20","#ed8936","#ecc94b","#9ae6b4","#48bb78","#38a169","#38b2ac","#4299e1","#3182ce","#5a67d8","#6b46c1","#805ad5","#553c9a","#44337a"]
            fig = go.Figure(data=[go.Bar(x=list(range(15)), y=[1] * 15, marker_color=ph_cols, showlegend=False)])
            fig.add_vline(x=ph, line_width=4, line_color="#111827", annotation_text=f"pH {ph:.1f}")
            fig.update_layout(height=200, xaxis_title="pH Scale (0 to 14)", yaxis=dict(visible=False), margin=dict(l=20, r=20, t=25, b=30), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_ph_{tid}")

        elif demo_type == "states_of_matter":
            temp = st.slider("Water Temperature (°C)", -20, 120, 25, key=f"igd_temp_{tid}")
            state_lbl = "🧊 Solid (Ice)" if temp <= 0 else ("💧 Liquid (Water)" if temp < 100 else "☁️ Gas (Steam)")
            st.caption(f"**{temp}°C** → **{state_lbl}**")
            fig = go.Figure(
                data=[
                    go.Bar(
                        x=["Temperature (°C)"],
                        y=[temp + 20],
                        base=-20,
                        marker_color="#2563eb" if temp <= 0 else ("#117063" if temp < 100 else "#dc2626"),
                        text=[f"{temp}°C ({state_lbl})"],
                        textposition="outside",
                    )
                ]
            )
            fig.add_hline(y=0, line_dash="dash", line_color="#2563eb", annotation_text="Freezing (0°C)")
            fig.add_hline(y=100, line_dash="dash", line_color="#dc2626", annotation_text="Boiling (100°C)")
            fig.update_layout(height=260, yaxis=dict(range=[-25, 135]), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_temp_{tid}")

        elif demo_type == "photosynthesis":
            c1, c2 = st.columns(2)
            sun = c1.slider("Sunlight Intensity (%)", 0, 100, 70, key=f"igd_pho_s_{tid}")
            water = c2.slider("Water & CO₂ Supply (%)", 0, 100, 70, key=f"igd_pho_w_{tid}")
            rate = min(sun, water) * 0.9 + 0.1 * ((sun + water) / 2.0)
            st.caption(f"**Estimated Oxygen & Glucose Production Rate: {rate:.0f}%**")
            xs = list(range(0, 101, 5))
            ys = [min(x, water) * 0.9 + 0.1 * ((x + water) / 2.0) for x in xs]
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name="Photosynthesis Rate", line=dict(color="#117063", width=3)))
            fig.add_trace(go.Scatter(x=[sun], y=[rate], mode="markers", name="Current Condition", marker=dict(size=12, color="#d97706")))
            fig.update_layout(height=260, xaxis_title="Sunlight Intensity (%)", yaxis_title="Oxygen & Glucose Output (%)", yaxis=dict(range=[0, 108]), margin=dict(l=20, r=20, t=15, b=25), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, key=f"igd_chart_pho_{tid}")

    return True
