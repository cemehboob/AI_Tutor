"""Streamlit UI component for the Bilingual Educational Simulation Studio."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from services.i18n import pick_lang, subject_content_lang
from services.simulation_service import (
    SIMULATION_STYLES,
    VISUAL_MODES,
    build_simulation_html,
    build_simulation_spec,
    recommend_style_for_topic,
)


def render_simulation_studio(
    topic: dict,
    subject: dict,
    ui_lang: str = "en",
) -> None:
    """Render the interactive Educational Simulation Studio for the selected lesson topic."""
    tid = topic["id"]
    sid = subject["id"]
    default_sim_lang = subject_content_lang(sid, ui_lang)
    is_ur_ui = ui_lang == "ur"

    show_key = "sim_studio_visible"
    if show_key not in st.session_state:
        st.session_state[show_key] = True

    h1, h2 = st.columns([3.2, 1.0])
    with h1:
        st.subheader(
            "🎞️ " + ("تعلیمی سیمولیشن اسٹوڈیو" if is_ur_ui else "Educational Simulation Studio")
        )
    with h2:
        if st.session_state[show_key]:
            if st.button("👁️ " + ("اسٹوڈیو چھپائیں" if is_ur_ui else "Hide Studio"), key="btn_hide_sim_studio", use_container_width=True):
                st.session_state[show_key] = False
                st.rerun()
        else:
            if st.button("🎞️ " + ("اسٹوڈیو کھولیں" if is_ur_ui else "Open Studio"), key="btn_show_sim_studio", type="primary", use_container_width=True):
                st.session_state[show_key] = True
                st.rerun()

    if not st.session_state[show_key]:
        return

    subj_display = pick_lang(subject, "name", default_sim_lang)
    topic_display = pick_lang(topic, "title", default_sim_lang)
    st.caption(
        f"آپ کے سبق سے تیار کردہ انٹرایکٹو متحرک مظاہرہ ({subj_display} · {topic_display})"
        if is_ur_ui
        else f"Interactive animated demonstration generated from your saved lesson ({subj_display} · {topic_display})"
    )

    rec_style = recommend_style_for_topic(sid, topic)
    mode_key = f"sim_mode_{tid}"
    if mode_key not in st.session_state:
        st.session_state[mode_key] = "2.5D"

    # Controls container
    with st.container(border=True):
        c_mode, c_style, c_lang = st.columns([1.2, 1.5, 1.3])

        with c_mode:
            st.caption("بصری موڈ" if is_ur_ui else "Visual Mode")
            m_cols = st.columns(3)
            for idx, m in enumerate(VISUAL_MODES):
                is_active = st.session_state[mode_key] == m
                if m_cols[idx].button(
                    m,
                    key=f"sim_mode_btn_{tid}_{m}",
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    st.session_state[mode_key] = m
                    st.rerun()

        with c_style:
            style_keys = list(SIMULATION_STYLES.keys())
            default_style_idx = style_keys.index(rec_style) if rec_style in style_keys else 0
            selected_style = st.selectbox(
                "سیمولیشن کا انداز" if is_ur_ui else "Simulation Style",
                options=style_keys,
                index=default_style_idx,
                format_func=lambda k: (
                    f"{SIMULATION_STYLES[k]['ur' if is_ur_ui else 'en']}"
                    + (" ★" if k == rec_style else "")
                ),
                key=f"sim_style_sel_{tid}",
            )

        with c_lang:
            lang_options = ["en", "ur"]
            selected_sim_lang = st.selectbox(
                "سیمولیشن کی زبان" if is_ur_ui else "Simulation Language",
                options=lang_options,
                index=1 if default_sim_lang == "ur" else 0,
                format_func=lambda lc: "English (English)" if lc == "en" else "اردو (Urdu)",
                key=f"sim_lang_sel_{tid}",
            )

        o1, o2, o3 = st.columns([1.2, 1.2, 1.4])
        with o1:
            narration_on = st.checkbox(
                "آواز کی وضاحت (Browser TTS)" if is_ur_ui else "Voice Narration (Browser TTS)",
                value=True,
                key=f"sim_narr_{tid}",
            )
        with o2:
            subtitles_on = st.checkbox(
                "ہم وقت ساز ذیلی عنوانات" if is_ur_ui else "Synchronized Subtitles",
                value=True,
                key=f"sim_subs_{tid}",
            )
        with o3:
            gen_clicked = st.button(
                "✨ " + ("سیمولیشن تیار کریں" if is_ur_ui else "Generate Simulation"),
                type="primary",
                use_container_width=True,
                key=f"sim_gen_btn_{tid}",
            )

    # Saved simulations history per topic in session state
    saved_map: dict[str, list[dict]] = st.session_state.setdefault("saved_simulations_by_topic", {})
    topic_saved = saved_map.setdefault(tid, [])
    active_idx_key = f"sim_active_idx_{tid}"

    current_cfg = {
        "visual_mode": st.session_state[mode_key],
        "style": selected_style,
        "language": selected_sim_lang,
        "narration": narration_on,
        "subtitles": subtitles_on,
    }

    if not topic_saved or gen_clicked:
        # Avoid duplicate identical entry right on top
        if not topic_saved or topic_saved[-1] != current_cfg:
            topic_saved.append(current_cfg)
            if len(topic_saved) > 6:
                topic_saved[:] = topic_saved[-6:]
        st.session_state[active_idx_key] = len(topic_saved) - 1

    active_idx = min(st.session_state.get(active_idx_key, len(topic_saved) - 1), len(topic_saved) - 1)
    active_cfg = topic_saved[active_idx]

    # Saved Simulations pills row
    if topic_saved:
        pill_cols = st.columns([1.1] + [1.15] * len(topic_saved))
        pill_cols[0].markdown(
            f"**{'محفوظ شدہ:' if is_ur_ui else 'Saved Simulations:'}**"
        )
        for i, cfg in enumerate(topic_saved):
            short = SIMULATION_STYLES[cfg["style"]]["short"]
            lbl = f"#{i + 1} · {cfg['visual_mode']} · {cfg['language'].upper()} · {short}"
            if pill_cols[i + 1].button(
                lbl,
                key=f"sim_saved_pill_{tid}_{i}",
                type="primary" if i == active_idx else "secondary",
                use_container_width=True,
            ):
                st.session_state[active_idx_key] = i
                st.rerun()

    # Build & render HTML5 simulation
    spec = build_simulation_spec(
        topic=topic,
        subject=subject,
        style=active_cfg["style"],
        visual_mode=active_cfg["visual_mode"],
        language=active_cfg["language"],
        narration_enabled=active_cfg["narration"],
        subtitles_enabled=active_cfg["subtitles"],
    )
    sim_html = build_simulation_html(spec)
    components.html(sim_html, height=645, scrolling=False)

    # Download Offline Simulation (HTML)
    st.download_button(
        label="⬇ " + ("آف لائن سیمولیشن ڈاؤن لوڈ کریں (HTML)" if is_ur_ui else "Download Offline Simulation (HTML)"),
        data=sim_html.encode("utf-8"),
        file_name=f"ai_tutor_sim_{tid}_{active_cfg['language']}_{active_cfg['style']}.html",
        mime="text/html",
        key=f"sim_dl_btn_{tid}_{active_idx}",
    )
