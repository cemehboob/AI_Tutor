"""Welcome, Language Selection, Guest Mode, Login, Signup, and Password Reset."""

from __future__ import annotations

import streamlit as st

from database.repository import RepositoryError
from services.i18n import t


def render_welcome_auth(ctx: dict) -> None:
    lang = st.session_state["lang"]
    repo = ctx["repo"]

    icon_uri = ctx.get("icon_uri", "")
    icon_html = (
        f'<img src="{icon_uri}" width="54" height="54" style="border-radius:12px;" alt="AI Tutor" />'
        if icon_uri
        else "🎓"
    )
    st.markdown(
        f"""
        <div class="aitutor-hero" style="display:flex;align-items:center;gap:16px;">
            {icon_html}
            <div>
                <h1>{t('app_title', lang)}</h1>
                <p>{t('app_tagline', lang)}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_intro, col_auth = st.columns([1.15, 1.0], gap="large")

    with col_intro:
        if lang == "ur":
            st.subheader("اپنی رفتار سے بنیادی مضامین سیکھیں")
            st.write(
                "اے آئی ٹیوٹر پاکستان کے طلبہ کے لیے ایک مفت، دو لسانی (انگریزی اور اردو) خود تعلیمی پلیٹ فارم ہے "
                "جو آپ کو ریاضی، انگریزی اور اردو کے اسباق، تشخیصی جائزے، ذاتی تعلیمی منصوبے اور "
                "علم و مہارتوں کے نقشے کے ذریعے آگے بڑھنے میں مدد دیتا ہے۔"
            )
            st.markdown(
                "- **دو تعلیمی طریقے:** طالب علم کی رہنمائی (Student-Led) اور اے آئی کی رہنمائی (AI-Led)\n"
                "- **مفت اور محفوظ:** کوئی لازمی فیس نہیں؛ مفت اے آئی کوٹہ ختم ہونے پر بھی تمام اسباق اور کوئز کام کرتے رہتے ہیں۔\n"
                "- **حقیقی پیشرفت:** آپ کا ہر جائزہ اور مہارت حقیقی ریکارڈ پر مبنی ہے۔"
            )
        else:
            st.subheader("Learn foundational subjects at your own pace")
            st.write(
                "AI Tutor is a free, bilingual (English & Urdu) self-learning platform designed for "
                "out-of-school and underserved learners in Pakistan. Build real mastery in Mathematics, "
                "English, and Urdu through diagnostic assessments, personalized plans, interactive quizzes, "
                "and curriculum-grounded AI guidance."
            )
            st.markdown(
                "- **Two Learning Modes:** Switch freely between **Student-Led** and **AI-Led** learning without losing history.\n"
                "- **Zero-Cost First:** All lessons, deterministic quizzes, and progress charts work even when free AI quotas are exhausted.\n"
                "- **Evidence-Based Progress:** Every mastery badge and chart comes from your real recorded work."
            )

        st.markdown(f'<div class="privacy-box">🔒 {t("privacy_notice", lang)}</div>', unsafe_allow_html=True)

        if st.button(f"👀 {t('guest_mode', lang)}", use_container_width=True, key="btn_enter_guest"):
            st.session_state["auth_session"] = None
            st.session_state["is_guest"] = True
            st.session_state["current_page"] = "subjects"
            st.rerun()

    with col_auth:
        tab_login, tab_signup, tab_reset = st.tabs(
            [
                t("login", lang),
                t("signup", lang),
                "پاس ورڈ ری سیٹ" if lang == "ur" else "Reset Password",
            ]
        )

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("ای میل" if lang == "ur" else "Email", key="login_email")
                password = st.text_input("پاس ورڈ" if lang == "ur" else "Password", type="password", key="login_pwd")
                submitted = st.form_submit_button(t("login", lang), type="primary", use_container_width=True)
                if submitted:
                    try:
                        session = repo.login(email, password)
                        st.session_state["auth_session"] = session
                        st.session_state["is_guest"] = False
                        st.session_state["lang"] = session.preferred_language
                        st.session_state["current_page"] = (
                            "dashboard" if session.onboarding_completed else "onboarding"
                        )
                        st.rerun()
                    except RepositoryError as exc:
                        st.error(str(exc))

        with tab_signup:
            with st.form("signup_form"):
                display_name = st.text_input("آپ کا نام" if lang == "ur" else "Your Name", key="signup_name")
                email = st.text_input("ای میل" if lang == "ur" else "Email", key="signup_email")
                password = st.text_input(
                    "پاس ورڈ (کم از کم 8 حروف)" if lang == "ur" else "Password (min 8 characters)",
                    type="password",
                    key="signup_pwd",
                )
                submitted = st.form_submit_button(t("signup", lang), type="primary", use_container_width=True)
                if submitted:
                    try:
                        session = repo.signup(email, password, display_name, preferred_language=lang)
                        st.session_state["auth_session"] = session
                        st.session_state["is_guest"] = False
                        st.session_state["current_page"] = "onboarding"
                        st.rerun()
                    except RepositoryError as exc:
                        st.error(str(exc))

        with tab_reset:
            with st.form("reset_form"):
                reset_email = st.text_input("رجسٹرڈ ای میل" if lang == "ur" else "Registered Email", key="reset_email")
                submitted = st.form_submit_button(
                    "ری سیٹ درخواست بھیجیں" if lang == "ur" else "Send Reset Instructions",
                    use_container_width=True,
                )
                if submitted:
                    msg = repo.request_password_reset(reset_email)
                    st.info(msg)
