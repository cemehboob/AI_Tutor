"""AI Tutor Page — Bounded Curriculum RAG + Free-Only Quota Controls."""

from __future__ import annotations

import streamlit as st

from services.i18n import pick_lang, t


def render_tutor_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    orchestrator = ctx["ai_orchestrator"]
    provider_manager = ctx["provider_manager"]

    st.header("🤖 " + t("nav_tutor", lang))

    user_id = session.user_id if session else "guest_transient"
    remaining = provider_manager.remaining_daily_quota(user_id)
    providers = provider_manager.get_available_providers()

    if providers:
        st.caption(
            f"Free-tier AI providers active: {', '.join(providers)} | Remaining daily requests: {remaining}"
            if lang == "en"
            else f"مفت اے آئی سروسز فعال: {', '.join(providers)} | آج کے باقی سوالات: {remaining}"
        )
    else:
        st.info(
            "No free-tier AI API key is configured right now. You can still ask questions and receive grounded curriculum excerpts from published lessons."
            if lang == "en"
            else "اس وقت کوئی مفت اے آئی کلید سیٹ نہیں ہے۔ آپ پھر بھی سوال پوچھ سکتے ہیں اور شائع شدہ نصاب سے متعلقہ رہنمائی حاصل کر سکتے ہیں۔"
        )

    topics = curriculum.list_all_topics(include_unpublished=False)
    topic_options = {t_item["id"]: f"[{t_item['subject_id'].upper()}] {pick_lang(t_item, 'title', lang)}" for t_item in topics}
    selected_tid = st.session_state.get("selected_topic_id")
    if selected_tid not in topic_options and topics:
        selected_tid = topics[0]["id"]

    active_tid = st.selectbox(
        "موجودہ سبق منتخب کریں" if lang == "ur" else "Current Lesson Context",
        options=list(topic_options.keys()),
        index=list(topic_options.keys()).index(selected_tid) if selected_tid in topic_options else 0,
        format_func=lambda tid: topic_options[tid],
    )
    st.session_state["selected_topic_id"] = active_tid
    active_topic = curriculum.get_topic(active_tid, include_unpublished=False)
    subject_id = active_topic["subject_id"] if active_topic else None

    # Show persisted or transient chat history
    if session:
        history = repo.list_ai_messages(session.user_id, topic_id=active_tid, limit=20)
    else:
        history = st.session_state.setdefault("guest_tutor_chat", [])

    for msg in history:
        role = "user" if msg["sender"] == "learner" else "assistant"
        with st.chat_message(role):
            st.write(msg["content"])
            if role == "assistant" and msg.get("provider_used"):
                st.caption(f"Source: {msg['provider_used']} ({msg.get('model_used') or 'curriculum'})")

    prompt = st.chat_input(
        "اس سبق کے بارے میں اپنا سوال لکھیں..." if lang == "ur" else "Ask a question about this lesson..."
    )
    if prompt:
        with st.chat_message("user"):
            st.write(prompt)

        profile_summary = ""
        if session:
            bundle = repo.get_profile_bundle(session.user_id, session.user_id)
            sp = bundle["student_profile"]
            profile_summary = f"Age range: {sp.get('age_range')}; Goals: {sp.get('learning_goals')}; Challenges: {sp.get('learning_challenges')}"

        reply = orchestrator.ask_tutor(
            user_id=user_id,
            question=prompt,
            language=lang,
            subject_id=subject_id,
            current_topic_id=active_tid,
            learner_profile_summary=profile_summary,
        )

        with st.chat_message("assistant"):
            if reply.quota_exhausted:
                st.warning(
                    "مفت اے آئی کوٹہ ختم ہو گیا ہے۔ نصاب سے متعلقہ رہنمائی نیچے دکھائی جا رہی ہے۔"
                    if lang == "ur"
                    else "Free AI quota reached. Showing curriculum-grounded fallback below — all non-AI features remain usable."
                )
            st.write(reply.answer_text)
            st.caption(f"Provider: {reply.provider} | Grounded topics: {', '.join(reply.retrieved_topic_ids) or 'none'}")

        if session:
            repo.save_ai_message(session.user_id, subject_id, active_tid, "learner", prompt, language=lang)
            repo.save_ai_message(
                session.user_id,
                subject_id,
                active_tid,
                "assistant",
                reply.answer_text,
                language=lang,
                provider_used=reply.provider,
                model_used=reply.model,
                retrieved_topic_ids=reply.retrieved_topic_ids,
            )
            repo.record_history(session.user_id, subject_id, active_tid, "tutor_question", "student_led")
        else:
            st.session_state["guest_tutor_chat"].append({"sender": "learner", "content": prompt})
            st.session_state["guest_tutor_chat"].append(
                {"sender": "assistant", "content": reply.answer_text, "provider_used": reply.provider, "model_used": reply.model}
            )
