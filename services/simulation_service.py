"""Bilingual Educational Simulation Studio Service (Zero-Cost, Client-Side HTML5 Canvas + gTTS).

Generates topic-tailored, interactive 2D / 2.5D / 3D animated educational simulations
in English and Urdu (with RTL support, crisp gTTS MP3 narration with browser TTS fallback,
synchronized subtitles, 5 distinct visual simulation styles, Fullscreen mode, WebM video
export, and standalone offline HTML download) for all 11 subjects and 220 curriculum topics.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from dataclasses import dataclass
from typing import Any

from services.simulation_generator import SimulationGeneratorProcess

_GENERATOR = SimulationGeneratorProcess()


SIMULATION_STYLES: dict[str, dict[str, str]] = {
    "process_flow": {
        "en": "Process and Flow Sim",
        "ur": "عمل اور بہاؤ کی نقل (Process & Flow)",
        "short": "process flow",
        "desc_en": "6-stage animated flowchart pipeline showing how the concept flows from Goal to Summary.",
        "desc_ur": "6 مراحل پر مشتمل متحرک فلو چارٹ جو مقصد سے خلاصے تک تصور کا بہاؤ دکھاتا ہے۔",
    },
    "worked_example": {
        "en": "Worked Example Walkthrough",
        "ur": "حل شدہ مثال کا مرحلہ وار جائزہ",
        "short": "worked example",
        "desc_en": "Split chalkboard solver walking step-by-step through a worked example from this lesson.",
        "desc_ur": "مرحلہ وار بلیک بورڈ حل جو سبق کی مثال کو قدم بہ قدم واضح کرتا ہے۔",
    },
    "concept_cards": {
        "en": "Concept Cards",
        "ur": "تصوراتی کارڈز (Concept Cards)",
        "short": "concept cards",
        "desc_en": "3D-stacked animated flashcards highlighting definitions, examples, mistakes, and memory cues.",
        "desc_ur": "متحرک فلیش کارڈز جو بنیادی تعریف، مثال، احتیاط اور یادداشت کے نکات دکھاتے ہیں۔",
    },
    "visual_lab": {
        "en": "Interactive Visual Lab",
        "ur": "انٹرایکٹو بصری لیب (Visual Lab)",
        "short": "visual lab",
        "desc_en": "Subject-tailored visual model (cell diagram, equal-groups math, atom, circuit, timeline, or grammar).",
        "desc_ur": "مضمون کے مطابق بصری ماڈل (خلیہ، ریاضی گروپس، ایٹم، سرکٹ، ٹائم لائن یا گرامر)۔",
    },
    "quick_recall": {
        "en": "Story & Check-In Sim",
        "ur": "کہانی اور فوری جائزہ (Check-In Sim)",
        "short": "check-in sim",
        "desc_en": "Guided storyboard walkthrough ending with a pause-and-think check-in and mastery trophy.",
        "desc_ur": "بصری کہانی، درمیان میں سوچنے کا سوال اور آخر میں کامیابی کا خلاصہ۔",
    },
}

VISUAL_MODES: tuple[str, ...] = ("2D", "2.5D", "3D")


@dataclass
class SimulationSpec:
    topic_id: str
    subject_id: str
    subject_name: str
    topic_title: str
    style: str
    visual_mode: str
    language: str
    visual_archetype: str
    scenes: list[dict[str, Any]]
    chapter_id: str = ""
    chapter_title: str = ""
    narration_enabled: bool = True
    subtitles_enabled: bool = True


def recommend_style_for_topic(
    subject_id: str,
    topic: dict[str, Any] | None = None,
    chapter: dict[str, Any] | None = None,
) -> str:
    """Return the most pedagogically effective default style for a (subject, chapter, topic)."""
    return _GENERATOR.recommend_style({"id": subject_id}, chapter, topic or {})


def detect_visual_archetype(
    subject_id: str,
    topic: dict[str, Any],
    chapter: dict[str, Any] | None = None,
) -> str:
    """Resolve the exact visual diagram archetype using Subject, Chapter, and Topic."""
    return _GENERATOR.resolve_visual_archetype({"id": subject_id}, chapter, topic)


def _split_sentences(text: str, max_parts: int = 4) -> list[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?۔])\s+", cleaned) if p.strip()]
    if not parts:
        return [cleaned]
    if len(parts) <= max_parts:
        return parts
    merged = parts[: max_parts - 1]
    merged.append(" ".join(parts[max_parts - 1 :]))
    return merged


def _extract_keywords(topic: dict[str, Any], lang: str) -> list[str]:
    title = topic.get("title_ur" if lang == "ur" else "title_en", "")
    exp = topic.get("explanation_ur" if lang == "ur" else "explanation_en", "")
    objs = [
        (o.get("ur") if lang == "ur" else o.get("en")) or ""
        for o in topic.get("objectives", [])
    ]
    candidates: list[str] = []
    if title:
        candidates.append(title[:28])
    for obj in objs[:2]:
        words = obj.split()
        if words:
            candidates.append(" ".join(words[:4])[:28])
    for sent in _split_sentences(exp, 3):
        words = sent.split()
        if words:
            candidates.append(" ".join(words[:4])[:28])
    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        c = c.strip(".,;:!?۔ ")
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out[:6]


def build_simulation_spec(
    topic: dict[str, Any],
    subject: dict[str, Any],
    chapter: dict[str, Any] | None = None,
    style: str = "process_flow",
    visual_mode: str = "2.5D",
    language: str = "en",
    narration_enabled: bool = True,
    subtitles_enabled: bool = True,
) -> SimulationSpec:
    """Build a structured 6-scene bilingual simulation spec using Subject, Chapter, and Topic."""
    sim_lang = "ur" if language == "ur" else "en"
    style = style if style in SIMULATION_STYLES else "process_flow"
    visual_mode = visual_mode if visual_mode in VISUAL_MODES else "2.5D"

    subj_id = subject.get("id") or topic.get("subject_id", "general")
    subj_name = subject.get("name_ur" if sim_lang == "ur" else "name_en") or subj_id.replace("_", " ").title()
    chapter_id = (chapter or {}).get("id") or topic.get("chapter_id", "")
    chapter_title = (
        (chapter or {}).get("title_ur" if sim_lang == "ur" else "title_en")
        or chapter_id.replace("_", " ").title()
    )
    topic_title = topic.get("title_ur" if sim_lang == "ur" else "title_en") or topic.get("id", "Lesson")
    explanation = topic.get("explanation_ur" if sim_lang == "ur" else "explanation_en") or ""
    objectives = [
        (o.get("ur") if sim_lang == "ur" else o.get("en")) or ""
        for o in topic.get("objectives", [])
    ]
    objectives = [o for o in objectives if o]
    examples = topic.get("examples", [])
    ex0 = examples[0] if examples else {}
    ex_title = ex0.get("title_ur" if sim_lang == "ur" else "title_en") or (
        "حل شدہ مثال" if sim_lang == "ur" else "Worked Example"
    )
    ex_content = ex0.get("content_ur" if sim_lang == "ur" else "content_en") or explanation

    exp_parts = _split_sentences(explanation, 3)
    ex_parts = _split_sentences(ex_content, 3)
    goal_text = " ".join(objectives[:2]) if objectives else (exp_parts[0] if exp_parts else topic_title)
    core_rule = exp_parts[0] if exp_parts else explanation
    context_text = exp_parts[1] if len(exp_parts) > 1 else (objectives[-1] if objectives else core_rule)
    input_text = ex_parts[0] if ex_parts else ex_content
    output_text = ex_parts[1] if len(ex_parts) > 1 else (ex_parts[-1] if ex_parts else core_rule)
    summary_text = (
        f"خلاصہ: {topic_title} میں آپ نے سیکھا — {objectives[0] if objectives else core_rule}"
        if sim_lang == "ur"
        else f"Summary: In {topic_title}, you learned to {objectives[0].rstrip('.').lower() if objectives else core_rule}"
    )

    blueprint = _GENERATOR.ensure_topic_simulation(subject, chapter, topic, persist=False)
    archetype = blueprint["visual_archetype"]
    keywords = _extract_keywords(topic, sim_lang)

    if sim_lang == "ur":
        pill_sets = {
            "process_flow": ["مقصد", "اصول", "سیاق", "مثال", "نتیجہ", "خلاصہ"],
            "worked_example": ["سوال", "اصول", "ترتیب", "حل", "جواب", "جانچ"],
            "concept_cards": ["تعارف", "تعریف", "اہم نکتہ", "مثال", "احتیاط", "یادداشت"],
            "visual_lab": ["مشاہدہ", "اجزاء", "عمل", "تجربہ", "نتیجہ", "خلاصہ"],
            "quick_recall": ["کہانی", "تصور", "مثال", "سوچیں", "جواب", "مہارت"],
        }
        title_prefixes = {
            "process_flow": [
                f"عمل کا جائزہ: {topic_title}",
                f"بنیادی اصول: {topic_title}",
                f"تصور کا سیاق: {topic_title}",
                f"عملی مثال: {ex_title}",
                f"نتیجہ اور اطلاق: {topic_title}",
                f"مکمل خلاصہ: {topic_title}",
            ],
            "worked_example": [
                f"مثال کی پہچان: {ex_title}",
                f"درست اصول کا انتخاب: {topic_title}",
                "مرحلہ 1: دی گئی معلومات ترتیب دیں",
                "مرحلہ 2: اصول کے مطابق حل کریں",
                "مرحلہ 3: حتمی جواب حاصل کریں",
                "جواب کی تصدیق اور خلاصہ",
            ],
            "concept_cards": [
                f"کارڈ 1: تعلیمی مقصد — {topic_title}",
                f"کارڈ 2: کلیدی تعریف — {topic_title}",
                "کارڈ 3: یہ تصور کیوں اہم ہے؟",
                f"کارڈ 4: عملی مثال — {ex_title}",
                "کارڈ 5: عام غلطی سے بچیں",
                "کارڈ 6: فوری یادداشت کا نکتہ",
            ],
            "visual_lab": [
                f"بصری لیب: {topic_title}",
                "اہم اجزاء کی پہچان",
                "اجزاء آپس میں کیسے کام کرتے ہیں؟",
                f"عملی تجربہ: {ex_title}",
                "مشاہدہ اور نتیجہ",
                f"لیب کا خلاصہ: {topic_title}",
            ],
            "quick_recall": [
                f"روزمرہ زندگی سے تعلق: {topic_title}",
                f"بنیادی تصور سمجھیں: {topic_title}",
                f"مثال سے وضاحت: {ex_title}",
                "فوری سوچ کا سوال (Check-In)",
                "درست جواب اور وضاحت",
                f"کامیابی کا خلاصہ: {topic_title}",
            ],
        }
        mistake_tip = f"احتیاط: {topic_title} کے مراحل کو ترتیب سے سمجھیں اور جلد بازی میں کوئی مرحلہ نہ چھوڑیں۔"
        check_prompt = f"فوری سوال: کیا آپ '{topic_title}' کو اپنے الفاظ میں بیان کر کے ایک مثال دے سکتے ہیں؟"
    else:
        pill_sets = {
            "process_flow": ["1. Goal", "2. Rule", "3. Context", "4. Input", "5. Output", "6. Summary"],
            "worked_example": ["1. Problem", "2. Rule", "3. Setup", "4. Solve", "5. Answer", "6. Verify"],
            "concept_cards": ["1. Goal", "2. Core Idea", "3. Key Fact", "4. Example", "5. Watch Out", "6. Memory Cue"],
            "visual_lab": ["1. Observe", "2. Parts", "3. Action", "4. Test", "5. Result", "6. Summary"],
            "quick_recall": ["1. Hook", "2. Concept", "3. Example", "4. Check-In", "5. Answer", "6. Mastery"],
        }
        title_prefixes = {
            "process_flow": [
                f"Process Overview: {topic_title}",
                f"Core Rule & Mechanism: {topic_title}",
                f"Connecting the Context: {topic_title}",
                f"Step-by-Step Input: {ex_title}",
                f"Result & Application: {topic_title}",
                f"Complete Recap: {topic_title}",
            ],
            "worked_example": [
                f"Worked Example: {ex_title}",
                f"Choose the Right Rule: {topic_title}",
                "Step 1 — Organize What Is Given",
                "Step 2 — Apply the Method Carefully",
                "Step 3 — Final Answer & Meaning",
                "Verify & Lock In the Method",
            ],
            "concept_cards": [
                f"Card 1 — Learning Goal: {topic_title}",
                f"Card 2 — Core Definition: {topic_title}",
                "Card 3 — Why It Matters",
                f"Card 4 — Real Example: {ex_title}",
                "Card 5 — Common Mistake to Avoid",
                "Card 6 — Quick Memory Cue",
            ],
            "visual_lab": [
                f"Visual Lab Overview: {topic_title}",
                f"Inside the Parts: {topic_title}",
                "How the Parts Work Together",
                f"Live Example in Action: {ex_title}",
                "Observed Outcome & Pattern",
                f"Lab Takeaways: {topic_title}",
            ],
            "quick_recall": [
                f"Real-World Hook: {topic_title}",
                f"Big Idea Explained: {topic_title}",
                f"Guided Example: {ex_title}",
                "Quick Check-In Challenge",
                "Model Answer & Why It Works",
                f"Mastery Summary: {topic_title}",
            ],
        }
        mistake_tip = f"Watch out: Don't skip the core rule of {topic_title}—always check each step against the worked example."
        check_prompt = f"Pause & Think: Can you explain '{topic_title}' in your own words and give one everyday example?"

    pills = pill_sets[style]
    titles = title_prefixes[style]

    narrations = [
        goal_text,
        core_rule,
        context_text,
        input_text,
        mistake_tip if style == "concept_cards" else (check_prompt if style == "quick_recall" else output_text),
        summary_text,
    ]
    if style == "quick_recall":
        narrations[3] = check_prompt
        narrations[4] = output_text

    scenes: list[dict[str, Any]] = []
    for idx in range(6):
        scenes.append(
            {
                "index": idx,
                "step_number": idx + 1,
                "pill": pills[idx],
                "title": titles[idx],
                "subtitle": narrations[idx],
                "narration": narrations[idx],
                "highlight_index": idx,
                "keywords": keywords,
                "example_title": ex_title,
                "example_snippet": ex_content[:180],
                "audioB64": "",
            }
        )

    return SimulationSpec(
        topic_id=topic.get("id", "topic"),
        subject_id=subj_id,
        subject_name=subj_name,
        chapter_id=chapter_id,
        chapter_title=chapter_title,
        topic_title=topic_title,
        style=style,
        visual_mode=visual_mode,
        language=sim_lang,
        visual_archetype=archetype,
        scenes=scenes,
        narration_enabled=narration_enabled,
        subtitles_enabled=subtitles_enabled,
    )


def attach_tts_audio_to_spec(
    spec: SimulationSpec,
    cache: dict[str, str] | None = None,
) -> SimulationSpec:
    """Attach free gTTS MP3 audio (base64) to each scene for reliable English & Urdu voice narration.

    Falls back silently to empty string (browser Web Speech TTS) if offline or gTTS unavailable.
    """
    from services.voice_service import VoiceServiceError, synthesize_speech

    audio_cache = cache if cache is not None else {}
    for sc in spec.scenes:
        text = (sc.get("narration") or "").strip()
        if not text:
            continue
        ckey = f"{spec.language}:{hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]}"
        if ckey in audio_cache:
            sc["audioB64"] = audio_cache[ckey]
            continue
        try:
            mp3_bytes = synthesize_speech(text, language=spec.language)
            b64 = base64.b64encode(mp3_bytes).decode("ascii")
            audio_cache[ckey] = b64
            sc["audioB64"] = b64
        except (VoiceServiceError, Exception):
            sc["audioB64"] = ""
    return spec


def build_simulation_html(spec: SimulationSpec) -> str:
    """Build a complete, self-contained HTML5 Canvas + gTTS/Web Speech + Fullscreen + WebM simulation."""
    is_ur = spec.language == "ur"
    style_meta = SIMULATION_STYLES.get(spec.style, SIMULATION_STYLES["process_flow"])
    style_short = style_meta["short"]
    lang_code = "UR" if is_ur else "EN"
    subj_upper = spec.subject_name.upper()
    dir_attr = "rtl" if is_ur else "ltr"

    payload = {
        "topicId": spec.topic_id,
        "subjectId": spec.subject_id,
        "subjectName": spec.subject_name,
        "subjectUpper": subj_upper,
        "chapterId": spec.chapter_id,
        "chapterTitle": spec.chapter_title,
        "topicTitle": spec.topic_title,
        "style": spec.style,
        "styleShort": style_short,
        "visualMode": spec.visual_mode,
        "language": spec.language,
        "langCode": lang_code,
        "isUrdu": is_ur,
        "archetype": spec.visual_archetype,
        "narrationEnabled": spec.narration_enabled,
        "subtitlesEnabled": spec.subtitles_enabled,
        "scenes": spec.scenes,
    }
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    safe_title = html.escape(f"AI Tutor Simulation — {spec.topic_title}")

    play_lbl = "چلائیں" if is_ur else "Play"
    pause_lbl = "روکیں" if is_ur else "Pause"
    narration_lbl = "آواز" if is_ur else "Narration"
    subtitles_lbl = "ذیلی عنوان" if is_ur else "Subtitles"
    labels_lbl = "لیبلز" if is_ur else "Labels"
    export_lbl = "WebM محفوظ کریں" if is_ur else "Export WebM"
    fs_lbl = "فل اسکرین" if is_ur else "Fullscreen"
    voice_lbl = "آواز کا انداز:" if is_ur else "VOICE PERSONA:"
    replay_lbl = "اس مرحلے کی آواز دوبارہ سنیں" if is_ur else "Replay Step Voice"

    return f"""<!DOCTYPE html>
<html lang="{spec.language}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_title}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Nastaliq Urdu", "Jameel Noori Nastaleeq", sans-serif;
    background: transparent;
    color: #f0f6fc;
    overflow-x: hidden;
  }}
  .studio-shell {{
    background: linear-gradient(180deg, #0d1b30 0%, #091426 100%);
    border: 1px solid rgba(110, 168, 254, 0.24);
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 0 14px 36px rgba(6, 15, 32, 0.42);
    display: flex;
    flex-direction: column;
  }}
  .studio-shell:fullscreen {{
    border-radius: 0;
    height: 100vh;
    justify-content: space-between;
  }}
  .studio-shell:fullscreen canvas#simCanvas {{
    height: calc(100vh - 290px);
  }}
  .studio-header {{
    padding: 13px 20px 10px 20px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    background: rgba(12, 26, 48, 0.9);
  }}
  .header-meta {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11px;
    letter-spacing: 0.06em;
    color: #7cc4fa;
    font-weight: 700;
    margin-bottom: 4px;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .header-meta-right {{
    color: #9fb3c8;
    font-weight: 600;
  }}
  .scene-title {{
    font-size: 17.5px;
    font-weight: 700;
    color: #ffffff;
    line-height: 1.4;
    direction: {dir_attr};
    text-align: {"right" if is_ur else "left"};
  }}
  .progress-track {{
    height: 3px;
    background: rgba(255, 255, 255, 0.08);
    width: 100%;
  }}
  .progress-fill {{
    height: 100%;
    background: linear-gradient(90deg, #47a3f3, #38d9a9);
    width: 16.6%;
    transition: width 0.35s ease;
  }}
  .stepper-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 32px 4px 32px;
    position: relative;
  }}
  .stepper-line {{
    position: absolute;
    left: 44px;
    right: 44px;
    top: 50%;
    height: 2px;
    background: rgba(148, 163, 184, 0.25);
    z-index: 0;
  }}
  .step-dot {{
    position: relative;
    z-index: 1;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    border: 1.5px solid rgba(148, 163, 184, 0.45);
    background: #13233d;
    color: #cbd5e1;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.25s ease;
  }}
  .step-dot.active {{
    background: #52b2ff;
    border-color: #93d5ff;
    color: #061529;
    box-shadow: 0 0 14px rgba(82, 178, 255, 0.7);
    transform: scale(1.1);
  }}
  .step-dot.done {{
    background: #1c4c5e;
    border-color: #38d9a9;
    color: #e6fcf5;
  }}
  .stage-wrap {{
    padding: 6px 18px 8px 18px;
    position: relative;
  }}
  canvas#simCanvas {{
    width: 100%;
    height: 355px;
    display: block;
    border-radius: 12px;
    background: #0a1628;
  }}
  .subtitle-box {{
    margin: 0 20px 10px 20px;
    padding: 11px 16px;
    border-radius: 10px;
    background: rgba(5, 11, 22, 0.9);
    border: 1px solid rgba(148, 163, 184, 0.2);
    color: #f1f5f9;
    font-size: {"14.5px" if is_ur else "13.8px"};
    line-height: {"1.85" if is_ur else "1.5"};
    text-align: center;
    direction: {dir_attr};
    min-height: 58px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .subtitle-box.hidden {{
    display: none;
  }}
  .controls-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 7px;
    padding: 9px 14px;
    background: #081222;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }}
  .ctrl-group {{
    display: flex;
    align-items: center;
    gap: 5px;
    flex-wrap: wrap;
  }}
  .cbtn {{
    background: #172740;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: all 0.18s ease;
  }}
  .cbtn:hover {{ background: #223859; }}
  .cbtn.play-btn {{
    background: #3b9eff;
    color: #05162b;
    border-color: #6bc0ff;
    padding: 6px 14px;
  }}
  .cbtn.mode-active {{
    background: #3b9eff;
    color: #05162b;
    border-color: #7cc4fa;
  }}
  .cbtn.pill-green {{
    background: #2f855a;
    color: #ffffff;
    border-color: #48bb78;
  }}
  .cbtn.pill-amber {{
    background: #c07a28;
    color: #ffffff;
    border-color: #ed8936;
  }}
  .cbtn.pill-teal {{
    background: #2c7a7b;
    color: #ffffff;
    border-color: #4fd1c5;
  }}
  .cbtn.off {{
    background: #172740;
    color: #94a3b8;
    border-color: rgba(148, 163, 184, 0.2);
  }}
  select.csel {{
    background: #172740;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 8px;
    padding: 6px 9px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  .voice-bar {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 9px 14px 12px 14px;
    background: #060e1c;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
    font-size: 12px;
    color: #7cc4fa;
    font-weight: 700;
    letter-spacing: 0.03em;
  }}
  .export-status {{
    font-size: 11.5px;
    color: #68d391;
    margin-left: auto;
  }}
</style>
</head>
<body>
<div id="studioShell" class="studio-shell">
  <div class="studio-header">
    <div class="header-meta">
      <span id="metaLeft">AI TUTOR {spec.visual_mode} SIMULATION · {subj_upper} · SCENE 1/6</span>
      <span id="metaRight" class="header-meta-right">VISUAL DIAGRAM · {spec.visual_mode} · {lang_code} · {style_short}</span>
    </div>
    <div id="sceneTitle" class="scene-title"></div>
  </div>
  <div class="progress-track"><div id="progressFill" class="progress-fill"></div></div>

  <div class="stepper-row">
    <div class="stepper-line"></div>
    <button class="step-dot active" data-step="0">1</button>
    <button class="step-dot" data-step="1">2</button>
    <button class="step-dot" data-step="2">3</button>
    <button class="step-dot" data-step="3">4</button>
    <button class="step-dot" data-step="4">5</button>
    <button class="step-dot" data-step="5">6</button>
  </div>

  <div class="stage-wrap">
    <canvas id="simCanvas"></canvas>
  </div>

  <div id="subtitleBox" class="subtitle-box"></div>

  <div class="controls-bar">
    <div class="ctrl-group">
      <button id="btnRestart" class="cbtn" title="Restart">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>
      </button>
      <button id="btnPrev" class="cbtn" title="Previous">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6l8.5 6V6z"/></svg>
      </button>
      <button id="btnPlay" class="cbtn play-btn">▶ {play_lbl}</button>
      <button id="btnNext" class="cbtn" title="Next">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><path d="M16 6h2v12h-2zM6 18l8.5-6L6 6z"/></svg>
      </button>
    </div>

    <div class="ctrl-group">
      <button class="cbtn mode-btn" data-mode="2D">2D</button>
      <button class="cbtn mode-btn" data-mode="2.5D">2.5D</button>
      <button class="cbtn mode-btn" data-mode="3D">3D</button>
      <select id="speedSel" class="csel">
        <option value="0.75">0.75x</option>
        <option value="1" selected>1x</option>
        <option value="1.25">1.25x</option>
        <option value="1.5">1.5x</option>
      </select>
    </div>

    <div class="ctrl-group">
      <button id="btnNarration" class="cbtn pill-green">🔊 {narration_lbl}</button>
      <button id="btnSubtitles" class="cbtn pill-amber">💬 {subtitles_lbl}</button>
      <button id="btnLabels" class="cbtn pill-amber">🏷️ {labels_lbl}</button>
      <button id="btnExport" class="cbtn pill-teal">⬇ {export_lbl}</button>
      <button id="btnFullscreen" class="cbtn" title="{fs_lbl}">⛶ {fs_lbl}</button>
    </div>
  </div>

  <div class="voice-bar">
    <span>{voice_lbl}</span>
    <select id="voicePersona" class="csel">
      <option value="woman">Woman — Clear, warm voice (خاتون)</option>
      <option value="man">Man — Calm, steady voice (مرد)</option>
      <option value="friendly">Friendly — Upbeat tutor (دوستانہ)</option>
    </select>
    <button id="btnReplayVoice" class="cbtn">🔊 {replay_lbl}</button>
    <span id="exportStatus" class="export-status"></span>
  </div>
</div>

<script>
const SIM = {payload_json};

const state = {{
  step: 0,
  playing: false,
  mode: SIM.visualMode || "2.5D",
  speed: 1.0,
  narration: !!SIM.narrationEnabled,
  subtitles: !!SIM.subtitlesEnabled,
  labels: true,
  persona: "woman",
  t: 0,
  stepTimer: null,
  activeAudio: null,
  recording: false
}};

const studioShell = document.getElementById("studioShell");
const canvas = document.getElementById("simCanvas");
const ctx = canvas.getContext("2d");
const metaLeft = document.getElementById("metaLeft");
const metaRight = document.getElementById("metaRight");
const sceneTitleEl = document.getElementById("sceneTitle");
const progressFill = document.getElementById("progressFill");
const subtitleBox = document.getElementById("subtitleBox");
const btnPlay = document.getElementById("btnPlay");
const btnNarration = document.getElementById("btnNarration");
const btnSubtitles = document.getElementById("btnSubtitles");
const btnLabels = document.getElementById("btnLabels");
const exportStatus = document.getElementById("exportStatus");

// Preload browser speechSynthesis voices
if ("speechSynthesis" in window) {{
  window.speechSynthesis.getVoices();
  window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices();
}}

function resizeCanvas() {{
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(600, Math.floor(rect.width * dpr));
  canvas.height = Math.max(280, Math.floor(rect.height * dpr));
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}}
window.addEventListener("resize", resizeCanvas);
document.addEventListener("fullscreenchange", () => setTimeout(resizeCanvas, 80));
resizeCanvas();

function stopVoice() {{
  if (state.activeAudio) {{
    try {{ state.activeAudio.pause(); state.activeAudio.currentTime = 0; }} catch (e) {{}}
    state.activeAudio = null;
  }}
  if ("speechSynthesis" in window) {{
    try {{ window.speechSynthesis.cancel(); }} catch (e) {{}}
  }}
}}

function advanceAfterCurrent() {{
  clearTimeout(state.stepTimer);
  if (!state.playing) return;
  state.stepTimer = setTimeout(() => {{
    if (!state.playing) return;
    if (state.step < SIM.scenes.length - 1) {{
      state.step += 1;
      syncUI(true);
    }} else {{
      state.playing = false;
      syncUI(false);
    }}
  }}, 750);
}}

function speakStep(scene, autoAdvance) {{
  stopVoice();
  clearTimeout(state.stepTimer);

  const fallbackTimer = () => {{
    if (!autoAdvance || !state.playing) return;
    const dur = Math.max(3000, Math.round(5400 / state.speed));
    state.stepTimer = setTimeout(() => {{
      if (!state.playing) return;
      if (state.step < SIM.scenes.length - 1) {{
        state.step += 1;
        syncUI(true);
      }} else {{
        state.playing = false;
        syncUI(false);
      }}
    }}, dur);
  }};

  if (!state.narration) {{
    fallbackTimer();
    return;
  }}

  // Primary: Crisp embedded gTTS MP3 audio (works identically for Urdu & English everywhere)
  if (scene.audioB64) {{
    try {{
      const audio = new Audio("data:audio/mp3;base64," + scene.audioB64);
      const personaMult = state.persona === "man" ? 0.93 : (state.persona === "friendly" ? 1.07 : 1.0);
      audio.playbackRate = Math.min(2.0, Math.max(0.6, state.speed * personaMult));
      state.activeAudio = audio;
      audio.onended = () => {{
        if (autoAdvance && state.playing) advanceAfterCurrent();
      }};
      audio.onerror = () => fallbackTimer();
      const p = audio.play();
      if (p && p.catch) p.catch(() => fallbackTimer());
      return;
    }} catch (e) {{}}
  }}

  // Secondary fallback: Browser Web Speech API
  if ("speechSynthesis" in window) {{
    try {{
      const utter = new SpeechSynthesisUtterance(scene.narration);
      utter.lang = SIM.isUrdu ? "ur-PK" : "en-US";
      const voices = window.speechSynthesis.getVoices() || [];
      const prefix = SIM.isUrdu ? "ur" : "en";
      const matched = voices.filter(v => (v.lang || "").toLowerCase().startsWith(prefix));
      if (matched.length > 0) {{
        utter.voice = (state.persona === "man" && matched.length > 1) ? matched[1] : matched[0];
      }}
      utter.pitch = state.persona === "man" ? 0.88 : (state.persona === "friendly" ? 1.15 : 1.06);
      utter.rate = Math.min(1.8, Math.max(0.7, state.speed * 0.96));
      utter.onend = () => {{
        if (autoAdvance && state.playing) advanceAfterCurrent();
      }};
      utter.onerror = () => fallbackTimer();
      window.speechSynthesis.speak(utter);
      return;
    }} catch (e) {{}}
  }}
  fallbackTimer();
}}

function syncUI(triggerVoice) {{
  const sc = SIM.scenes[state.step];
  metaLeft.textContent = `AI TUTOR ${{state.mode}} SIMULATION · ${{SIM.subjectUpper}} · SCENE ${{state.step + 1}}/${{SIM.scenes.length}}`;
  metaRight.textContent = `VISUAL DIAGRAM · ${{state.mode}} · ${{SIM.langCode}} · ${{SIM.styleShort}}`;
  sceneTitleEl.textContent = sc.title;
  progressFill.style.width = `${{((state.step + 1) / SIM.scenes.length) * 100}}%`;
  subtitleBox.textContent = sc.subtitle;
  subtitleBox.classList.toggle("hidden", !state.subtitles);

  document.querySelectorAll(".step-dot").forEach((el, i) => {{
    el.classList.toggle("active", i === state.step);
    el.classList.toggle("done", i < state.step);
  }});
  document.querySelectorAll(".mode-btn").forEach(el => {{
    el.classList.toggle("mode-active", el.dataset.mode === state.mode);
  }});
  btnNarration.className = "cbtn " + (state.narration ? "pill-green" : "off");
  btnSubtitles.className = "cbtn " + (state.subtitles ? "pill-amber" : "off");
  btnLabels.className = "cbtn " + (state.labels ? "pill-amber" : "off");
  btnPlay.textContent = state.playing ? "⏸ {pause_lbl}" : "▶ {play_lbl}";

  if (triggerVoice) speakStep(sc, state.playing);
}}

document.querySelectorAll(".step-dot").forEach(btn => {{
  btn.addEventListener("click", () => {{
    state.step = Number(btn.dataset.step);
    syncUI(true);
  }});
}});

document.querySelectorAll(".mode-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    state.mode = btn.dataset.mode;
    syncUI(false);
  }});
}});

document.getElementById("btnRestart").addEventListener("click", () => {{
  state.step = 0;
  syncUI(true);
}});

document.getElementById("btnPrev").addEventListener("click", () => {{
  state.step = Math.max(0, state.step - 1);
  syncUI(true);
}});

document.getElementById("btnNext").addEventListener("click", () => {{
  state.step = Math.min(SIM.scenes.length - 1, state.step + 1);
  syncUI(true);
}});

btnPlay.addEventListener("click", () => {{
  state.playing = !state.playing;
  if (state.playing && state.step === SIM.scenes.length - 1) state.step = 0;
  syncUI(state.playing);
  if (!state.playing) {{
    clearTimeout(state.stepTimer);
    stopVoice();
  }}
}});

document.getElementById("speedSel").addEventListener("change", e => {{
  state.speed = parseFloat(e.target.value) || 1.0;
  if (state.activeAudio) {{
    const personaMult = state.persona === "man" ? 0.93 : (state.persona === "friendly" ? 1.07 : 1.0);
    state.activeAudio.playbackRate = Math.min(2.0, Math.max(0.6, state.speed * personaMult));
  }}
}});

btnNarration.addEventListener("click", () => {{
  state.narration = !state.narration;
  if (!state.narration) stopVoice();
  syncUI(false);
}});

btnSubtitles.addEventListener("click", () => {{
  state.subtitles = !state.subtitles;
  syncUI(false);
}});

btnLabels.addEventListener("click", () => {{
  state.labels = !state.labels;
  syncUI(false);
}});

document.getElementById("voicePersona").addEventListener("change", e => {{
  state.persona = e.target.value;
}});

document.getElementById("btnReplayVoice").addEventListener("click", () => {{
  state.narration = true;
  syncUI(false);
  speakStep(SIM.scenes[state.step], state.playing);
}});

document.getElementById("btnFullscreen").addEventListener("click", () => {{
  if (!document.fullscreenElement) {{
    if (studioShell.requestFullscreen) studioShell.requestFullscreen();
  }} else {{
    if (document.exitFullscreen) document.exitFullscreen();
  }}
}});

document.getElementById("btnExport").addEventListener("click", () => {{
  if (state.recording) return;
  if (!canvas.captureStream || typeof MediaRecorder === "undefined") {{
    exportStatus.textContent = SIM.isUrdu ? "اس براؤزر میں WebM سپورٹ نہیں ہے۔" : "WebM export not supported in this browser.";
    return;
  }}
  try {{
    state.recording = true;
    exportStatus.textContent = SIM.isUrdu ? "ویڈیو ریکارڈ ہو رہی ہے (5 سیکنڈ)..." : "Recording clip (5s)...";
    const stream = canvas.captureStream(30);
    const recorder = new MediaRecorder(stream, {{ mimeType: "video/webm" }});
    const chunks = [];
    recorder.ondataavailable = e => {{ if (e.data.size > 0) chunks.push(e.data); }};
    recorder.onstop = () => {{
      const blob = new Blob(chunks, {{ type: "video/webm" }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ai_tutor_${{SIM.topicId}}_${{SIM.style}}.webm`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      state.recording = false;
      exportStatus.textContent = SIM.isUrdu ? "WebM محفوظ ہو گئی!" : "WebM exported!";
    }};
    recorder.start();
    setTimeout(() => {{ if (recorder.state !== "inactive") recorder.stop(); }}, 5000);
  }} catch (err) {{
    state.recording = false;
    exportStatus.textContent = "Export unavailable: " + err.message;
  }}
}});

// --- Canvas Helpers ---
function roundRect(c, x, y, w, h, r) {{
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}}

function wrapText(text, x, y, maxWidth, lineHeight, maxLines) {{
  const words = (text || "").split(/\\s+/);
  let line = "";
  let lines = [];
  for (let i = 0; i < words.length; i++) {{
    const testLine = line ? line + " " + words[i] : words[i];
    if (ctx.measureText(testLine).width > maxWidth && line) {{
      lines.push(line);
      line = words[i];
      if (lines.length >= maxLines - 1) {{
        // Append remaining truncated cleanly
        const rem = [line, ...words.slice(i + 1)].join(" ");
        let clipped = rem;
        while (clipped.length > 4 && ctx.measureText(clipped + "…").width > maxWidth) {{
          clipped = clipped.slice(0, -2);
        }}
        lines.push(clipped + (clipped.length < rem.length ? "…" : ""));
        line = "";
        break;
      }}
    }} else {{
      line = testLine;
    }}
  }}
  if (line) lines.push(line);
  lines.forEach((ln, idx) => ctx.fillText(ln, x, y + idx * lineHeight));
  return lines.length;
}}

function drawGrid(w, h) {{
  ctx.save();
  ctx.strokeStyle = "rgba(124, 196, 250, 0.06)";
  ctx.lineWidth = 1;
  const step = 28;
  for (let x = 0; x < w; x += step) {{ ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }}
  for (let y = 0; y < h; y += step) {{ ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }}
  ctx.restore();
}}

function drawBottomPills(cardX, cardY, cardW, cardH) {{
  const n = SIM.scenes.length;
  const padX = 16;
  const gap = 12;
  const pillW = (cardW - padX * 2 - gap * (n - 1)) / n;
  const pillH = 28;
  const y = cardY + cardH - 40;

  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";
  for (let i = 0; i < n; i++) {{
    const x = cardX + padX + i * (pillW + gap);
    const active = i === state.step;
    roundRect(ctx, x, y, pillW, pillH, 8);
    if (active) {{
      const g = ctx.createLinearGradient(x, y, x + pillW, y);
      g.addColorStop(0, "#4ca9f5");
      g.addColorStop(1, "#38b2ac");
      ctx.fillStyle = g;
      ctx.fill();
      ctx.strokeStyle = "#a3e0ff";
      ctx.lineWidth = 1.3;
      ctx.stroke();
    }} else {{
      ctx.fillStyle = "rgba(23, 39, 64, 0.9)";
      ctx.fill();
      ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }}
    ctx.fillStyle = active ? "#061529" : "#cbd5e1";
    ctx.font = "600 11px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const lbl = SIM.scenes[i].pill;
    ctx.fillText(lbl.length > 14 ? lbl.slice(0, 13) + "…" : lbl, x + pillW / 2, y + pillH / 2);

    if (i < n - 1) {{
      ctx.fillStyle = "rgba(124, 196, 250, 0.65)";
      ctx.font = "700 11px sans-serif";
      ctx.fillText("→", x + pillW + gap / 2, y + pillH / 2);
    }}
  }}
  ctx.restore();
}}

// =========================================================================
// STYLE 1: PROCESS AND FLOW SIM (6-Stage Horizontal Pipeline + Spotlight)
// =========================================================================
function drawProcessFlowStyle(cardX, cardY, cardW, cardH, t) {{
  const sc = SIM.scenes[state.step];
  const cx = cardX + cardW / 2;
  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";

  // Top Spotlight Box
  const boxW = Math.min(cardW - 60, 620);
  const boxH = 104;
  const boxX = cx - boxW / 2;
  const boxY = cardY + 20;
  roundRect(ctx, boxX, boxY, boxW, boxH, 14);
  const bg = ctx.createLinearGradient(boxX, boxY, boxX + boxW, boxY + boxH);
  bg.addColorStop(0, "rgba(37, 99, 235, 0.28)");
  bg.addColorStop(1, "rgba(20, 184, 166, 0.22)");
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.strokeStyle = "#52b2ff";
  ctx.lineWidth = 1.6;
  ctx.stroke();

  // Stage Badge
  roundRect(ctx, cx - 80, boxY - 12, 160, 24, 12);
  ctx.fillStyle = "#52b2ff";
  ctx.fill();
  ctx.fillStyle = "#061529";
  ctx.font = "700 11px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(`STAGE ${{state.step + 1}} · ${{sc.pill}}`, cx, boxY + 2);

  // Spotlight text
  ctx.fillStyle = "#f8fafc";
  ctx.font = "600 13.5px -apple-system, BlinkMacSystemFont, sans-serif";
  ctx.textAlign = "center";
  wrapText(sc.subtitle, cx, boxY + 34, boxW - 36, 22, 3);

  // Horizontal 6-Box Flow Pipeline
  const n = 6;
  const gap = 16;
  const nodeW = Math.min(92, (cardW - 54 - gap * (n - 1)) / n);
  const nodeH = 54;
  const totalW = n * nodeW + (n - 1) * gap;
  const startX = cx - totalW / 2;
  const flowY = boxY + boxH + 34;

  // Connecting rail
  ctx.strokeStyle = "rgba(124, 196, 250, 0.35)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(startX + nodeW / 2, flowY + nodeH / 2);
  ctx.lineTo(startX + totalW - nodeW / 2, flowY + nodeH / 2);
  ctx.stroke();

  // Active energy flow line up to current step
  if (state.step > 0) {{
    ctx.strokeStyle = "#38d9a9";
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(startX + nodeW / 2, flowY + nodeH / 2);
    ctx.lineTo(startX + state.step * (nodeW + gap) + nodeW / 2, flowY + nodeH / 2);
    ctx.stroke();
  }}

  // Animated glowing packet
  const segCount = Math.max(1, state.step);
  const p = (t * 0.55) % 1;
  const px = startX + nodeW / 2 + p * (segCount * (nodeW + gap));
  ctx.beginPath();
  ctx.arc(px, flowY + nodeH / 2, 5.5, 0, Math.PI * 2);
  ctx.fillStyle = "#fbd38d";
  ctx.fill();

  for (let i = 0; i < n; i++) {{
    const nx = startX + i * (nodeW + gap);
    const active = i === state.step;
    const done = i < state.step;
    const bob = active ? Math.sin(t * 4) * 3 : 0;
    roundRect(ctx, nx, flowY + bob, nodeW, nodeH, 10);
    ctx.fillStyle = active ? "#2b6cb0" : (done ? "#1e4e5f" : "#15253d");
    ctx.fill();
    ctx.strokeStyle = active ? "#90cdf4" : (done ? "#38d9a9" : "rgba(148,163,184,0.3)");
    ctx.lineWidth = active ? 2.4 : 1.2;
    ctx.stroke();

    if (state.labels) {{
      ctx.fillStyle = active ? "#ffffff" : "#cbd5e1";
      ctx.font = "700 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(SIM.scenes[i].pill.slice(0, 12), nx + nodeW / 2, flowY + bob + 32);
    }}
  }}
  ctx.restore();
}}

// =========================================================================
// STYLE 2: WORKED EXAMPLE WALKTHROUGH (Split Chalkboard Problem + Steps)
// =========================================================================
function drawWorkedExampleStyle(cardX, cardY, cardW, cardH, t) {{
  const sc = SIM.scenes[state.step];
  const pad = 22;
  const boardY = cardY + 18;
  const boardH = cardH - 72;
  const leftW = Math.floor((cardW - pad * 3) * 0.42);
  const rightW = cardW - pad * 3 - leftW;
  const leftX = cardX + pad;
  const rightX = leftX + leftW + pad;

  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";

  // Left Panel: Problem / Worked Example Card
  roundRect(ctx, leftX, boardY, leftW, boardH, 12);
  ctx.fillStyle = "rgba(16, 48, 52, 0.85)";
  ctx.fill();
  ctx.strokeStyle = "#4fd1c5";
  ctx.lineWidth = 1.8;
  ctx.stroke();

  ctx.fillStyle = "#81e6d9";
  ctx.font = "700 11.5px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(SIM.isUrdu ? "📘 مثال / سوال" : "📘 WORKED EXAMPLE", leftX + leftW / 2, boardY + 22);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 13px sans-serif";
  wrapText(sc.example_title, leftX + leftW / 2, boardY + 48, leftW - 22, 19, 2);

  ctx.fillStyle = "#e2e8f0";
  ctx.font = "500 12px sans-serif";
  wrapText(sc.example_snippet, leftX + leftW / 2, boardY + 94, leftW - 24, 19, 5);

  // Right Panel: Progressive Step-by-Step Solver
  roundRect(ctx, rightX, boardY, rightW, boardH, 12);
  ctx.fillStyle = "rgba(14, 29, 51, 0.9)";
  ctx.fill();
  ctx.strokeStyle = "rgba(124, 196, 250, 0.35)";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  ctx.fillStyle = "#7cc4fa";
  ctx.font = "700 11.5px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(SIM.isUrdu ? "✏️ مرحلہ وار حل" : "✏️ STEP-BY-STEP SOLUTION", rightX + rightW / 2, boardY + 22);

  const rowH = 31;
  for (let i = 0; i < 6; i++) {{
    const ry = boardY + 34 + i * rowH;
    const revealed = i <= state.step;
    const isCur = i === state.step;
    roundRect(ctx, rightX + 12, ry, rightW - 24, rowH - 5, 7);
    ctx.fillStyle = isCur ? "rgba(59, 158, 255, 0.28)" : (revealed ? "rgba(56, 178, 172, 0.16)" : "rgba(255,255,255,0.03)");
    ctx.fill();
    ctx.strokeStyle = isCur ? "#52b2ff" : (revealed ? "#38b2ac" : "rgba(148,163,184,0.14)");
    ctx.lineWidth = isCur ? 1.6 : 1;
    ctx.stroke();

    if (revealed && state.labels) {{
      const badge = i < state.step ? "✓" : (i === 5 ? "★" : `${{i + 1}}`);
      ctx.fillStyle = isCur ? "#ffffff" : "#cbd5e1";
      ctx.font = (isCur ? "700 " : "500 ") + "11.5px sans-serif";
      ctx.textAlign = "center";
      const snippet = `${{badge}}  ${{SIM.scenes[i].pill}}: ${{SIM.scenes[i].subtitle.slice(0, 42)}}${{SIM.scenes[i].subtitle.length > 42 ? "…" : ""}}`;
      ctx.fillText(snippet, rightX + rightW / 2, ry + 16);
    }}
  }}
  ctx.restore();
}}

// =========================================================================
// STYLE 3: CONCEPT CARDS (3D-Stacked Animated Flashcard Deck)
// =========================================================================
function drawConceptCardsStyle(cardX, cardY, cardW, cardH, t) {{
  const sc = SIM.scenes[state.step];
  const cx = cardX + cardW / 2;
  const cy = cardY + (cardH - 50) / 2;
  const floatY = Math.sin(t * 2.4) * 4;
  const deckW = Math.min(cardW - 120, 500);
  const deckH = 186;

  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";

  // Back stacked cards for 3D deck effect
  for (let b = 2; b >= 1; b--) {{
    ctx.save();
    ctx.translate(cx + b * 12, cy + floatY + b * 6);
    ctx.rotate(b * 0.028);
    roundRect(ctx, -deckW / 2, -deckH / 2, deckW, deckH, 18);
    ctx.fillStyle = b === 2 ? "rgba(30, 58, 95, 0.55)" : "rgba(44, 82, 130, 0.72)";
    ctx.fill();
    ctx.strokeStyle = "rgba(124, 196, 250, 0.22)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();
  }}

  // Front active flashcard
  const fx = cx - deckW / 2;
  const fy = cy - deckH / 2 + floatY;
  roundRect(ctx, fx, fy, deckW, deckH, 18);
  const palettes = [
    ["#1e4e8c", "#2c7a7b"],
    ["#553c9a", "#2b6cb0"],
    ["#285e61", "#2f855a"],
    ["#744210", "#b7791f"],
    ["#9b2c2c", "#c05621"],
    ["#234e52", "#319795"],
  ];
  const pal = palettes[state.step % palettes.length];
  const g = ctx.createLinearGradient(fx, fy, fx + deckW, fy + deckH);
  g.addColorStop(0, pal[0]);
  g.addColorStop(1, pal[1]);
  ctx.fillStyle = g;
  ctx.fill();
  ctx.strokeStyle = "#a3e0ff";
  ctx.lineWidth = 2;
  ctx.stroke();

  // Top ribbon pill
  roundRect(ctx, cx - 85, fy + 14, 170, 26, 13);
  ctx.fillStyle = "rgba(6, 21, 41, 0.65)";
  ctx.fill();
  ctx.fillStyle = "#90cdf4";
  ctx.font = "700 11.5px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(`CARD ${{state.step + 1}} / 6 · ${{sc.pill}}`, cx, fy + 31);

  // Card Headline
  ctx.fillStyle = "#ffffff";
  ctx.font = "700 15px -apple-system, BlinkMacSystemFont, sans-serif";
  wrapText(sc.title, cx, fy + 64, deckW - 44, 21, 2);

  // Card Body
  if (state.labels) {{
    ctx.fillStyle = "#edf2f7";
    ctx.font = "500 12.5px -apple-system, BlinkMacSystemFont, sans-serif";
    wrapText(sc.subtitle, cx, fy + 108, deckW - 48, 20, 3);
  }}

  // Progress dots inside card bottom
  for (let d = 0; d < 6; d++) {{
    ctx.beginPath();
    ctx.arc(cx - 40 + d * 16, fy + deckH - 14, d === state.step ? 4.5 : 3, 0, Math.PI * 2);
    ctx.fillStyle = d === state.step ? "#ffffff" : "rgba(255,255,255,0.35)";
    ctx.fill();
  }}
  ctx.restore();
}}

// =========================================================================
// STYLE 4: INTERACTIVE VISUAL LAB (Subject-Tailored Animated Models)
// =========================================================================
function drawCellLab(cx, cy, t) {{
  const pulse = 1 + 0.05 * Math.sin(t * 3.2);
  ctx.save();
  roundRect(ctx, cx - 155, cy - 82, 310, 152, 26);
  ctx.fillStyle = "rgba(38, 92, 54, 0.75)";
  ctx.fill();
  ctx.strokeStyle = state.step <= 1 ? "#68d391" : "#38a169";
  ctx.lineWidth = 3;
  ctx.stroke();

  ctx.setLineDash([6, 4]);
  roundRect(ctx, cx - 142, cy - 70, 284, 128, 20);
  ctx.strokeStyle = "rgba(198, 246, 213, 0.78)";
  ctx.lineWidth = 1.6;
  ctx.stroke();
  ctx.setLineDash([]);

  const nucR = 34 * (state.step === 1 || state.step === 2 ? pulse : 1);
  ctx.beginPath();
  ctx.arc(cx - 52, cy - 4, nucR, 0, Math.PI * 2);
  const ng = ctx.createRadialGradient(cx - 60, cy - 12, 6, cx - 52, cy - 4, nucR);
  ng.addColorStop(0, "#9f7aea");
  ng.addColorStop(1, "#6b46c1");
  ctx.fillStyle = ng;
  ctx.fill();
  ctx.strokeStyle = "#d6bcfa";
  ctx.lineWidth = 2;
  ctx.stroke();

  const chlorOffset = Math.sin(t * 2.2) * 3;
  ctx.beginPath();
  ctx.ellipse(cx + 62, cy - 28 + chlorOffset, 30, 15, 0, 0, Math.PI * 2);
  ctx.fillStyle = "#48bb78";
  ctx.fill();
  ctx.strokeStyle = "#c6f6d5";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  ctx.beginPath();
  ctx.ellipse(cx + 66, cy + 20 - chlorOffset, 28, 14, 0, 0, Math.PI * 2);
  ctx.fillStyle = "#38a169";
  ctx.fill();
  ctx.strokeStyle = "#9ae6b4";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  if (state.labels) {{
    ctx.fillStyle = "#ffffff";
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "مرکزہ" : "Nucleus", cx - 52, cy - 1);
    ctx.font = "600 10.5px sans-serif";
    ctx.fillText(SIM.isUrdu ? "کلوروپلاسٹ" : "Chloroplast", cx + 62, cy - 25 + chlorOffset);
    ctx.fillStyle = "#9ae6b4";
    ctx.font = "600 12px sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(SIM.isUrdu ? "خلوی دیوار" : "Cell Wall →", cx - 164, cy - 42);
    ctx.textAlign = "left";
    ctx.fillText(SIM.isUrdu ? "سائٹوپلازم" : "← Cytoplasm", cx + 164, cy + 36);
  }}
  ctx.restore();
}}

function drawMathEqualGroupsLab(cx, cy, t) {{
  // Visualizes Multiplication / Addition / Place Value with animated Equal Groups + Number Line!
  ctx.save();
  const groups = Math.min(4, Math.max(2, state.step >= 3 ? 4 : 3));
  const perGroup = 4;
  const boxW = 92;
  const gap = 18;
  const totalW = groups * boxW + (groups - 1) * gap;
  const startX = cx - totalW / 2;
  const boxY = cy - 76;
  const colors = ["#4299e1", "#48bb78", "#ed8936", "#9f7aea"];

  for (let g = 0; g < groups; g++) {{
    const gx = startX + g * (boxW + gap);
    const active = g <= state.step;
    roundRect(ctx, gx, boxY, boxW, 82, 12);
    ctx.fillStyle = active ? "rgba(30, 58, 95, 0.85)" : "rgba(20, 34, 58, 0.5)";
    ctx.fill();
    ctx.strokeStyle = active ? colors[g % 4] : "rgba(148,163,184,0.25)";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Draw 4 dots inside each group
    for (let d = 0; d < perGroup; d++) {{
      const col = d % 2;
      const row = Math.floor(d / 2);
      const dx = gx + 28 + col * 36;
      const dy = boxY + 24 + row * 30;
      const r = 9 + (active ? Math.sin(t * 3 + g + d) * 1.2 : 0);
      ctx.beginPath();
      ctx.arc(dx, dy, r, 0, Math.PI * 2);
      ctx.fillStyle = colors[g % 4];
      ctx.fill();
    }}
    if (state.labels) {{
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "700 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(SIM.isUrdu ? `گروپ ${{g + 1}}` : `Group ${{g + 1}}`, gx + boxW / 2, boxY - 8);
    }}
  }}

  // Number Line Jump Visualizer underneath
  const nlY = cy + 44;
  const nlW = 420;
  const nlX = cx - nlW / 2;
  ctx.strokeStyle = "#7cc4fa";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.moveTo(nlX, nlY);
  ctx.lineTo(nlX + nlW, nlY);
  ctx.stroke();

  const jumps = groups;
  const segW = nlW / jumps;
  for (let j = 0; j <= jumps; j++) {{
    const tx = nlX + j * segW;
    ctx.beginPath();
    ctx.moveTo(tx, nlY - 6);
    ctx.lineTo(tx, nlY + 6);
    ctx.stroke();
    ctx.fillStyle = "#f8fafc";
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(String(j * perGroup), tx, nlY + 20);
    if (j < jumps) {{
      ctx.beginPath();
      ctx.arc(tx + segW / 2, nlY, segW / 2, Math.PI, 0, false);
      ctx.strokeStyle = colors[j % 4];
      ctx.lineWidth = 2;
      ctx.stroke();
    }}
  }}
  if (state.labels) {{
    ctx.fillStyle = "#68d391";
    ctx.font = "700 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(
      SIM.isUrdu ? `${{groups}} × ${{perGroup}} = ${{groups * perGroup}} (برابر گروپ)` : `${{groups}} groups × ${{perGroup}} = ${{groups * perGroup}}`,
      cx,
      nlY + 40
    );
  }}
  ctx.restore();
}}

function drawChemistryLab(cx, cy, t) {{
  ctx.save();
  // Left: Orbiting Atom
  const ax = cx - 95;
  for (let i = 0; i < 3; i++) {{
    ctx.save();
    ctx.translate(ax, cy - 6);
    ctx.rotate((i * Math.PI) / 3 + t * 0.28);
    ctx.beginPath();
    ctx.ellipse(0, 0, 88, 32, 0, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(82, 178, 255, 0.55)";
    ctx.lineWidth = 1.6;
    ctx.stroke();
    const ang = t * (1.8 + i * 0.4) + i * 2;
    ctx.beginPath();
    ctx.arc(Math.cos(ang) * 88, Math.sin(ang) * 32, 5.5, 0, Math.PI * 2);
    ctx.fillStyle = "#38d9a9";
    ctx.fill();
    ctx.restore();
  }}
  ctx.beginPath();
  ctx.arc(ax, cy - 6, 22, 0, Math.PI * 2);
  ctx.fillStyle = "#805ad5";
  ctx.fill();

  // Right: Bubbling Reaction Beaker
  const bx = cx + 85;
  roundRect(ctx, bx - 44, cy - 54, 88, 102, 10);
  ctx.fillStyle = "rgba(56, 178, 172, 0.25)";
  ctx.fill();
  ctx.strokeStyle = "#81e6d9";
  ctx.lineWidth = 2.2;
  ctx.stroke();
  roundRect(ctx, bx - 40, cy - 6, 80, 50, 6);
  ctx.fillStyle = "rgba(72, 187, 120, 0.55)";
  ctx.fill();
  for (let b = 0; b < 5; b++) {{
    const prog = (t * 0.7 + b * 0.22) % 1;
    ctx.beginPath();
    ctx.arc(bx - 22 + b * 11, cy + 36 - prog * 74, 4 + (b % 2), 0, Math.PI * 2);
    ctx.fillStyle = "rgba(255, 255, 255, 0.75)";
    ctx.fill();
  }}
  if (state.labels) {{
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "ایٹم کی ساخت" : "Atomic Structure", ax, cy + 68);
    ctx.fillText(SIM.isUrdu ? "کیمیائی ردِعمل" : "Reaction Lab", bx, cy + 68);
  }}
  ctx.restore();
}}

function drawMathBarsLab(cx, cy, t) {{
  ctx.save();
  const bars = [0.25, 0.5, 0.75, 1.0];
  const labels = ["1/4 (25%)", "1/2 (50%)", "3/4 (75%)", "1 (100%)"];
  const barW = 240;
  const startX = cx - 210;
  const startY = cy - 62;
  for (let i = 0; i < bars.length; i++) {{
    const y = startY + i * 32;
    roundRect(ctx, startX, y, barW, 22, 6);
    ctx.fillStyle = "rgba(30, 58, 95, 0.75)";
    ctx.fill();
    const fillW = barW * bars[i];
    roundRect(ctx, startX, y, fillW, 22, 6);
    ctx.fillStyle = i === state.step % 4 ? "#4fd1c5" : "#4299e1";
    ctx.fill();
    if (state.labels) {{
      ctx.fillStyle = "#f8fafc";
      ctx.font = "600 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(labels[i], startX + barW + 10, y + 14);
    }}
  }}
  // Pie chart on right
  const px = cx + 150;
  const py = cy - 4;
  const frac = bars[state.step % 4];
  ctx.beginPath();
  ctx.arc(px, py, 54, 0, Math.PI * 2);
  ctx.fillStyle = "rgba(30, 58, 95, 0.8)";
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(px, py);
  ctx.arc(px, py, 54, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac);
  ctx.closePath();
  ctx.fillStyle = "#4fd1c5";
  ctx.fill();
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.restore();
}}

function drawMathGeoLab(cx, cy, t) {{
  ctx.save();
  const pulse = 1 + 0.04 * Math.sin(t * 2.5);
  ctx.beginPath();
  ctx.moveTo(cx - 125, cy + 48);
  ctx.lineTo(cx - 55, cy - 58 * pulse);
  ctx.lineTo(cx + 15, cy + 48);
  ctx.closePath();
  ctx.fillStyle = "rgba(79, 209, 197, 0.34)";
  ctx.fill();
  ctx.strokeStyle = "#4fd1c5";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  roundRect(ctx, cx + 48, cy - 46, 120, 94, 8);
  ctx.fillStyle = "rgba(99, 179, 237, 0.32)";
  ctx.fill();
  ctx.strokeStyle = "#63b3ed";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  if (state.labels) {{
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "مثلث (زاویے)" : "Triangle (Angles)", cx - 55, cy + 68);
    ctx.fillText(SIM.isUrdu ? "مستطیل (رقبہ و احاطہ)" : "Rectangle (Area & Perimeter)", cx + 108, cy + 68);
  }}
  ctx.restore();
}}

function drawScienceSolarLab(cx, cy, t) {{
  ctx.save();
  // Glowing sun / energy center
  ctx.beginPath();
  ctx.arc(cx, cy - 4, 28, 0, Math.PI * 2);
  ctx.fillStyle = "#f6ad55";
  ctx.fill();
  ctx.strokeStyle = "#fefcbf";
  ctx.lineWidth = 2.5;
  ctx.stroke();
  const radii = [62, 102, 144];
  const cols = ["#63b3ed", "#48bb78", "#fc8181"];
  radii.forEach((r, i) => {{
    ctx.beginPath();
    ctx.ellipse(cx, cy - 4, r, r * 0.45, 0, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.32)";
    ctx.lineWidth = 1.4;
    ctx.stroke();
    const ang = t * (1.2 - i * 0.25) + i * 2.1;
    ctx.beginPath();
    ctx.arc(cx + Math.cos(ang) * r, cy - 4 + Math.sin(ang) * r * 0.45, 8 + i, 0, Math.PI * 2);
    ctx.fillStyle = cols[i];
    ctx.fill();
  }});
  ctx.restore();
}}

function drawComputerLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const inOn = allOn || state.step === 1;
  const cpuOn = allOn || state.step === 2 || state.step === 3;
  const outOn = allOn || state.step === 4;

  ctx.save();
  const boxes = [
    {{ x: cx - 195, y: cy - 34, w: 102, h: 64, lbl: SIM.isUrdu ? "ان پٹ" : "Input", col: "#4299e1", on: inOn }},
    {{ x: cx - 55, y: cy - 44, w: 118, h: 84, lbl: SIM.isUrdu ? "سی پی یو" : "CPU / Logic", col: "#805ad5", on: cpuOn || inOn || outOn }},
    {{ x: cx + 98, y: cy - 34, w: 102, h: 64, lbl: SIM.isUrdu ? "آؤٹ پٹ" : "Output", col: "#38b2ac", on: outOn }}
  ];
  drawDashedArrow(cx - 91, cy - 2, cx - 57, cy - 2, "#63b3ed", t, inOn);
  drawDashedArrow(cx + 65, cy - 2, cx + 96, cy - 2, "#4fd1c5", t, outOn);
  boxes.forEach((b, i) => {{
    withFocus(b.on, () => {{
      roundRect(ctx, b.x, b.y, b.w, b.h, 12);
      ctx.fillStyle = b.col + "cc";
      ctx.fill();
      ctx.strokeStyle = b.on ? "#ffffff" : "rgba(226,232,240,0.35)";
      ctx.lineWidth = b.on ? 2.4 : 1.2;
      ctx.stroke();
      if (state.labels) {{
        ctx.fillStyle = "#ffffff";
        ctx.font = "700 12px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(b.lbl, b.x + b.w / 2, b.y + b.h / 2 - 2);
      }}
    }});
  }});
  withFocus(cpuOn, () => {{
    const bits = ((Math.floor(t * 4) % 2) === 0) ? "0101 1010" : "1011 0100";
    ctx.fillStyle = "#fbd38d";
    ctx.font = "700 11px monospace";
    ctx.textAlign = "center";
    ctx.fillText(bits, cx + 4, cy + 20);
  }});
  ctx.restore();
}}

function drawLanguageLab(cx, cy, t) {{
  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";
  const blocks = SIM.isUrdu
    ? ["فاعل (Subject)", "مفعول (Object)", "فعل (Verb)"]
    : ["Subject (Who)", "Verb (Action)", "Object / Detail"];
  const cols = ["#4299e1", "#805ad5", "#38b2ac"];
  const bw = 135;
  const gap = 22;
  const startX = cx - (bw * 3 + gap * 2) / 2;
  blocks.forEach((lbl, i) => {{
    const bx = startX + i * (bw + gap);
    const lift = (state.step % 3 === i) ? -8 : 0;
    roundRect(ctx, bx, cy - 36 + lift, bw, 68, 12);
    ctx.fillStyle = cols[i] + (state.step % 3 === i ? "dd" : "77");
    ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = state.step % 3 === i ? 2.4 : 1.2;
    ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(lbl, bx + bw / 2, cy + 2 + lift);
    }}
  }});
  ctx.restore();
}}

function drawTimelineLab(cx, cy, t) {{
  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";
  const lineW = 460;
  const x0 = cx - lineW / 2;
  ctx.strokeStyle = "#7cc4fa";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(x0, cy + 12);
  ctx.lineTo(x0 + lineW, cy + 12);
  ctx.stroke();
  for (let i = 0; i < 4; i++) {{
    const mx = x0 + (i + 0.5) * (lineW / 4);
    const active = Math.min(3, Math.floor((state.step / 5) * 3.5)) === i;
    ctx.beginPath();
    ctx.arc(mx, cy + 12, active ? 11 : 8, 0, Math.PI * 2);
    ctx.fillStyle = active ? "#fbd38d" : "#38b2ac";
    ctx.fill();
    roundRect(ctx, mx - 48, cy - 58, 96, 46, 10);
    ctx.fillStyle = active ? "rgba(66, 153, 225, 0.55)" : "rgba(23, 39, 64, 0.85)";
    ctx.fill();
    ctx.strokeStyle = active ? "#fbd38d" : "rgba(148,163,184,0.3)";
    ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(SIM.scenes[Math.min(5, i * 2)].pill.slice(0, 12), mx, cy - 31);
    }}
  }}
  ctx.restore();
}}

function drawBioCycleLab(cx, cy, t) {{
  ctx.save();
  const r = 74;
  ctx.beginPath();
  ctx.arc(cx, cy - 6, r, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(72, 187, 120, 0.45)";
  ctx.lineWidth = 3;
  ctx.stroke();
  // Orbiting pulse
  const ang = t * 1.1;
  ctx.beginPath();
  ctx.arc(cx + Math.cos(ang) * r, cy - 6 + Math.sin(ang) * r, 7, 0, Math.PI * 2);
  ctx.fillStyle = "#fbd38d";
  ctx.fill();
  const pts = [0, 1, 2, 3];
  const cols = ["#48bb78", "#4299e1", "#9f7aea", "#38b2ac"];
  pts.forEach(i => {{
    const a = -Math.PI / 2 + (i * Math.PI) / 2;
    const nx = cx + Math.cos(a) * r;
    const ny = cy - 6 + Math.sin(a) * r;
    ctx.beginPath();
    ctx.arc(nx, ny, 24, 0, Math.PI * 2);
    ctx.fillStyle = cols[i];
    ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = (state.step % 4 === i) ? 2.5 : 1;
    ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 10px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(SIM.scenes[i].pill.slice(0, 9), nx, ny + 3);
    }}
  }});
  ctx.restore();
}}

// =========================================================================
// STYLE 5: STORY & CHECK-IN SIM (Storyboard -> Quiz Challenge -> Trophy)
// =========================================================================
function drawQuickRecallStyle(cardX, cardY, cardW, cardH, t) {{
  const sc = SIM.scenes[state.step];
  const cx = cardX + cardW / 2;
  const cy = cardY + (cardH - 52) / 2;
  const panelW = Math.min(cardW - 84, 560);
  const panelH = 180;
  const px = cx - panelW / 2;
  const py = cy - panelH / 2;

  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";

  const isChallenge = state.step === 3;
  const isReveal = state.step === 4;
  const isTrophy = state.step === 5;

  roundRect(ctx, px, py, panelW, panelH, 16);
  ctx.fillStyle = isChallenge
    ? "rgba(180, 83, 9, 0.34)"
    : (isReveal ? "rgba(22, 101, 52, 0.38)" : (isTrophy ? "rgba(133, 77, 14, 0.38)" : "rgba(30, 58, 138, 0.35)"));
  ctx.fill();
  ctx.strokeStyle = isChallenge ? "#f6ad55" : (isReveal ? "#48bb78" : (isTrophy ? "#ecc94b" : "#63b3ed"));
  ctx.lineWidth = 2.2;
  ctx.stroke();

  // Icon badge circle at top
  const badgeR = 26 + (isChallenge ? Math.sin(t * 5) * 2.5 : 0);
  ctx.beginPath();
  ctx.arc(cx, py + 34, badgeR, 0, Math.PI * 2);
  ctx.fillStyle = isChallenge ? "#dd6b20" : (isReveal ? "#2f855a" : (isTrophy ? "#d69e2e" : "#3182ce"));
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.font = "700 22px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(isChallenge ? "?" : (isReveal ? "✓" : (isTrophy ? "★" : "📖")), cx, py + 42);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 14.5px sans-serif";
  wrapText(sc.title, cx, py + 84, panelW - 44, 21, 2);

  if (state.labels) {{
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "500 12.5px sans-serif";
    wrapText(sc.subtitle, cx, py + 122, panelW - 48, 20, 3);
  }}
  ctx.restore();
}}

function withFocus(isActive, drawFn) {{
  ctx.save();
  ctx.globalAlpha = isActive ? 1.0 : 0.24;
  drawFn();
  ctx.restore();
}}

function drawDashedArrow(x1, y1, x2, y2, color, t, isActive = true) {{
  ctx.save();
  const strokeCol = isActive ? color : "rgba(148, 163, 184, 0.32)";
  ctx.strokeStyle = strokeCol;
  ctx.lineWidth = isActive ? 2.8 : 1.5;
  ctx.setLineDash([6, 5]);
  ctx.lineDashOffset = isActive ? -t * 32 : 0;
  if (isActive) {{
    ctx.shadowColor = color;
    ctx.shadowBlur = 10;
  }}
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.shadowBlur = 0;

  // Arrowhead
  const ang = Math.atan2(y2 - y1, x2 - x1);
  ctx.fillStyle = strokeCol;
  ctx.beginPath();
  ctx.moveTo(x2, y2);
  ctx.lineTo(x2 - 9 * Math.cos(ang - 0.45), y2 - 9 * Math.sin(ang - 0.45));
  ctx.lineTo(x2 - 9 * Math.cos(ang + 0.45), y2 - 9 * Math.sin(ang + 0.45));
  ctx.closePath();
  ctx.fill();

  // Animated glowing flow bead only when this direction line is active
  if (isActive) {{
    const p = (t * 0.75) % 1;
    const bx = x1 + (x2 - x1) * p;
    const by = y1 + (y2 - y1) * p;
    ctx.beginPath();
    ctx.arc(bx, by, 3.6, 0, Math.PI * 2);
    ctx.fillStyle = "#ffffff";
    ctx.shadowColor = color;
    ctx.shadowBlur = 8;
    ctx.fill();
  }}
  ctx.restore();
}}

function drawPhotosynthesisLab(cx, cy, t) {{
  // Step-synchronized Photosynthesis diagram (only active step's object & direction line glow!)
  const allOn = (state.step === 0 || state.step === 5);
  const sunOn = allOn || state.step === 1;
  const co2On = allOn || state.step === 2 || state.step === 3;
  const h2oOn = allOn || state.step === 2 || state.step === 3;
  const outOn = allOn || state.step === 4;

  ctx.save();
  const skyX = cx - 260, skyY = cy - 95, skyW = 520, skyH = 135;
  const skyGrad = ctx.createLinearGradient(skyX, skyY, skyX, skyY + skyH);
  skyGrad.addColorStop(0, "rgba(18, 60, 96, 0.72)");
  skyGrad.addColorStop(1, "rgba(12, 34, 58, 0.45)");
  roundRect(ctx, skyX, skyY, skyW, skyH, 12);
  ctx.fillStyle = skyGrad;
  ctx.fill();

  // Brown Soil Bed
  const soilY = cy + 36;
  roundRect(ctx, skyX, soilY, skyW, 52, 8);
  ctx.fillStyle = "#5c3a1e";
  ctx.fill();
  ctx.strokeStyle = "#8a5a32";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Blue Water (H2O) Pool in Soil
  withFocus(h2oOn, () => {{
    ctx.beginPath();
    ctx.ellipse(cx - 125, soilY + 24, 34, 13, 0, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(56, 178, 246, 0.85)";
    ctx.fill();
    ctx.strokeStyle = "#90cdf4";
    ctx.lineWidth = 1.6;
    ctx.stroke();
  }});

  // Plant Roots + Stem + Leaves + Sunflower (always visible as central organism)
  ctx.strokeStyle = "#d6b28e";
  ctx.lineWidth = 2.2;
  [[0, 0, -24, 30], [0, 0, 0, 34], [0, 0, 24, 30], [-10, 12, -26, 20], [10, 12, 26, 20]].forEach(r => {{
    ctx.beginPath();
    ctx.moveTo(cx + r[0], soilY + r[1]);
    ctx.lineTo(cx + r[2], soilY + r[3]);
    ctx.stroke();
  }});

  ctx.strokeStyle = "#2f9e44";
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.moveTo(cx, soilY + 2);
  ctx.lineTo(cx, cy - 46);
  ctx.stroke();

  const sway = Math.sin(t * 2.2) * 2.5;
  const leaves = [
    {{ x: cx - 32, y: cy - 6 + sway, rx: 30, ry: 12, rot: -0.22 }},
    {{ x: cx + 32, y: cy - 6 - sway, rx: 30, ry: 12, rot: 0.22 }},
    {{ x: cx - 26, y: cy + 16 + sway, rx: 24, ry: 10, rot: -0.15 }},
    {{ x: cx + 26, y: cy + 16 - sway, rx: 24, ry: 10, rot: 0.15 }},
  ];
  leaves.forEach(lf => {{
    ctx.save();
    ctx.translate(lf.x, lf.y);
    ctx.rotate(lf.rot);
    if (state.step === 3) {{ ctx.shadowColor = "#69db7c"; ctx.shadowBlur = 14; }}
    ctx.beginPath();
    ctx.ellipse(0, 0, lf.rx, lf.ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = "#37b24d";
    ctx.fill();
    ctx.strokeStyle = "#8ce99a";
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.restore();
  }});

  ctx.beginPath(); ctx.arc(cx, cy - 58, 20, 0, Math.PI * 2); ctx.fillStyle = "#f59f00"; ctx.fill();
  ctx.beginPath(); ctx.arc(cx, cy - 58, 11, 0, Math.PI * 2); ctx.fillStyle = "#5c3a1e"; ctx.fill();

  // Glowing Sun (Top Left)
  const sunX = cx - 195, sunY = cy - 60;
  withFocus(sunOn, () => {{
    const sunR = 22 + (sunOn ? Math.sin(t * 3) * 2 : 0);
    const sunGrad = ctx.createRadialGradient(sunX, sunY, 4, sunX, sunY, sunR + 14);
    sunGrad.addColorStop(0, "#fff3bf");
    sunGrad.addColorStop(0.55, "#fcc419");
    sunGrad.addColorStop(1, "rgba(252, 196, 25, 0)");
    ctx.beginPath();
    ctx.arc(sunX, sunY, sunR + 14, 0, Math.PI * 2);
    ctx.fillStyle = sunGrad;
    ctx.fill();
  }});

  // CO2 Molecule (Left Mid)
  withFocus(co2On, () => {{
    ctx.beginPath(); ctx.arc(cx - 205, cy - 4, 8, 0, Math.PI * 2); ctx.fillStyle = "#fa5252"; ctx.fill();
    ctx.beginPath(); ctx.arc(cx - 191, cy - 4, 9, 0, Math.PI * 2); ctx.fillStyle = "#495057"; ctx.fill();
    ctx.beginPath(); ctx.arc(cx - 177, cy - 4, 8, 0, Math.PI * 2); ctx.fillStyle = "#fa5252"; ctx.fill();
  }});

  // O2 Molecule (Right Top)
  withFocus(outOn, () => {{
    ctx.beginPath(); ctx.arc(cx + 168, cy - 56, 9, 0, Math.PI * 2); ctx.fillStyle = "#20c997"; ctx.fill();
    ctx.beginPath(); ctx.arc(cx + 185, cy - 56, 9, 0, Math.PI * 2); ctx.fillStyle = "#20c997"; ctx.fill();
  }});

  // Glucose / Sugar Cubes (Right Mid)
  withFocus(outOn, () => {{
    roundRect(ctx, cx + 164, cy - 4, 18, 18, 4); ctx.fillStyle = "#f8f9fa"; ctx.fill();
    roundRect(ctx, cx + 185, cy + 2, 16, 16, 4); ctx.fillStyle = "#e9ecef"; ctx.fill();
  }});

  // Step-Synchronized Direction Arrows (glowing when active, muted gray when inactive!)
  drawDashedArrow(sunX + 26, sunY + 12, cx - 55, cy - 22, "#ffd43b", t, sunOn);
  drawDashedArrow(cx - 160, cy - 4, cx - 64, cy - 4, "#74c0fc", t, co2On);
  drawDashedArrow(cx - 88, soilY + 22, cx - 18, soilY + 22, "#74c0fc", t, h2oOn);
  drawDashedArrow(cx + 58, cy - 18, cx + 152, cy - 52, "#63e6be", t, outOn);
  drawDashedArrow(cx + 62, cy + 2, cx + 154, cy + 10, "#ffd43b", t, outOn);

  if (state.labels) {{
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    withFocus(sunOn, () => {{ ctx.fillStyle = "#fff3bf"; ctx.fillText(SIM.isUrdu ? "سورج کی روشنی" : "Sunlight", sunX, sunY + 34); }});
    withFocus(co2On, () => {{ ctx.fillStyle = "#a5d8ff"; ctx.fillText(SIM.isUrdu ? "کاربن ڈائی آکسائیڈ (CO₂)" : "Carbon Dioxide (CO₂)", cx - 190, cy + 18); }});
    withFocus(h2oOn, () => {{ ctx.fillStyle = "#a5d8ff"; ctx.fillText(SIM.isUrdu ? "پانی (H₂O)" : "Water (H₂O)", cx - 125, soilY + 46); }});
    withFocus(outOn, () => {{
      ctx.fillStyle = "#96f2d7"; ctx.fillText(SIM.isUrdu ? "آکسیجن (O₂)" : "Oxygen (O₂)", cx + 178, cy - 34);
      ctx.fillStyle = "#ffe066"; ctx.fillText(SIM.isUrdu ? "گلوکوز / خوراک" : "Sugars (Glucose)", cx + 182, cy + 32);
    }});
  }}
  ctx.restore();
}}

function drawWaterCycleLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const evapOn = allOn || state.step === 1;
  const condOn = allOn || state.step === 2;
  const rainOn = allOn || state.step === 3;
  const collOn = allOn || state.step === 4;

  ctx.save();
  withFocus(evapOn, () => {{ ctx.beginPath(); ctx.arc(cx - 185, cy - 64, 22, 0, Math.PI * 2); ctx.fillStyle = "#fcc419"; ctx.fill(); }});
  roundRect(ctx, cx - 235, cy + 32, 230, 44, 8); ctx.fillStyle = "#1971c2"; ctx.fill();
  ctx.beginPath();
  ctx.moveTo(cx - 10, cy + 76); ctx.lineTo(cx + 115, cy - 20); ctx.lineTo(cx + 235, cy + 76);
  ctx.closePath(); ctx.fillStyle = "#2b8a3e"; ctx.fill();

  const clX = cx + 45 + Math.sin(t * 0.9) * 8;
  withFocus(condOn || rainOn, () => {{
    ctx.fillStyle = "#dee2e6";
    [[0, 0, 24], [24, -6, 26], [50, 0, 22], [25, 10, 22]].forEach(c => {{
      ctx.beginPath(); ctx.arc(clX + c[0], cy - 58 + c[1], c[2], 0, Math.PI * 2); ctx.fill();
    }});
  }});
  withFocus(rainOn, () => {{
    for (let r = 0; r < 5; r++) {{
      const prog = (t * 1.4 + r * 0.2) % 1;
      const rx = clX + 4 + r * 14;
      const ry = cy - 30 + prog * 54;
      ctx.beginPath(); ctx.arc(rx, ry, 3.2, 0, Math.PI * 2); ctx.fillStyle = "#74c0fc"; ctx.fill();
    }}
  }});

  drawDashedArrow(cx - 125, cy + 28, cx - 105, cy - 42, "#ffd43b", t, evapOn);
  drawDashedArrow(cx - 80, cy - 56, clX - 24, cy - 56, "#a5d8ff", t, condOn);
  drawDashedArrow(cx + 68, cy + 44, cx - 4, cy + 52, "#4dabf7", t, collOn);

  if (state.labels) {{
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    withFocus(evapOn, () => {{ ctx.fillStyle = "#fff3bf"; ctx.fillText(SIM.isUrdu ? "تبخیر (Evaporation)" : "Evaporation ↑", cx - 140, cy - 10); }});
    withFocus(condOn, () => {{ ctx.fillStyle = "#ffffff"; ctx.fillText(SIM.isUrdu ? "تکثیف (Condensation)" : "Condensation", clX + 25, cy - 88); }});
    withFocus(rainOn, () => {{ ctx.fillStyle = "#a5d8ff"; ctx.fillText(SIM.isUrdu ? "بارش (Precipitation)" : "Precipitation ↓", clX + 90, cy - 6); }});
    withFocus(collOn, () => {{ ctx.fillStyle = "#90cdf4"; ctx.fillText(SIM.isUrdu ? "ذخیرہ (Collection)" : "Ocean / Collection", cx - 120, cy + 58); }});
  }}
  ctx.restore();
}}

function drawStatesOfMatterLab(cx, cy, t) {{
  ctx.save();
  const boxes = [
    {{ x: cx - 225, title: SIM.isUrdu ? "ٹھوس (Solid)" : "Solid", col: "#4299e1", mode: "solid" }},
    {{ x: cx - 65,  title: SIM.isUrdu ? "مائع (Liquid)" : "Liquid", col: "#38b2ac", mode: "liquid" }},
    {{ x: cx + 95,  title: SIM.isUrdu ? "گیس (Gas)" : "Gas", col: "#ed8936", mode: "gas" }},
  ];
  boxes.forEach((b, idx) => {{
    roundRect(ctx, b.x, cy - 68, 130, 126, 12);
    ctx.fillStyle = "rgba(18, 36, 62, 0.85)";
    ctx.fill();
    ctx.strokeStyle = state.step % 3 === idx ? "#ffffff" : b.col;
    ctx.lineWidth = state.step % 3 === idx ? 2.5 : 1.6;
    ctx.stroke();

    for (let i = 0; i < 12; i++) {{
      const r = i % 4, c = Math.floor(i / 4);
      let px, py;
      if (b.mode === "solid") {{
        px = b.x + 28 + r * 24 + Math.sin(t * 14 + i) * 1.2;
        py = cy - 22 + c * 24 + Math.cos(t * 14 + i) * 1.2;
      }} else if (b.mode === "liquid") {{
        px = b.x + 26 + r * 25 + Math.sin(t * 3.5 + i) * 6;
        py = cy - 6 + c * 22 + Math.cos(t * 3 + i) * 5;
      }} else {{
        px = b.x + 65 + Math.sin(t * 2.8 + i * 1.7) * 48;
        py = cy - 6 + Math.cos(t * 3.1 + i * 2.1) * 46;
      }}
      ctx.beginPath(); ctx.arc(px, py, 7, 0, Math.PI * 2); ctx.fillStyle = b.col; ctx.fill();
    }}
    if (state.labels) {{
      ctx.fillStyle = "#f8fafc";
      ctx.font = "700 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(b.title, b.x + 65, cy + 76);
    }}
  }});
  ctx.restore();
}}

function drawPhysicsMotionLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const forceOn = allOn || state.step === 1 || state.step === 2;
  const fricOn = allOn || state.step === 3;
  const keOn = allOn || state.step === 4;

  ctx.save();
  const trackY = cy + 28;
  ctx.strokeStyle = "#7cc4fa"; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(cx - 220, trackY); ctx.lineTo(cx + 220, trackY); ctx.stroke();
  const bx = cx - 150 + ((t * 55) % 260);
  roundRect(ctx, bx, trackY - 52, 74, 50, 8);
  ctx.fillStyle = "#3182ce"; ctx.fill();
  ctx.strokeStyle = "#90cdf4"; ctx.lineWidth = 2; ctx.stroke();

  drawDashedArrow(bx + 76, trackY - 27, bx + 136, trackY - 27, "#48bb78", t, forceOn);
  drawDashedArrow(bx - 2, trackY - 12, bx - 52, trackY - 12, "#fc8181", t, fricOn);

  const ke = (bx - (cx - 150)) / 260;
  withFocus(keOn, () => {{
    roundRect(ctx, cx - 210, cy - 76, 160, 14, 6); ctx.fillStyle = "rgba(255,255,255,0.12)"; ctx.fill();
    roundRect(ctx, cx - 210, cy - 76, 160 * Math.max(0.15, ke), 14, 6); ctx.fillStyle = "#48bb78"; ctx.fill();
  }});
  if (state.labels) {{
    ctx.font = "700 11.5px sans-serif"; ctx.textAlign = "center";
    ctx.fillStyle = "#ffffff"; ctx.fillText(SIM.isUrdu ? "جسم (Mass)" : "Object", bx + 37, trackY - 24);
    withFocus(forceOn, () => {{ ctx.fillStyle = "#68d391"; ctx.fillText(SIM.isUrdu ? "قوت (Force) →" : "Applied Force →", bx + 108, trackY - 40); }});
    withFocus(fricOn, () => {{ ctx.fillStyle = "#feb2b2"; ctx.fillText(SIM.isUrdu ? "← رگڑ (Friction)" : "← Friction", bx - 28, trackY - 26); }});
    withFocus(keOn, () => {{ ctx.fillStyle = "#90cdf4"; ctx.textAlign = "left"; ctx.fillText(SIM.isUrdu ? "توانائی / رفتار" : "Kinetic Energy & Speed", cx - 210, cy - 82); }});
  }}
  ctx.restore();
}}

function drawChemistryPhLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const acidOn = allOn || state.step === 1;
  const baseOn = allOn || state.step === 2;
  const neutOn = allOn || state.step === 3 || state.step === 4;

  ctx.save();
  const stripW = 420, sx = cx - stripW / 2, sy = cy + 20;
  const cols = ["#e53e3e","#dd6b20","#ed8936","#ecc94b","#9ae6b4","#48bb78","#38a169","#38b2ac","#4299e1","#3182ce","#5a67d8","#6b46c1","#805ad5","#553c9a"];
  const seg = stripW / 14;
  withFocus(neutOn || allOn, () => {{
    cols.forEach((c, i) => {{
      ctx.fillStyle = c;
      ctx.fillRect(sx + i * seg, sy, seg - 1, 24);
      if (state.labels && (i === 0 || i === 6 || i === 13)) {{
        ctx.fillStyle = "#ffffff"; ctx.font = "700 10.5px sans-serif"; ctx.textAlign = "center";
        ctx.fillText(String(i + 1), sx + i * seg + seg / 2, sy + 38);
      }}
    }});
  }});
  const beakers = [
    {{ x: cx - 155, col: "#e53e3e", lbl: SIM.isUrdu ? "تیزاب (Acid)" : "Acid (pH < 7)", on: acidOn }},
    {{ x: cx,       col: "#38a169", lbl: SIM.isUrdu ? "معتدل (Neutral)" : "Neutral (pH = 7)", on: neutOn }},
    {{ x: cx + 155, col: "#5a67d8", lbl: SIM.isUrdu ? "اساس (Base)" : "Base (pH > 7)", on: baseOn }},
  ];
  beakers.forEach(bk => {{
    withFocus(bk.on, () => {{
      roundRect(ctx, bk.x - 32, cy - 72, 64, 68, 8);
      ctx.fillStyle = bk.col + "55"; ctx.fill();
      ctx.strokeStyle = bk.col; ctx.lineWidth = 2; ctx.stroke();
      if (state.labels) {{
        ctx.fillStyle = "#f8fafc"; ctx.font = "700 11px sans-serif"; ctx.textAlign = "center";
        ctx.fillText(bk.lbl, bk.x, cy - 80);
      }}
    }});
  }});
  drawDashedArrow(cx - 118, cy - 38, cx - 38, cy - 38, "#fc8181", t, acidOn || neutOn);
  drawDashedArrow(cx + 118, cy - 38, cx + 38, cy - 38, "#7f9cf5", t, baseOn || neutOn);
  ctx.restore();
}}

function drawMathPlaceValueLab(cx, cy, t) {{
  ctx.save();
  // Hundreds (100), Tens (10), Ones (1) Place Value Columns
  const cols = [
    {{ x: cx - 175, title: SIM.isUrdu ? "سیکڑے (100s)" : "Hundreds (100)", count: 2, col: "#805ad5" }},
    {{ x: cx - 25,  title: SIM.isUrdu ? "دہائیاں (10s)" : "Tens (10)", count: 3, col: "#4299e1" }},
    {{ x: cx + 125, title: SIM.isUrdu ? "اکائیاں (1s)" : "Ones (1)", count: 5, col: "#48bb78" }},
  ];
  cols.forEach((c, idx) => {{
    roundRect(ctx, c.x - 58, cy - 72, 116, 136, 12);
    ctx.fillStyle = "rgba(18, 36, 62, 0.85)"; ctx.fill();
    ctx.strokeStyle = state.step % 3 === idx ? "#ffffff" : c.col; ctx.lineWidth = 2; ctx.stroke();
    if (idx === 0) {{
      for (let i = 0; i < 2; i++) {{
        roundRect(ctx, c.x - 38 + i * 16, cy - 38 + i * 14, 52, 52, 6);
        ctx.fillStyle = c.col + "aa"; ctx.fill(); ctx.strokeStyle = "#e9d8fd"; ctx.stroke();
      }}
    }} else if (idx === 1) {{
      for (let i = 0; i < 3; i++) {{
        roundRect(ctx, c.x - 34 + i * 26, cy - 42, 16, 72, 4);
        ctx.fillStyle = c.col; ctx.fill();
      }}
    }} else {{
      for (let i = 0; i < 5; i++) {{
        roundRect(ctx, c.x - 36 + (i % 3) * 26, cy - 32 + Math.floor(i / 3) * 28, 18, 18, 4);
        ctx.fillStyle = c.col; ctx.fill();
      }}
    }}
    if (state.labels) {{
      ctx.fillStyle = "#ffffff"; ctx.font = "700 11.5px sans-serif"; ctx.textAlign = "center";
      ctx.fillText(c.title, c.x, cy - 52);
    }}
  }});
  if (state.labels) {{
    ctx.fillStyle = "#68d391"; ctx.font = "700 13px sans-serif"; ctx.textAlign = "center";
    ctx.fillText("200 + 30 + 5 = 235", cx, cy + 80);
  }}
  ctx.restore();
}}

function drawComputerSafetyLab(cx, cy, t) {{
  ctx.save();
  // Glowing Security Shield
  const pulse = 1 + 0.04 * Math.sin(t * 3);
  ctx.save();
  ctx.translate(cx, cy - 8);
  ctx.scale(pulse, pulse);
  ctx.beginPath();
  ctx.moveTo(0, -68); ctx.lineTo(58, -44); ctx.lineTo(50, 22); ctx.lineTo(0, 68); ctx.lineTo(-50, 22); ctx.lineTo(-58, -44);
  ctx.closePath();
  ctx.fillStyle = "rgba(49, 151, 149, 0.42)"; ctx.fill();
  ctx.strokeStyle = "#4fd1c5"; ctx.lineWidth = 3; ctx.stroke();
  ctx.fillStyle = "#ffffff"; ctx.font = "700 28px sans-serif"; ctx.textAlign = "center";
  ctx.fillText("🔒", 0, 10);
  ctx.restore();
  if (state.labels) {{
    ctx.fillStyle = "#81e6d9"; ctx.font = "700 12px sans-serif"; ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "مضبوط پاس ورڈ اور محفوظ انٹرنیٹ" : "Strong Password · Privacy · Safe Browsing", cx, cy + 78);
  }}
  ctx.restore();
}}

function drawMapCompassLab(cx, cy, t) {{
  ctx.save();
  // Compass Rose on Left
  const rx = cx - 125, ry = cy - 6;
  ctx.beginPath(); ctx.arc(rx, ry, 56, 0, Math.PI * 2);
  ctx.fillStyle = "rgba(23, 39, 64, 0.9)"; ctx.fill();
  ctx.strokeStyle = "#7cc4fa"; ctx.lineWidth = 2; ctx.stroke();
  const needle = Math.sin(t * 1.4) * 0.12;
  ctx.save(); ctx.translate(rx, ry); ctx.rotate(needle);
  ctx.beginPath(); ctx.moveTo(0, -44); ctx.lineTo(9, 0); ctx.lineTo(-9, 0); ctx.closePath(); ctx.fillStyle = "#fc8181"; ctx.fill();
  ctx.beginPath(); ctx.moveTo(0, 44); ctx.lineTo(9, 0); ctx.lineTo(-9, 0); ctx.closePath(); ctx.fillStyle = "#cbd5e1"; ctx.fill();
  ctx.restore();
  // Region Map Card on Right
  roundRect(ctx, cx - 25, cy - 66, 220, 122, 12);
  ctx.fillStyle = "rgba(47, 133, 90, 0.32)"; ctx.fill();
  ctx.strokeStyle = "#68d391"; ctx.lineWidth = 2; ctx.stroke();
  // River curve
  ctx.strokeStyle = "#63b3ed"; ctx.lineWidth = 3.5;
  ctx.beginPath(); ctx.moveTo(cx + 125, cy - 58); ctx.bezierCurveTo(cx + 80, cy - 15, cx + 100, cy + 15, cx + 55, cy + 48); ctx.stroke();
  if (state.labels) {{
    ctx.fillStyle = "#ffffff"; ctx.font = "700 12px sans-serif"; ctx.textAlign = "center";
    ctx.fillText("N", rx, ry - 62); ctx.fillText("S", rx, ry + 72);
    ctx.fillText(SIM.isUrdu ? "نقشہ اور جغرافیہ" : "Map, Regions & Rivers", cx + 85, cy + 74);
  }}
  ctx.restore();
}}

function drawIslamicPillarsLab(cx, cy, t) {{
  ctx.save();
  // Five Pillars / Values Archway
  const cols = ["#38a169", "#319795", "#3182ce", "#805ad5", "#d69e2e"];
  const names = SIM.isUrdu ? ["توحید", "نماز", "روزہ", "زکوٰۃ", "حج"] : ["Faith", "Prayer", "Fasting", "Charity", "Pilgrimage"];
  // Top Dome / Arch Beam
  roundRect(ctx, cx - 210, cy - 72, 420, 22, 10);
  ctx.fillStyle = "#2f855a"; ctx.fill(); ctx.strokeStyle = "#9ae6b4"; ctx.stroke();
  for (let i = 0; i < 5; i++) {{
    const px = cx - 172 + i * 86;
    const active = state.step % 5 === i;
    roundRect(ctx, px - 24, cy - 48, 48, 96, 8);
    ctx.fillStyle = cols[i] + (active ? "dd" : "77"); ctx.fill();
    ctx.strokeStyle = active ? "#ffffff" : "rgba(255,255,255,0.35)"; ctx.lineWidth = active ? 2.4 : 1.2; ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff"; ctx.font = "700 10.5px sans-serif"; ctx.textAlign = "center";
      ctx.fillText(names[i], px, cy + 64);
    }}
  }}
  ctx.restore();
}}

function drawHumanDigestiveLab(cx, cy, t) {{
  // Step-synchronized Digestive System: ONLY active organ-to-organ flow glows while others stay muted gray!
  const allOn = (state.step === 0 || state.step === 5);
  const activeSeg = Math.max(0, Math.min(3, state.step - 1));
  ctx.save();
  const stages = [
    {{ x: cx - 195, y: cy - 34, col: "#f6ad55", lbl: SIM.isUrdu ? "منہ (چبانا)" : "1. Mouth" }},
    {{ x: cx - 100, y: cy - 34, col: "#fc8181", lbl: SIM.isUrdu ? "خوراک کی نالی" : "2. Esophagus" }},
    {{ x: cx - 2,   y: cy - 12, col: "#ed64a6", lbl: SIM.isUrdu ? "معدہ (Stomach)" : "3. Stomach" }},
    {{ x: cx + 102, y: cy + 16, col: "#48bb78", lbl: SIM.isUrdu ? "چھوٹی آنت" : "4. Intestine" }},
    {{ x: cx + 200, y: cy - 12, col: "#4299e1", lbl: SIM.isUrdu ? "توانائی جذب" : "5. Nutrients" }},
  ];
  for (let i = 0; i < stages.length - 1; i++) {{
    const segOn = allOn || i === activeSeg;
    drawDashedArrow(stages[i].x, stages[i].y, stages[i + 1].x, stages[i + 1].y, stages[i].col, t, segOn);
  }}
  stages.forEach((s, i) => {{
    const nodeOn = allOn || i === activeSeg || i === activeSeg + 1;
    withFocus(nodeOn, () => {{
      const rad = (i === 2 ? 28 : 22) * (nodeOn && !allOn ? 1.08 : 1);
      ctx.beginPath(); ctx.arc(s.x, s.y, rad, 0, Math.PI * 2);
      ctx.fillStyle = s.col; ctx.fill();
      ctx.strokeStyle = nodeOn ? "#ffffff" : "rgba(255,255,255,0.3)"; ctx.lineWidth = nodeOn ? 2.4 : 1.2; ctx.stroke();
      if (state.labels) {{
        ctx.fillStyle = "#ffffff"; ctx.font = "700 11px sans-serif"; ctx.textAlign = "center";
        ctx.fillText(s.lbl, s.x, s.y + rad + 16);
      }}
    }});
  }});
  ctx.restore();
}}

function drawHumanRespiratoryLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const inOn = allOn || state.step === 1 || state.step === 2;
  const lungOn = allOn || state.step === 3;
  const outOn = allOn || state.step === 4;

  ctx.save();
  const breath = 1 + 0.08 * Math.sin(t * 2.4);
  ctx.strokeStyle = "#90cdf4"; ctx.lineWidth = 10; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(cx, cy - 82); ctx.lineTo(cx, cy - 22); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx, cy - 24); ctx.lineTo(cx - 46, cy - 4); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx, cy - 24); ctx.lineTo(cx + 46, cy - 4); ctx.stroke();

  withFocus(lungOn || allOn, () => {{
    [-62, 62].forEach(dx => {{
      ctx.beginPath();
      ctx.ellipse(cx + dx, cy + 12, 42 * breath, 58 * breath, dx < 0 ? 0.14 : -0.14, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(237, 100, 166, 0.55)"; ctx.fill();
      ctx.strokeStyle = "#fbb6ce"; ctx.lineWidth = 2.4; ctx.stroke();
    }});
  }});
  drawDashedArrow(cx - 170, cy - 52, cx - 18, cy - 62, "#63b3ed", t, inOn);
  drawDashedArrow(cx + 18, cy - 62, cx + 170, cy - 52, "#f6ad55", t, outOn);
  if (state.labels) {{
    ctx.font = "700 11.5px sans-serif"; ctx.textAlign = "center";
    withFocus(inOn, () => {{ ctx.fillStyle = "#90cdf4"; ctx.fillText(SIM.isUrdu ? "آکسیجن اندر (O₂)" : "O₂ Inhale →", cx - 145, cy - 66); }});
    withFocus(outOn, () => {{ ctx.fillStyle = "#fbd38d"; ctx.fillText(SIM.isUrdu ? "CO₂ باہر" : "→ CO₂ Exhale", cx + 145, cy - 66); }});
    withFocus(lungOn || allOn, () => {{ ctx.fillStyle = "#ffffff"; ctx.fillText(SIM.isUrdu ? "پھیپھڑے (Lungs)" : "Lungs (Expand & Contract)", cx, cy + 84); }});
  }}
  ctx.restore();
}}

function drawHumanCirculatoryLab(cx, cy, t) {{
  // Pulsing Heart + Red Oxygenated / Blue Deoxygenated Blood Loop!
  ctx.save();
  const beat = 1 + 0.09 * Math.abs(Math.sin(t * 3.8));
  // Circulation loop
  ctx.beginPath(); ctx.ellipse(cx, cy - 4, 155, 62, 0, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(229, 62, 62, 0.55)"; ctx.lineWidth = 6; ctx.stroke();
  // Moving blood cells
  for (let i = 0; i < 4; i++) {{
    const ang = t * 1.3 + i * (Math.PI / 2);
    const px = cx + Math.cos(ang) * 155;
    const py = cy - 4 + Math.sin(ang) * 62;
    ctx.beginPath(); ctx.arc(px, py, 7, 0, Math.PI * 2);
    ctx.fillStyle = py < cy ? "#fc8181" : "#63b3ed"; ctx.fill();
  }}
  // Pulsing Heart Center
  ctx.beginPath(); ctx.arc(cx, cy - 4, 34 * beat, 0, Math.PI * 2);
  ctx.fillStyle = "#e53e3e"; ctx.fill();
  ctx.strokeStyle = "#feb2b2"; ctx.lineWidth = 2.5; ctx.stroke();
  if (state.labels) {{
    ctx.fillStyle = "#ffffff"; ctx.font = "700 12px sans-serif"; ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "دل (Heart)" : "Heart", cx, cy);
    ctx.fillStyle = "#feb2b2";
    ctx.fillText(SIM.isUrdu ? "آکسیجن والا خون (شریانیں)" : "Oxygen-Rich Blood (Arteries)", cx, cy - 76);
    ctx.fillStyle = "#90cdf4";
    ctx.fillText(SIM.isUrdu ? "واپسی خون (وریدیں)" : "Return Blood (Veins)", cx, cy + 76);
  }}
  ctx.restore();
}}

function drawHumanNervousLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  ctx.save();
  const senses = SIM.isUrdu ? ["بینائی", "سماعت", "لمس", "ذائقہ", "سونگھنا"] : ["Sight", "Hearing", "Touch", "Taste", "Smell"];
  for (let i = 0; i < 5; i++) {{
    const ang = -Math.PI / 2 + (i * Math.PI * 2) / 5;
    const sx = cx + Math.cos(ang) * 115;
    const sy = cy - 2 + Math.sin(ang) * 70;
    const sOn = allOn || ((state.step - 1) % 5 === i);
    drawDashedArrow(sx, sy, cx, cy - 2, "#a3bffa", t, sOn);
    withFocus(sOn, () => {{
      ctx.beginPath(); ctx.arc(sx, sy, 22, 0, Math.PI * 2);
      ctx.fillStyle = "#4c51bf"; ctx.fill(); ctx.strokeStyle = "#c3dafe"; ctx.lineWidth = 1.6; ctx.stroke();
      if (state.labels) {{
        ctx.fillStyle = "#ffffff"; ctx.font = "700 10.5px sans-serif"; ctx.textAlign = "center";
        ctx.fillText(senses[i], sx, sy + 4);
      }}
    }});
  }}
  ctx.beginPath(); ctx.arc(cx, cy - 2, 34, 0, Math.PI * 2);
  ctx.fillStyle = "#805ad5"; ctx.fill(); ctx.strokeStyle = "#e9d8fd"; ctx.lineWidth = 2.4; ctx.stroke();
  if (state.labels) {{
    ctx.fillStyle = "#ffffff"; ctx.font = "700 12px sans-serif"; ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "دماغ" : "Brain", cx, cy + 2);
  }}
  ctx.restore();
}}

function drawHumanSkeletonLab(cx, cy, t) {{
  ctx.save();
  const bend = Math.sin(t * 2.2) * 0.32;
  // Upper arm bone
  ctx.strokeStyle = "#edf2f7"; ctx.lineWidth = 14; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(cx - 110, cy + 16); ctx.lineTo(cx, cy + 16); ctx.stroke();
  // Forearm bone bending at joint
  const fx = cx + Math.cos(-0.6 + bend) * 110;
  const fy = cy + 16 + Math.sin(-0.6 + bend) * 110;
  ctx.beginPath(); ctx.moveTo(cx, cy + 16); ctx.lineTo(fx, fy); ctx.stroke();
  // Muscle band
  ctx.strokeStyle = "#e53e3e"; ctx.lineWidth = 8;
  ctx.beginPath(); ctx.moveTo(cx - 75, cy - 6); ctx.quadraticCurveTo(cx - 10, cy - 36 - bend * 20, fx - 25, fy + 10); ctx.stroke();
  // Joint circle
  ctx.beginPath(); ctx.arc(cx, cy + 16, 14, 0, Math.PI * 2);
  ctx.fillStyle = "#4299e1"; ctx.fill(); ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2; ctx.stroke();
  if (state.labels) {{
    ctx.fillStyle = "#ffffff"; ctx.font = "700 11.5px sans-serif"; ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "جوڑ (Joint)" : "Joint Hinge", cx, cy + 46);
    ctx.fillStyle = "#feb2b2";
    ctx.fillText(SIM.isUrdu ? "پٹھے (Muscle)" : "Contracting Muscle", cx - 15, cy - 48);
  }}
  ctx.restore();
}}

function drawFoodChainLab(cx, cy, t) {{
  const allOn = (state.step === 0 || state.step === 5);
  const activeSeg = Math.max(0, Math.min(3, state.step - 1));
  ctx.save();
  const items = [
    {{ x: cx - 200, col: "#ecc94b", icon: "☀️", lbl: SIM.isUrdu ? "سورج" : "Sun" }},
    {{ x: cx - 100, col: "#48bb78", icon: "🌿", lbl: SIM.isUrdu ? "پودے" : "Producer" }},
    {{ x: cx,       col: "#4299e1", icon: "🐇", lbl: SIM.isUrdu ? "سبزی خور" : "Herbivore" }},
    {{ x: cx + 100, col: "#ed8936", icon: "🦊", lbl: SIM.isUrdu ? "گوشت خور" : "Carnivore" }},
    {{ x: cx + 200, col: "#9f7aea", icon: "🍄", lbl: SIM.isUrdu ? "تجزیہ کار" : "Decomposer" }},
  ];
  for (let i = 0; i < items.length - 1; i++) {{
    drawDashedArrow(items[i].x + 28, cy - 6, items[i + 1].x - 28, cy - 6, "#68d391", t, allOn || i === activeSeg);
  }}
  items.forEach((it, i) => {{
    const nodeOn = allOn || i === activeSeg || i === activeSeg + 1;
    withFocus(nodeOn, () => {{
      ctx.beginPath(); ctx.arc(it.x, cy - 6, nodeOn && !allOn ? 28 : 24, 0, Math.PI * 2);
      ctx.fillStyle = it.col; ctx.fill();
      ctx.strokeStyle = nodeOn ? "#ffffff" : "rgba(255,255,255,0.3)"; ctx.lineWidth = nodeOn ? 2.4 : 1.2; ctx.stroke();
      ctx.font = "20px sans-serif"; ctx.textAlign = "center"; ctx.fillText(it.icon, it.x, cy + 1);
      if (state.labels) {{
        ctx.fillStyle = "#f8fafc"; ctx.font = "700 11px sans-serif";
        ctx.fillText(it.lbl, it.x, cy + 40);
      }}
    }});
  }});
  ctx.restore();
}}

function drawSpreadsheetTableLab(cx, cy, t) {{
  // Animated Spreadsheet Grid (A1:D4) + Live Formula Bar (=SUM(B2:B4))!
  ctx.save();
  const gx = cx - 210, gy = cy - 78, gw = 420, gh = 152;
  // Formula Bar
  roundRect(ctx, gx, gy, gw, 26, 6);
  ctx.fillStyle = "rgba(18, 42, 68, 0.95)"; ctx.fill();
  ctx.strokeStyle = "#4fd1c5"; ctx.lineWidth = 1.4; ctx.stroke();
  ctx.fillStyle = "#81e6d9"; ctx.font = "700 11.5px monospace"; ctx.textAlign = "left";
  ctx.fillText("fx  =SUM(B2:B4)  →  270", gx + 12, gy + 17);

  // Table Grid (4 cols x 4 rows)
  const cols = ["", "A (Item)", "B (Score)", "C (Grade)"];
  const rows = [
    ["1", "Math", "95", "A+"],
    ["2", "Science", "85", "A"],
    ["3", "English", "90", "A+"],
    ["4", "Total", "=SUM", "270"],
  ];
  const colW = [36, 132, 126, 126];
  const rowH = 24;
  const tableY = gy + 32;

  // Header row
  let curX = gx;
  cols.forEach((h, ci) => {{
    ctx.fillStyle = "rgba(49, 130, 206, 0.38)";
    ctx.fillRect(curX, tableY, colW[ci], rowH);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.35)"; ctx.strokeRect(curX, tableY, colW[ci], rowH);
    ctx.fillStyle = "#90cdf4"; ctx.font = "700 11px sans-serif"; ctx.textAlign = "center";
    ctx.fillText(h, curX + colW[ci] / 2, tableY + 16);
    curX += colW[ci];
  }});

  // Data rows with active animated cell highlight
  const activeRow = state.step % 4;
  rows.forEach((r, ri) => {{
    let rx = gx;
    const ry = tableY + (ri + 1) * rowH;
    r.forEach((val, ci) => {{
      const isCellActive = (ri === activeRow && ci === 2) || (ri === 3 && ci === 3 && state.step >= 4);
      ctx.fillStyle = isCellActive ? "rgba(72, 187, 120, 0.38)" : "rgba(15, 29, 50, 0.85)";
      ctx.fillRect(rx, ry, colW[ci], rowH);
      ctx.strokeStyle = isCellActive ? "#68d391" : "rgba(148, 163, 184, 0.25)";
      ctx.lineWidth = isCellActive ? 2 : 1;
      ctx.strokeRect(rx, ry, colW[ci], rowH);
      ctx.fillStyle = isCellActive ? "#ffffff" : "#e2e8f0";
      ctx.font = (isCellActive ? "700 " : "500 ") + "11.5px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(val, rx + colW[ci] / 2, ry + 16);
      rx += colW[ci];
    }});
  }});
  ctx.restore();
}}

function drawSubjectDiagram(cx, cy, t) {{
  if (SIM.archetype === "human_digestive") drawHumanDigestiveLab(cx, cy, t);
  else if (SIM.archetype === "human_respiratory") drawHumanRespiratoryLab(cx, cy, t);
  else if (SIM.archetype === "human_circulatory") drawHumanCirculatoryLab(cx, cy, t);
  else if (SIM.archetype === "human_nervous") drawHumanNervousLab(cx, cy, t);
  else if (SIM.archetype === "human_skeleton") drawHumanSkeletonLab(cx, cy, t);
  else if (SIM.archetype === "food_chain") drawFoodChainLab(cx, cy, t);
  else if (SIM.archetype === "spreadsheet_table") drawSpreadsheetTableLab(cx, cy, t);
  else if (SIM.archetype === "photosynthesis") drawPhotosynthesisLab(cx, cy, t);
  else if (SIM.archetype === "cell") drawCellLab(cx, cy, t);
  else if (SIM.archetype === "water_cycle") drawWaterCycleLab(cx, cy, t);
  else if (SIM.archetype === "states_of_matter") drawStatesOfMatterLab(cx, cy, t);
  else if (SIM.archetype === "solar_system") drawScienceSolarLab(cx, cy, t);
  else if (SIM.archetype === "physics_motion") drawPhysicsMotionLab(cx, cy, t);
  else if (SIM.archetype === "chemistry_ph") drawChemistryPhLab(cx, cy, t);
  else if (SIM.archetype === "chemistry") drawChemistryLab(cx, cy, t);
  else if (SIM.archetype === "math_place_value") drawMathPlaceValueLab(cx, cy, t);
  else if (SIM.archetype === "math_bars") drawMathBarsLab(cx, cy, t);
  else if (SIM.archetype === "math_geo") drawMathGeoLab(cx, cy, t);
  else if (SIM.archetype === "math_flow") drawMathEqualGroupsLab(cx, cy, t);
  else if (SIM.archetype === "computer_safety") drawComputerSafetyLab(cx, cy, t);
  else if (SIM.archetype === "computer") drawComputerLab(cx, cy, t);
  else if (SIM.archetype === "language") drawLanguageLab(cx, cy, t);
  else if (SIM.archetype === "map_compass") drawMapCompassLab(cx, cy, t);
  else if (SIM.archetype === "islamic_pillars") drawIslamicPillarsLab(cx, cy, t);
  else if (SIM.archetype === "timeline") drawTimelineLab(cx, cy, t);
  else drawBioCycleLab(cx, cy, t);
}}

function drawVisualLabInspector(cardX, cardY, cardW, cardH, t) {{
  // Split Lab View: Left = scaled topic diagram, Right = live Component Inspector & Key Facts panel
  const sc = SIM.scenes[state.step];
  const pad = 18;
  const panelY = cardY + 18;
  const panelH = cardH - 72;
  const rightW = Math.min(255, Math.floor(cardW * 0.36));
  const leftW = cardW - pad * 3 - rightW;
  const leftCx = cardX + pad + leftW / 2;
  const leftCy = panelY + panelH / 2 + 4;
  const rightX = cardX + pad * 2 + leftW;

  // Left: scaled topic-specific model
  ctx.save();
  ctx.translate(leftCx, leftCy);
  ctx.scale(0.76, 0.76);
  drawSubjectDiagram(0, 0, t);
  ctx.restore();

  // Right: Component Inspector card
  ctx.save();
  ctx.direction = SIM.isUrdu ? "rtl" : "ltr";
  roundRect(ctx, rightX, panelY, rightW, panelH, 12);
  ctx.fillStyle = "rgba(12, 31, 56, 0.92)";
  ctx.fill();
  ctx.strokeStyle = "#38d9a9";
  ctx.lineWidth = 1.6;
  ctx.stroke();

  roundRect(ctx, rightX + 12, panelY + 12, rightW - 24, 24, 8);
  ctx.fillStyle = "rgba(56, 217, 169, 0.22)";
  ctx.fill();
  ctx.fillStyle = "#68d391";
  ctx.font = "700 11px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(SIM.isUrdu ? "🔬 اجزاء کا تجزیہ (LAB)" : "🔬 LAB INSPECTOR", rightX + rightW / 2, panelY + 27);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 12.5px sans-serif";
  wrapText(sc.pill + " — " + SIM.topicTitle, rightX + rightW / 2, panelY + 54, rightW - 24, 18, 2);

  if (state.labels) {{
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "500 11.5px sans-serif";
    wrapText(sc.subtitle, rightX + rightW / 2, panelY + 96, rightW - 24, 18, 5);
  }}
  ctx.restore();
}}

function renderFrame() {{
  state.t += 0.016 * state.speed;
  const rect = canvas.getBoundingClientRect();
  const w = rect.width;
  const h = rect.height;

  ctx.clearRect(0, 0, w, h);
  drawGrid(w, h);

  const cardW = Math.min(w - 48, 780);
  const cardH = h - 30;
  const cardX = (w - cardW) / 2;
  const cardY = 14;

  ctx.save();
  ctx.translate(w / 2, h / 2);
  if (state.mode === "2.5D") {{
    ctx.rotate(-0.01);
    ctx.scale(0.985, 0.978);
  }} else if (state.mode === "3D") {{
    const sway = Math.sin(state.t * 0.85) * 0.02;
    ctx.rotate(sway);
    ctx.transform(1, Math.sin(state.t * 0.85) * 0.018, Math.cos(state.t * 0.85) * 0.014, 0.96, 0, 0);
  }}
  ctx.translate(-w / 2, -h / 2);

  roundRect(ctx, cardX, cardY, cardW, cardH, 16);
  ctx.fillStyle = "rgba(13, 27, 48, 0.94)";
  ctx.shadowColor = state.mode === "2D" ? "transparent" : "rgba(0, 0, 0, 0.48)";
  ctx.shadowBlur = state.mode === "3D" ? 30 : 18;
  ctx.shadowOffsetY = state.mode === "3D" ? 12 : 7;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  ctx.strokeStyle = state.mode === "3D" ? "rgba(82, 178, 255, 0.45)" : "rgba(124, 196, 250, 0.24)";
  ctx.lineWidth = 1.4;
  ctx.stroke();

  const cx = cardX + cardW / 2;
  const cy = cardY + (cardH - 48) / 2;

  // Dispatch cleanly by Simulation Style:
  // - process_flow: Full topic-specific animated visual diagram + 1. Goal -> 6. Summary flow strip
  // - worked_example: Split chalkboard Problem + progressive Steps 1-6
  // - concept_cards: 3D-stacked Flashcard Deck
  // - visual_lab: Split Visual Lab + live Component Inspector panel
  // - quick_recall: Storyboard -> Check-In Challenge -> Model Answer -> Trophy
  if (SIM.style === "process_flow") {{
    drawSubjectDiagram(cx, cy, state.t);
  }} else if (SIM.style === "worked_example") {{
    drawWorkedExampleStyle(cardX, cardY, cardW, cardH, state.t);
  }} else if (SIM.style === "concept_cards") {{
    drawConceptCardsStyle(cardX, cardY, cardW, cardH, state.t);
  }} else if (SIM.style === "quick_recall") {{
    drawQuickRecallStyle(cardX, cardY, cardW, cardH, state.t);
  }} else {{
    drawVisualLabInspector(cardX, cardY, cardW, cardH, state.t);
  }}

  drawBottomPills(cardX, cardY, cardW, cardH);
  ctx.restore();

  requestAnimationFrame(renderFrame);
}}

syncUI(false);
renderFrame();
</script>
</body>
</html>
"""
