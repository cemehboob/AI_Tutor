"""Welcome, Language Selection, Guest Mode, Login, Signup, and Password Reset."""

from __future__ import annotations

import streamlit as st

from database.repository import RepositoryError
from services.effort_service import resolve_login_landing_target
from services.i18n import t


def render_password_reset_complete(ctx: dict) -> None:
    """Dedicated Set New Password screen when a learner arrives via email recovery link."""
    lang = st.session_state["lang"]
    repo = ctx["repo"]

    auth_code = st.session_state.get("recovery_code")
    token_hash = st.session_state.get("recovery_token_hash")

    icon_uri = ctx.get("icon_uri", "")
    icon_html = (
        f'<img src="{icon_uri}" width="50" height="50" style="border-radius:12px;" alt="AI Tutor" />'
        if icon_uri
        else "🔐"
    )
    st.markdown(
        f"""
        <div class="aitutor-hero" style="display:flex;align-items:center;gap:14px;">
            {icon_html}
            <div>
                <h1>{"نیا پاس ورڈ مقرر کریں" if lang == "ur" else "Set Your New Password"}</h1>
                <p>{"اپنے اکاؤنٹ کے لیے نیا اور محفوظ پاس ورڈ درج کریں۔" if lang == "ur" else "Enter a strong new password for your AI Tutor account."}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("complete_password_reset_form"):
        new_pwd = st.text_input(
            "نیا پاس ورڈ (کم از کم 8 حروف)" if lang == "ur" else "New Password (min 8 characters)",
            type="password",
            key="reset_new_pwd",
        )
        confirm_pwd = st.text_input(
            "نئے پاس ورڈ کی تصدیق کریں" if lang == "ur" else "Confirm New Password",
            type="password",
            key="reset_confirm_pwd",
        )
        submitted = st.form_submit_button(
            "پاس ورڈ تبدیل کریں" if lang == "ur" else "Update Password",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if len(new_pwd) < 8:
            st.error("Password must be at least 8 characters long." if lang == "en" else "پاس ورڈ کم از کم 8 حروف کا ہونا چاہیے۔")
        elif new_pwd != confirm_pwd:
            st.error("Passwords do not match." if lang == "en" else "دونوں پاس ورڈ ایک جیسے نہیں ہیں۔")
        else:
            try:
                msg = repo.complete_password_reset(
                    new_password=new_pwd,
                    auth_code=auth_code,
                    token_hash=token_hash,
                )
                st.session_state.pop("recovery_code", None)
                st.session_state.pop("recovery_token_hash", None)
                st.query_params.clear()
                st.session_state["password_reset_success_msg"] = msg
                st.session_state["current_page"] = "welcome"
                st.rerun()
            except RepositoryError as exc:
                st.error(str(exc))

    if st.button("← " + ("لاگ ان پر واپس جائیں" if lang == "ur" else "Back to Log In")):
        st.session_state.pop("recovery_code", None)
        st.session_state.pop("recovery_token_hash", None)
        st.query_params.clear()
        st.session_state["current_page"] = "welcome"
        st.rerun()


def render_welcome_auth(ctx: dict) -> None:
    lang = st.session_state["lang"]
    repo = ctx["repo"]

    reset_ok = st.session_state.pop("password_reset_success_msg", None)
    if reset_ok:
        st.success(reset_ok)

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
                        if not session.onboarding_completed:
                            st.session_state["current_page"] = "onboarding"
                        else:
                            target = resolve_login_landing_target(repo, ctx["curriculum"], session.user_id)
                            st.session_state["current_page"] = target["page"]
                            if target.get("subject_id"):
                                st.session_state["selected_subject_id"] = target["subject_id"]
                            if target.get("topic_id"):
                                st.session_state["selected_topic_id"] = target["topic_id"]
                            if target["reason"] == "bookmark":
                                st.session_state["resumed_bookmark"] = target.get("bookmark_meta", {})
                            elif target["reason"] == "pending_plan":
                                st.session_state["active_plan_activity_id"] = target.get("activity_id")
                                st.session_state["auto_resume_plan_msg"] = (
                                    "📌 آپ کے تعلیمی منصوبے کا سب سے پہلا باقی سبق خودکار طور پر کھول دیا گیا ہے۔"
                                    if session.preferred_language == "ur"
                                    else "📌 Automatically opened your top pending lesson from your Learning Plan!"
                                )
                        st.rerun()
                    except RepositoryError as exc:
                        msg_str = str(exc)
                        if msg_str.startswith("User created successfully"):
                            st.success(msg_str)
                        else:
                            st.error(msg_str)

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
                        msg_str = str(exc)
                        if msg_str.startswith("User created successfully"):
                            st.success(msg_str)
                        else:
                            st.error(msg_str)

        with tab_reset:
            with st.form("reset_form"):
                reset_email = st.text_input("رجسٹرڈ ای میل" if lang == "ur" else "Registered Email", key="reset_email")
                submitted = st.form_submit_button(
                    "ری سیٹ درخواست بھیجیں" if lang == "ur" else "Send Reset Instructions",
                    use_container_width=True,
                )
                if submitted:
                    try:
                        msg = repo.request_password_reset(reset_email)
                        st.info(msg)
                    except RepositoryError as exc:
                        msg_str = str(exc)
                        if msg_str.startswith("User created successfully"):
                            st.success(msg_str)
                        else:
                            st.error(msg_str)
