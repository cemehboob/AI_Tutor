"""AI Tutor Page — Bounded Curriculum RAG + English/Urdu Voice Input (STT) + TTS."""

from __future__ import annotations

import hashlib
import streamlit as st

from services.chat_export_service import export_chat_as_pdf, export_chat_as_png, export_chat_as_text
from services.i18n import pick_lang, subject_content_lang, t
from services.voice_service import VoiceServiceError, synthesize_speech, transcribe_audio


def render_tutor_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    session = st.session_state.get("auth_session")
    repo = ctx["repo"]
    curriculum = ctx["curriculum"]
    orchestrator = ctx["ai_orchestrator"]
    provider_manager = ctx["provider_manager"]
    settings = ctx["settings"]

    icon_uri = ctx.get("icon_uri", "")
    if icon_uri:
        st.markdown(
            f"""
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:0.4rem;">
                <img src="{icon_uri}" width="42" height="42" style="border-radius:10px;" alt="AI Tutor" />
                <h2 style="margin:0;">{t('nav_tutor', lang)}</h2>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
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

    UNCLEAR_CONTEXT = "__UNCLEAR__"
    unclear_label = "❓ مضمون / موضوع واضح نہیں" if lang == "ur" else "❓ Subject/topic not clear"

    subjects = curriculum.list_subjects_for_user(session.user_id if session else None)
    subj_options: dict[str, str] = {UNCLEAR_CONTEXT: unclear_label}
    for s in subjects:
        s_lang = subject_content_lang(s["id"], lang)
        subj_options[s["id"]] = f"{s.get('icon', '📘')} {pick_lang(s, 'name', s_lang)}"

    # Determine default subject from previously chosen tutor subject or active lesson topic
    prev_tid = st.session_state.get("selected_topic_id")
    prev_topic = curriculum.get_topic(prev_tid, include_unpublished=False) if prev_tid else None
    default_subj = st.session_state.get("tutor_subject_id")
    if default_subj not in subj_options:
        if prev_topic and prev_topic["subject_id"] in subj_options:
            default_subj = prev_topic["subject_id"]
        elif subjects:
            default_subj = subjects[0]["id"]
        else:
            default_subj = UNCLEAR_CONTEXT

    col_subj, col_topic, col_out_lang, col_tts = st.columns([1.2, 1.5, 1.0, 0.9], vertical_alignment="bottom")
    with col_subj:
        selected_subj_id = st.selectbox(
            "مضمون منتخب کریں" if lang == "ur" else "Select Subject",
            options=list(subj_options.keys()),
            index=list(subj_options.keys()).index(default_subj),
            format_func=lambda sid: subj_options[sid],
            key="tutor_subject_select",
        )
    st.session_state["tutor_subject_id"] = selected_subj_id

    if selected_subj_id == UNCLEAR_CONTEXT:
        topic_options: dict[str, str] = {UNCLEAR_CONTEXT: unclear_label}
        default_tid = UNCLEAR_CONTEXT
        topic_disabled = True
    else:
        subj_topics = curriculum.list_all_topics(subject_id=selected_subj_id, include_unpublished=False)
        t_lang = subject_content_lang(selected_subj_id, lang)
        topic_options = {UNCLEAR_CONTEXT: unclear_label}
        for t_item in subj_topics:
            topic_options[t_item["id"]] = pick_lang(t_item, "title", t_lang)
        saved_tutor_tid = st.session_state.get(f"tutor_topic_for_{selected_subj_id}")
        if saved_tutor_tid in topic_options:
            default_tid = saved_tutor_tid
        elif prev_tid in topic_options:
            default_tid = prev_tid
        elif subj_topics:
            default_tid = subj_topics[0]["id"]
        else:
            default_tid = UNCLEAR_CONTEXT
        topic_disabled = False

    with col_topic:
        selected_tid = st.selectbox(
            "موضوع منتخب کریں" if lang == "ur" else "Select Topic",
            options=list(topic_options.keys()),
            index=list(topic_options.keys()).index(default_tid) if default_tid in topic_options else 0,
            format_func=lambda tid: topic_options[tid],
            disabled=topic_disabled,
            key=f"tutor_topic_select_{selected_subj_id}",
        )
    if selected_subj_id != UNCLEAR_CONTEXT:
        st.session_state[f"tutor_topic_for_{selected_subj_id}"] = selected_tid

    with col_out_lang:
        default_ans_lang = st.session_state.get("tutor_answer_lang")
        if default_ans_lang not in ("en", "ur"):
            default_ans_lang = subject_content_lang(
                None if selected_subj_id == UNCLEAR_CONTEXT else selected_subj_id, lang
            )
        answer_lang = st.selectbox(
            "جواب اور پڑھنے کی زبان" if lang == "ur" else "Answer & Reading Language",
            options=["en", "ur"],
            index=1 if default_ans_lang == "ur" else 0,
            format_func=lambda v: "English" if v == "en" else "اردو (Urdu)",
            key="tutor_answer_lang",
        )

    with col_tts:
        auto_tts = st.toggle(
            "🔊 " + ("جواب سنیں (TTS)" if lang == "ur" else "Read Aloud (TTS)"),
            value=st.session_state.get("tutor_auto_tts", True),
            key="tutor_auto_tts_toggle",
        )
        st.session_state["tutor_auto_tts"] = auto_tts

    context_unclear = (selected_subj_id == UNCLEAR_CONTEXT) or (selected_tid == UNCLEAR_CONTEXT)
    subject_id = None if selected_subj_id == UNCLEAR_CONTEXT else selected_subj_id
    active_tid = None if context_unclear else selected_tid
    if active_tid:
        st.session_state["selected_topic_id"] = active_tid
    if context_unclear:
        st.session_state.pop("pending_ooc_question", None)

    # --- Voice Input Section (English & Urdu) ---
    with st.expander("🎙️ " + ("آواز کے ذریعے سوال پوچھیں (انگریزی یا اردو)" if lang == "ur" else "Ask by Voice (English or Urdu)"), expanded=False):
        v_col1, v_col2 = st.columns([1.2, 2.0])
        with v_col1:
            voice_lang = st.selectbox(
                "بولنے کی زبان" if lang == "ur" else "Spoken Language",
                options=["auto", "en", "ur"],
                index=2 if lang == "ur" else 1,
                format_func=lambda v: {
                    "auto": "Auto (English / اردو)",
                    "en": "English",
                    "ur": "اردو (Urdu)",
                }[v],
                key="tutor_voice_lang",
            )
        with v_col2:
            audio_file = st.audio_input(
                "مائیکروفون دبائیں اور اپنا سوال بولیں" if lang == "ur" else "Record your question",
                key="tutor_audio_input",
            )

    voice_prompt: str | None = None
    if audio_file is not None:
        audio_bytes = audio_file.getvalue()
        audio_hash = hashlib.sha256(audio_bytes).hexdigest()
        if audio_bytes and st.session_state.get("last_processed_audio_hash") != audio_hash:
            with st.spinner("آواز کو متن میں تبدیل کیا جا رہا ہے..." if lang == "ur" else "Transcribing your voice question..."):
                try:
                    tx = transcribe_audio(
                        audio_bytes=audio_bytes,
                        language=voice_lang,
                        settings=settings,
                        filename=getattr(audio_file, "name", "recording.wav"),
                    )
                    st.session_state["last_processed_audio_hash"] = audio_hash
                    voice_prompt = tx.text
                    st.caption(f"🎙️ Transcribed ({tx.provider}): {tx.text}")
                except VoiceServiceError as exc:
                    st.session_state["last_processed_audio_hash"] = audio_hash
                    st.warning(str(exc))

    # --- Show persisted or transient chat history ---
    if session:
        history = repo.list_ai_messages(session.user_id, topic_id=active_tid, limit=20)
        if active_tid is None:
            history = sorted(history, key=lambda m: m.get("created_at", ""))
    else:
        history = st.session_state.setdefault("guest_tutor_chat", [])

    # --- Clear Chat & Export (Text / PDF / Image) Toolbar ---
    if history:
        active_topic_label = topic_options.get(selected_tid, "AI Tutor Chat") if selected_tid in topic_options else "AI Tutor Chat"
        export_title = f"AI Tutor — {active_topic_label}"
        safe_slug = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (active_tid or "ai_tutor_chat")).strip("_") or "ai_tutor_chat"
        tc1, tc2, tc3, tc4 = st.columns(4)
        with tc1:
            if st.button(
                "🗑️ " + ("چیٹ صاف کریں" if lang == "ur" else "Clear Chat"),
                use_container_width=True,
                key=f"btn_clear_chat_{safe_slug}",
            ):
                if session:
                    repo.clear_ai_messages(session.user_id, topic_id=active_tid)
                else:
                    st.session_state["guest_tutor_chat"] = []
                st.session_state.pop("pending_ooc_question", None)
                st.session_state.pop("pending_did_you_mean", None)
                st.session_state["tutor_tts_cache"] = {}
                st.toast("چیٹ صاف ہو گئی۔" if lang == "ur" else "Chat cleared.", icon="🗑️")
                st.rerun()
        with tc2:
            st.download_button(
                "📄 " + ("ٹیکسٹ ایکسپورٹ (.txt)" if lang == "ur" else "Export Text (.txt)"),
                data=export_chat_as_text(history, title=export_title),
                file_name=f"{safe_slug}_chat.txt",
                mime="text/plain",
                use_container_width=True,
                key=f"dl_chat_txt_{safe_slug}_{len(history)}",
            )
        with tc3:
            st.download_button(
                "📑 " + ("پی ڈی ایف ایکسپورٹ (.pdf)" if lang == "ur" else "Export PDF (.pdf)"),
                data=export_chat_as_pdf(history, title=export_title),
                file_name=f"{safe_slug}_chat.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"dl_chat_pdf_{safe_slug}_{len(history)}",
            )
        with tc4:
            st.download_button(
                "🖼️ " + ("تصویر ایکسپورٹ (.png)" if lang == "ur" else "Export Image (.png)"),
                data=export_chat_as_png(history, title=export_title),
                file_name=f"{safe_slug}_chat.png",
                mime="image/png",
                use_container_width=True,
                key=f"dl_chat_png_{safe_slug}_{len(history)}",
            )

    tts_cache: dict[str, bytes] = st.session_state.setdefault("tutor_tts_cache", {})

    for idx, msg in enumerate(history):
        role = "user" if msg["sender"] == "learner" else "assistant"
        with st.chat_message(role):
            msg_content = str(msg.get("content") or "")
            # Detect Urdu script if language wasn't saved, ensuring TTS & RTL always match actual output language
            has_urdu_script = any("\u0600" <= ch <= "\u06FF" for ch in msg_content)
            msg_lang = "ur" if (msg.get("language") == "ur" or has_urdu_script) else "en"
            if msg_lang == "ur":
                st.markdown(f'<div class="rtl-urdu-block">{msg_content}</div>', unsafe_allow_html=True)
            else:
                st.write(msg_content)
            if role == "assistant":
                msg_key = f"tts_{idx}_{msg_lang}_{hashlib.md5(msg_content.encode('utf-8')).hexdigest()[:8]}"
                if msg.get("provider_used"):
                    st.caption(f"Source: {msg['provider_used']} ({msg.get('model_used') or 'curriculum'}) | Output: {'اردو' if msg_lang == 'ur' else 'English'}")
                if msg_key in tts_cache:
                    st.audio(tts_cache[msg_key], format="audio/mp3")
                elif st.button("🔊 " + ("سنیں" if msg_lang == "ur" else "Listen"), key=f"btn_{msg_key}"):
                    try:
                        tts_cache[msg_key] = synthesize_speech(msg_content, language=msg_lang)
                        st.audio(tts_cache[msg_key], format="audio/mp3")
                    except VoiceServiceError as exc:
                        st.warning(str(exc))

    # If there is a pending "Did you mean <topic>?" confirmation, show quick action buttons
    pending_dym = st.session_state.get("pending_did_you_mean")
    dym_action: str | None = None
    if pending_dym:
        dym_title = pending_dym.get("topic_title") or "this topic"
        d1, d2, d3 = st.columns([1.8, 1.5, 0.7])
        if d1.button(
            f"✅ " + (f"جی ہاں، میرا مطلب {dym_title} ہے" if lang == "ur" else f"Yes, I meant {dym_title}"),
            type="primary",
            use_container_width=True,
            key="btn_confirm_dym_topic",
        ):
            dym_action = "meant_topic"
        if d2.button(
            "💬 " + ("نہیں، میرا اصل سوال حل کریں" if lang == "ur" else "No, answer my exact question"),
            use_container_width=True,
            key="btn_confirm_dym_exact",
        ):
            dym_action = "exact_question"
        if d3.button("❌ " + ("منسوخ" if lang == "ur" else "Cancel"), use_container_width=True, key="btn_cancel_dym"):
            st.session_state.pop("pending_did_you_mean", None)
            st.rerun()

    # If there is a pending out-of-context question awaiting learner confirmation, show quick buttons
    pending_ooc = st.session_state.get("pending_ooc_question")
    ooc_confirmed = False
    if pending_ooc and not pending_dym:
        c_ooc1, c_ooc2 = st.columns([2, 1])
        if c_ooc1.button(
            "✅ " + ("جی ہاں، اس غیر متعلقہ سوال کا جواب دیں" if lang == "ur" else "Yes, please answer this out-of-context question anyway"),
            type="primary",
            use_container_width=True,
            key="btn_confirm_ooc",
        ):
            ooc_confirmed = True
        if c_ooc2.button(
            "❌ " + ("منسوخ کریں" if lang == "ur" else "Cancel"),
            use_container_width=True,
            key="btn_cancel_ooc",
        ):
            st.session_state.pop("pending_ooc_question", None)
            st.rerun()

    typed_prompt = st.chat_input(
        (
            "اپنا کوئی بھی سوال لکھیں (مضمون/موضوع واضح نہیں)..."
            if lang == "ur"
            else "Ask any question (subject/topic not clear)..."
        )
        if context_unclear
        else ("اس سبق کے بارے میں اپنا سوال لکھیں..." if lang == "ur" else "Ask a question about this lesson...")
    )
    prompt = voice_prompt or typed_prompt

    # Also detect affirmative text/voice confirmation ("yes", "answer", "جی ہاں", "ہاں", "جواب دیں")
    AFFIRMATIVES = {"yes", "y", "yes please", "please answer", "answer", "answer it", "need answer", "haan", "han", "ji", "ji haan", "جی", "جی ہاں", "ہاں", "جواب دیں"}
    allow_ooc = False
    if dym_action == "meant_topic" and pending_dym:
        dym_title = pending_dym.get("topic_title") or "this lesson"
        reply_lang = pending_dym["language"]
        prompt = f"Please explain {dym_title} clearly with a simple example." if reply_lang == "en" else f"براہِ کرم {dym_title} کو آسان مثال کے ساتھ سمجھائیں۔"
        st.session_state.pop("pending_did_you_mean", None)
    elif dym_action == "exact_question" and pending_dym:
        prompt = pending_dym["question"]
        reply_lang = pending_dym["language"]
        allow_ooc = True
        st.session_state.pop("pending_did_you_mean", None)
    elif prompt and pending_dym and prompt.strip().lower() in AFFIRMATIVES:
        dym_title = pending_dym.get("topic_title") or "this lesson"
        reply_lang = pending_dym["language"]
        prompt = f"Please explain {dym_title} clearly with a simple example." if reply_lang == "en" else f"براہِ کرم {dym_title} کو آسان مثال کے ساتھ سمجھائیں۔"
        st.session_state.pop("pending_did_you_mean", None)
    elif ooc_confirmed and pending_ooc:
        prompt = pending_ooc["question"]
        reply_lang = pending_ooc["language"]
        allow_ooc = True
        st.session_state.pop("pending_ooc_question", None)
    elif prompt and pending_ooc and prompt.strip().lower() in AFFIRMATIVES:
        prompt = pending_ooc["question"]
        reply_lang = pending_ooc["language"]
        allow_ooc = True
        st.session_state.pop("pending_ooc_question", None)
    else:
        # Always honor the user's explicit Answer & Reading Language selection
        reply_lang = answer_lang

    if prompt:
        with st.chat_message("user"):
            st.write(prompt if not allow_ooc else (f"Yes, please answer: {prompt}" if reply_lang == "en" else f"جی ہاں، جواب دیں: {prompt}"))

        profile_summary = ""
        if session:
            bundle = repo.get_profile_bundle(session.user_id, session.user_id)
            sp = bundle["student_profile"]
            profile_summary = f"Age range: {sp.get('age_range')}; Goals: {sp.get('learning_goals')}; Challenges: {sp.get('learning_challenges')}"

        reply = orchestrator.ask_tutor(
            user_id=user_id,
            question=prompt,
            language=reply_lang,
            subject_id=subject_id,
            current_topic_id=active_tid,
            learner_profile_summary=profile_summary,
            allow_out_of_context=allow_ooc,
            open_context=context_unclear,
        )

        if reply.is_did_you_mean:
            st.session_state["pending_did_you_mean"] = {
                "question": prompt,
                "language": reply_lang,
                "topic_title": reply.suggested_topic_title,
            }
            st.session_state.pop("pending_ooc_question", None)
        elif reply.is_out_of_context:
            st.session_state["pending_ooc_question"] = {"question": prompt, "language": reply_lang}
            st.session_state.pop("pending_did_you_mean", None)
        else:
            st.session_state.pop("pending_ooc_question", None)
            st.session_state.pop("pending_did_you_mean", None)

        with st.chat_message("assistant"):
            if reply.quota_exhausted:
                st.warning(
                    "مفت اے آئی کوٹہ ختم ہو گیا ہے۔ نصاب سے متعلقہ رہنمائی نیچے دکھائی جا رہی ہے۔"
                    if reply_lang == "ur"
                    else "Free AI quota reached. Showing curriculum-grounded fallback below — all non-AI features remain usable."
                )
            if reply_lang == "ur":
                st.markdown(f'<div class="rtl-urdu-block">{reply.answer_text}</div>', unsafe_allow_html=True)
            else:
                st.write(reply.answer_text)
            st.caption(
                f"Provider: {reply.provider} | Output & Audio: {'اردو (Urdu)' if reply_lang == 'ur' else 'English'} | "
                f"Grounded topics: {', '.join(reply.retrieved_topic_ids) or 'none'}"
            )

            if auto_tts:
                try:
                    # Match TTS reading language strictly to the output language
                    audio_mp3 = synthesize_speech(reply.answer_text, language=reply_lang)
                    new_key = f"tts_{len(history) + 1}_{reply_lang}_{hashlib.md5(reply.answer_text.encode('utf-8')).hexdigest()[:8]}"
                    tts_cache[new_key] = audio_mp3
                    st.audio(audio_mp3, format="audio/mp3", autoplay=True)
                except VoiceServiceError as exc:
                    st.caption(f"TTS unavailable: {exc}")

        if session:
            repo.save_ai_message(session.user_id, subject_id, active_tid, "learner", prompt, language=reply_lang)
            repo.save_ai_message(
                session.user_id,
                subject_id,
                active_tid,
                "assistant",
                reply.answer_text,
                language=reply_lang,
                provider_used=reply.provider,
                model_used=reply.model,
                retrieved_topic_ids=reply.retrieved_topic_ids,
            )
            repo.record_history(session.user_id, subject_id, active_tid, "tutor_question", "student_led")
        else:
            st.session_state["guest_tutor_chat"].append({"sender": "learner", "content": prompt, "language": reply_lang})
            st.session_state["guest_tutor_chat"].append(
                {
                    "sender": "assistant",
                    "content": reply.answer_text,
                    "language": reply_lang,
                    "provider_used": reply.provider,
                    "model_used": reply.model,
                }
            )
        if reply.is_out_of_context or reply.is_did_you_mean:
            st.rerun()
