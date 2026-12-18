"""AI Tutor — Main Streamlit Application Entry Point."""

from __future__ import annotations

import base64
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import streamlit as st
import streamlit.components.v1 as components

from ai_providers.gemini_adapter import GeminiAdapter
from ai_providers.groq_adapter import GroqAdapter
from ai_providers.provider_manager import AIProviderManager, QuotaPolicy
from config import load_settings
from database.repository import get_repository
from pages.admin_panel import render_admin_panel
from pages.assessments_page import render_assessments_page
from pages.dashboard import render_dashboard
from pages.diagnostic_and_plan import render_diagnostic_and_plan
from pages.help_tutor_page import render_help_tutor_page
from pages.mentor_page import render_mentor_page
from pages.onboarding import render_onboarding
from pages.progress_and_map import render_progress_and_map
from pages.subjects_lessons import render_subjects_lessons
from pages.surprise_test_page import render_surprise_test_page
from pages.tutor_page import render_tutor_page
from pages.welcome_auth import render_password_reset_complete, render_welcome_auth
from services.ai_orchestrator import AIOrchestrator
from services.curriculum_service import CurriculumService
from services.effort_service import evaluate_lesson_effort
from services.i18n import t
from services.mastery_service import MasteryService
from services.mentor_service import MentorService
from services.next_step_decision_engine import NextStepDecisionEngine
from services.plan_service import LearningPlanService
from services.progress_service import ProgressService
from services.rag_service import CurriculumRAGService
from services.surprise_test_service import SurpriseTestService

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
        "primary": "#3A6F70",
        "hover": "#2E5B5C",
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
        "primary": "#38698F",
        "hover": "#2B5475",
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
        "primary": "#825B3F",
        "hover": "#6B4A32",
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
        "primary": "#645787",
        "hover": "#514570",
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


@st.cache_data
def _load_minified_css(filename: str) -> str:
    import re as _re

    raw = (ROOT_DIR / "styles" / filename).read_text(encoding="utf-8")
    no_comments = _re.sub(r"/\*.*?\*/", "", raw, flags=_re.DOTALL)
    return _re.sub(r"\s+", " ", no_comments).strip()


def _inject_styles(lang: str, theme_key: str = "sage", font_level: str = "normal") -> None:
    theme = SOFT_THEMES.get(theme_key, SOFT_THEMES["sage"])
    font_cfg = FONT_SCALES.get(font_level, FONT_SCALES["normal"])
    css = _load_minified_css("main.css")
    theme_override = (
        f":root{{--brand-primary:{theme['primary']};--brand-hover:{theme['hover']};"
        f"--brand-soft-bg:{theme['soft_bg']};--bg-soft:{theme['bg']};--sidebar-bg:{theme['sidebar']};"
        f"--border-soft:{theme['border']};--hero-bg:{theme['hero_bg']};--hero-border:{theme['hero_border']};"
        f"--hero-text:{theme['hero_text']};--reading-font-size:{font_cfg['size']};}}"
        "section[data-testid=\"stMain\"] .stMarkdown p,"
        "section[data-testid=\"stMain\"] .stMarkdown li,"
        "section[data-testid=\"stMain\"] .aitutor-card,"
        "section[data-testid=\"stMain\"] .stRadio label p,"
        "section[data-testid=\"stMain\"] .stCheckbox label p,"
        "section[data-testid=\"stMain\"] textarea,"
        "section[data-testid=\"stMain\"] input{font-size:var(--reading-font-size)!important;}"
    )
    css = css + theme_override
    if lang == "ur":
        css += _load_minified_css("rtl.css")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def _inject_busy_logo_overlay(lang: str, theme_key: str = "sage") -> None:
    """Pure-CSS centered AI Tutor logo 0%->100% busy overlay bound directly to Streamlit's native stStatusWidget.

    Because this uses pure CSS inside the main document (no sandboxed iframe or window.parent JS),
    it activates reliably on Streamlit Cloud the instant any request starts and disappears the instant it finishes.
    """
    theme = SOFT_THEMES.get(theme_key, SOFT_THEMES["sage"])
    icon_uri = _load_icon_data_uri()
    busy_label = "AI ٹیوٹر کام کر رہا ہے..." if lang == "ur" else "AI Tutor is working..."
    primary_color = theme["primary"]
    soft_bg = theme["soft_bg"]

    st.markdown(
        f"""
        <style>
        @property --aitutor-pct {{
            syntax: '<integer>';
            initial-value: 0;
            inherits: false;
        }}
        @keyframes aitutor-pct-run {{
            0%   {{ --aitutor-pct: 0; }}
            25%  {{ --aitutor-pct: 34; }}
            55%  {{ --aitutor-pct: 68; }}
            85%  {{ --aitutor-pct: 92; }}
            100% {{ --aitutor-pct: 100; }}
        }}
        @keyframes aitutor-logo-pulse {{
            0%   {{ transform: scale(0.96); box-shadow: 0 0 0 0 rgba(58, 111, 112, 0.35), 0 10px 28px rgba(36, 52, 59, 0.16); }}
            50%  {{ transform: scale(1.04); box-shadow: 0 0 0 14px rgba(58, 111, 112, 0.0), 0 12px 32px rgba(36, 52, 59, 0.22); }}
            100% {{ transform: scale(0.96); box-shadow: 0 0 0 0 rgba(58, 111, 112, 0.0), 0 10px 28px rgba(36, 52, 59, 0.16); }}
        }}
        @keyframes aitutor-fade-in {{
            0%   {{ opacity: 0; }}
            100% {{ opacity: 1; }}
        }}

        /* Transform Streamlit's native running status widget into a centered AI Tutor Logo 0%->100% overlay */
        [data-testid="stStatusWidget"] {{
            position: fixed !important;
            inset: 0 !important;
            top: 0 !important;
            left: 0 !important;
            right: 0 !important;
            bottom: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            z-index: 999999 !important;
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            gap: 12px !important;
            background: rgba(247, 249, 247, 0.58) !important;
            backdrop-filter: blur(3px) !important;
            -webkit-backdrop-filter: blur(3px) !important;
            animation: aitutor-fade-in 0.16s ease forwards !important;
            pointer-events: auto !important;
        }}
        [data-testid="stStatusWidget"] > * {{
            display: none !important;
        }}

        /* Centered AI Tutor Logo inside an animated progress ring */
        [data-testid="stStatusWidget"]::before {{
            content: "" !important;
            display: block !important;
            width: 88px !important;
            height: 88px !important;
            border-radius: 50% !important;
            border: 4px solid {primary_color} !important;
            background-color: #FFFFFF !important;
            background-image: url("{icon_uri}") !important;
            background-repeat: no-repeat !important;
            background-position: center !important;
            background-size: 56px 56px !important;
            animation: aitutor-logo-pulse 1.3s ease-in-out infinite !important;
        }}

        /* Live 0% -> 100% percentage counter + status label directly below the logo */
        [data-testid="stStatusWidget"]::after {{
            counter-reset: pct var(--aitutor-pct);
            content: "{busy_label}  " counter(pct) "%" !important;
            display: inline-block !important;
            padding: 8px 18px !important;
            border-radius: 999px !important;
            background: rgba(255, 255, 255, 0.96) !important;
            border: 1px solid #DCE5E1 !important;
            box-shadow: 0 6px 18px rgba(36, 52, 59, 0.12) !important;
            font-family: system-ui, -apple-system, sans-serif !important;
            font-size: 14px !important;
            font-weight: 700 !important;
            font-variant-numeric: tabular-nums !important;
            color: #24343B !important;
            animation: aitutor-pct-run 2.4s ease-out infinite !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_session_state() -> None:
    defaults = {
        "lang": "en",
        "theme": "sage",
        "font_level": "normal",
        "session_start_epoch_ms": int(time.time() * 1000),
        "active_study_session_id": None,
        "active_study_user_id": None,
        "page_visits_count": 0,
        "surprise_prompt_dismissed": False,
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

    # Apply any admin-updated free-tier model IDs / priorities from DB (cached 60s in session to keep UI fast)
    groq_model = settings.groq_model
    gemini_model = settings.gemini_model
    priority = settings.ai_provider_priority
    if session:
        try:
            now_s = time.time()
            cached_pcfg = st.session_state.get("_cached_provider_cfgs")
            if cached_pcfg and (now_s - float(cached_pcfg.get("ts", 0))) < 60.0:
                db_cfgs = cached_pcfg.get("data") or []
            else:
                db_cfgs = repo.get_provider_configs()
                st.session_state["_cached_provider_cfgs"] = {"ts": now_s, "data": db_cfgs}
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
    surprise_svc = SurpriseTestService(repo=repo, curriculum_service=curriculum, provider_manager=provider_manager)
    next_step_engine = NextStepDecisionEngine(
        repo=repo,
        curriculum_service=curriculum,
        mastery_service=mastery_svc,
        provider_manager=provider_manager,
    )

    surprise_assignments: list[dict] = []
    if session and session.role == "student":
        try:
            now_s = time.time()
            cache_key = f"_cached_surp_{session.user_id}"
            eval_key = f"_last_surp_eval_{session.user_id}"
            cached_surp = st.session_state.get(cache_key)
            cur_page = st.session_state.get("current_page", "dashboard")
            # Refresh immediately on Surprise Test / Profile pages or every 120s elsewhere
            if cached_surp and cur_page not in ("surprise_test", "onboarding") and (now_s - float(cached_surp.get("ts", 0))) < 120.0:
                surprise_assignments = cached_surp.get("data") or []
            else:
                last_eval = float(st.session_state.get(eval_key, 0.0))
                if (now_s - last_eval) >= 120.0:
                    # Set timestamp BEFORE calling so any DB/migration error never retries on every click
                    st.session_state[eval_key] = now_s
                    # use_ai=False keeps automatic page-load assignment instant (<5ms) without blocking on external LLMs
                    surprise_svc.evaluate_and_maybe_assign(session.user_id, use_ai=False)
                surprise_assignments = repo.list_surprise_assignments(session.user_id)
                st.session_state[cache_key] = {"ts": now_s, "data": surprise_assignments}
        except Exception:
            surprise_assignments = []

    return {
        "settings": settings,
        "language": st.session_state.get("lang", "en"),
        "icon_uri": _load_icon_data_uri(),
        "repo": repo,
        "curriculum": curriculum,
        "curriculum_service": curriculum,
        "rag": rag,
        "mastery_service": mastery_svc,
        "plan_service": plan_svc,
        "progress_service": progress_svc,
        "provider_manager": provider_manager,
        "ai_orchestrator": orchestrator,
        "mentor_service": mentor_svc,
        "surprise_service": surprise_svc,
        "surprise_assignments": surprise_assignments,
        "next_step_engine": next_step_engine,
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
                    use_container_width=False,
                ):
                    if lang != "en":
                        st.session_state["lang"] = "en"
                        st.rerun()
            with lcol2:
                if st.button(
                    "اُردو",
                    key="lang_btn_ur",
                    type="primary" if lang == "ur" else "secondary",
                    use_container_width=False,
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
                            use_container_width=False,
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
            ]
            # Surprise Tests nav item: Student-only, hidden until first successful assignment, then permanently visible
            surp_list = ctx.get("surprise_assignments") or []
            if session.role == "student" and len(surp_list) >= 1:
                pending_cnt = sum(1 for a in surp_list if a.get("status") in ("pending", "in_progress"))
                surp_lbl = ("⚡ اچانک ٹیسٹ" if lang == "ur" else "⚡ Surprise Tests")
                if pending_cnt > 0:
                    surp_lbl += f" ({pending_cnt})"
                nav_items.append(("surprise_test", surp_lbl))
            nav_items.extend([
                ("tutor", "🤖 " + t("nav_tutor", lang)),
                ("progress_map", "📊 " + t("nav_knowledge_map", lang)),
                ("mentor", "🌱 " + t("nav_mentor", lang)),
            ])
            if session.role == "admin":
                nav_items.append(("admin", "🛡️ " + t("nav_admin", lang)))

        for page_key, label in nav_items:
            btn_type = "primary" if st.session_state["current_page"] == page_key else "secondary"
            if st.button(label, key=f"nav_{page_key}", use_container_width=True, type=btn_type):
                # Evaluate effort if learner is leaving an active tracked lesson for another interface
                if session and st.session_state.get("current_page") == "subjects" and page_key != "subjects":
                    tracked = st.session_state.pop("tracked_lesson_effort", None)
                    if tracked and tracked.get("activity_id"):
                        elapsed = max(0, int((time.time() * 1000 - int(tracked.get("opened_at_ms", 0))) / 1000))
                        ev = evaluate_lesson_effort(
                            elapsed_seconds=elapsed,
                            estimated_minutes=int(tracked.get("estimated_minutes", 15)),
                            used_simulation=bool(tracked.get("used_simulation")),
                            used_graph_demo=bool(tracked.get("used_graph_demo")),
                            asked_tutor=bool(tracked.get("asked_tutor") or page_key == "tutor"),
                            bookmarked=bool(tracked.get("bookmarked")),
                            quiz_attempted=bool(tracked.get("quiz_attempted") or page_key == "assessments"),
                        )
                        try:
                            ctx["repo"].update_plan_activity_status(
                                session.user_id, tracked["activity_id"], ev.recommended_status
                            )
                        except Exception:
                            pass
                st.session_state["current_page"] = page_key
                st.rerun()

        if session:
            st.divider()
            if st.button("🚪 " + t("logout", lang), use_container_width=True):
                # Persist accumulated study seconds for this session before logging out
                sid_row = st.session_state.get("active_study_session_id")
                start_ms = int(st.session_state.get("session_start_epoch_ms", int(time.time() * 1000)))
                elapsed = max(0, int((time.time() * 1000 - start_ms) / 1000))
                if sid_row and elapsed > 0:
                    ctx["repo"].upsert_study_session(session.user_id, sid_row, elapsed)
                user_timers_map = st.session_state.get("user_study_timers")
                if isinstance(user_timers_map, dict):
                    user_timers_map.pop(session.user_id, None)
                st.session_state["auth_session"] = None
                st.session_state["active_study_session_id"] = None
                st.session_state["active_study_user_id"] = None
                st.session_state["active_study_date"] = None
                st.session_state["session_start_epoch_ms"] = int(time.time() * 1000)
                st.session_state["is_guest"] = False
                st.session_state["current_page"] = "welcome"
                st.rerun()

        st.divider()
        mode_label = ctx["settings"].effective_storage_mode()
        st.caption(f"Storage: `{mode_label}` | Free-Only AI Policy")


def _render_floating_help_tutor_widget(ctx: dict) -> None:
    """Render a standalone floating bottom-right 'Tutor / Ask Tutor' chat popover widget.

    Uses native `st.popover` + `st.html` CSS injection (zero extra pip packages,
    reliable on Streamlit Cloud, no Markdown mangling, and never overlaps st.chat_input
    because it is hidden on the full-screen `help_tutor` page).
    """
    current_page = st.session_state.get("current_page", "welcome")
    if current_page == "help_tutor":
        return

    from pages.help_tutor_page import _get_cached_doc_index
    from services.doc_rag_service import TutorHelpChatbotService

    lang = st.session_state.get("lang", "en")
    is_ur = lang == "ur"
    session = st.session_state.get("auth_session")
    user_id = session.user_id if session else "guest_help_tutor"
    icon_uri = _load_icon_data_uri()

    avatar_bg_css = (
        f'background-image: url("{icon_uri}") !important;'
        "background-size: 32px 32px !important;"
        "background-repeat: no-repeat !important;"
        "background-position: center !important;"
        if icon_uri
        else ""
    )

    # Inject via st.html() so Streamlit never passes <style> through the Markdown parser
    st.html(
        f"""
        <style>
        /* Pin the st.popover wrapper to bottom-right like a floating chat widget */
        div[data-testid="stPopover"],
        div.stPopover {{
            position: fixed !important;
            bottom: 22px !important;
            right: 24px !important;
            left: auto !important;
            top: auto !important;
            z-index: 9995 !important;
            width: auto !important;
            max-width: none !important;
            margin: 0 !important;
            padding: 0 !important;
            direction: ltr !important;
        }}

        /* Pill trigger styled after the floating avatar widget */
        div[data-testid="stPopover"] > button,
        div.stPopover > button {{
            position: relative !important;
            display: inline-flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            gap: 10px !important;
            width: auto !important;
            min-width: 152px !important;
            min-height: 54px !important;
            padding: 6px 20px 6px 7px !important;
            border-radius: 999px !important;
            background: #FFFFFF !important;
            border: 2px solid #F1C962 !important;
            box-shadow: 0 8px 24px rgba(36, 52, 59, 0.18), 0 0 0 2px rgba(241, 201, 98, 0.25) !important;
            color: #1F2937 !important;
            text-align: left !important;
            cursor: pointer !important;
            transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease !important;
        }}

        div[data-testid="stPopover"] > button:hover,
        div.stPopover > button:hover {{
            transform: translateY(-2px) scale(1.02) !important;
            border-color: #EAB308 !important;
            background: #FFFFFF !important;
            box-shadow: 0 12px 28px rgba(36, 52, 59, 0.24), 0 0 0 4px rgba(241, 201, 98, 0.32) !important;
        }}

        /* Hide default popover chevron icon on trigger button only (keep body icons visible) */
        div[data-testid="stPopover"] > button svg,
        div.stPopover > button svg {{
            display: none !important;
        }}

        /* Circular avatar badge */
        div[data-testid="stPopover"] > button::before,
        div.stPopover > button::before {{
            content: "" !important;
            flex-shrink: 0 !important;
            display: inline-block !important;
            width: 40px !important;
            height: 40px !important;
            border-radius: 50% !important;
            background-color: var(--brand-soft-bg, #EAF3F2) !important;
            border: 1.5px solid #DCE5E1 !important;
            {avatar_bg_css}
        }}

        /* Green online status indicator dot on bottom-right corner of avatar */
        div[data-testid="stPopover"] > button::after,
        div.stPopover > button::after {{
            content: "" !important;
            position: absolute !important;
            left: 36px !important;
            bottom: 7px !important;
            width: 11px !important;
            height: 11px !important;
            border-radius: 50% !important;
            background: #22C55E !important;
            border: 2px solid #FFFFFF !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2) !important;
        }}

        /* Two-line typography inside the pill trigger */
        div[data-testid="stPopover"] > button [data-testid="stMarkdownContainer"],
        div.stPopover > button [data-testid="stMarkdownContainer"] {{
            text-align: left !important;
            line-height: 1.2 !important;
        }}

        div[data-testid="stPopover"] > button [data-testid="stMarkdownContainer"] p,
        div.stPopover > button [data-testid="stMarkdownContainer"] p {{
            margin: 0 !important;
            font-size: 0.72rem !important;
            font-weight: 700 !important;
            color: #B45309 !important;
            line-height: 1.25 !important;
            direction: ltr !important;
            text-align: left !important;
        }}

        div[data-testid="stPopover"] > button [data-testid="stMarkdownContainer"] p::first-line,
        div.stPopover > button [data-testid="stMarkdownContainer"] p::first-line {{
            font-size: 0.94rem !important;
            font-weight: 800 !important;
            color: #111827 !important;
        }}

        /* Floating chat popover panel window */
        div[data-testid="stPopoverBody"] {{
            width: min(390px, 92vw) !important;
            max-width: min(390px, 92vw) !important;
            border-radius: 18px !important;
            border: 1px solid #DCE5E1 !important;
            box-shadow: 0 18px 44px rgba(36, 52, 59, 0.22) !important;
            padding: 0.85rem 0.95rem !important;
            background: #FFFFFF !important;
        }}

        @media (max-width: 768px) {{
            div[data-testid="stPopover"],
            div.stPopover {{
                bottom: 14px !important;
                right: 14px !important;
            }}
            div[data-testid="stPopover"] > button,
            div.stPopover > button {{
                min-width: 136px !important;
                min-height: 48px !important;
                padding: 5px 15px 5px 6px !important;
                gap: 8px !important;
            }}
            div[data-testid="stPopover"] > button::before,
            div.stPopover > button::before {{
                width: 34px !important;
                height: 34px !important;
                background-size: 26px 26px !important;
            }}
            div[data-testid="stPopover"] > button::after,
            div.stPopover > button::after {{
                left: 30px !important;
                bottom: 6px !important;
                width: 10px !important;
                height: 10px !important;
            }}
        }}
        </style>
        """
    )

    import inspect

    popover_params = inspect.signature(st.popover).parameters
    supports_popover_state = "key" in popover_params and "on_change" in popover_params

    def _minimize_help_tutor_popover() -> None:
        st.session_state["help_tutor_popover_open"] = False

    trigger_label = "ٹیوٹر ✨  \nٹیوٹر سے پوچھیں" if is_ur else "Tutor ✨  \nAsk Tutor"
    popover_kwargs: dict = {"use_container_width": False}
    if supports_popover_state:
        popover_kwargs["key"] = "help_tutor_popover_open"
        popover_kwargs["on_change"] = "rerun"

    with st.popover(trigger_label, **popover_kwargs):
        h_title, h_full, h_clear, h_min = st.columns([2.05, 0.65, 0.65, 0.65], vertical_alignment="center")
        with h_title:
            st.markdown(
                f"**💬 {'ٹیوٹر (ایپ مدد)' if is_ur else 'Tutor — App Help'}**"
            )
        with h_full:
            if st.button("⛶", key="pop_help_fullscreen", help="Open full screen" if not is_ur else "مکمل اسکرین"):
                st.session_state["help_tutor_popover_open"] = False
                st.session_state["help_tutor_return_page"] = current_page
                st.session_state["current_page"] = "help_tutor"
                st.rerun()
        with h_clear:
            if st.button("🗑️", key="pop_help_clear", help="Clear chat" if not is_ur else "چیٹ صاف کریں"):
                st.session_state["help_tutor_messages"] = []
                st.rerun()
        with h_min:
            min_help = "کم سے کم کریں (بند کریں)" if is_ur else "Minimize chat"
            if supports_popover_state:
                st.button(
                    "—",
                    key="pop_help_minimize",
                    help=min_help,
                    on_click=_minimize_help_tutor_popover,
                )
            elif st.button("—", key="pop_help_minimize", help=min_help):
                st.session_state["help_tutor_popover_open"] = False
                st.rerun()

        doc_index = _get_cached_doc_index()
        bot = TutorHelpChatbotService(doc_index=doc_index, provider_manager=ctx.get("provider_manager"))
        messages: list[dict] = st.session_state.setdefault("help_tutor_messages", [])

        chat_box = st.container(height=290)
        clicked_starter: str | None = None
        with chat_box:
            if not messages:
                welcome_msg = (
                    "السلام علیکم! میں **ٹیوٹر (Tutor)** ہوں — آپ کا ایپ ہیلپ اسسٹنٹ۔ مجھ سے ایپ کے کسی بھی فیچر کے بارے میں پوچھیں!"
                    if is_ur
                    else "Hi! I am **Tutor**, your AI Tutor App Assistant. Ask me how to use any feature!"
                )
                with st.chat_message("assistant"):
                    st.write(welcome_msg)
                starters = (
                    [
                        "سیمولیشن اسٹوڈیو کیسے استعمال کریں؟",
                        "میتھس سولور کیسے کام کرتا ہے؟",
                    ]
                    if is_ur
                    else [
                        "How do I use the Simulation Studio?",
                        "How does the Math Solver work?",
                    ]
                )
                for idx, q_txt in enumerate(starters):
                    if st.button(q_txt, key=f"pop_starter_{idx}", use_container_width=True):
                        clicked_starter = q_txt
            else:
                for m in messages:
                    with st.chat_message(m["role"]):
                        st.write(m["content"])
                        if m["role"] == "assistant" and m.get("sources"):
                            with st.expander(
                                "📚 " + ("حوالہ جات" if is_ur else f"Sources ({len(m['sources'])})"),
                                expanded=False,
                            ):
                                for s in m["sources"]:
                                    st.caption(f"• `{s['doc_file']}` › *{s['section']}* ({s['score']:.2f})")

        with st.form(key="floating_help_tutor_form", clear_on_submit=True):
            i_col, s_col = st.columns([3.4, 1.0], vertical_alignment="bottom")
            with i_col:
                typed_q = st.text_input(
                    "Question",
                    placeholder="سوال لکھیں..." if is_ur else "Ask Tutor...",
                    label_visibility="collapsed",
                )
            with s_col:
                submitted = st.form_submit_button("➤", use_container_width=True)

        user_q = clicked_starter or (typed_q.strip() if submitted and typed_q and typed_q.strip() else None)
        if user_q:
            messages.append({"role": "user", "content": user_q})
            with st.spinner("Searching docs..." if not is_ur else "تلاش جاری ہے..."):
                reply = bot.ask(user_id=user_id, question=user_q, language=lang, top_k=4)
            src_payload = [
                {"doc_file": h.chunk.doc_file, "section": h.chunk.section, "score": h.score}
                for h in reply.sources
            ]
            messages.append(
                {
                    "role": "assistant",
                    "content": reply.answer_text,
                    "sources": src_payload,
                    "provider": reply.provider,
                    "model": reply.model,
                    "index_backend": reply.index_backend,
                }
            )
            st.rerun()


def _render_top_timer_and_surprise_banner(ctx: dict) -> None:
    """Render accumulated daily study timer (only after login) and AI Surprise Test prompt."""
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    if not session:
        return
    repo = ctx["repo"]
    page = st.session_state.get("current_page", "welcome")
    theme = SOFT_THEMES.get(st.session_state.get("theme", "sage"), SOFT_THEMES["sage"])

    prior_today_seconds = 0
    daily_goal_minutes = 30

    if session:
        # Resolve THIS user's own local timezone and local calendar date
        raw_tz = getattr(getattr(st, "context", None), "timezone", None) or "UTC"
        st.session_state["user_timezone"] = str(raw_tz)
        try:
            user_tz = ZoneInfo(str(raw_tz))
        except (ZoneInfoNotFoundError, Exception):
            user_tz = timezone.utc

        local_now = datetime.now(user_tz)
        user_local_date = local_now.date().isoformat()
        local_midnight = datetime(local_now.year, local_now.month, local_now.day, 0, 0, 0, tzinfo=user_tz)
        day_start_utc_iso = local_midnight.astimezone(timezone.utc).isoformat()

        # Maintain strictly isolated per-user timer state keyed by session.user_id
        user_timers: dict[str, dict] = st.session_state.setdefault("user_study_timers", {})
        u_timer = user_timers.get(session.user_id)
        if not u_timer or u_timer.get("active_date") != user_local_date:
            new_sid = str(uuid.uuid4())
            # Fetch prior study seconds ONCE when the local-day timer starts (never changes mid-session)
            try:
                fetched_prior = repo.get_today_study_seconds(
                    session.user_id,
                    exclude_session_id=new_sid,
                    since_utc_iso=day_start_utc_iso,
                )
            except Exception:
                fetched_prior = 0
            u_timer = {
                "session_id": new_sid,
                "active_date": user_local_date,
                "start_ms": int(time.time() * 1000),
                "prior_seconds": int(fetched_prior),
                "last_synced_s": 0.0,
            }
            user_timers[session.user_id] = u_timer
            st.session_state["surprise_prompt_dismissed"] = False

        # Mirror active user's timer keys for logout persistence
        st.session_state["active_study_user_id"] = session.user_id
        st.session_state["active_study_session_id"] = u_timer["session_id"]
        st.session_state["active_study_date"] = u_timer["active_date"]
        st.session_state["session_start_epoch_ms"] = u_timer["start_ms"]

        active_sid = u_timer["session_id"]
        start_ms = int(u_timer["start_ms"])
        now_s = time.time()
        current_elapsed_sec = max(0, int((now_s * 1000 - start_ms) / 1000))

        # Persist current session elapsed time every 30s (plus immediately on logout) to avoid DB lag on every click
        if current_elapsed_sec > 0 and (now_s - float(u_timer.get("last_synced_s", 0.0))) >= 30.0:
            try:
                repo.upsert_study_session(session.user_id, active_sid, current_elapsed_sec)
                u_timer["last_synced_s"] = now_s
            except Exception:
                pass

        prior_today_seconds = int(u_timer.get("prior_seconds", 0))

        # Cache daily study goal minutes in session (60s TTL) instead of 3 DB queries per click
        goal_cache_key = f"_cached_goal_min_{session.user_id}"
        cached_goal = st.session_state.get(goal_cache_key)
        if cached_goal and (now_s - float(cached_goal.get("ts", 0.0))) < 60.0:
            daily_goal_minutes = int(cached_goal.get("val", 30))
        else:
            try:
                bundle = repo.get_profile_bundle(session.user_id, session.user_id)
                daily_goal_minutes = int(bundle.get("preferences", {}).get("daily_study_minutes") or 30)
            except Exception:
                daily_goal_minutes = 30
            st.session_state[goal_cache_key] = {"ts": now_s, "val": daily_goal_minutes}
    else:
        start_ms = int(st.session_state.get("session_start_epoch_ms", int(time.time() * 1000)))

    goal_seconds = max(60, daily_goal_minutes * 60)
    label_txt = "آج کا مطالعہ وقت" if lang == "ur" else "Today's Study Time"
    goal_label = f"{daily_goal_minutes}m" if lang == "en" else f"{daily_goal_minutes} منٹ"
    approaching_msg = ""
    reached_msg = "روزانہ ہدف مکمل!" if lang == "ur" else "Daily Goal Reached!"

    t_col, btn_col = st.columns([3.2, 1.2], vertical_alignment="center")
    with t_col:
        components.html(
            f"""
            <style>
                @keyframes aitutor-blink {{
                    0%, 49% {{ opacity: 1; }}
                    50%, 100% {{ opacity: 0.25; }}
                }}
                .timer-normal {{
                    background: {theme['soft_bg']};
                    border: 1px solid {theme['border']};
                    color: {theme['hero_text']};
                }}
                .timer-approaching {{
                    background: #16A34A !important;
                    border: 1px solid #15803D !important;
                    color: #FFFFFF !important;
                }}
                .timer-reached {{
                    background: #FECACA !important;
                    border: 1px solid #F87171 !important;
                    color: #000000 !important;
                }}
                .timer-blink {{
                    animation: aitutor-blink 1s infinite;
                    color: #000000 !important;
                }}
            </style>
            <div id="aitutor-timer-bar" class="timer-normal"
                 style="display:flex;align-items:center;justify-content:space-between;gap:10px;
                        border-radius:10px;padding:7px 14px;
                        font-family:system-ui,-apple-system,sans-serif;font-size:14px;">
                <div style="display:flex;align-items:center;gap:8px;">
                    <span>⏱️ <strong>{label_txt}:</strong></span>
                    <span id="aitutor-timer" style="font-variant-numeric:tabular-nums;font-weight:800;">00:00:00</span>
                    <span id="aitutor-goal" style="opacity:0.85;font-size:12.5px;">/ {goal_label}</span>
                </div>
                <span id="aitutor-status" style="font-size:12.5px;font-weight:700;"></span>
            </div>
            <script>
                let curStartMs = {start_ms};
                let curPriorSec = {prior_today_seconds};
                let activeDayStr = new Date().toLocaleDateString();
                const goalSec = {goal_seconds};
                const approachingTxt = "{approaching_msg}";
                const reachedTxt = "{reached_msg}";

                function updateTimer() {{
                    // Automatically reset daily timer to 00:00:00 as soon as the calendar date changes
                    const nowDayStr = new Date().toLocaleDateString();
                    if (nowDayStr !== activeDayStr) {{
                        activeDayStr = nowDayStr;
                        curStartMs = Date.now();
                        curPriorSec = 0;
                    }}
                    const sessionSec = Math.max(0, Math.floor((Date.now() - curStartMs) / 1000));
                    const totalSec = curPriorSec + sessionSec;
                    const h = String(Math.floor(totalSec / 3600)).padStart(2, '0');
                    const m = String(Math.floor((totalSec % 3600) / 60)).padStart(2, '0');
                    const s = String(totalSec % 60).padStart(2, '0');

                    const bar = document.getElementById('aitutor-timer-bar');
                    const el = document.getElementById('aitutor-timer');
                    const st = document.getElementById('aitutor-status');
                    if (!el || !bar) return;

                    el.textContent = h + ':' + m + ':' + s;

                    const ratio = goalSec > 0 ? (totalSec / goalSec) : 0;
                    bar.classList.remove('timer-normal', 'timer-approaching', 'timer-reached');
                    el.classList.remove('timer-blink');
                    st.classList.remove('timer-blink');

                    if (ratio >= 1.0) {{
                        bar.classList.add('timer-reached');
                        el.classList.add('timer-blink');
                        st.classList.add('timer-blink');
                        st.textContent = reachedTxt;
                    }} else if (ratio >= 0.9) {{
                        bar.classList.add('timer-approaching');
                        st.textContent = approachingTxt;
                    }} else {{
                        bar.classList.add('timer-normal');
                        st.textContent = '';
                    }}
                }}
                updateTimer();
                setInterval(updateTimer, 1000);
            </script>
            """,
            height=48,
        )
    surp_list = ctx.get("surprise_assignments") or []
    pending_cnt = sum(1 for a in surp_list if a.get("status") in ("pending", "in_progress"))
    show_surprise_btn = bool(session and session.role == "student" and len(surp_list) >= 1 and page != "surprise_test")

    with btn_col:
        if show_surprise_btn:
            btn_lbl = (
                f"⚡ {'اچانک ٹیسٹ' if lang == 'ur' else 'AI Surprise Test'}"
                + (f" — {pending_cnt} Pending" if pending_cnt > 0 else "")
            )
            if st.button(
                btn_lbl,
                key="top_btn_surprise_test",
                type="primary" if pending_cnt > 0 else "secondary",
                use_container_width=True,
            ):
                st.session_state["current_page"] = "surprise_test"
                st.rerun()

    # Supportive, non-punitive Surprise Test assignment & expiry reminders (computed locally from cached list — 0 extra DB calls)
    if (
        session
        and session.role == "student"
        and pending_cnt > 0
        and page not in ("welcome", "reset_password", "onboarding", "admin", "surprise_test")
        and not st.session_state.get("surprise_reminder_dismissed", False)
    ):
        now_utc = datetime.now(timezone.utc)
        top_rem = None
        for a in surp_list:
            if a.get("status") != "pending":
                continue
            exp_dt = SurpriseTestService._parse_utc(a.get("expires_at"))
            asg_dt = SurpriseTestService._parse_utc(a.get("assigned_at"))
            if not exp_dt or not asg_dt or exp_dt <= now_utc:
                continue
            hours_left = (exp_dt - now_utc).total_seconds() / 3600.0
            hours_since = (now_utc - asg_dt).total_seconds() / 3600.0
            kind = "final_reminder" if hours_left <= 6 else ("first_reminder" if hours_since >= 24 else "new_assignment")
            top_rem = {
                "subject_id": a["subject_id"],
                "kind": kind,
                "remaining_text": SurpriseTestService.format_remaining_time(a.get("expires_at"), now_utc),
            }
            break
        if top_rem:
            if top_rem["kind"] == "final_reminder":
                st.info(
                    f"⏰ **Reminder:** Your AI Surprise Test ({top_rem['subject_id'].upper()}) closes in **{top_rem['remaining_text']}**. Complete it whenever you have a few quiet minutes!"
                    if lang != "ur"
                    else f"⏰ **یاد دہانی:** آپ کا سرپرائز ٹیسٹ ({top_rem['subject_id'].upper()}) **{top_rem['remaining_text']}** میں بند ہو جائے گا۔ جب وقت ملے مکمل کر لیں!"
                )
            elif top_rem["kind"] == "first_reminder":
                st.info(
                    f"🔔 **Friendly Reminder:** You have {pending_cnt} pending AI Surprise Test(s) ({top_rem['remaining_text']} left)."
                    if lang != "ur"
                    else f"🔔 **یاد دہانی:** آپ کے {pending_cnt} سرپرائز ٹیسٹ زیر التواء ہیں ({top_rem['remaining_text']} باقی)۔"
                )
            else:
                st.info(
                    f"✨ **New AI Surprise Test Assigned!** Based on your recent lessons ({top_rem['remaining_text']} available)."
                    if lang != "ur"
                    else f"✨ **نیا سرپرائز ٹیسٹ تفویض کیا گیا ہے!** آپ کے حالیہ اسباق کی بنیاد پر ({top_rem['remaining_text']} باقی)۔"
                )
            r1, r2 = st.columns([1.2, 1])
            if r1.button("⚡ " + ("سرپرائز ٹیسٹ کھولیں" if lang == "ur" else "Open Surprise Tests"), key="rem_open_surprise", type="primary", use_container_width=True):
                st.session_state["current_page"] = "surprise_test"
                st.rerun()
            if r2.button("✓ " + ("بعد میں دیکھوں گا" if lang == "ur" else "Dismiss for Now"), key="rem_dismiss_surprise", use_container_width=True):
                st.session_state["surprise_reminder_dismissed"] = True
                st.rerun()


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

    # Automatically detect HMAC-signed one-click Admin Email Approval link (?approve_batches=...&sig=...)
    q_approve = st.query_params.get("approve_batches")
    q_sig = st.query_params.get("sig")
    if q_approve and q_sig:
        from services.admin_email_approval_service import _effective_secret, verify_signed_approval_token

        try:
            verified = verify_signed_approval_token(
                str(q_approve), str(q_sig), _effective_secret(load_settings())
            )
            st.session_state["pending_email_approval"] = verified
        except ValueError as exc:
            st.session_state["email_approval_error"] = str(exc)
        try:
            st.query_params.clear()
        except Exception:
            pass

    _inject_styles(
        st.session_state["lang"],
        st.session_state.get("theme", "sage"),
        st.session_state.get("font_level", "normal"),
    )
    _inject_busy_logo_overlay(
        st.session_state["lang"],
        st.session_state.get("theme", "sage"),
    )
    st.markdown('<div id="aitutor-page-top-anchor" style="position:relative;top:-60px;"></div>', unsafe_allow_html=True)
    ctx = _build_services()

    # Execute verified one-click Admin Email Approval automatically once Admin is signed in
    pending_email_app = st.session_state.get("pending_email_approval")
    session = st.session_state.get("auth_session")
    if pending_email_app:
        if session and session.role == "admin":
            bids = pending_email_app["batch_ids"]
            dec = pending_email_app["decision"]
            processed = 0
            for bid in bids:
                try:
                    ctx["repo"].review_generated_quiz_batch(session.user_id, session.role, bid, dec)
                    processed += 1
                except Exception:
                    pass
            ctx["repo"].log_app_audit(
                session.user_id,
                "email_one_click_review",
                "generated_quiz_batches",
                "allowed",
                {"decision": dec, "count": processed, "batch_ids": bids},
            )
            st.session_state.pop("pending_email_approval", None)
            action_lbl = "approved & published" if dec == "published" else "rejected"
            st.session_state["email_approval_executed_msg"] = (
                f"✅ One-Click Email Approval Complete: {processed} batch(es) {action_lbl}!"
            )
            st.session_state["current_page"] = "admin"
        else:
            st.info(
                f"📧 **Verified Email Approval Link ({len(pending_email_app['batch_ids'])} batch(es)):** "
                "Please sign in with your Administrator account to automatically complete approval."
            )
            st.session_state["current_page"] = "welcome"

    email_err = st.session_state.pop("email_approval_error", None)
    if email_err:
        st.error(f"Email Approval Link Error: {email_err}")
    _render_sidebar(ctx)
    _render_top_timer_and_surprise_banner(ctx)
    _render_floating_help_tutor_widget(ctx)

    page = st.session_state.get("current_page", "welcome")
    routes = {
        "welcome": render_welcome_auth,
        "reset_password": render_password_reset_complete,
        "onboarding": render_onboarding,
        "dashboard": render_dashboard,
        "subjects": render_subjects_lessons,
        "diagnostic": render_diagnostic_and_plan,
        "assessments": render_assessments_page,
        "surprise_test": render_surprise_test_page,
        "tutor": render_tutor_page,
        "help_tutor": render_help_tutor_page,
        "progress_map": render_progress_and_map,
        "mentor": render_mentor_page,
        "admin": render_admin_panel,
    }
    handler = routes.get(page, render_welcome_auth)
    handler(ctx)


if __name__ == "__main__":
    main()
