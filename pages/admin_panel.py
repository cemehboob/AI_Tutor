"""Administrator Panel — Users & Token Control, Nightly 00:00 Quiz Job, Approval Queue, AI Config & Logs.

Strictly enforces role == 'admin'.
"""

from __future__ import annotations

import streamlit as st

from ai_providers.base import AIProviderError, AIRequest
from ai_providers.gemini_adapter import GeminiAdapter
from ai_providers.groq_adapter import GroqAdapter
from config import redact_secrets
from database.repository import AuthorizationError
from services.i18n import pick_lang, t
from services.quiz_generator_service import QuizGeneratorService


def render_admin_panel(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]

    if not session or session.role != "admin":
        st.error("403 Forbidden: Administrator privileges are required to access this panel.")
        return

    st.header("🛡️ " + t("nav_admin", lang))

    # Top aggregate KPI strip (including live Need Approval counter)
    stats = repo.get_admin_aggregate_analytics(session.user_id, session.role)
    pending_batches = repo.list_generated_quiz_batches(status="in_review", limit=50)
    need_approval_count = len(pending_batches)

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Students", stats.get("total_students", 0))
    k2.metric("Onboarded", stats.get("onboarded_students", 0))
    k3.metric("Assessments", stats.get("total_assessments_taken", 0))
    k4.metric("AI Requests", stats.get("total_ai_requests", 0))
    k5.metric("Quota Events", stats.get("ai_quota_events", 0))
    k6.metric("Need Approval", need_approval_count)

    # Display one-click email approval confirmation if just executed
    email_exec = st.session_state.pop("email_approval_executed_msg", None)
    if email_exec:
        st.success(email_exec)

    # Wrap admin tabs onto multiple rows so ALL tabs (incl. Home Charts) are always visible, never hidden off-screen
    st.markdown(
        """
        <style>
        div[data-testid="stTabs"] div[data-baseweb="tab-list"],
        div[data-testid="stTabs"] [role="tablist"] {
            flex-wrap: wrap !important;
            overflow: visible !important;
            row-gap: 4px;
        }
        div[data-testid="stTabs"] [role="tablist"] button[role="tab"] {
            flex: 0 0 auto !important;
            padding: 6px 12px !important;
        }
        div[data-testid="stTabs"] div[data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] div[data-baseweb="tab-border"] {
            display: none !important;
        }
        div[data-testid="stTabs"] [role="tablist"] button[aria-selected="true"] {
            border-bottom: 3px solid #3A6F70 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    tab_users, tab_nightly, tab_review, tab_ai, tab_surprise, tab_ai_led, tab_home_charts, tab_logs = st.tabs(
        [
            "👥 Users & Tokens",
            "⏰ Nightly Quiz Job",
            f"✅ Approvals ({need_approval_count}) & Curriculum",
            "⚙️ AI Models",
            "⚡ Surprise Tests",
            "🤖 AI-Led Policies",
            "📊 Home Charts & Schedule",
            "📜 Logs",
        ]
    )

    # =========================================================================
    # TAB 1: USERS OVERVIEW, ACTIVITIES & PER-USER AI TOKEN CONTROL
    # =========================================================================
    with tab_users:
        st.subheader("Registered Users & Per-User AI Token Controls")
        users = repo.list_users_overview(session.user_id, session.role)
        if not users:
            st.info("No users found (or run migration 003 in Supabase to enable get_admin_users_overview).")
        else:
            for u in users:
                with st.expander(
                    f"👤 {u.get('display_name', 'Learner')} ({u.get('email', '—')}) | Role: {u.get('role')} | "
                    f"Assessments: {u.get('assessments_count', 0)} | 24h Tokens: {u.get('tokens_used_24h', 0)}",
                    expanded=False,
                ):
                    st.caption(
                        f"Age Range: `{u.get('age_range') or '—'}` | Mode: `{u.get('current_learning_mode') or '—'}` | "
                        f"Language: `{u.get('preferred_language', 'en')}` | Joined: `{str(u.get('created_at', ''))[:16]}`"
                    )
                    with st.form(f"user_quota_{u['id']}"):
                        c1, c2, c3 = st.columns(3)
                        ai_on = c1.checkbox("AI Access Enabled", value=bool(u.get("ai_enabled", True)))
                        req_lim = c2.number_input(
                            "Daily AI Requests Limit",
                            min_value=0,
                            max_value=500,
                            value=int(u.get("daily_request_limit", 30)),
                        )
                        tok_lim = c3.number_input(
                            "Daily AI Token Limit",
                            min_value=0,
                            max_value=200000,
                            step=500,
                            value=int(u.get("daily_token_limit", 15000)),
                        )
                        if st.form_submit_button("Save User AI Quota", type="primary"):
                            repo.upsert_user_ai_quota(
                                session.user_id, session.role, u["id"], ai_on, int(req_lim), int(tok_lim)
                            )
                            st.success(f"Updated AI quota for {u.get('email')}.")
                            st.rerun()

        st.divider()
        st.subheader("Recent Learner Activities (Academic Events)")
        activities = repo.list_recent_activities_admin(session.user_id, session.role, limit=30)
        if not activities:
            st.info("No learner activities recorded yet.")
        else:
            for act in activities:
                st.write(
                    f"• `{str(act.get('created_at', ''))[:16]}` | **{act.get('display_name') or act.get('email') or 'User'}** "
                    f"→ `{act.get('activity_type')}` ({act.get('subject_id') or '—'} / {act.get('topic_id') or '—'})"
                )

    # =========================================================================
    # TAB 2: NIGHTLY 00:00 QUIZ GENERATOR & PER-SUBJECT APPROVAL POLICIES
    # =========================================================================
    with tab_nightly:
        st.subheader("Daily 00:00 UTC Quiz & Practice Generator")
        job_cfg = repo.get_nightly_job_config()
        current_mode = job_cfg.get("mode", "automatic")

        col_j1, col_j2 = st.columns([2, 1])
        with col_j1:
            new_mode = st.radio(
                "Execution Mode (00:00 UTC Daily Job)",
                options=["automatic", "manual"],
                index=0 if current_mode == "automatic" else 1,
                format_func=lambda m: (
                    "Automatic — Run daily at 00:00 UTC via GitHub Actions cron"
                    if m == "automatic"
                    else "Manual Only — Scheduled 00:00 runs are paused until triggered by Admin"
                ),
                key="admin_nightly_mode_radio",
            )
            cur_q_per_subj = int(job_cfg.get("questions_per_subject", 2))
            new_q_per_subj = st.number_input(
                "Target Batches per Subject per Run (system retries/rotates topics to fulfill counter without duplicates)",
                min_value=1,
                max_value=10,
                value=cur_q_per_subj,
                step=1,
                key="admin_nightly_q_per_subj",
            )
            cur_email_en = bool(job_cfg.get("email_approval_enabled", False))
            new_email_en = st.checkbox(
                "📧 Enable Email to Admin for Approval of Generated Quizzes & Practice Tests",
                value=cur_email_en,
                key="admin_nightly_email_approval_toggle",
                help="When enabled, an email with all pending questions, options, answers, and a one-click Approve link is sent to ADMIN_NOTIFICATION_EMAIL after generation.",
            )
            if (
                new_mode != current_mode
                or int(new_q_per_subj) != cur_q_per_subj
                or new_email_en != cur_email_en
            ):
                repo.update_nightly_job_config(
                    session.user_id,
                    session.role,
                    mode=new_mode,
                    questions_per_subject=int(new_q_per_subj),
                    email_approval_enabled=new_email_en,
                )
                st.success(
                    f"Generator settings updated (mode='{new_mode}', target={int(new_q_per_subj)}/subject, "
                    f"approval email={'Enabled' if new_email_en else 'Disabled'})."
                )
                st.rerun()
            st.caption(f"Last Run: `{job_cfg.get('last_run_at') or 'Never'}`")

        with col_j2:
            if st.button("▶️ Run Generator Now (Manual)", type="primary", use_container_width=True):
                gen = QuizGeneratorService(
                    repo=repo,
                    curriculum_service=curriculum,
                    provider_manager=ctx.get("provider_manager"),
                )
                res = gen.run_generation_job(
                    session.user_id, session.role, trigger_mode="manual", force_new_topics=True
                )
                in_rev_batches = [b for b in res.get("batches", []) if b.get("status") == "in_review"]
                if in_rev_batches and cur_email_en:
                    from services.admin_email_approval_service import send_approval_email

                    res["email_status"] = send_approval_email(ctx["settings"], in_rev_batches)
                elif in_rev_batches and not cur_email_en:
                    res["email_status"] = {
                        "sent": False,
                        "reason": "Admin approval email is currently disabled (enable the checkbox on the left to send automatically).",
                    }
                st.session_state["last_gen_job_summary"] = res
                st.rerun()

        last_gen = st.session_state.pop("last_gen_job_summary", None)
        if last_gen:
            in_rev = last_gen.get("created_in_review", 0)
            auto_pub = last_gen.get("created_published", 0)
            skp = last_gen.get("skipped_duplicates", 0)
            st.success(
                f"Generation complete: **{in_rev}** batch(es) sent to Approval Queue, "
                f"**{auto_pub}** batch(es) auto-published, and **{skp}** duplicate(s) skipped."
            )
            email_st = last_gen.get("email_status")
            if email_st:
                if email_st.get("sent"):
                    st.info(f"📧 {email_st['reason']}")
                else:
                    st.caption(f"📧 Email Notification: {email_st.get('reason')}")
            if in_rev == 0 and auto_pub > 0:
                st.info(
                    "Note: Batches were auto-published because 'Require Admin Approval' is unchecked for those subjects below. "
                    "Tick 'Require Admin Approval' (and click Save) for any subject whose batches should wait in the Approval Queue."
                )

        st.divider()
        st.subheader("Per-Subject Approval vs Auto-Publish Rules")
        st.caption(
            "Subjects with 'Require Admin Approval' ticked will NEVER auto-publish generated quizzes/practice tests; "
            "they will wait in the Approval Queue until an administrator publishes them."
        )

        policies_map = {p["subject_id"]: p for p in repo.list_subject_generation_policies()}
        subjects = curriculum.list_subjects()

        # Initialize per-subject checkbox states from DB on first load
        for subj in subjects:
            sid = subj["id"]
            pol = policies_map.get(sid, {"auto_generate_enabled": True, "require_admin_approval": True})
            if f"pol_gen_{sid}" not in st.session_state:
                st.session_state[f"pol_gen_{sid}"] = bool(pol.get("auto_generate_enabled", True))
            if f"pol_app_{sid}" not in st.session_state:
                st.session_state[f"pol_app_{sid}"] = bool(pol.get("require_admin_approval", True))

        def _toggle_all_gen() -> None:
            val = bool(st.session_state.get("pol_select_all_gen", True))
            for s_item in subjects:
                st.session_state[f"pol_gen_{s_item['id']}"] = val

        def _toggle_all_app() -> None:
            val = bool(st.session_state.get("pol_select_all_app", True))
            for s_item in subjects:
                st.session_state[f"pol_app_{s_item['id']}"] = val

        all_gen_checked = all(bool(st.session_state.get(f"pol_gen_{s['id']}", True)) for s in subjects) if subjects else False
        all_app_checked = all(bool(st.session_state.get(f"pol_app_{s['id']}", True)) for s in subjects) if subjects else False

        hdr_name, hdr_gen, hdr_app = st.columns([2, 1.3, 1.7])
        hdr_name.markdown("**Subject**")
        hdr_gen.checkbox(
            "Select All Generation",
            value=all_gen_checked,
            key="pol_select_all_gen",
            on_change=_toggle_all_gen,
        )
        hdr_app.checkbox(
            "Select All Require Approval",
            value=all_app_checked,
            key="pol_select_all_app",
            on_change=_toggle_all_app,
        )

        with st.form("subject_policies_form"):
            updated_policies: list[tuple[str, bool, bool]] = []
            for subj in subjects:
                sid = subj["id"]
                c_name, c_gen, c_app = st.columns([2, 1.3, 1.7])
                c_name.write(f"**{subj.get('icon', '📘')} {pick_lang(subj, 'name', lang)}**")
                en_gen = c_gen.checkbox(
                    "Enable Generation",
                    key=f"pol_gen_{sid}",
                )
                req_app = c_app.checkbox(
                    "Require Admin Approval (unchecked = Auto-Publish)",
                    key=f"pol_app_{sid}",
                )
                updated_policies.append((sid, en_gen, req_app))

            if st.form_submit_button("Save Subject Approval Policies", type="primary", use_container_width=True):
                for sid, en_gen, req_app in updated_policies:
                    repo.upsert_subject_generation_policy(session.user_id, session.role, sid, en_gen, req_app)
                st.success("Saved per-subject quiz generation & approval policies.")
                st.rerun()

    # =========================================================================
    # TAB 3: QUIZ APPROVAL QUEUE & CURRICULUM PUBLISHING
    # =========================================================================
    with tab_review:
        rq1, rq2 = st.columns([2.4, 1.2], vertical_alignment="center")
        with rq1:
            st.subheader(f"Pending Quiz & Practice Approval Queue ({need_approval_count})")
        with rq2:
            if pending_batches and st.button("📧 Email Pending to Admin", key="send_pending_email_btn", use_container_width=True):
                from services.admin_email_approval_service import send_approval_email

                eres = send_approval_email(ctx["settings"], pending_batches)
                if eres.get("sent"):
                    st.success(eres["reason"])
                else:
                    st.warning(eres["reason"])
        if not pending_batches:
            st.info("No generated quizzes or practice tests are waiting for admin approval.")
        else:
            # Bulk Selection & Bulk Approve/Reject Controls
            if st.session_state.pop("_reset_sel_all_batches", False):
                st.session_state["sel_all_pending_batches"] = False
            for b in pending_batches:
                if f"sel_batch_{b['id']}" not in st.session_state:
                    st.session_state[f"sel_batch_{b['id']}"] = False

            def _toggle_all_batches() -> None:
                val = bool(st.session_state.get("sel_all_pending_batches", False))
                for b_item in pending_batches:
                    st.session_state[f"sel_batch_{b_item['id']}"] = val

            all_batches_sel = all(bool(st.session_state.get(f"sel_batch_{b['id']}", False)) for b in pending_batches)
            bc1, bc2, bc3 = st.columns([1.4, 1.4, 1.2], vertical_alignment="center")
            bc1.checkbox(
                f"Select All Pending ({len(pending_batches)})",
                value=all_batches_sel,
                key="sel_all_pending_batches",
                on_change=_toggle_all_batches,
            )
            selected_batch_ids = [
                b["id"] for b in pending_batches if bool(st.session_state.get(f"sel_batch_{b['id']}", False))
            ]
            if bc2.button(
                f"✅ Bulk Approve & Publish ({len(selected_batch_ids)})",
                key="bulk_approve_batches_btn",
                type="primary",
                disabled=len(selected_batch_ids) == 0,
                use_container_width=True,
            ):
                for bid in selected_batch_ids:
                    repo.review_generated_quiz_batch(session.user_id, session.role, bid, "published")
                    st.session_state.pop(f"sel_batch_{bid}", None)
                st.session_state["_reset_sel_all_batches"] = True
                st.success(f"Approved & published {len(selected_batch_ids)} batch(es)!")
                st.rerun()
            if bc3.button(
                f"❌ Bulk Reject ({len(selected_batch_ids)})",
                key="bulk_reject_batches_btn",
                disabled=len(selected_batch_ids) == 0,
                use_container_width=True,
            ):
                for bid in selected_batch_ids:
                    repo.review_generated_quiz_batch(session.user_id, session.role, bid, "rejected")
                    st.session_state.pop(f"sel_batch_{bid}", None)
                st.session_state["_reset_sel_all_batches"] = True
                st.warning(f"Rejected {len(selected_batch_ids)} batch(es).")
                st.rerun()

            for b in pending_batches:
                row_chk, row_exp = st.columns([0.12, 1.88], vertical_alignment="top")
                with row_chk:
                    st.checkbox("Select", key=f"sel_batch_{b['id']}", label_visibility="collapsed")
                with row_exp:
                    with st.expander(
                        f"📝 [{b['subject_id'].upper()}] {b['batch_type'].title()} for `{b['topic_id']}` "
                        f"({len(b.get('questions', []))} items | {str(b.get('created_at', ''))[:16]})",
                        expanded=False,
                    ):
                        for q_idx, q in enumerate(b.get("questions", []), start=1):
                            st.markdown(f"**Q{q_idx} (EN):** {q.get('prompt_en', '')}")
                            st.markdown(f"**Q{q_idx} (UR):** {q.get('prompt_ur', '')}")
                            correct_key = str(q.get("correct_answer") or "").strip().upper()
                            correct_label = correct_key
                            opts = q.get("options", [])
                            if opts:
                                for o in opts:
                                    o_key = str(o.get("key", "")).strip().upper()
                                    is_right = o_key == correct_key
                                    mark = "✅" if is_right else "•"
                                    if is_right:
                                        correct_label = f"{o_key} — {o.get('en', '')} / {o.get('ur', '')}"
                                    st.write(f"  {mark} **{o_key}:** {o.get('en', '')} | {o.get('ur', '')}")
                            st.success(f"**Correct Answer:** {correct_label}")
                            if q.get("explanation_en") or q.get("explanation_ur"):
                                st.caption(
                                    f"**Explanation (EN):** {q.get('explanation_en', '')}  \n"
                                    f"**وضاحت (UR):** {q.get('explanation_ur', '')}"
                                )
                            st.divider()
                        b1, b2 = st.columns(2)
                        if b1.button("✅ Approve & Publish", key=f"pub_batch_{b['id']}", type="primary", use_container_width=True):
                            repo.review_generated_quiz_batch(session.user_id, session.role, b["id"], "published")
                            st.session_state.pop(f"sel_batch_{b['id']}", None)
                            st.success("Batch published!")
                            st.rerun()
                        if b2.button("❌ Reject", key=f"rej_batch_{b['id']}", use_container_width=True):
                            repo.review_generated_quiz_batch(session.user_id, session.role, b["id"], "rejected")
                            st.session_state.pop(f"sel_batch_{b['id']}", None)
                            st.warning("Batch rejected.")
                            st.rerun()

        st.divider()
        st.subheader("Curriculum Topic Editor & Publication Workflow")
        topics = curriculum.list_all_topics(include_unpublished=True)
        topic_map = {f"{t_item['subject_id'].upper()} | {t_item['id']} ({t_item['status']})": t_item for t_item in topics}
        selected_label = st.selectbox("Select Topic to Edit / Review / Publish", options=list(topic_map.keys()))
        topic = topic_map[selected_label]

        with st.form(f"admin_edit_{topic['id']}"):
            title_en = st.text_input("Title (English)", value=topic["title_en"])
            title_ur = st.text_input("Title (Urdu)", value=topic["title_ur"])
            exp_en = st.text_area("Explanation (English)", value=topic["explanation_en"], height=110)
            exp_ur = st.text_area("Explanation (Urdu)", value=topic["explanation_ur"], height=110)
            new_status = st.selectbox(
                "Publication Status",
                options=["draft", "in_review", "published", "archived"],
                index=["draft", "in_review", "published", "archived"].index(topic.get("status", "published")),
            )
            change_summary = st.text_input("Change Summary", placeholder="e.g., Clarified example for beginners")
            if st.form_submit_button("Save Version & Update Status", type="primary"):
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
                except Exception as exc:
                    st.error(f"Could not save curriculum topic update: {exc}")

    # =========================================================================
    # TAB 4: AI MODEL CONFIGURATION, GLOBAL FREE-TIER BUDGETS & DIAGNOSTIC LIMIT
    # =========================================================================
    with tab_ai:
        pol_col1, pol_col2 = st.columns(2)
        window_labels = {
            1: "Per Day (1 day)",
            7: "Per Week (7 days)",
            15: "Per 15 Days",
            30: "Per Month (30 days)",
        }

        with pol_col1:
            st.subheader("🧭 Diagnostic Retake Limit")
            diag_pol = repo.get_diagnostic_policy()
            d_opts = sorted(set([1, 7, 15, 30, int(diag_pol.get("window_days", 7))]))
            with st.form("admin_diag_policy_form"):
                max_att = st.number_input(
                    "Max Diagnostic Attempts per Student",
                    min_value=1,
                    max_value=20,
                    value=int(diag_pol.get("max_attempts", 2)),
                )
                win_days = st.selectbox(
                    "Diagnostic Time Window",
                    options=d_opts,
                    index=d_opts.index(int(diag_pol.get("window_days", 7))),
                    format_func=lambda d: window_labels.get(d, f"Per {d} Days"),
                )
                if st.form_submit_button("Save Diagnostic Limit", type="primary", use_container_width=True):
                    repo.update_diagnostic_policy(session.user_id, session.role, int(max_att), int(win_days))
                    st.success(f"Diagnostic limit: {int(max_att)} per {int(win_days)} day(s).")
                    st.rerun()

        with pol_col2:
            st.subheader("🔄 Plan Regeneration Limit")
            regen_pol = repo.get_plan_regeneration_policy()
            r_opts = sorted(set([1, 7, 15, 30, int(regen_pol.get("window_days", 7))]))
            with st.form("admin_regen_policy_form"):
                max_regen = st.number_input(
                    "Max Plan Regenerations per Student",
                    min_value=1,
                    max_value=20,
                    value=int(regen_pol.get("max_attempts", 2)),
                )
                regen_win = st.selectbox(
                    "Regeneration Time Window",
                    options=r_opts,
                    index=r_opts.index(int(regen_pol.get("window_days", 7))),
                    format_func=lambda d: window_labels.get(d, f"Per {d} Days"),
                )
                if st.form_submit_button("Save Regeneration Limit", type="primary", use_container_width=True):
                    repo.update_plan_regeneration_policy(session.user_id, session.role, int(max_regen), int(regen_win))
                    st.success(f"Plan regeneration limit: {int(max_regen)} per {int(regen_win)} day(s).")
                    st.rerun()

        st.divider()
        st.info("Paid AI fallbacks are permanently disabled (`allow_paid_fallback = FALSE`).")
        settings = ctx["settings"]
        configs = repo.get_provider_configs()
        for cfg in configs:
            pname = cfg["provider_name"]
            with st.form(f"cfg_{pname}"):
                st.subheader(f"Provider: {pname.upper()}")
                enabled = st.checkbox("Enabled", value=bool(cfg["enabled"]))
                priority = st.number_input("Priority Order (1 = first)", min_value=1, max_value=5, value=int(cfg["priority_order"]))
                model_id = st.text_input("Free-Tier Model ID", value=cfg["free_model_id"])
                daily_limit = st.number_input("Daily Request Limit", min_value=10, max_value=5000, value=int(cfg["daily_request_limit"]))
                b_save, b_test = st.columns(2)
                save_clicked = b_save.form_submit_button("💾 Update Provider Config", type="primary", use_container_width=True)
                test_clicked = b_test.form_submit_button("🧪 Test Model Connection", use_container_width=True)

                if save_clicked:
                    repo.update_provider_config(
                        session.user_id, session.role, pname, enabled, int(priority), int(daily_limit), model_id
                    )
                    st.success(f"Updated {pname.upper()} configuration to `{model_id.strip()}`.")
                    st.rerun()

                if test_clicked:
                    test_model = model_id.strip()
                    if pname == "groq":
                        adapter = GroqAdapter(
                            api_key=settings.groq_api_key,
                            model=test_model,
                            timeout_seconds=settings.ai_request_timeout_seconds,
                        )
                    elif pname == "gemini":
                        adapter = GeminiAdapter(
                            api_key=settings.gemini_api_key,
                            model=test_model,
                            timeout_seconds=settings.ai_request_timeout_seconds,
                        )
                    else:
                        adapter = None

                    if adapter is None or not adapter.is_configured():
                        st.warning(f"{pname.upper()} API key is not configured in secrets/environment.")
                    else:
                        with st.spinner(f"Testing {pname.upper()} model `{test_model}`..."):
                            try:
                                resp = adapter.generate(
                                    AIRequest(
                                        system_prompt="You are a concise health-check responder.",
                                        user_prompt="Reply with 'OK' and confirm you are ready in under 8 words.",
                                        max_tokens=256,
                                        temperature=0.0,
                                        feature="tutor",
                                    )
                                )
                                st.success(
                                    f"✅ {pname.upper()} (`{resp.model}`) responded in **{resp.latency_ms} ms** "
                                    f"({resp.total_tokens} tokens): \"{resp.text[:140]}\""
                                )
                                repo.log_app_audit(
                                    session.user_id, "test_ai_model", f"{pname}:{resp.model}", "allowed", {"latency_ms": resp.latency_ms}
                                )
                            except AIProviderError as exc:
                                safe_err = redact_secrets(str(exc), [settings.groq_api_key, settings.gemini_api_key])
                                st.error(f"❌ {pname.upper()} (`{test_model}`) test failed [{exc.code}]: {safe_err}")
                                repo.log_app_audit(
                                    session.user_id, "test_ai_model", f"{pname}:{test_model}", "error", {"code": exc.code}
                                )

    # =========================================================================
    # TAB 5: SURPRISE TEST CONFIGURATION, AGGREGATE ANALYTICS & AUDITED OVERRIDES
    # =========================================================================
    with tab_surprise:
        st.subheader("⚡ Surprise Test Configuration & Governance")
        st.caption(
            "Configure automatic surprise test generation, 48-hour default availability, reminders, and zero-cost AI token limits. "
            "All changes and overrides are recorded in the audit log."
        )

        # Aggregate-only KPI strip (no private student responses exposed)
        st_stats = repo.get_admin_surprise_test_analytics(session.user_id, session.role)
        sk1, sk2, sk3, sk4, sk5, sk6 = st.columns(6)
        sk1.metric("Assigned", st_stats.get("total_assigned", 0))
        sk2.metric("Attempted", st_stats.get("total_attempted", 0))
        sk3.metric("Skipped", st_stats.get("total_skipped", 0))
        sk4.metric("Pending", st_stats.get("total_pending", 0))
        sk5.metric("Interrupted", st_stats.get("total_interrupted", 0))
        sk6.metric("AI Tokens", st_stats.get("total_ai_tokens", 0))

        by_subj = st_stats.get("by_subject") or []
        if by_subj:
            st.markdown("#### 📊 Subject-Wise Aggregate Performance")
            st.dataframe(by_subj, use_container_width=True, hide_index=True)

        st.divider()
        cfg = repo.get_surprise_test_config()
        all_subjects = curriculum.list_subjects()
        all_subject_ids = [s["id"] for s in all_subjects]
        age_options = ["6-9", "10-13", "14-17", "18-24", "25+"]

        with st.form("admin_surprise_test_config_form"):
            st.markdown("#### ⚙️ Policy Settings")
            c1, c2, c3 = st.columns(3)
            enabled = c1.checkbox("Enable Surprise Tests", value=bool(cfg.get("enabled", True)))
            allow_reassign = c2.checkbox("Allow Admin Reassignment", value=bool(cfg.get("allow_reassignment", True)))
            min_activities = c3.number_input(
                "Min Covered Topics Required", min_value=1, max_value=20, value=int(cfg.get("min_learning_activities", 1))
            )

            c4, c5, c6 = st.columns(3)
            avail_hours = c4.number_input(
                "Availability Window (hours, default 48)", min_value=1, max_value=336, value=int(cfg.get("availability_hours", 48))
            )
            min_interval_hours = c5.number_input(
                "Min Interval Between Tests (hours)", min_value=1, max_value=336, value=int(cfg.get("min_interval_hours", 48))
            )
            max_pending = c6.number_input(
                "Max Pending Tests per Student", min_value=1, max_value=5, value=int(cfg.get("max_pending_tests", 2))
            )

            c7, c8, c9 = st.columns(3)
            q_per_test = c7.number_input(
                "Questions per Test", min_value=1, max_value=15, value=int(cfg.get("questions_per_test", 5))
            )
            duration_min = c8.number_input(
                "Test Duration (minutes)", min_value=5, max_value=60, value=int(cfg.get("duration_minutes", 12))
            )
            gen_freq_h = c9.number_input(
                "Generation Frequency (hours)", min_value=1, max_value=336, value=int(cfg.get("generation_frequency_hours", 48))
            )

            c10, c11, c12 = st.columns(3)
            first_rem_h = c10.number_input(
                "First Reminder (hours after assign)", min_value=1, max_value=168, value=int(cfg.get("first_reminder_hours", 24))
            )
            final_rem_h = c11.number_input(
                "Final Reminder (hours before expiry)", min_value=1, max_value=48, value=int(cfg.get("final_reminder_hours", 6))
            )
            max_retries = c12.number_input(
                "Max AI Generation Retries", min_value=0, max_value=5, value=int(cfg.get("max_generation_retries", 2))
            )

            c13, c14 = st.columns(2)
            max_gen_tok = c13.number_input(
                "Max AI Generation Tokens", min_value=200, max_value=4000, step=100, value=int(cfg.get("max_generation_tokens", 1200))
            )
            max_eval_tok = c14.number_input(
                "Max AI Evaluation Tokens", min_value=100, max_value=2000, step=100, value=int(cfg.get("max_evaluation_tokens", 600))
            )

            eligible_ages = st.multiselect(
                "Eligible Age Ranges",
                options=age_options,
                default=[a for a in (cfg.get("eligible_age_ranges") or age_options) if a in age_options],
            )
            eligible_subjs = st.multiselect(
                "Eligible Subjects (leave empty for all subjects)",
                options=all_subject_ids,
                default=[s for s in (cfg.get("eligible_subject_ids") or []) if s in all_subject_ids],
            )

            if st.form_submit_button("💾 Save Surprise Test Configuration", type="primary"):
                repo.update_surprise_test_config(
                    session.user_id,
                    session.role,
                    {
                        "enabled": enabled,
                        "allow_reassignment": allow_reassign,
                        "min_learning_activities": int(min_activities),
                        "availability_hours": int(avail_hours),
                        "min_interval_hours": int(min_interval_hours),
                        "max_pending_tests": int(max_pending),
                        "questions_per_test": int(q_per_test),
                        "duration_minutes": int(duration_min),
                        "generation_frequency_hours": int(gen_freq_h),
                        "first_reminder_hours": int(first_rem_h),
                        "final_reminder_hours": int(final_rem_h),
                        "max_generation_retries": int(max_retries),
                        "max_generation_tokens": int(max_gen_tok),
                        "max_evaluation_tokens": int(max_eval_tok),
                        "eligible_age_ranges": eligible_ages or age_options,
                        "eligible_subject_ids": eligible_subjs,
                    },
                )
                st.success("Surprise Test Configuration saved and audited!")
                st.rerun()

        st.divider()
        st.markdown("#### 🛡️ Audited Assignment Override (Cancel / Reassign)")
        with st.form("admin_surprise_override_form"):
            oc1, oc2 = st.columns([1.6, 1])
            target_aid = oc1.text_input("Assignment ID", placeholder="Paste assignment UUID")
            override_action = oc2.selectbox("Action", options=["reassign", "cancel"])
            override_reason = st.text_input("Audit Reason (required)", placeholder="e.g., Verified connectivity outage during attempt")
            if st.form_submit_button("Execute Audited Override"):
                try:
                    surp_svc = ctx["surprise_service"]
                    surp_svc.admin_override_assignment(
                        session.user_id, session.role, target_aid.strip(), override_action, override_reason.strip()
                    )
                    st.success(f"Override '{override_action}' completed and logged to audit trail.")
                except Exception as exc:
                    st.error(str(exc))

    # =========================================================================
    # TAB 6: AI-LED LEARNING POLICIES & AGGREGATE MONITORING
    # =========================================================================
    with tab_ai_led:
        st.subheader("🤖 AI-Led Learning Policies & Aggregate Monitoring")
        st.caption(
            "Configure the 6 educational boundary areas guiding the Next-Step Decision Engine. "
            "All policy updates are versioned in the database and recorded in the audit log."
        )

        # Aggregate-only KPI strip (zero private student content exposed)
        al_stats = repo.get_admin_ai_led_analytics(session.user_id, session.role)
        ak1, ak2, ak3, ak4, ak5, ak6 = st.columns(6)
        ak1.metric("AI-Led Students", al_stats.get("ai_led_students", 0))
        ak2.metric("Active Plans", al_stats.get("active_plans", 0))
        ak3.metric("Recommendations", al_stats.get("total_recommendations", 0))
        ak4.metric("Accepted/Done", al_stats.get("accepted_recommendations", 0))
        ak5.metric("Postponed", al_stats.get("postponed_recommendations", 0))
        ak6.metric("AI / Fallback", f"{al_stats.get('ai_decisions', 0)} / {al_stats.get('fallback_decisions', 0)}")

        st.divider()
        pol = repo.get_ai_learning_policy()
        bands = pol.get("performance_bands") or {"gap_below": 40, "developing_below": 60, "progressing_below": 80, "strong_below": 90}
        st.caption(f"Active Policy Version: **v{pol.get('version', 1)}** | Last Updated: `{str(pol.get('updated_at') or 'Default')[:16]}`")

        with st.form("admin_ai_led_policies_form"):
            st.markdown("#### 1. Learning Progression & Mastery Evidence")
            p1, p2, p3 = st.columns(3)
            min_prog_score = p1.number_input("Min Progression Score (%)", min_value=30.0, max_value=100.0, value=float(pol.get("min_progression_score", 70.0)), step=5.0)
            min_prog_ev = p2.number_input("Min Evidence Before Progression", min_value=1, max_value=10, value=int(pol.get("min_progression_evidence", 2)))
            max_diff_inc = p3.number_input("Max Difficulty Jump (0-2)", min_value=0, max_value=2, value=int(pol.get("max_difficulty_increase", 1)))

            p4, p5, p6 = st.columns(3)
            req_prereqs = p4.checkbox("Require Prerequisites", value=bool(pol.get("require_prerequisites", True)))
            req_mastery_conf = p5.checkbox("Require Mastery Confirmation", value=bool(pol.get("require_mastery_confirmation", True)))
            req_multi_types = p6.checkbox("Require Multiple Activity Types", value=bool(pol.get("require_multiple_activity_types", True)))

            p7, p8 = st.columns(2)
            min_mastery_acts = p7.number_input("Min Successful Activities for Mastery", min_value=2, max_value=10, value=int(pol.get("min_mastery_activities", 2)))
            rev_trigger = p8.number_input("Revision Trigger Score (%)", min_value=10.0, max_value=90.0, value=float(pol.get("revision_trigger_score", 55.0)), step=5.0)

            st.markdown("#### 2. Recommendation Frequency & Revision Behaviour")
            f1, f2, f3 = st.columns(3)
            prim_cnt = f1.number_input("Primary Recommendations Shown", min_value=1, max_value=3, value=int(pol.get("primary_recommendations_count", 1)))
            min_dur = f2.number_input("Min Study Duration (min)", min_value=5, max_value=60, value=int(pol.get("min_study_duration_min", 10)))
            max_dur = f3.number_input("Max Study Duration (min)", min_value=10, max_value=120, value=int(pol.get("max_study_duration_min", 30)))

            f4, f5, f6 = st.columns(3)
            max_consec = f4.number_input("Max Consecutive Before Break", min_value=1, max_value=10, value=int(pol.get("max_consecutive_before_break", 3)))
            max_rep = f5.number_input("Max Repeated Recommendations", min_value=1, max_value=5, value=int(pol.get("max_repeated_recommendations", 2)))
            rev_days = f6.number_input("Revision Eligibility (days)", min_value=1, max_value=90, value=int(pol.get("revision_interval_days", 7)))

            f7, f8, f9 = st.columns(3)
            rev_enabled = f7.checkbox("Enable Revision Recommendations", value=bool(pol.get("revision_enabled", True)))
            prio_prereq = f8.checkbox("Prioritize Weak Prerequisites", value=bool(pol.get("prioritize_weak_prerequisites", True)))
            allow_post_re = f9.checkbox("Allow Re-recommending Postponed", value=bool(pol.get("allow_postponed_re_recommendation", True)))

            st.markdown("#### 3. Decision Authority & Free-Tier AI Usage Limits")
            a1, a2, a3 = st.columns(3)
            auth_opts = ["guided", "ai_led_standard", "ai_led_strict"]
            cur_auth = pol.get("decision_authority", "ai_led_standard")
            dec_auth = a1.selectbox(
                "Decision Authority",
                options=auth_opts,
                index=auth_opts.index(cur_auth) if cur_auth in auth_opts else 1,
                format_func=lambda v: {
                    "guided": "Guided Recommendation",
                    "ai_led_standard": "AI-Led Standard (Default)",
                    "ai_led_strict": "AI-Led Strict Restrictions",
                }[v],
            )
            daily_ai_rec = a2.number_input("Daily AI Recommendation Limit", min_value=1, max_value=500, value=int(pol.get("daily_ai_recommendation_limit", 20)))
            daily_ai_eval = a3.number_input("Daily AI Evaluation Limit", min_value=1, max_value=500, value=int(pol.get("daily_ai_evaluation_limit", 20)))

            b1, b2, b3, b4 = st.columns(4)
            gap_b = b1.number_input("Gap Below (%)", min_value=10, max_value=60, value=int(bands.get("gap_below", 40)))
            dev_b = b2.number_input("Developing Below (%)", min_value=30, max_value=75, value=int(bands.get("developing_below", 60)))
            prog_b = b3.number_input("Progressing Below (%)", min_value=50, max_value=90, value=int(bands.get("progressing_below", 80)))
            str_b = b4.number_input("Strong Below (%)", min_value=70, max_value=99, value=int(bands.get("strong_below", 90)))

            change_note = st.text_input("Policy Change Note (audited)", placeholder="e.g., Adjusted progression threshold to 75%")

            if st.form_submit_button("💾 Save AI-Led Learning Policies", type="primary"):
                repo.update_ai_learning_policy(
                    session.user_id,
                    session.role,
                    {
                        "min_progression_score": float(min_prog_score),
                        "min_progression_evidence": int(min_prog_ev),
                        "max_difficulty_increase": int(max_diff_inc),
                        "require_prerequisites": req_prereqs,
                        "require_mastery_confirmation": req_mastery_conf,
                        "require_multiple_activity_types": req_multi_types,
                        "min_mastery_activities": int(min_mastery_acts),
                        "revision_trigger_score": float(rev_trigger),
                        "primary_recommendations_count": int(prim_cnt),
                        "min_study_duration_min": int(min_dur),
                        "max_study_duration_min": max(int(min_dur), int(max_dur)),
                        "max_consecutive_before_break": int(max_consec),
                        "max_repeated_recommendations": int(max_rep),
                        "revision_interval_days": int(rev_days),
                        "revision_enabled": rev_enabled,
                        "prioritize_weak_prerequisites": prio_prereq,
                        "allow_postponed_re_recommendation": allow_post_re,
                        "decision_authority": dec_auth,
                        "daily_ai_recommendation_limit": int(daily_ai_rec),
                        "daily_ai_evaluation_limit": int(daily_ai_eval),
                        "performance_bands": {
                            "gap_below": int(gap_b),
                            "developing_below": int(dev_b),
                            "progressing_below": int(prog_b),
                            "strong_below": int(str_b),
                        },
                    },
                    change_note=change_note.strip(),
                )
                st.success("AI-Led Learning Policies saved and versioned!")
                st.rerun()

    # =========================================================================
    # TAB 7: HOME PAGE OVERALL PROGRESS CHART & WEEKLY SCHEDULE
    # =========================================================================
    with tab_home_charts:
        from components.charts import (
            HOME_CHART_TYPES,
            WEEKDAYS,
            build_home_overall_progress_chart,
            resolve_active_home_chart_type,
        )

        st.subheader("📊 Home Page Overall Progress Chart & Weekly Schedule")
        st.caption(
            "Configure the Overall Subject Progress graph displayed on the right side of the student Home page. "
            "Set a fixed style or assign a different chart style for each day of the week."
        )

        hc_cfg = repo.get_home_chart_config()
        active_today_type, today_day_key = resolve_active_home_chart_type(hc_cfg)
        today_day_name = next((d[1] for d in WEEKDAYS if d[0] == today_day_key), today_day_key.title())
        st.info(
            f"📅 **Active Today ({today_day_name}):** {HOME_CHART_TYPES[active_today_type][0]} "
            f"(Mode: `{'Weekly Day-wise Schedule' if hc_cfg.get('schedule_mode') == 'weekly' else 'Fixed Single Chart'}`)"
        )

        chart_keys = list(HOME_CHART_TYPES.keys())
        with st.form("admin_home_chart_schedule_form"):
            hc_enabled = st.checkbox(
                "Show Overall Progress Chart on Student Home Page",
                value=bool(hc_cfg.get("enabled", True)),
            )
            hc_mode = st.radio(
                "Display Schedule Mode",
                options=["weekly", "fixed"],
                index=0 if hc_cfg.get("schedule_mode", "weekly") == "weekly" else 1,
                format_func=lambda m: (
                    "📅 Weekly Day-wise Schedule (Different chart per day)"
                    if m == "weekly"
                    else "📌 Fixed Single Chart Type (Same chart every day)"
                ),
                horizontal=True,
            )
            fixed_choice = st.selectbox(
                "Fixed Chart Style (used when Fixed mode is selected)",
                options=chart_keys,
                index=chart_keys.index(hc_cfg.get("fixed_chart_type", "bar"))
                if hc_cfg.get("fixed_chart_type", "bar") in chart_keys
                else 0,
                format_func=lambda k: HOME_CHART_TYPES[k][0],
            )

            st.markdown("##### 📅 Weekly Day-wise Chart Setup (Monday – Sunday)")
            cur_weekly = hc_cfg.get("weekly_schedule") or {}
            new_weekly: dict[str, str] = {}
            w_col1, w_col2 = st.columns(2)
            for idx_d, (d_key, d_en, _d_ur) in enumerate(WEEKDAYS):
                target_col = w_col1 if idx_d < 4 else w_col2
                cur_val = cur_weekly.get(d_key, "bar")
                if cur_val not in chart_keys:
                    cur_val = "bar"
                with target_col:
                    new_weekly[d_key] = st.selectbox(
                        f"{d_en}",
                        options=chart_keys,
                        index=chart_keys.index(cur_val),
                        format_func=lambda k: HOME_CHART_TYPES[k][0],
                        key=f"admin_hc_day_{d_key}",
                    )

            btn_s1, btn_s2 = st.columns([1.5, 1])
            save_hc = btn_s1.form_submit_button("💾 Save Home Chart Schedule", type="primary", use_container_width=True)
            reset_hc = btn_s2.form_submit_button("🔄 Reset to 7-Day Diverse Rotation", use_container_width=True)

            if save_hc:
                repo.update_home_chart_config(
                    session.user_id,
                    session.role,
                    {
                        "enabled": hc_enabled,
                        "schedule_mode": hc_mode,
                        "fixed_chart_type": fixed_choice,
                        "weekly_schedule": new_weekly,
                    },
                )
                st.session_state.pop("_home_chart_cfg_cache", None)
                st.success("Home page chart configuration saved!")
                st.rerun()
            if reset_hc:
                repo.update_home_chart_config(
                    session.user_id,
                    session.role,
                    {
                        "enabled": True,
                        "schedule_mode": "weekly",
                        "fixed_chart_type": "bar",
                        "weekly_schedule": {
                            "monday": "bar",
                            "tuesday": "radar",
                            "wednesday": "column",
                            "thursday": "donut",
                            "friday": "polar_bar",
                            "saturday": "lollipop",
                            "sunday": "gauge",
                        },
                    },
                )
                st.session_state.pop("_home_chart_cfg_cache", None)
                st.success("Reset to default 7-day diverse chart rotation!")
                st.rerun()

        st.divider()
        st.markdown("##### 👁️ Live Preview of Home Page Progress Chart Styles")
        preview_style = st.selectbox(
            "Preview any chart style",
            options=chart_keys,
            index=chart_keys.index(active_today_type),
            format_func=lambda k: HOME_CHART_TYPES[k][0],
            key="admin_hc_preview_select",
        )
        sample_subjects = [
            {"name": "Mathematics", "score": 82.0},
            {"name": "English", "score": 74.0},
            {"name": "General Science", "score": 68.0},
            {"name": "Urdu", "score": 90.0},
            {"name": "Pakistan Studies", "score": 60.0},
        ]
        st.plotly_chart(
            build_home_overall_progress_chart(sample_subjects, chart_type=preview_style, lang="en"),
            use_container_width=True,
            key="admin_hc_live_preview",
            config={"displaylogo": False},
        )

    # =========================================================================
    # TAB 8: APPLICATION LOGS & CURRICULUM AUDIT LOGS
    # =========================================================================
    with tab_logs:
        col_l1, col_l2 = st.columns(2)
        with col_l1:
            st.subheader("Application & Security Logs")
            app_logs = repo.list_app_audit_logs(session.user_id, session.role, limit=40)
            if not app_logs:
                st.info("No application audit events recorded yet.")
            else:
                for log in app_logs:
                    details = log.get("details_json")
                    detail_str = f" — `{details}`" if details and details != "{}" and details != {} else ""
                    st.write(
                        f"• `{str(log.get('created_at', ''))[:16]}` | **{log.get('action')}** on `{log.get('resource')}` "
                        f"→ `{log.get('outcome')}`{detail_str}"
                    )
        with col_l2:
            st.subheader("Curriculum Audit Logs")
            curr_logs = repo.list_curriculum_audit_logs(session.user_id, session.role, limit=40)
            if not curr_logs:
                st.info("No curriculum audit logs yet.")
            else:
                for log in curr_logs:
                    st.write(
                        f"• `{str(log.get('created_at', ''))[:16]}` | **{log.get('action')}** on `{log.get('entity_id')}` "
                        f"by `{log.get('actor_id')}`"
                    )
