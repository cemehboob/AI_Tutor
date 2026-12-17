"""AI Tutor — Main Streamlit Application Entry Point."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from ai_providers.gemini_adapter import GeminiAdapter
from ai_providers.groq_adapter import GroqAdapter
from ai_providers.provider_manager import AIProviderManager, QuotaPolicy
from config import load_settings
from database.repository import get_repository
from pages.admin_panel import render_admin_panel
from pages.assessments_page import render_assessments_page
from pages.dashboard import render_dashboard
from pages.diagnostic_and_plan import render_diagnostic_and_plan
from pages.mentor_page import render_mentor_page
from pages.onboarding import render_onboarding
from pages.progress_and_map import render_progress_and_map
from pages.subjects_lessons import render_subjects_lessons
from pages.tutor_page import render_tutor_page
from pages.welcome_auth import render_welcome_auth
from services.ai_orchestrator import AIOrchestrator
from services.curriculum_service import CurriculumService
from services.i18n import t
from services.mastery_service import MasteryService
from services.mentor_service import MentorService
from services.plan_service import LearningPlanService
from services.progress_service import ProgressService
from services.rag_service import CurriculumRAGService

ROOT_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title="AI Tutor — Bilingual Learning Platform",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_styles(lang: str) -> None:
    css = (ROOT_DIR / "styles" / "main.css").read_text(encoding="utf-8")
    if lang == "ur":
        css += "\n" + (ROOT_DIR / "styles" / "rtl.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def _init_session_state() -> None:
    defaults = {
        "lang": "en",
        "auth_session": None,
        "is_guest": False,
        "current_page": "welcome",
        "selected_subject_id": "math",
        "selected_topic_id": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _build_services() -> dict:
    """Build per-request/per-session services (never globally caching authenticated clients)."""
    settings = load_settings()
    repo = get_repository(settings)
    curriculum = CurriculumService(repo=repo)
    rag = CurriculumRAGService(curriculum)
    mastery_svc = MasteryService(repo=repo, curriculum_service=curriculum)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curriculum)
    progress_svc = ProgressService(repo=repo, curriculum_service=curriculum)

    adapters = {
        "groq": GroqAdapter(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            timeout_seconds=settings.ai_request_timeout_seconds,
        ),
        "gemini": GeminiAdapter(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.ai_request_timeout_seconds,
        ),
    }
    provider_manager = AIProviderManager(
        adapters=adapters,
        priority=settings.ai_provider_priority,
        quota_policy=QuotaPolicy(
            max_requests_per_user_per_day=settings.ai_max_requests_per_user_per_day,
            max_requests_per_user_per_minute=settings.ai_max_requests_per_user_per_minute,
            max_tokens_per_request=settings.ai_max_tokens_per_request,
            allow_paid_fallback=False,
        ),
        usage_logger=repo.log_ai_usage,
        usage_counter=repo.count_ai_usage_since,
    )
    orchestrator = AIOrchestrator(provider_manager=provider_manager, rag_service=rag)
    mentor_svc = MentorService(repo=repo, curriculum_service=curriculum, provider_manager=provider_manager)

    return {
        "settings": settings,
        "repo": repo,
        "curriculum": curriculum,
        "rag": rag,
        "mastery_service": mastery_svc,
        "plan_service": plan_svc,
        "progress_service": progress_svc,
        "provider_manager": provider_manager,
        "ai_orchestrator": orchestrator,
        "mentor_service": mentor_svc,
    }


def _render_sidebar(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    is_guest = st.session_state.get("is_guest", False)

    with st.sidebar:
        st.title(f"🎓 {t('app_title', lang)}")

        # Language Selector (English / Urdu RTL)
        selected_lang = st.radio(
            "Language / زبان",
            options=["en", "ur"],
            format_func=lambda x: "English" if x == "en" else "اردو (RTL)",
            index=0 if lang == "en" else 1,
            horizontal=True,
            key="sidebar_lang_radio",
        )
        if selected_lang != lang:
            st.session_state["lang"] = selected_lang
            st.rerun()

        st.divider()

        if session:
            role_badge = "🛡️ Admin" if session.role == "admin" else "🎒 Student"
            st.markdown(f"**{session.display_name}**  \n`{role_badge}`")
        elif is_guest:
            st.markdown("👀 **Guest Mode**")

        nav_items: list[tuple[str, str]] = []
        if not session and not is_guest:
            nav_items = [("welcome", "🏠 " + t("nav_welcome", lang))]
        elif is_guest:
            nav_items = [
                ("subjects", "📚 " + t("nav_subjects", lang)),
                ("assessments", "📝 " + t("nav_assessments", lang)),
                ("tutor", "🤖 " + t("nav_tutor", lang)),
                ("progress_map", "🗺️ " + t("nav_knowledge_map", lang)),
                ("welcome", "🔑 " + t("login", lang) + " / " + t("signup", lang)),
            ]
        else:
            nav_items = [
                ("dashboard", "🏠 " + t("nav_dashboard", lang)),
                ("onboarding", "👤 " + t("nav_onboarding", lang)),
                ("diagnostic", "🧭 " + t("nav_diagnostic", lang)),
                ("subjects", "📚 " + t("nav_subjects", lang)),
                ("assessments", "📝 " + t("nav_assessments", lang)),
                ("tutor", "🤖 " + t("nav_tutor", lang)),
                ("progress_map", "📊 " + t("nav_knowledge_map", lang)),
                ("mentor", "🌱 " + t("nav_mentor", lang)),
            ]
            if session.role == "admin":
                nav_items.append(("admin", "🛡️ " + t("nav_admin", lang)))

        for page_key, label in nav_items:
            btn_type = "primary" if st.session_state["current_page"] == page_key else "secondary"
            if st.button(label, key=f"nav_{page_key}", use_container_width=True, type=btn_type):
                st.session_state["current_page"] = page_key
                st.rerun()

        if session:
            st.divider()
            if st.button("🚪 " + t("logout", lang), use_container_width=True):
                st.session_state["auth_session"] = None
                st.session_state["is_guest"] = False
                st.session_state["current_page"] = "welcome"
                st.rerun()

        st.divider()
        mode_label = ctx["settings"].effective_storage_mode()
        st.caption(f"Storage: `{mode_label}` | Free-Only AI Policy")


def main() -> None:
    _init_session_state()
    _inject_styles(st.session_state["lang"])
    ctx = _build_services()
    _render_sidebar(ctx)

    page = st.session_state.get("current_page", "welcome")
    routes = {
        "welcome": render_welcome_auth,
        "onboarding": render_onboarding,
        "dashboard": render_dashboard,
        "subjects": render_subjects_lessons,
        "diagnostic": render_diagnostic_and_plan,
        "assessments": render_assessments_page,
        "tutor": render_tutor_page,
        "progress_map": render_progress_and_map,
        "mentor": render_mentor_page,
        "admin": render_admin_panel,
    }
    handler = routes.get(page, render_welcome_auth)
    handler(ctx)


if __name__ == "__main__":
    main()
