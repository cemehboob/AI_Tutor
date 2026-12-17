"""AI Tutor — Main Streamlit Application Entry Point."""

from __future__ import annotations

import base64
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
from pages.welcome_auth import render_password_reset_complete, render_welcome_auth
from services.ai_orchestrator import AIOrchestrator
from services.curriculum_service import CurriculumService
from services.i18n import t
from services.mastery_service import MasteryService
from services.mentor_service import MentorService
from services.plan_service import LearningPlanService
from services.progress_service import ProgressService
from services.rag_service import CurriculumRAGService

ROOT_DIR = Path(__file__).resolve().parent
ICON_PATH = ROOT_DIR / "assets" / "ai_tutor_icon.png"


@st.cache_data
def _load_icon_data_uri() -> str:
    if not ICON_PATH.exists():
        return ""
    b64 = base64.b64encode(ICON_PATH.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


st.set_page_config(
    page_title="AI Tutor — Bilingual Learning Platform",
    page_icon=str(ICON_PATH) if ICON_PATH.exists() else "🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)


SOFT_THEMES: dict[str, dict[str, str]] = {
    "sage": {
        "label_en": "🌿 Soft Sage",
        "label_ur": "🌿 ہلکا سبز (Sage)",
        "primary": "#4F8A8B",
        "hover": "#3F7677",
        "soft_bg": "#EAF3F2",
        "bg": "#F7F9F7",
        "sidebar": "#EEF3F0",
        "border": "#DCE5E1",
        "hero_bg": "linear-gradient(135deg, #E3F0EE 0%, #EEF6F1 55%, #F6EFE6 100%)",
        "hero_border": "#CFE3E0",
        "hero_text": "#1F3A3D",
    },
    "sky": {
        "label_en": "☁️ Calm Sky",
        "label_ur": "☁️ ہلکا آسمانی (Sky)",
        "primary": "#4A7FA7",
        "hover": "#3B6B8F",
        "soft_bg": "#EAF2F9",
        "bg": "#F6F9FC",
        "sidebar": "#ECF2F8",
        "border": "#D8E3EE",
        "hero_bg": "linear-gradient(135deg, #E3EFFA 0%, #EEF5FC 60%, #F4F1FA 100%)",
        "hero_border": "#CCDFEE",
        "hero_text": "#1E364D",
    },
    "sand": {
        "label_en": "🌾 Warm Sand",
        "label_ur": "🌾 ہلکا ریتیلا (Sand)",
        "primary": "#9E7454",
        "hover": "#855F43",
        "soft_bg": "#F5EFE7",
        "bg": "#FAF8F4",
        "sidebar": "#F2ECE3",
        "border": "#E5DDD1",
        "hero_bg": "linear-gradient(135deg, #F3E9DC 0%, #F9F3EA 60%, #EEF4EC 100%)",
        "hero_border": "#E2D4C1",
        "hero_text": "#3D2E22",
    },
    "lavender": {
        "label_en": "🌸 Soft Lavender",
        "label_ur": "🌸 ہلکا جامنی (Lavender)",
        "primary": "#7A6D9E",
        "hover": "#655887",
        "soft_bg": "#F0ECF8",
        "bg": "#F8F7FC",
        "sidebar": "#EFEBF7",
        "border": "#DFD9EC",
        "hero_bg": "linear-gradient(135deg, #ECE6F8 0%, #F4F0FA 60%, #F8EEF3 100%)",
        "hero_border": "#D8CEEC",
        "hero_text": "#2F2647",
    },
}


FONT_SCALES: dict[str, dict[str, str]] = {
    "normal": {"label": "A", "size": "15px"},
    "large": {"label": "A+", "size": "16.5px"},
    "xlarge": {"label": "A++", "size": "18px"},
}


def _inject_styles(lang: str, theme_key: str = "sage", font_level: str = "normal") -> None:
    theme = SOFT_THEMES.get(theme_key, SOFT_THEMES["sage"])
    font_cfg = FONT_SCALES.get(font_level, FONT_SCALES["normal"])
    css = (ROOT_DIR / "styles" / "main.css").read_text(encoding="utf-8")
    theme_override = f"""
    :root {{
        --brand-primary: {theme['primary']};
        --brand-hover: {theme['hover']};
        --brand-soft-bg: {theme['soft_bg']};
        --bg-soft: {theme['bg']};
        --sidebar-bg: {theme['sidebar']};
        --border-soft: {theme['border']};
        --hero-bg: {theme['hero_bg']};
        --hero-border: {theme['hero_border']};
        --hero-text: {theme['hero_text']};
        --reading-font-size: {font_cfg['size']};
    }}
    /* Scale reading content cleanly without distorting root rem layout or sidebar controls */
    section[data-testid="stMain"] .stMarkdown p,
    section[data-testid="stMain"] .stMarkdown li,
    section[data-testid="stMain"] .aitutor-card,
    section[data-testid="stMain"] .stRadio label p,
    section[data-testid="stMain"] .stCheckbox label p,
    section[data-testid="stMain"] textarea,
    section[data-testid="stMain"] input {{
        font-size: var(--reading-font-size) !important;
    }}
    """
    css = css + "\n" + theme_override
    if lang == "ur":
        css += "\n" + (ROOT_DIR / "styles" / "rtl.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def _init_session_state() -> None:
    defaults = {
        "lang": "en",
        "theme": "sage",
        "font_level": "normal",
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
    session = st.session_state.get("auth_session")
    access_token = session.access_token if session else ""
    repo = get_repository(settings, access_token=access_token)
    curriculum = CurriculumService(repo=repo)
    rag = CurriculumRAGService(curriculum)
    mastery_svc = MasteryService(repo=repo, curriculum_service=curriculum)
    plan_svc = LearningPlanService(repo=repo, curriculum_service=curriculum)
    progress_svc = ProgressService(repo=repo, curriculum_service=curriculum)

    # Apply any admin-updated free-tier model IDs / priorities from DB when authenticated
    groq_model = settings.groq_model
    gemini_model = settings.gemini_model
    priority = settings.ai_provider_priority
    if session:
        try:
            db_cfgs = repo.get_provider_configs()
            if db_cfgs:
                cfg_map = {c["provider_name"]: c for c in db_cfgs}
                if "groq" in cfg_map and cfg_map["groq"].get("free_model_id"):
                    groq_model = cfg_map["groq"]["free_model_id"]
                if "gemini" in cfg_map and cfg_map["gemini"].get("free_model_id"):
                    gemini_model = cfg_map["gemini"]["free_model_id"]
                enabled_ordered = tuple(
                    c["provider_name"]
                    for c in sorted(db_cfgs, key=lambda x: int(x.get("priority_order", 1)))
                    if c.get("enabled")
                )
                if enabled_ordered:
                    priority = enabled_ordered
        except Exception:
            pass

    adapters = {
        "groq": GroqAdapter(
            api_key=settings.groq_api_key,
            model=groq_model,
            timeout_seconds=settings.ai_request_timeout_seconds,
        ),
        "gemini": GeminiAdapter(
            api_key=settings.gemini_api_key,
            model=gemini_model,
            timeout_seconds=settings.ai_request_timeout_seconds,
        ),
    }
    provider_manager = AIProviderManager(
        adapters=adapters,
        priority=priority,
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
        "icon_uri": _load_icon_data_uri(),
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
        icon_uri = _load_icon_data_uri()
        if icon_uri:
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:11px;padding:0.15rem 0 0.85rem 0;border-bottom:1px solid var(--border-soft);margin-bottom:0.35rem;">
                    <img src="{icon_uri}" width="42" height="42" style="border-radius:11px;box-shadow:0 2px 6px rgba(36,52,59,0.12);" alt="AI Tutor" />
                    <span style="font-size:1.65rem;font-weight:800;letter-spacing:-0.02em;color:var(--text-main);line-height:1.15;">{t('app_title', lang)}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.title(f"🎓 {t('app_title', lang)}")

        # Pill-style Language Toggle (EN | اُردو)
        with st.container(key="lang_pill_toggle"):
            lcol1, lcol2 = st.columns(2)
            with lcol1:
                if st.button(
                    "EN",
                    key="lang_btn_en",
                    type="primary" if lang == "en" else "secondary",
                    use_container_width=True,
                ):
                    if lang != "en":
                        st.session_state["lang"] = "en"
                        st.rerun()
            with lcol2:
                if st.button(
                    "اُردو",
                    key="lang_btn_ur",
                    type="primary" if lang == "ur" else "secondary",
                    use_container_width=True,
                ):
                    if lang != "ur":
                        st.session_state["lang"] = "ur"
                        st.rerun()

        # Inline Parallel Row: Text Size | [ A | A+ | A++ ]
        ts_lbl, ts_ctrl = st.columns([1.0, 2.1], vertical_alignment="center")
        with ts_lbl:
            st.markdown(
                f'<div style="font-size:0.84rem;color:var(--text-main);font-weight:600;white-space:nowrap;">'
                f'{"فونٹ" if lang == "ur" else "Text Size"}</div>',
                unsafe_allow_html=True,
            )
        with ts_ctrl:
            current_font = st.session_state.get("font_level", "normal")
            with st.container(key="font_pill_toggle"):
                fcol1, fcol2, fcol3 = st.columns(3)
                for col, level_key, label in (
                    (fcol1, "normal", "A"),
                    (fcol2, "large", "A+"),
                    (fcol3, "xlarge", "A++"),
                ):
                    with col:
                        if st.button(
                            label,
                            key=f"font_btn_{level_key}",
                            type="primary" if current_font == level_key else "secondary",
                            use_container_width=True,
                        ):
                            if current_font != level_key:
                                st.session_state["font_level"] = level_key
                                st.rerun()

        # Inline Parallel Row: 🎨 Theme | [ Soft Sage v ]
        th_lbl, th_ctrl = st.columns([1.0, 2.1], vertical_alignment="center")
        with th_lbl:
            st.markdown(
                f'<div style="font-size:0.84rem;color:var(--text-main);font-weight:600;white-space:nowrap;">'
                f'🎨 {"رنگ" if lang == "ur" else "Theme"}</div>',
                unsafe_allow_html=True,
            )
        with th_ctrl:
            theme_keys = list(SOFT_THEMES.keys())
            current_theme = st.session_state.get("theme", "sage")
            if current_theme not in theme_keys:
                current_theme = "sage"
            selected_theme = st.selectbox(
                "Theme",
                options=theme_keys,
                index=theme_keys.index(current_theme),
                format_func=lambda k: SOFT_THEMES[k]["label_ur" if lang == "ur" else "label_en"],
                label_visibility="collapsed",
                key="sidebar_theme_select",
            )
            if selected_theme != current_theme:
                st.session_state["theme"] = selected_theme
                st.rerun()

        st.divider()

        if session:
            role_badge = "🛡️ Admin" if session.role == "admin" else "🎒 Student"
            st.markdown(
                f'<div style="display:flex;align-items:center;justify-content:space-between;padding:0.2rem 0.1rem 0.5rem 0.1rem;font-size:0.88rem;line-height:1.35;">'
                f'<strong>{session.display_name}</strong>'
                f'<span class="status-pill status-populated" style="font-size:0.75rem;padding:0.12rem 0.55rem;">{role_badge}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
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

    # Automatically detect Supabase password-reset redirect query params (?code=... or ?token_hash=...)
    q_code = st.query_params.get("code")
    q_token_hash = st.query_params.get("token_hash")
    if q_code or q_token_hash:
        if q_code:
            st.session_state["recovery_code"] = str(q_code)
        if q_token_hash:
            st.session_state["recovery_token_hash"] = str(q_token_hash)
        st.session_state["current_page"] = "reset_password"

    _inject_styles(
        st.session_state["lang"],
        st.session_state.get("theme", "sage"),
        st.session_state.get("font_level", "normal"),
    )
    ctx = _build_services()
    _render_sidebar(ctx)

    page = st.session_state.get("current_page", "welcome")
    routes = {
        "welcome": render_welcome_auth,
        "reset_password": render_password_reset_complete,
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
