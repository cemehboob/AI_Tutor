"""'Tutor' — FAISS Documentation RAG Help Chatbot Page.

Helps Students, Guests, and Administrators understand how to use every screen,
button, simulation, math solver, voice feature, and Admin Panel control in AI Tutor.
"""

from __future__ import annotations

import streamlit as st

from services.doc_rag_service import DocumentationFAISSIndex, TutorHelpChatbotService


@st.cache_resource(show_spinner=False)
def _get_cached_doc_index() -> DocumentationFAISSIndex:
    return DocumentationFAISSIndex()


def render_help_tutor_page(ctx: dict) -> None:
    lang = st.session_state["lang"]
    is_ur = lang == "ur"
    session = st.session_state.get("auth_session")
    user_id = session.user_id if session else "guest_help_tutor"
    provider_manager = ctx.get("provider_manager")

    doc_index = _get_cached_doc_index()
    bot = TutorHelpChatbotService(doc_index=doc_index, provider_manager=provider_manager)

    h1, h2, h3 = st.columns([2.8, 0.9, 0.9], vertical_alignment="center")
    with h1:
        st.header("💬 " + ("ٹیوٹر — ایپلی کیشن ہیلپ چیٹ بوٹ" if is_ur else "Tutor — AI Tutor App Help Chatbot"))
    with h2:
        if st.button("← " + ("واپس" if is_ur else "Back"), use_container_width=True, key="help_tutor_back"):
            default_page = "dashboard" if session else ("subjects" if st.session_state.get("is_guest") else "welcome")
            return_page = st.session_state.pop("help_tutor_return_page", default_page)
            if return_page == "help_tutor":
                return_page = default_page
            st.session_state["current_page"] = return_page
            st.rerun()
    with h3:
        if st.button("🗑️ " + ("چیٹ صاف کریں" if is_ur else "Clear Chat"), use_container_width=True, key="help_tutor_clear"):
            st.session_state["help_tutor_messages"] = []
            st.rerun()

    backend_badge = "FAISS (`IndexFlatIP`)" if doc_index.index_backend == "faiss" else "NumPy Cosine Fallback"
    st.caption(
        f"⚡ {backend_badge} · {len(doc_index.chunks)} indexed chunks from {len(doc_index.doc_files)} documentation files (`documentation/`)"
        if not is_ur
        else f"⚡ {backend_badge} · {len(doc_index.doc_files)} دستاویزات سے {len(doc_index.chunks)} حصے انڈیکس کیے گئے (`documentation/`)"
    )

    # Starter quick-question buttons
    starters = (
        [
            "ایجوکیشنل سیمولیشن اسٹوڈیو کیسے استعمال کریں؟",
            "میتھس سوال حل کنندہ (Math Solver) کیسے کام کرتا ہے؟",
            "روزانہ اسٹڈی ٹائمر اور سرپرائز ٹیسٹ کیسے کام کرتے ہیں؟",
            "ایڈمن پینل میں رات 00:00 کوئز اور ماڈل ٹیسٹ کیسے کریں؟",
        ]
        if is_ur
        else [
            "How do I use the Educational Simulation Studio?",
            "How does the Mathematics Question Solver work?",
            "How do the Daily Study Timer and AI Surprise Test work?",
            "How do Admins approve nightly quizzes and test AI models?",
        ]
    )

    st.caption("فوری سوالات:" if is_ur else "Quick Questions:")
    q_cols = st.columns(2)
    clicked_starter: str | None = None
    for idx, q_txt in enumerate(starters):
        if q_cols[idx % 2].button(q_txt, key=f"help_starter_{idx}", use_container_width=True):
            clicked_starter = q_txt

    messages: list[dict] = st.session_state.setdefault("help_tutor_messages", [])
    if not messages:
        welcome_msg = (
            "السلام علیکم! میں **ٹیوٹر (Tutor)** ہوں — آپ کا آفیشل ایپ ہیلپ اسسٹنٹ۔ مجھ سے پوچھیں کہ اسباق، سیمولیشن اسٹوڈیو، میتھس سولور، وائس ٹیوٹر، یا ایڈمن پینل کیسے استعمال کریں!"
            if is_ur
            else "Hi! I am **Tutor**, your official AI Tutor App Assistant powered by FAISS documentation search. Ask me how to use any student or admin feature in this application!"
        )
        with st.chat_message("assistant"):
            st.write(welcome_msg)

    for m in messages:
        with st.chat_message(m["role"]):
            st.write(m["content"])
            if m["role"] == "assistant" and m.get("sources"):
                with st.expander(
                    "📚 " + ("FAISS سے حاصل کردہ حوالہ جات" if is_ur else f"Sources Retrieved via FAISS ({len(m['sources'])})"),
                    expanded=False,
                ):
                    for s in m["sources"]:
                        st.markdown(f"• **`{s['doc_file']}`** › *{s['section']}* (similarity: `{s['score']:.2f}`)")
                if m.get("provider"):
                    st.caption(f"Engine: {m['index_backend']} | Provider: {m['provider']} ({m['model']})")

    typed_q = st.chat_input(
        "ٹیوٹر سے ایپلی کیشن کے کسی بھی فیچر کے بارے میں پوچھیں..."
        if is_ur
        else "Ask Tutor anything about how to use or administer AI Tutor..."
    )
    user_q = clicked_starter or typed_q

    if user_q:
        messages.append({"role": "user", "content": user_q})
        with st.chat_message("user"):
            st.write(user_q)

        with st.spinner("Searching documentation via FAISS..." if not is_ur else "FAISS کے ذریعے دستاویزات میں تلاش جاری ہے..."):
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
