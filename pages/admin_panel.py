"""Administrator Panel — Curriculum Review/Publishing, Aggregate Analytics & AI Quotas.

Strictly enforces role == 'admin' and does NOT expose private student conversations.
"""

from __future__ import annotations

import streamlit as st

from database.repository import AuthorizationError
from services.i18n import t


def render_admin_panel(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session or session.role != "admin":
        st.error("403 Forbidden: Administrator privileges are required to access this panel.")
        return

    st.header("🛡️ " + t("nav_admin", lang))
    st.caption(
        "Authorized administrators can edit, review, publish, or archive curriculum, inspect aggregate analytics, "
        "and manage free-tier AI budgets. Private learner conversations are not exposed here."
    )

    tab_curr, tab_analytics, tab_ai, tab_audit = st.tabs(
        ["📚 Curriculum Workflow", "📊 Aggregate Analytics", "⚙️ AI Free-Tier Budgets", "📜 Audit Logs"]
    )

    with tab_curr:
        topics = curriculum.list_all_topics(include_unpublished=True)
        topic_map = {f"{t_item['subject_id'].upper()} | {t_item['id']} ({t_item['status']})": t_item for t_item in topics}
        selected_label = st.selectbox("Select Topic to Edit / Review / Publish", options=list(topic_map.keys()))
        topic = topic_map[selected_label]

        with st.form(f"admin_edit_{topic['id']}"):
            title_en = st.text_input("Title (English)", value=topic["title_en"])
            title_ur = st.text_input("Title (Urdu)", value=topic["title_ur"])
            exp_en = st.text_area("Explanation (English)", value=topic["explanation_en"], height=120)
            exp_ur = st.text_area("Explanation (Urdu)", value=topic["explanation_ur"], height=120)
            new_status = st.selectbox(
                "Publication Status",
                options=["draft", "in_review", "published", "archived"],
                index=["draft", "in_review", "published", "archived"].index(topic.get("status", "published")),
            )
            change_summary = st.text_input("Change Summary", placeholder="e.g., Clarified example for beginners")
            saved = st.form_submit_button("Save Version & Update Status", type="primary")
            if saved:
                try:
                    updated = curriculum.admin_update_topic(
                        actor_user_id=session.user_id,
                        actor_role=session.role,
                        topic_id=topic["id"],
                        updates={
                            "title_en": title_en.strip(),
                            "title_ur": title_ur.strip(),
                            "explanation_en": exp_en.strip(),
                            "explanation_ur": exp_ur.strip(),
                        },
                        new_status=new_status,
                        change_summary=change_summary.strip(),
                    )
                    st.success(f"Saved topic '{topic['id']}' as v{updated['curriculum_version']} ({updated['status']}).")
                    st.rerun()
                except AuthorizationError as exc:
                    st.error(str(exc))

    with tab_analytics:
        stats = repo.get_admin_aggregate_analytics(session.user_id, session.role)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Registered Students", stats["total_students"])
        c2.metric("Onboarded Students", stats["onboarded_students"])
        c3.metric("Assessments Taken", stats["total_assessments_taken"])
        c4.metric("AI Requests Logged", stats["total_ai_requests"])
        st.caption(f"AI quota/rate-limit events recorded: {stats['ai_quota_events']}")

    with tab_ai:
        st.info("Paid AI fallbacks are permanently disabled (`allow_paid_fallback = FALSE`).")
        configs = repo.get_provider_configs()
        for cfg in configs:
            with st.form(f"cfg_{cfg['provider_name']}"):
                st.subheader(f"Provider: {cfg['provider_name'].upper()}")
                enabled = st.checkbox("Enabled", value=bool(cfg["enabled"]))
                priority = st.number_input("Priority Order (1 = first)", min_value=1, max_value=5, value=int(cfg["priority_order"]))
                model_id = st.text_input("Free-Tier Model ID", value=cfg["free_model_id"])
                daily_limit = st.number_input("Daily Request Limit", min_value=10, max_value=5000, value=int(cfg["daily_request_limit"]))
                if st.form_submit_button("Update Provider Config"):
                    repo.update_provider_config(
                        session.user_id, session.role, cfg["provider_name"], enabled, int(priority), int(daily_limit), model_id
                    )
                    st.success(f"Updated {cfg['provider_name']} configuration.")
                    st.rerun()

    with tab_audit:
        logs = repo.list_curriculum_audit_logs(session.user_id, session.role, limit=25)
        if not logs:
            st.info("No curriculum edits have been logged yet.")
        else:
            for log in logs:
                st.write(f"• `{log['created_at'][:16]}` | **{log['action']}** on `{log['entity_id']}` by `{log['actor_id']}`")
