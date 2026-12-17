"""Free-tier Bilingual Voice Service (English & Urdu STT + TTS).

- Speech-to-Text (STT):
  1. Primary: Groq free-tier Whisper (`whisper-large-v3-turbo`)
  2. Fallback: Google Gemini free-tier Flash (`gemini-2.5-flash`) inline audio
  Zero paid APIs; strict secret redaction on errors.

- Text-to-Speech (TTS):
  Uses `gTTS` (free, pure-Python, supports both `en` and `ur`, no system binaries needed).
"""

from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass

import httpx

from config import AppSettings, redact_secrets


class VoiceServiceError(Exception):
    """Raised when speech transcription or synthesis fails gracefully."""


@dataclass
class TranscriptionResult:
    text: str
    provider: str
    language: str


def clean_text_for_tts(text: str, max_chars: int = 1500) -> str:
    """Strip markdown symbols so TTS reads naturally in English or Urdu."""
    if not text:
        return ""
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    cleaned = re.sub(r"[#*_`~>|]", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_chars]


def _transcribe_with_groq(
    audio_bytes: bytes,
    filename: str,
    language: str,
    api_key: str,
    timeout_seconds: int = 25,
    http_client: httpx.Client | None = None,
) -> TranscriptionResult:
    endpoint = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key}"}
    data: dict[str, str] = {
        "model": "whisper-large-v3-turbo",
        "response_format": "json",
    }
    if language in ("en", "ur"):
        data["language"] = language

    files = {"file": (filename or "recording.wav", audio_bytes, "audio/wav")}

    try:
        if http_client is not None:
            resp = http_client.post(endpoint, headers=headers, data=data, files=files, timeout=timeout_seconds)
        else:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(endpoint, headers=headers, data=data, files=files)
    except httpx.TimeoutException as exc:
        raise VoiceServiceError("Groq speech transcription timed out.") from exc
    except httpx.HTTPError as exc:
        raise VoiceServiceError(f"Groq speech network error: {redact_secrets(str(exc), [api_key])}") from exc

    if resp.status_code == 429:
        raise VoiceServiceError("Groq free-tier audio rate limit reached (HTTP 429).")
    if resp.status_code >= 400:
        safe_body = redact_secrets(resp.text[:180], [api_key])
        raise VoiceServiceError(f"Groq transcription failed (HTTP {resp.status_code}): {safe_body}")

    try:
        text = (resp.json().get("text") or "").strip()
    except Exception as exc:
        raise VoiceServiceError("Groq returned an invalid transcription response.") from exc

    if not text:
        raise VoiceServiceError("No speech detected in the recording. Please try speaking clearly.")

    return TranscriptionResult(text=text, provider="groq-whisper", language=language)


def _transcribe_with_gemini(
    audio_bytes: bytes,
    language: str,
    api_key: str,
    model: str = "gemini-3.5-flash-lite",
    timeout_seconds: int = 25,
    http_client: httpx.Client | None = None,
) -> TranscriptionResult:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    lang_hint = "Urdu" if language == "ur" else ("English" if language == "en" else "English or Urdu")
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"Transcribe this student's spoken question accurately in {lang_hint}. "
                            "Return ONLY the transcription text with no extra commentary."
                        )
                    },
                    {
                        "inlineData": {
                            "mimeType": "audio/wav",
                            "data": b64_audio,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {"maxOutputTokens": 300, "temperature": 0.0},
    }

    try:
        if http_client is not None:
            resp = http_client.post(url, headers=headers, json=payload, timeout=timeout_seconds)
        else:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise VoiceServiceError("Gemini speech transcription timed out.") from exc
    except httpx.HTTPError as exc:
        raise VoiceServiceError(f"Gemini speech network error: {redact_secrets(str(exc), [api_key])}") from exc

    if resp.status_code == 429:
        raise VoiceServiceError("Gemini free-tier rate limit reached (HTTP 429).")
    if resp.status_code >= 400:
        safe_body = redact_secrets(resp.text[:180], [api_key])
        raise VoiceServiceError(f"Gemini transcription failed (HTTP {resp.status_code}): {safe_body}")

    try:
        parts = resp.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except Exception as exc:
        raise VoiceServiceError("Gemini returned an invalid transcription response.") from exc

    if not text:
        raise VoiceServiceError("No speech detected in the recording.")

    return TranscriptionResult(text=text, provider="gemini-audio", language=language)


def transcribe_audio(
    audio_bytes: bytes,
    language: str,
    settings: AppSettings,
    filename: str = "recording.wav",
    http_client: httpx.Client | None = None,
) -> TranscriptionResult:
    """Transcribe English or Urdu audio using configured free-tier providers."""
    if not audio_bytes:
        raise VoiceServiceError("Empty audio recording.")

    errors: list[str] = []
    for provider in settings.ai_provider_priority:
        if provider == "groq" and settings.groq_api_key:
            try:
                return _transcribe_with_groq(
                    audio_bytes=audio_bytes,
                    filename=filename,
                    language=language,
                    api_key=settings.groq_api_key,
                    timeout_seconds=settings.ai_request_timeout_seconds,
                    http_client=http_client,
                )
            except VoiceServiceError as exc:
                errors.append(str(exc))
        elif provider == "gemini" and settings.gemini_api_key:
            try:
                return _transcribe_with_gemini(
                    audio_bytes=audio_bytes,
                    language=language,
                    api_key=settings.gemini_api_key,
                    model=settings.gemini_model,
                    timeout_seconds=settings.ai_request_timeout_seconds,
                    http_client=http_client,
                )
            except VoiceServiceError as exc:
                errors.append(str(exc))

    if not errors:
        raise VoiceServiceError(
            "Voice transcription requires a free Groq or Gemini API key. You can still type your question below."
        )
    raise VoiceServiceError("Voice transcription failed: " + " | ".join(errors))


def synthesize_speech(text: str, language: str = "en") -> bytes:
    """Convert English or Urdu tutor reply text into MP3 audio bytes using free gTTS."""
    cleaned = clean_text_for_tts(text)
    if not cleaned:
        raise VoiceServiceError("No text available to read aloud.")

    tts_lang = "ur" if language == "ur" else "en"
    try:
        from gtts import gTTS

        buf = io.BytesIO()
        gTTS(text=cleaned, lang=tts_lang, slow=False).write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except Exception as exc:
        raise VoiceServiceError(f"Text-to-speech is temporarily unavailable: {exc}") from exc
