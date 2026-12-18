"""Mathematics Question Solver & Interactive Simulation UI component.

Displayed at the bottom of Subjects & Lessons ONLY when the selected subject is Mathematics.
"""

from __future__ import annotations

import math
from fractions import Fraction

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from config import AppSettings
from services.math_solver_service import (
    MATH_SYMBOLS,
    QUICK_EXAMPLES,
    MathSolution,
    extract_math_question_from_media,
    solve_math_question,
)


def _render_interactive_simulation(sol: MathSolution, lang: str = "en") -> None:
    """Render live interactive sliders + Plotly visualization for the solved math question."""
    st.subheader("انٹرایکٹو سیمولیشن" if lang == "ur" else "Interactive Simulation")
    st_type = sol.sim_type
    p = sol.sim_params

    if st_type == "linear_equation":
        c1, c2, c3 = st.columns(3)
        a_init = float(p.get("a", 2.0))
        b_init = float(p.get("b", 4.0))
        c_init = float(p.get("c", 12.0))
        a = c1.slider("a (slope)", min_value=-10.0, max_value=10.0, value=max(-10.0, min(10.0, a_init)), step=0.5, key="msim_lin_a")
        b = c2.slider("b (offset)", min_value=-20.0, max_value=20.0, value=max(-20.0, min(20.0, b_init)), step=0.5, key="msim_lin_b")
        c = c3.slider("c (target)", min_value=-30.0, max_value=30.0, value=max(-30.0, min(30.0, c_init)), step=0.5, key="msim_lin_c")

        x_sol = (c - b) / a if abs(a) > 1e-9 else None
        x_center = x_sol if (x_sol is not None and abs(x_sol) < 50) else 0.0
        x_min, x_max = x_center - 8.0, x_center + 8.0
        xs = [x_min + i * (x_max - x_min) / 80 for i in range(81)]
        ys = [a * x + b for x in xs]

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(x=xs, y=ys, mode="lines", name=f"y = {a:.1f}x + {b:.1f}", line=dict(color="#1f6f63", width=3))
        )
        fig.add_trace(
            go.Scatter(
                x=[x_min, x_max],
                y=[c, c],
                mode="lines",
                name=f"y = {c:.1f}",
                line=dict(color="#d97706", width=2.2, dash="dash"),
            )
        )
        if x_sol is not None:
            fig.add_trace(
                go.Scatter(
                    x=[x_sol],
                    y=[c],
                    mode="markers+text",
                    name="Solution",
                    text=[f"x = {x_sol:.2f}"],
                    textposition="top center",
                    marker=dict(color="#dc2626", size=11),
                )
            )
        fig.update_layout(height=340, margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_linear")

    elif st_type == "quadratic":
        c1, c2, c3 = st.columns(3)
        a = c1.slider("a (x² coef)", min_value=-5.0, max_value=5.0, value=max(-5.0, min(5.0, float(p.get("a", 1.0)))), step=0.5, key="msim_quad_a")
        b = c2.slider("b (x coef)", min_value=-15.0, max_value=15.0, value=max(-15.0, min(15.0, float(p.get("b", -5.0)))), step=0.5, key="msim_quad_b")
        c = c3.slider("c (constant)", min_value=-15.0, max_value=15.0, value=max(-15.0, min(15.0, float(p.get("c", 6.0)))), step=0.5, key="msim_quad_c")

        vx = -b / (2 * a) if abs(a) > 1e-9 else 0.0
        xs = [vx - 6 + i * 12 / 100 for i in range(101)]
        ys = [a * x * x + b * x + c for x in xs]

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=f"y = {a:.1f}x² + {b:.1f}x + {c:.1f}", line=dict(color="#1f6f63", width=3)))
        fig.add_hline(y=0, line_dash="dash", line_color="#d97706")
        if abs(a) > 1e-9:
            disc = b * b - 4 * a * c
            if disc >= 0:
                r1 = (-b - math.sqrt(disc)) / (2 * a)
                r2 = (-b + math.sqrt(disc)) / (2 * a)
                fig.add_trace(
                    go.Scatter(
                        x=[r1, r2],
                        y=[0, 0],
                        mode="markers+text",
                        name="Roots",
                        text=[f"x = {r1:.2f}", f"x = {r2:.2f}"],
                        textposition="top center",
                        marker=dict(color="#dc2626", size=11),
                    )
                )
        fig.update_layout(height=340, margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_quad")

    elif st_type == "linear_graph":
        c1, c2 = st.columns(2)
        m = c1.slider("m (slope)", min_value=-10.0, max_value=10.0, value=max(-10.0, min(10.0, float(p.get("m", 2.0)))), step=0.5, key="msim_gr_m")
        b = c2.slider("b (y-intercept)", min_value=-15.0, max_value=15.0, value=max(-15.0, min(15.0, float(p.get("b", 1.0)))), step=0.5, key="msim_gr_b")
        xs = [-10 + i * 20 / 80 for i in range(81)]
        ys = [m * x + b for x in xs]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=f"y = {m:.1f}x + {b:.1f}", line=dict(color="#1f6f63", width=3)))
        fig.add_trace(go.Scatter(x=[0], y=[b], mode="markers+text", name="y-intercept", text=[f"(0, {b:.1f})"], textposition="top left", marker=dict(color="#dc2626", size=10)))
        fig.add_hline(y=0, line_color="#94a3b8", line_width=1)
        fig.add_vline(x=0, line_color="#94a3b8", line_width=1)
        fig.update_layout(height=340, margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_graph")

    elif st_type == "percentage":
        c1, c2 = st.columns(2)
        pct = c1.slider("Percentage (%)", min_value=0.0, max_value=100.0, value=max(0.0, min(100.0, float(p.get("pct", 25.0)))), step=1.0, key="msim_pct_p")
        total = c2.slider("Total Value", min_value=10.0, max_value=1000.0, value=max(10.0, min(1000.0, float(p.get("total", 200.0)))), step=10.0, key="msim_pct_t")
        part = (pct / 100.0) * total
        rem = max(0.0, total - part)
        fig = go.Figure(
            data=[
                go.Bar(name=f"{pct:.0f}% = {part:.1f}", y=["Total"], x=[part], orientation="h", marker_color="#1f6f63", text=[f"{part:.1f}"], textposition="inside"),
                go.Bar(name=f"Remaining ({100 - pct:.0f}%)", y=["Total"], x=[rem], orientation="h", marker_color="#cbd5e1", text=[f"{rem:.1f}"], textposition="inside"),
            ]
        )
        fig.update_layout(barmode="stack", height=220, margin=dict(l=20, r=20, t=25, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_pct")

    elif st_type == "geometry_rect":
        c1, c2 = st.columns(2)
        length = c1.slider("Length (l)", min_value=1.0, max_value=25.0, value=max(1.0, min(25.0, float(p.get("length", 8.0)))), step=0.5, key="msim_rect_l")
        width = c2.slider("Width (w)", min_value=1.0, max_value=25.0, value=max(1.0, min(25.0, float(p.get("width", 5.0)))), step=0.5, key="msim_rect_w")
        area = length * width
        perim = 2 * (length + width)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=[0, length, length, 0, 0],
                y=[0, 0, width, width, 0],
                fill="toself",
                fillcolor="rgba(31, 111, 99, 0.28)",
                line=dict(color="#1f6f63", width=3),
                name=f"Area = {area:.1f} | Perimeter = {perim:.1f}",
            )
        )
        fig.add_annotation(x=length / 2, y=width / 2, text=f"<b>Area = {area:.1f}</b><br>Perimeter = {perim:.1f}", showarrow=False, font=dict(size=14, color="#1f6f63"))
        fig.update_layout(height=320, xaxis=dict(range=[-1, max(length, width) + 2]), yaxis=dict(range=[-1, max(length, width) + 2], scaleanchor="x"), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_rect")

    elif st_type == "geometry_triangle":
        c1, c2 = st.columns(2)
        base = c1.slider("Base (b)", min_value=1.0, max_value=20.0, value=max(1.0, min(20.0, float(p.get("base", 6.0)))), step=0.5, key="msim_tri_b")
        height = c2.slider("Height (h)", min_value=1.0, max_value=20.0, value=max(1.0, min(20.0, float(p.get("height", 4.0)))), step=0.5, key="msim_tri_h")
        area = 0.5 * base * height
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[0, base, base / 2, 0], y=[0, 0, height, 0], fill="toself", fillcolor="rgba(31, 111, 99, 0.28)", line=dict(color="#1f6f63", width=3), name=f"Area = {area:.1f}"))
        fig.add_trace(go.Scatter(x=[base / 2, base / 2], y=[0, height], mode="lines", line=dict(color="#d97706", dash="dash"), name=f"Height = {height:.1f}"))
        fig.add_annotation(x=base / 2, y=height / 3, text=f"<b>Area = {area:.1f}</b>", showarrow=False, font=dict(size=14, color="#1f6f63"))
        fig.update_layout(height=320, yaxis=dict(scaleanchor="x"), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_tri")

    elif st_type == "geometry_circle":
        r = st.slider("Radius (r)", min_value=1.0, max_value=15.0, value=max(1.0, min(15.0, float(p.get("radius", 5.0)))), step=0.5, key="msim_circ_r")
        thetas = [2 * math.pi * i / 100 for i in range(101)]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[r * math.cos(t) for t in thetas], y=[r * math.sin(t) for t in thetas], fill="toself", fillcolor="rgba(31, 111, 99, 0.25)", line=dict(color="#1f6f63", width=3), name=f"r = {r:.1f}"))
        fig.add_trace(go.Scatter(x=[0, r], y=[0, 0], mode="lines+markers", line=dict(color="#dc2626", width=2.5), name="Radius"))
        fig.add_annotation(x=0, y=r * 0.28, text=f"<b>Area = {math.pi * r * r:.2f}</b><br>C = {2 * math.pi * r:.2f}", showarrow=False)
        fig.update_layout(height=320, yaxis=dict(scaleanchor="x"), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_circ")

    elif st_type == "fraction":
        c1, c2 = st.columns(2)
        n1 = c1.slider("First Numerator", 1, 12, min(12, max(1, int(p.get("n1", 1)))), key="msim_fr_n1")
        d1 = c1.slider("First Denominator", 1, 12, min(12, max(1, int(p.get("d1", 2)))), key="msim_fr_d1")
        n2 = c2.slider("Second Numerator", 1, 12, min(12, max(1, int(p.get("n2", 1)))), key="msim_fr_n2")
        d2 = c2.slider("Second Denominator", 1, 12, min(12, max(1, int(p.get("d2", 4)))), key="msim_fr_d2")
        op = p.get("op", "+")
        f1, f2 = Fraction(n1, d1), Fraction(n2, d2)
        res = f1 + f2 if op == "+" else (f1 - f2 if op == "-" else (f1 * f2 if op in ("*", "×") else f1 / f2))
        fig = go.Figure(
            data=[
                go.Bar(x=[f"{n1}/{d1}", f"{n2}/{d2}", f"Result ({res})"], y=[float(f1), float(f2), float(res)], marker_color=["#3b82f6", "#d97706", "#1f6f63"], text=[f"{float(f1):.3f}", f"{float(f2):.3f}", f"{float(res):.3f}"], textposition="outside")
            ]
        )
        fig.update_layout(height=300, margin=dict(l=20, r=20, t=25, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_frac")

    elif st_type == "trig":
        deg = st.slider("Angle θ (degrees)", min_value=0, max_value=360, value=int(round(float(p.get("deg", 30)))) % 361, step=5, key="msim_trig_deg")
        rad = math.radians(deg)
        cx, cy = math.cos(rad), math.sin(rad)
        thetas = [2 * math.pi * i / 120 for i in range(121)]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[math.cos(t) for t in thetas], y=[math.sin(t) for t in thetas], mode="lines", name="Unit Circle", line=dict(color="#94a3b8", width=2)))
        fig.add_trace(go.Scatter(x=[0, cx], y=[0, cy], mode="lines+markers", name=f"θ = {deg}°", line=dict(color="#1f6f63", width=3), marker=dict(size=9, color="#dc2626")))
        fig.add_trace(go.Scatter(x=[cx, cx], y=[0, cy], mode="lines", name=f"sin({deg}°) = {cy:.3f}", line=dict(color="#d97706", width=3)))
        fig.add_trace(go.Scatter(x=[0, cx], y=[0, 0], mode="lines", name=f"cos({deg}°) = {cx:.3f}", line=dict(color="#2563eb", width=3)))
        fig.update_layout(height=340, xaxis=dict(range=[-1.35, 1.35]), yaxis=dict(range=[-1.35, 1.35], scaleanchor="x"), margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_trig")

    elif st_type == "arithmetic":
        c1, c2 = st.columns(2)
        n1 = c1.slider("First Number", min_value=-50.0, max_value=100.0, value=max(-50.0, min(100.0, float(p.get("n1", 8.0)))), step=1.0, key="msim_ar_n1")
        n2 = c2.slider("Second Number", min_value=-50.0, max_value=100.0, value=max(-50.0, min(100.0, float(p.get("n2", 5.0)))), step=1.0, key="msim_ar_n2")
        op = p.get("op", "+")
        res = n1 + n2 if op == "+" else (n1 - n2 if op == "-" else (n1 * n2 if op in ("*", "×") else (n1 / n2 if abs(n2) > 1e-9 else 0.0)))
        fig = go.Figure(
            data=[
                go.Bar(x=["First", "Second", f"Result ({op})"], y=[n1, n2, res], marker_color=["#3b82f6", "#d97706", "#1f6f63"], text=[f"{n1:.1f}", f"{n2:.1f}", f"{res:.2f}"], textposition="outside")
            ]
        )
        fig.update_layout(height=290, margin=dict(l=20, r=20, t=25, b=20), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True, key="msim_chart_arith")


def render_math_solver_frame(settings: AppSettings, lang: str = "en") -> None:
    """Render the complete Mathematics Question Solver & Interactive Simulation frame."""
    is_ur = lang == "ur"

    # Anchor for smooth scrolling when user clicks "Mathematics Question Solver" under Subject
    st.markdown('<div id="math-question-solver-anchor"></div>', unsafe_allow_html=True)
    if st.session_state.pop("scroll_to_math_solver", False):
        components.html(
            """
            <script>
                try {
                    const anchor = window.parent.document.getElementById("math-question-solver-anchor");
                    if (anchor) {
                        anchor.scrollIntoView({ behavior: "smooth", block: "start" });
                    }
                } catch (e) {}
            </script>
            """,
            height=0,
        )

    if "math_solver_mode" not in st.session_state:
        st.session_state["math_solver_mode"] = "manual"
    if "math_solver_input" not in st.session_state:
        st.session_state["math_solver_input"] = "Solve 2x + 4 = 12"

    # Apply any pending symbol append or example click BEFORE instantiating the text_area widget
    pending_text = st.session_state.pop("math_solver_pending_text", None)
    if pending_text is not None:
        st.session_state["math_solver_input"] = pending_text

    with st.container(border=True):
        st.markdown(
            '<div style="font-size:0.78rem;font-weight:700;letter-spacing:0.04em;color:#c05621;margin-bottom:0.2rem;">'
            "🧮 "
            + (
                "اضافی ریاضی کی سہولت (اسباق سے الگ)"
                if is_ur
                else "ADDITIONAL MATHEMATICS CAPABILITY (INDEPENDENT OF LESSONS)"
            )
            + "</div>",
            unsafe_allow_html=True,
        )
        st.subheader(
            "ریاضی کے سوالات حل کرنے والا اور انٹرایکٹو سیمولیشن"
            if is_ur
            else "Mathematics Question Solver & Interactive Simulation"
        )
        st.caption(
            "کوئی بھی ریاضی کا سوال لکھیں، اپ لوڈ کریں یا اسکین کریں ← درستگی کی تصدیق ← مرحلہ وار حل ← انٹرایکٹو سیمولیشن۔"
            if is_ur
            else "Enter, upload, or scan any math question → independently validate accuracy → view step-by-step solution → explore an interactive simulation."
        )

        # 3 Input Mode Buttons
        m1, m2, m3 = st.columns(3)
        mode = st.session_state["math_solver_mode"]
        if m1.button(
            "⌨️ " + ("سوال خود لکھیں" if is_ur else "Enter Question Manually"),
            type="primary" if mode == "manual" else "secondary",
            use_container_width=True,
            key="msolver_mode_manual",
        ):
            st.session_state["math_solver_mode"] = "manual"
            st.rerun()
        if m2.button(
            "📄 " + ("سوال اپ لوڈ کریں (PDF / Image)" if is_ur else "Upload Question (PDF / Image)"),
            type="primary" if mode == "upload" else "secondary",
            use_container_width=True,
            key="msolver_mode_upload",
        ):
            st.session_state["math_solver_mode"] = "upload"
            st.rerun()
        if m3.button(
            "📷 " + ("کیمرہ سے اسکین کریں" if is_ur else "Scan Question Using Camera"),
            type="primary" if mode == "camera" else "secondary",
            use_container_width=True,
            key="msolver_mode_camera",
        ):
            st.session_state["math_solver_mode"] = "camera"
            st.rerun()

        # Upload or Camera extraction panels
        if mode == "upload":
            uploaded = st.file_uploader(
                "تصویر یا پی ڈی ایف اپ لوڈ کریں" if is_ur else "Upload a math question image or PDF",
                type=["png", "jpg", "jpeg", "webp", "pdf"],
                key="msolver_file_upload",
            )
            if uploaded is not None:
                if st.button("🔍 " + ("فائل سے سوال نکالیں" if is_ur else "Extract Question from File"), type="primary", key="msolver_extract_file"):
                    with st.spinner("Reading math question..." if not is_ur else "سوال پڑھا جا رہا ہے..."):
                        extracted, err = extract_math_question_from_media(
                            uploaded.getvalue(),
                            uploaded.type or "image/png",
                            settings=settings,
                        )
                    if err:
                        st.warning(err)
                    elif extracted:
                        st.session_state["math_solver_pending_text"] = extracted
                        st.session_state["math_solver_last_solution"] = solve_math_question(extracted)
                        st.toast("Question extracted!" if not is_ur else "سوال نکال لیا گیا!")
                        st.rerun()

        elif mode == "camera":
            cam_photo = st.camera_input(
                "کیمرہ سے ریاضی کے سوال کی تصویر لیں" if is_ur else "Take a clear photo of the math question",
                key="msolver_cam_input",
            )
            if cam_photo is not None:
                if st.button("🔍 " + ("تصویر سے سوال نکالیں" if is_ur else "Extract Question from Photo"), type="primary", key="msolver_extract_cam"):
                    with st.spinner("Scanning photo..." if not is_ur else "تصویر اسکین ہو رہی ہے..."):
                        extracted, err = extract_math_question_from_media(
                            cam_photo.getvalue(),
                            "image/jpeg",
                            settings=settings,
                        )
                    if err:
                        st.warning(err)
                    elif extracted:
                        st.session_state["math_solver_pending_text"] = extracted
                        st.session_state["math_solver_last_solution"] = solve_math_question(extracted)
                        st.toast("Question scanned!" if not is_ur else "سوال اسکین ہو گیا!")
                        st.rerun()

        # Math Symbol Keypad + Editable Question Box (always accessible so user can edit manual or scanned text)
        st.markdown(
            f"**{'ریاضی کا سوال لکھیں یا پیسٹ کریں' if is_ur else 'Enter or Paste Mathematical Question'}**"
        )
        sym_cols = st.columns(len(MATH_SYMBOLS))
        for idx, sym in enumerate(MATH_SYMBOLS):
            if sym_cols[idx].button(sym, key=f"msolver_sym_{idx}", use_container_width=True):
                st.session_state["math_solver_pending_text"] = st.session_state["math_solver_input"] + sym
                st.rerun()

        question_text = st.text_area(
            "Math Question",
            label_visibility="collapsed",
            height=90,
            key="math_solver_input",
        )

        # Quick Examples (2 rows x 4 columns)
        st.caption("فوری مثالیں:" if is_ur else "Quick Examples:")
        for row_start in (0, 4):
            q_cols = st.columns(4)
            for offset in range(4):
                ex_label, ex_full = QUICK_EXAMPLES[row_start + offset]
                if q_cols[offset].button(ex_label, key=f"msolver_ex_{row_start + offset}", use_container_width=True):
                    st.session_state["math_solver_pending_text"] = ex_full
                    st.session_state["math_solver_last_solution"] = solve_math_question(ex_full)
                    st.rerun()

        # Validate & Solve button + instant native Back to Top button directly underneath (aligned right)
        _, btn_col = st.columns([2.4, 1.2])
        solve_clicked = btn_col.button(
            "✨ " + ("سوال کی تصدیق اور حل کریں" if is_ur else "Validate & Solve Question"),
            type="primary",
            use_container_width=True,
            key="msolver_solve_btn",
        )
        top_lbl = "⬆️ " + ("اوپر جائیں" if is_ur else "Back to Top")
        btn_col.markdown(
            f'<a href="#aitutor-page-top-anchor" target="_self" '
            f'style="display:flex;align-items:center;justify-content:center;width:100%;min-height:2.5rem;'
            f'padding:0.35rem 0.75rem;border-radius:10px;border:1px solid var(--border-soft,#DCE5E1);'
            f'background:var(--surface,#FFFFFF);color:var(--text-main,#24343B);font-weight:600;'
            f'font-size:0.92rem;text-decoration:none;box-sizing:border-box;">{top_lbl}</a>',
            unsafe_allow_html=True,
        )

        if solve_clicked or "math_solver_last_solution" not in st.session_state:
            st.session_state["math_solver_last_solution"] = solve_math_question(question_text)

        sol: MathSolution = st.session_state["math_solver_last_solution"]
        st.divider()

        if not sol.is_valid:
            st.error(sol.error_message)
            return

        # Verified Answer Banner
        st.success(f"**{'تصدیق شدہ جواب:' if is_ur else 'Verified Answer:'}** `{sol.verified_answer}`")
        st.caption(sol.validation_check)

        # Step-by-Step Solution
        st.markdown(f"**{'مرحلہ وار حل:' if is_ur else 'Step-by-Step Solution:'}**")
        for i, step in enumerate(sol.steps, start=1):
            st.markdown(f"{i}. {step}")

        # Interactive Simulation
        if sol.sim_type != "none":
            _render_interactive_simulation(sol, lang=lang)

        # Bottom instant native Back to Top button below the solution & simulation
        _, btm_col = st.columns([2.4, 1.2])
        btm_col.markdown(
            f'<a href="#aitutor-page-top-anchor" target="_self" '
            f'style="display:flex;align-items:center;justify-content:center;width:100%;min-height:2.5rem;'
            f'padding:0.35rem 0.75rem;border-radius:10px;border:1px solid var(--border-soft,#DCE5E1);'
            f'background:var(--surface,#FFFFFF);color:var(--text-main,#24343B);font-weight:600;'
            f'font-size:0.92rem;text-decoration:none;box-sizing:border-box;">{top_lbl}</a>',
            unsafe_allow_html=True,
        )
