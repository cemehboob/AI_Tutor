"""Age-Adaptive Multi-Subject Diagnostic Assessment & Full Personalized Learning Plan."""

from __future__ import annotations

import uuid
import streamlit as st

from database.repository import DuplicateSubmissionError, RepositoryError
from services.i18n import is_rtl_subject, pick_lang, subject_content_lang
from services.scoring_service import ScoringService


def render_diagnostic_and_plan(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    mastery_svc = ctx["mastery_service"]
    plan_svc = ctx["plan_service"]

    if not session:
        st.warning(
            "تشخیصی جائزے اور ذاتی تعلیمی منصوبے کے لیے براہِ کرم لاگ ان یا رجسٹر کریں۔"
            if lang == "ur"
            else "Please log in or sign up to take a persisted diagnostic assessment and save a personalized learning plan."
        )
        return

    st.header("🧭 " + ("تشخیصی جائزہ اور مکمل تعلیمی منصوبہ" if lang == "ur" else "Age-Adaptive Diagnostic & Full Learning Plan"))

    bundle = repo.get_profile_bundle(session.user_id, session.user_id)
    sp = bundle.get("student_profile", {})
    prefs = bundle.get("preferences", {})
    age_range = sp.get("age_range") or "10-13"
    study_days = int(prefs.get("study_days_per_week") or 5)
    onboarding_subjects = list(prefs.get("subjects_of_interest") or ["math", "english", "urdu"])

    all_subjects = curriculum.list_subjects()
    populated_subjects = [s for s in all_subjects if s.get("content_readiness") == "populated"]
    populated_ids = [s["id"] for s in populated_subjects]
    subj_map = {s["id"]: f"{s.get('icon', '📘')} {pick_lang(s, 'name', lang)}" for s in populated_subjects}

    # Pre-select ALL populated subjects the learner chose during onboarding
    default_selected = [sid for sid in onboarding_subjects if sid in populated_ids]
    if not default_selected:
        default_selected = populated_ids[:3]

    st.caption(
        (f"عمر کی حد: **{age_range}** | سوالات آپ کی عمر اور تمام منتخب مضامین کے مطابق خودکار طور پر تیار کیے جاتے ہیں۔")
        if lang == "ur"
        else f"Learner Age Group: **{age_range}** | Questions are tailored to your age group, randomized per learner/attempt, and cover all your selected subjects."
    )

    st.markdown("**" + ("تشخیص اور منصوبے کے مضامین (جتنے چاہیں منتخب کریں)" if lang == "ur" else "Subjects Included in Diagnostic & Learning Plan (tick all that apply)") + "**")
    selected_subject_ids: list[str] = []
    cb_cols = st.columns(3)
    for idx, sid in enumerate(populated_ids):
        with cb_cols[idx % 3]:
            if st.checkbox(
                subj_map[sid],
                value=(sid in default_selected),
                key=f"diag_cb_{sid}",
            ):
                selected_subject_ids.append(sid)

    if not selected_subject_ids:
        st.info("Please tick at least one subject above." if lang == "en" else "براہِ کرم کم از کم ایک مضمون منتخب کریں۔")
        return
    st.session_state["diag_selected_subjects"] = selected_subject_ids

    # Evaluate diagnostic retake eligibility upfront so buttons remain visible but disabled when exhausted
    elig = plan_svc.check_diagnostic_eligibility(session.user_id)
    window_labels = {
        1: ("1 day", "1 دن"),
        7: ("1 week (7 days)", "1 ہفتہ (7 دن)"),
        15: ("15 days", "15 دن"),
        30: ("1 month (30 days)", "1 مہینہ (30 دن)"),
    }
    w_en, w_ur = window_labels.get(elig["window_days"], (f"{elig['window_days']} days", f"{elig['window_days']} دن"))

    # Controlled two-step navigation so submitting auto-opens the Personalized Learning Plan view
    if "diag_active_view" not in st.session_state:
        st.session_state["diag_active_view"] = "diagnostic" if elig["allowed"] else "plan"
    elif not elig["allowed"] and st.session_state["diag_active_view"] == "diagnostic":
        st.session_state["diag_active_view"] = "plan"

    diag_disabled_help = (
        None
        if elig["allowed"]
        else (
            f"تشخیصی جائزے کی حد پوری ہو چکی ہے ({elig['used']}/{elig['max_attempts']} فی {w_ur})۔ دوبارہ کوشش: {elig['next_allowed_at']}"
            if lang == "ur"
            else f"Diagnostic quota exhausted ({elig['used']}/{elig['max_attempts']} per {w_en}). Try again after {elig['next_allowed_at']}."
        )
    )

    view_col1, view_col2 = st.columns(2)
    diag_label = "📝 " + ("1. تشخیصی جائزہ" if lang == "ur" else "1. Diagnostic Assessment")
    plan_label = "📋 " + ("2. مکمل تعلیمی منصوبہ" if lang == "ur" else "2. Full Personalized Learning Plan")

    if view_col1.button(
        diag_label,
        type="primary" if st.session_state["diag_active_view"] == "diagnostic" else "secondary",
        use_container_width=True,
        disabled=not elig["allowed"],
        help=diag_disabled_help,
        key="btn_view_diagnostic",
    ):
        st.session_state["diag_active_view"] = "diagnostic"
        st.rerun()

    if view_col2.button(
        plan_label,
        type="primary" if st.session_state["diag_active_view"] == "plan" else "secondary",
        use_container_width=True,
        key="btn_view_plan",
    ):
        st.session_state["diag_active_view"] = "plan"
        st.rerun()

    if not elig["allowed"]:
        st.warning(
            (
                f"آپ تشخیصی جائزے کی مقررہ حد پوری کر چکے ہیں "
                f"({elig['used']}/{elig['max_attempts']} فی {w_ur})۔ "
                f"براہِ کرم ایڈمن کے مقرر کردہ وقت کے بعد دوبارہ کوشش کریں: **{elig['next_allowed_at']}**۔"
            )
            if lang == "ur"
            else (
                f"You have already exhausted the diagnostic assessment limit "
                f"({elig['used']}/{elig['max_attempts']} allowed per {w_en}). "
                f"Please try again after **{elig['next_allowed_at']}** (as configured by the administrator)."
            )
        )

    st.divider()

    # Show full multi-subject diagnostic evaluation summary right at the top when transitioning to Plan view
    eval_summary = st.session_state.pop("diag_eval_summary", None)
    if eval_summary:
        st.success(eval_summary["banner"])
        if eval_summary.get("stopped_notice"):
            st.warning(eval_summary["stopped_notice"])
        per_subj = eval_summary.get("per_subject", {})
        if per_subj:
            cols = st.columns(len(per_subj))
            for idx, (sid, sc) in enumerate(per_subj.items()):
                cols[idx].metric(
                    subj_map.get(sid, sid.upper()),
                    f"{sc['percentage']}%",
                    f"{sc['earned']}/{sc['possible']}",
                )

    # =========================================================================
    # VIEW 1: AGE-ADAPTIVE MULTI-SUBJECT DIAGNOSTIC ASSESSMENT
    # =========================================================================
    if st.session_state["diag_active_view"] == "diagnostic":
        if not elig["allowed"]:
            if st.button("📋 " + ("اپنا تعلیمی منصوبہ دیکھیں" if lang == "ur" else "View Your Learning Plan"), type="primary"):
                st.session_state["diag_active_view"] = "plan"
                st.rerun()
            return

        st.caption(
            (f"تشخیصی جائزے کی حد: {elig['used']}/{elig['max_attempts']} استعمال شدہ (فی {w_ur})۔")
            if lang == "ur"
            else f"Diagnostic allowance: {elig['used']}/{elig['max_attempts']} used in the current {w_en} window."
        )
        attempt_nonce_key = "diag_attempt_nonce"
        if attempt_nonce_key not in st.session_state:
            st.session_state[attempt_nonce_key] = str(uuid.uuid4())

        # Unique seed per (user_id + age_range + selected_subjects + attempt_nonce)
        # Keeps questions stable across reruns during an attempt, but unique for every user & retake!
        seed_str = f"{session.user_id}:{age_range}:{','.join(sorted(selected_subject_ids))}:{st.session_state[attempt_nonce_key]}"
        q_per_subj = 2 if len(selected_subject_ids) > 3 else 3
        questions = curriculum.get_age_adaptive_diagnostic_questions(
            subject_ids=selected_subject_ids,
            age_range=age_range,
            user_seed=seed_str,
            questions_per_subject=q_per_subj,
        )

        if not questions:
            st.info("No diagnostic questions available for the selected subjects.")
            return

        c_info, c_new = st.columns([3, 1])
        c_info.caption(
            f"کل سوالات: {len(questions)} ({len(selected_subject_ids)} مضامین)"
            if lang == "ur"
            else f"Total questions: {len(questions)} across {len(selected_subject_ids)} subject(s)"
        )
        if c_new.button("🔀 " + ("نئے سوالات" if lang == "ur" else "New Question Set"), use_container_width=True):
            st.session_state[attempt_nonce_key] = str(uuid.uuid4())
            st.rerun()

        token_key = "diag_submission_token"
        if token_key not in st.session_state:
            st.session_state[token_key] = str(uuid.uuid4())

        with st.form("multi_subject_diagnostic_form"):
            answers: dict[str, str] = {}
            q_num = 0
            for sid in selected_subject_ids:
                subj_qs = [q for q in questions if q["subject_id"] == sid]
                if not subj_qs:
                    continue
                s_lang = subject_content_lang(sid, lang)
                s_rtl = "rtl-urdu-block" if is_rtl_subject(sid, lang) else ""
                st.markdown(f'<div class="{s_rtl}"><h3>{subj_map.get(sid, sid.upper())}</h3></div>', unsafe_allow_html=True)
                for q in subj_qs:
                    q_num += 1
                    st.markdown(
                        f'<div class="{s_rtl}"><strong>Q{q_num}. {pick_lang(q, "prompt", s_lang)}</strong> <em>(Difficulty: {q["difficulty"]})</em></div>',
                        unsafe_allow_html=True,
                    )
                    opts = q.get("options", [])
                    opt_keys = [o["key"] for o in opts]
                    opt_labels = {o["key"]: (o["ur"] if s_lang == "ur" else o["en"]) for o in opts}
                    chosen = st.radio(
                        label=f"q_diag_{q['id']}",
                        options=opt_keys,
                        format_func=lambda k, m=opt_labels: f"{k}: {m[k]}",
                        label_visibility="collapsed",
                        key=f"diag_ans_{st.session_state[attempt_nonce_key]}_{q['id']}",
                    )
                    answers[q["id"]] = chosen or ""
                    st.divider()

            submitted = st.form_submit_button(
                "مکمل تشخیص جمع کروائیں اور تعلیمی منصوبہ دیکھیں"
                if lang == "ur"
                else "Submit Full Diagnostic & View Complete Learning Plan",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            overall = ScoringService.score_assessment(questions, answers, language=lang)
            base_token = st.session_state[token_key]
            per_subject_breakdown: dict[str, dict[str, float]] = {}

            try:
                for sid in selected_subject_ids:
                    subj_qs = [q for q in questions if q["subject_id"] == sid]
                    if not subj_qs:
                        continue
                    subj_summary = ScoringService.score_assessment(subj_qs, answers, language=lang)
                    per_subject_breakdown[sid] = {
                        "earned": subj_summary.objective_earned,
                        "possible": subj_summary.objective_possible,
                        "percentage": subj_summary.objective_percentage,
                    }
                    attempt = repo.save_assessment_attempt(
                        actor_user_id=session.user_id,
                        assessment_id=f"diagnostic_{sid}",
                        subject_id=sid,
                        topic_id=None,
                        assessment_type="diagnostic",
                        submission_token=f"{base_token}_{sid}",
                        curriculum_version=1,
                        objective_earned=subj_summary.objective_earned,
                        objective_possible=subj_summary.objective_possible,
                        objective_percentage=subj_summary.objective_percentage,
                        subjective_count=0,
                        answers=[ga.__dict__ for ga in subj_summary.graded_answers],
                        summary={"per_topic_scores": subj_summary.per_topic_scores, "age_range": age_range},
                    )
                    for tid, tscore in subj_summary.per_topic_scores.items():
                        ratio = (tscore["earned"] / tscore["possible"]) if tscore["possible"] > 0 else 0.0
                        mastery_svc.record_evidence_and_recompute(
                            actor_user_id=session.user_id,
                            topic_id=tid,
                            source_type="diagnostic",
                            source_id=attempt["id"],
                            score_ratio=ratio,
                            correct_delta=int(tscore["correct"]),
                            total_delta=int(tscore["total"]),
                            notes=f"Age-adaptive diagnostic ({age_range})",
                        )
                    repo.record_history(
                        session.user_id,
                        sid,
                        None,
                        "diagnostic_completed",
                        "ai_led",
                        {
                            "percentage": subj_summary.objective_percentage,
                            "age_range": age_range,
                            "diagnostic_session_id": base_token,
                        },
                    )

                # Stop all prior plans (approved, started, or not) with explicit re-evaluation note
                stop_note = (
                    "Stopped automatically because the user ran the diagnostic assessment again to re-evaluate themselves."
                )
                stopped_count = repo.archive_all_active_plans(session.user_id, stop_note)

                # Generate complete personalized learning plans across ALL selected subjects
                plan_svc.propose_multi_subject_plans(
                    actor_user_id=session.user_id,
                    subject_ids=selected_subject_ids,
                    per_topic_scores=overall.per_topic_scores,
                    study_days_per_week=study_days,
                    supersede_existing=False,
                )

                # Rotate tokens/nonce so any future retake gets brand-new questions
                st.session_state[token_key] = str(uuid.uuid4())
                st.session_state[attempt_nonce_key] = str(uuid.uuid4())
                stopped_notice = None
                if stopped_count > 0:
                    stopped_notice = (
                        f"نوٹ: آپ کے {stopped_count} سابقہ تعلیمی منصوبے روک دیے گئے ہیں کیونکہ آپ نے اپنی سطح کا دوبارہ جائزہ لینے کے لیے تشخیصی جائزہ دوبارہ لیا ہے۔"
                        if lang == "ur"
                        else f"Note: {stopped_count} previous learning plan(s) were automatically stopped because you ran the diagnostic again to re-evaluate yourself."
                    )
                st.session_state["diag_eval_summary"] = {
                    "banner": (
                        f"مکمل تشخیصی نتیجہ: {overall.objective_earned}/{overall.objective_possible} ({overall.objective_percentage}%) — آپ کے تمام {len(selected_subject_ids)} منتخب مضامین کا ذاتی تعلیمی منصوبہ تیار ہے۔"
                        if lang == "ur"
                        else f"Full Diagnostic Score: {overall.objective_earned}/{overall.objective_possible} ({overall.objective_percentage}%) — Your complete personalized learning plan across all {len(selected_subject_ids)} selected subject(s) is ready below."
                    ),
                    "stopped_notice": stopped_notice,
                    "per_subject": per_subject_breakdown,
                }
                st.session_state["diag_active_view"] = "plan"
                st.rerun()
            except DuplicateSubmissionError:
                st.warning("This diagnostic submission was already recorded.")
            except RepositoryError as exc:
                st.error(
                    "Could not save diagnostic results to Supabase. Please make sure SQL migration "
                    "`database/migrations/004_seed_curriculum.sql` has been executed in Supabase SQL Editor "
                    f"so all subjects, topics, and diagnostic rows exist. (Detail: {exc})"
                )
                st.info(
                    f"Your Diagnostic Score (calculated locally): {overall.objective_earned}/{overall.objective_possible} ({overall.objective_percentage}%)"
                )
        return

    # =========================================================================
    # VIEW 2: FULL MULTI-SUBJECT PERSONALIZED LEARNING PLAN
    # =========================================================================
    plans = [
        p for sid in selected_subject_ids if (p := repo.get_learning_plan(session.user_id, sid)) is not None
    ]

    if not plans:
        st.info(
            "منتخب مضامین کے لیے ابھی تعلیمی منصوبہ نہیں بنا۔ پہلے تشخیصی جائزہ مکمل کریں یا ابتدائی منصوبہ بنائیں۔"
            if lang == "ur"
            else "No learning plan exists yet for your selected subjects. Take the diagnostic assessment or generate plans now."
        )
        c_gen1, c_gen2 = st.columns(2)
        if c_gen1.button(
            "📝 " + ("تشخیصی جائزہ لیں" if lang == "ur" else "Take Diagnostic First"),
            use_container_width=True,
            disabled=not elig["allowed"],
            help=diag_disabled_help,
        ):
            st.session_state["diag_active_view"] = "diagnostic"
            st.rerun()
        if c_gen2.button("✨ " + ("تمام مضامین کا منصوبہ بنائیں" if lang == "ur" else "Generate Plans for All Selected Subjects"), type="primary", use_container_width=True):
            plan_svc.propose_multi_subject_plans(session.user_id, selected_subject_ids, study_days_per_week=study_days)
            st.rerun()
        return

    # Check plan regeneration allowance (admin-controlled, separate from diagnostic limit)
    regen_elig = plan_svc.check_plan_regeneration_eligibility(session.user_id)
    regen_notice = st.session_state.pop("plan_regen_notice", None)
    if regen_notice:
        st.info(regen_notice)

    if not regen_elig["allowed"]:
        st.warning(
            (
                f"آپ منصوبہ دوبارہ بنانے کی حد پوری کر چکے ہیں ({regen_elig['used']}/{regen_elig['max_attempts']} فی {regen_elig['window_days']} دن)۔ "
                f"براہِ کرم **{regen_elig['next_allowed_at']}** کے بعد دوبارہ کوشش کریں۔"
            )
            if lang == "ur"
            else (
                f"You have already exhausted the plan regeneration limit "
                f"({regen_elig['used']}/{regen_elig['max_attempts']} allowed per {regen_elig['window_days']} day(s)). "
                f"Please try again after **{regen_elig['next_allowed_at']}** (as configured by the administrator)."
            )
        )
    else:
        st.caption(
            (f"منصوبہ دوبارہ بنانے کی حد: {regen_elig['used']}/{regen_elig['max_attempts']} استعمال شدہ (فی {regen_elig['window_days']} دن)۔")
            if lang == "ur"
            else f"Plan regeneration allowance: {regen_elig['used']}/{regen_elig['max_attempts']} used per {regen_elig['window_days']} day(s)."
        )

    # Top bar: Approve All Plans at once (only shown if at least one plan is not yet approved)
    unapproved_plans = [p for p in plans if p["status"] != "approved"]
    if unapproved_plans:
        if st.button(
            "✅ " + ("تمام باقی منصوبے منظور کریں" if lang == "ur" else f"Approve All Remaining ({len(unapproved_plans)}) Subject Plans"),
            type="primary",
            use_container_width=True,
            key="btn_approve_all_plans",
        ):
            for p in unapproved_plans:
                plan_svc.decide_plan(session.user_id, p["subject_id"], "approved", learner_note="Approved all subject plans.")
            st.success("All learning plans approved!" if lang == "en" else "تمام تعلیمی منصوبے منظور کر لیے گئے!")
            st.rerun()

    for plan in plans:
        sid = plan["subject_id"]
        is_approved = plan["status"] == "approved"
        st.markdown(f"### {subj_map.get(sid, sid.upper())}")
        st.markdown(f"**Status:** `{plan['status']}` | **Version:** `v{plan['active_version']}`")
        st.info(plan.get("rationale_ur") if lang == "ur" else plan.get("rationale_en", ""))

        c1, c2, c3 = st.columns(3)
        approve_label = (
            ("✅ " + ("منظور شدہ" if lang == "ur" else "Approved"))
            if is_approved
            else ("✅ " + ("منظور کریں" if lang == "ur" else "Approve"))
        )
        if c1.button(
            approve_label,
            key=f"approve_{sid}",
            type="primary",
            disabled=is_approved,
            use_container_width=True,
        ):
            plan_svc.decide_plan(session.user_id, sid, "approved", learner_note="Approved by learner.")
            st.rerun()
        if c2.button("❌ " + ("مسترد کریں" if lang == "ur" else "Reject"), key=f"reject_{sid}", use_container_width=True):
            plan_svc.decide_plan(session.user_id, sid, "rejected", learner_note="Rejected by learner.")
            st.rerun()
        if c3.button(
            "🔄 " + ("دوبارہ بنائیں" if lang == "ur" else "Re-Generate"),
            key=f"regen_{sid}",
            disabled=(not regen_elig["allowed"]),
            use_container_width=True,
        ):
            try:
                res = plan_svc.regenerate_subject_plan(session.user_id, sid, study_days_per_week=study_days)
                if res["stopped_original"]:
                    st.session_state["plan_regen_notice"] = (
                        f"سابقہ منصوبے پر اختتامی تاریخ ({res['stop_date']}) درج کر کے نیا منصوبہ تیار کر دیا گیا ہے۔"
                        if lang == "ur"
                        else f"Original plan stopped on {res['stop_date']} and a fresh learning plan has been regenerated."
                    )
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        topic_lookup = {t_item["id"]: t_item for t_item in curriculum.list_all_topics(subject_id=sid)}
        for act in plan.get("activities", []):
            t_obj = topic_lookup.get(act["topic_id"], {})
            t_title = pick_lang(t_obj, "title", lang) if t_obj else act["topic_id"]
            col_a, col_b, col_c = st.columns([2.5, 1.2, 1.3], vertical_alignment="center")
            col_a.write(
                f"**{act['sequence_order']}. {t_title}** (`{act['activity_type']}`) — Target: `{act.get('recommended_date') or 'Flexible'}`"
            )
            new_status = col_b.selectbox(
                f"status_{act['id']}",
                options=["pending", "in_progress", "completed", "skipped", "revised"],
                index=["pending", "in_progress", "completed", "skipped", "revised"].index(act["status"]),
                label_visibility="collapsed",
                key=f"act_st_{act['id']}",
            )
            if new_status != act["status"]:
                repo.update_plan_activity_status(session.user_id, act["id"], new_status)
                st.rerun()
            with col_c:
                act_status = act["status"]
                if act_status == "in_progress":
                    st.markdown('<span class="plan-btn-inprogress"></span>', unsafe_allow_html=True)
                    btn_label = "⏳ " + ("جاری — کھولیں" if lang == "ur" else "In Progress")
                elif act_status == "completed":
                    st.markdown('<span class="plan-btn-completed"></span>', unsafe_allow_html=True)
                    btn_label = "✅ " + ("مکمل" if lang == "ur" else "Completed")
                elif act_status == "skipped":
                    st.markdown('<span class="plan-btn-skipped"></span>', unsafe_allow_html=True)
                    btn_label = "⚠️ " + ("چھوڑا گیا — دوبارہ کھولیں" if lang == "ur" else "Skipped — Re-Open")
                else:
                    btn_label = "📖 " + ("کھولیں" if lang == "ur" else "Open")

                if st.button(btn_label, key=f"open_act_{act['id']}", use_container_width=True):
                    if act_status in ("pending", "skipped", "revised"):
                        repo.update_plan_activity_status(session.user_id, act["id"], "in_progress")
                    st.session_state["active_plan_activity_id"] = act["id"]
                    st.session_state["selected_subject_id"] = sid
                    st.session_state["selected_topic_id"] = act["topic_id"]
                    st.session_state["current_page"] = "assessments" if act["activity_type"] == "quiz" else "subjects"
                    st.rerun()

        with st.expander("📜 " + ("ورژن ہسٹری" if lang == "ur" else f"Version History ({sid.upper()})")):
            for v in plan.get("versions", []):
                st.write(f"• **v{v['version_number']}** — `{v['status']}` ({str(v['created_at'])[:16]}) — {v.get('learner_note', '')}")

        st.divider()
