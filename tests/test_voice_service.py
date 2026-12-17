"""Tests for bilingual English/Urdu voice STT (Groq Whisper + Gemini fallback) and TTS cleaning."""

from __future__ import annotations

import httpx
import pytest

from config import AppSettings
from services.voice_service import (
    VoiceServiceError,
    clean_text_for_tts,
    transcribe_audio,
)


def _make_settings(groq_key: str = "gsk_test_12345678", gemini_key: str = "AIza_test_12345678") -> AppSettings:
    return AppSettings(
        storage_mode="local_sqlite",
        supabase_url="",
        supabase_anon_key="",
        local_sqlite_path=":memory:",
        ai_provider_priority=("groq", "gemini"),
        groq_api_key=groq_key,
        groq_model="openai/gpt-oss-20b",
        gemini_api_key=gemini_key,
        gemini_model="gemini-2.5-flash",
        ai_max_requests_per_user_per_day=30,
        ai_max_requests_per_user_per_minute=5,
        ai_max_tokens_per_request=800,
        ai_request_timeout_seconds=10,
        ai_allow_paid_fallback=False,
    )


def test_clean_text_for_tts_strips_markdown():
    raw = "### **Fractions** `3/4` means [three quarters](https://example.com)!"
    cleaned = clean_text_for_tts(raw)
    assert "#" not in cleaned
    assert "*" not in cleaned
    assert "`" not in cleaned
    assert "three quarters" in cleaned


def test_transcribe_audio_uses_groq_whisper_for_urdu():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "groq.com" in str(request.url)
        return httpx.Response(200, json={"text": "کسر کیا ہوتی ہے؟"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = transcribe_audio(b"RIFF....WAVE", language="ur", settings=_make_settings(), http_client=client)
    assert res.provider == "groq-whisper"
    assert res.text == "کسر کیا ہوتی ہے؟"
    assert res.language == "ur"


def test_transcribe_audio_falls_back_to_gemini_on_groq_429():
    def handler(request: httpx.Request) -> httpx.Response:
        if "groq.com" in str(request.url):
            return httpx.Response(429, text="rate limit exceeded")
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "What is multiplication?"}]}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = transcribe_audio(b"RIFF....WAVE", language="en", settings=_make_settings(), http_client=client)
    assert res.provider == "gemini-audio"
    assert res.text == "What is multiplication?"


def test_transcribe_audio_raises_clear_error_when_no_keys():
    with pytest.raises(VoiceServiceError) as exc:
        transcribe_audio(b"RIFF....WAVE", language="en", settings=_make_settings(groq_key="", gemini_key=""))
    assert "API key" in str(exc.value)
