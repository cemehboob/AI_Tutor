"""AI Learning Mentor Page (P1) — Supportive, evidence-based guidance."""

from __future__ import annotations

import streamlit as st

from services.i18n import t


def render_mentor_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    mentor_svc = ctx["mentor_service"]

    st.header("🌱 " + t("nav_mentor", lang))

    if not session:
        st.info(
            "اے آئی تعلیمی رہنما آپ کے محفوظ شدہ ریکارڈ اور شیڈول کی بنیاد پر مدد کرتا ہے۔ جاری رکھنے کے لیے لاگ ان کریں۔"
            if lang == "ur"
            else "The AI Learning Mentor uses your saved study schedule and recorded attempts to give supportive advice. Please log in to use it."
        )
        return

    st.caption(
        "رہنما صرف آپ کے حقیقی ریکارڈ اور شیڈول کی بنیاد پر دوستانہ مشورے دیتا ہے۔"
        if lang == "ur"
        else "Your Mentor only references your real recorded study activities and schedule—supportive, non-judgmental, and always honest."
    )

    if st.button(
        "💬 " + ("آج کی تعلیمی رہنمائی حاصل کریں" if lang == "ur" else "Get Supportive Study Check-In"),
        type="primary",
    ):
        result = mentor_svc.generate_checkin(session.user_id, language=lang, use_ai=True)
        st.success(result["guidance_text"])
        st.caption(f"Generated via: {result['provider_used']}")

        with st.expander("🔍 " + ("استعمال شدہ حقیقی ریکارڈ" if lang == "ur" else "Persisted Evidence Used")):
            st.json(result["evidence_snapshot"])

    st.subheader("📜 " + ("گزشتہ رہنمائی" if lang == "ur" else "Previous Mentor Check-Ins"))
    past = repo.list_mentor_interactions(session.user_id, limit=5)
    if not past:
        st.info(
            "ابھی تک کوئی رہنمائی ریکارڈ نہیں ہوئی۔"
            if lang == "ur"
            else "No mentor check-ins yet. Click the button above for your first check-in."
        )
    else:
        for item in past:
            st.markdown(
                f"""
                <div class="aitutor-card">
                    <small>{item['created_at'][:16]} • {item['provider_used']}</small><br/>
                    {item['guidance_text']}
                </div>
                """,
                unsafe_allow_html=True,
            )
