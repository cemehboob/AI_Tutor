"""Bilingual Educational Simulation Studio Service (Zero-Cost, Client-Side HTML5 Canvas).

Generates topic-tailored, interactive 2D / 2.5D / 3D animated educational simulations
in English and Urdu (with RTL support, browser Web Speech TTS narration, synchronized
subtitles, WebM video export, and standalone offline HTML download) for all 11 subjects
and 220 curriculum topics.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from typing import Any


SIMULATION_STYLES: dict[str, dict[str, str]] = {
    "process_flow": {
        "en": "Process and Flow Sim",
        "ur": "عمل اور بہاؤ کی نقل (Process & Flow)",
        "short": "process flow",
        "desc_en": "Step-by-step animated diagram showing how the concept works from Goal to Summary.",
        "desc_ur": "مرحلہ وار متحرک خاکہ جو مقصد سے خلاصے تک تصور کو واضح کرتا ہے۔",
    },
    "worked_example": {
        "en": "Worked Example Walkthrough",
        "ur": "حل شدہ مثال کا مرحلہ وار جائزہ",
        "short": "worked example",
        "desc_en": "Interactive step-by-step walkthrough of a real worked example from this lesson.",
        "desc_ur": "سبق کی حقیقی مثال کا مرحلہ وار انٹرایکٹو حل۔",
    },
    "concept_cards": {
        "en": "Concept Cards",
        "ur": "تصوراتی کارڈز (Concept Cards)",
        "short": "concept cards",
        "desc_en": "Animated visual flashcards highlighting core definitions, examples, and memory cues.",
        "desc_ur": "متحرک فلیش کارڈز جو بنیادی تعریف، مثال اور یادداشت کے نکات دکھاتے ہیں۔",
    },
    "visual_lab": {
        "en": "Interactive Visual Lab",
        "ur": "انٹرایکٹو بصری لیب (Visual Lab)",
        "short": "visual lab",
        "desc_en": "Subject-tailored visual model (cell diagram, math bars, atom, circuit, timeline, or grammar).",
        "desc_ur": "مضمون کے مطابق بصری ماڈل (خلیہ، ریاضی گراف، ایٹم، سرکٹ، ٹائم لائن یا گرامر)۔",
    },
    "quick_recall": {
        "en": "Story & Check-In Sim",
        "ur": "کہانی اور فوری جائزہ (Check-In Sim)",
        "short": "check-in sim",
        "desc_en": "Guided visual story ending with an interactive self-check to lock in understanding.",
        "desc_ur": "بصری کہانی اور آخر میں فوری خود احتسابی سوال تاکہ تصور پختہ ہو جائے۔",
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
    narration_enabled: bool = True
    subtitles_enabled: bool = True


def recommend_style_for_topic(subject_id: str, topic: dict[str, Any] | None = None) -> str:
    """Return the most pedagogically effective default style for a subject/topic."""
    sid = (subject_id or "").lower()
    if sid in ("math",):
        return "worked_example"
    if sid in ("biology", "chemistry", "general_science", "computer_fundamentals"):
        return "process_flow"
    if sid in ("english", "urdu", "islamiat", "pakistan_studies", "social_studies"):
        return "concept_cards"
    return "process_flow"


def detect_visual_archetype(subject_id: str, topic: dict[str, Any]) -> str:
    """Choose the best canvas visual diagram archetype for the subject & topic."""
    sid = (subject_id or "").lower()
    text = (
        f"{topic.get('title_en', '')} {topic.get('explanation_en', '')} "
        f"{topic.get('id', '')}"
    ).lower()

    if sid == "biology" or any(k in text for k in ("cell", "nucleus", "chloroplast", "photosynthesis", "organ", "dna", "mitosis", "plant")):
        if any(k in text for k in ("cell", "nucleus", "chloroplast", "membrane", "cytoplasm", "mitosis")):
            return "cell"
        return "bio_cycle"
    if sid == "chemistry" or any(k in text for k in ("atom", "molecule", "element", "acid", "base", "reaction", "periodic", "matter", "compound")):
        return "chemistry"
    if sid == "math":
        if any(k in text for k in ("fraction", "percent", "ratio", "decimal", "division")):
            return "math_bars"
        if any(k in text for k in ("angle", "triangle", "perimeter", "area", "shape", "geometry")):
            return "math_geo"
        return "math_flow"
    if sid == "general_science":
        if any(k in text for k in ("solar", "planet", "earth", "space", "gravity", "light", "sound", "force", "energy", "circuit", "magnet")):
            return "science_lab"
        return "bio_cycle"
    if sid == "computer_fundamentals":
        return "computer"
    if sid in ("english", "urdu"):
        return "language"
    if sid in ("pakistan_studies", "social_studies", "islamiat"):
        return "timeline"
    return "process_generic"


def _split_sentences(text: str, max_parts: int = 4) -> list[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?۔])\s+", cleaned) if p.strip()]
    if not parts:
        return [cleaned]
    if len(parts) <= max_parts:
        return parts
    # Merge trailing sentences neatly
    merged = parts[: max_parts - 1]
    merged.append(" ".join(parts[max_parts - 1 :]))
    return merged


def _extract_keywords(topic: dict[str, Any], lang: str) -> list[str]:
    """Extract 4-6 short display labels from topic title, objectives, and explanation."""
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
    # Deduplicate preserving order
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
    style: str = "process_flow",
    visual_mode: str = "2.5D",
    language: str = "en",
    narration_enabled: bool = True,
    subtitles_enabled: bool = True,
) -> SimulationSpec:
    """Build a structured 6-scene bilingual simulation spec grounded in the lesson."""
    sim_lang = "ur" if language == "ur" else "en"
    style = style if style in SIMULATION_STYLES else "process_flow"
    visual_mode = visual_mode if visual_mode in VISUAL_MODES else "2.5D"

    subj_id = subject.get("id") or topic.get("subject_id", "general")
    subj_name = subject.get("name_ur" if sim_lang == "ur" else "name_en") or subj_id.replace("_", " ").title()
    topic_title = topic.get("title_ur" if sim_lang == "ur" else "title_en") or topic.get("id", "Lesson")
    explanation = topic.get("explanation_ur" if sim_lang == "ur" else "explanation_en") or ""
    objectives = [
        (o.get("ur") if sim_lang == "ur" else o.get("en")) or ""
        for o in topic.get("objectives", [])
    ]
    objectives = [o for o in objectives if o]
    examples = topic.get("examples", [])
    ex0 = examples[0] if examples else {}
    ex_title = (ex0.get("title_ur" if sim_lang == "ur" else "title_en") or ("Worked Example" if sim_lang == "en" else "حل شدہ مثال"))
    ex_content = (ex0.get("content_ur" if sim_lang == "ur" else "content_en") or explanation)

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

    archetype = detect_visual_archetype(subj_id, topic)
    keywords = _extract_keywords(topic, sim_lang)

    if sim_lang == "ur":
        pill_sets = {
            "process_flow": ["1. مقصد", "2. اصول", "3. سیاق", "4. مثال", "5. نتیجہ", "6. خلاصہ"],
            "worked_example": ["1. سوال", "2. اصول", "3. ترتیب", "4. حل", "5. جواب", "6. جانچ"],
            "concept_cards": ["1. تعارف", "2. تعریف", "3. اہم نکتہ", "4. مثال", "5. احتیاط", "6. یادداشت"],
            "visual_lab": ["1. مشاہدہ", "2. اجزاء", "3. عمل", "4. تجربہ", "5. نتیجہ", "6. خلاصہ"],
            "quick_recall": ["1. کہانی", "2. تصور", "3. مثال", "4. سوچیں", "5. جواب", "6. مہارت"],
        }
        title_prefixes = {
            "process_flow": [
                "عمل کا جائزہ",
                "بنیادی اصول اور ساخت",
                "تصور کی گہرائی",
                "عملی مثال کا آغاز",
                "نتیجہ اور اطلاق",
                "مکمل خلاصہ",
            ],
            "worked_example": [
                f"مثال کی پہچان: {ex_title}",
                "کون سا اصول لگے گا؟",
                "مرحلہ 1: معلومات ترتیب دیں",
                "مرحلہ 2: حل کا عمل",
                "مرحلہ 3: حتمی جواب",
                "جواب کی تصدیق اور خلاصہ",
            ],
            "concept_cards": [
                "کارڈ 1: بنیادی مقصد",
                "کارڈ 2: کلیدی تعریف",
                "کارڈ 3: یہ کیوں اہم ہے؟",
                "کارڈ 4: عملی مثال",
                "کارڈ 5: عام غلطی سے بچیں",
                "کارڈ 6: فوری یادداشت",
            ],
            "visual_lab": [
                "بصری لیب: تعارف",
                "اہم اجزاء کی پہچان",
                "اجزاء کیسے کام کرتے ہیں؟",
                "عملی مشاہدہ اور مثال",
                "تبدیلی اور نتیجہ",
                "لیب کا خلاصہ",
            ],
            "quick_recall": [
                "روزمرہ زندگی سے تعلق",
                "بنیادی تصور سمجھیں",
                "مثال سے وضاحت",
                "فوری سوچ کا سوال",
                "درست وضاحت",
                "آپ نے کیا سیکھا؟",
            ],
        }
        mistake_tip = f"احتیاط: {topic_title} کے مراحل کو ترتیب سے سمجھیں اور جلد بازی نہ کریں۔"
        check_prompt = f"اپنے آپ سے پوچھیں: کیا آپ '{topic_title}' کی ایک مثال اپنے الفاظ میں بیان کر سکتے ہیں؟"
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
        mistake_tip = f"Watch out: Don't skip the core rule of {topic_title}—check each step against the worked example."
        check_prompt = f"Quick check: Can you explain '{topic_title}' in one sentence and give your own example?"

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
                "example_snippet": input_text[:160],
            }
        )

    return SimulationSpec(
        topic_id=topic.get("id", "topic"),
        subject_id=subj_id,
        subject_name=subj_name,
        topic_title=topic_title,
        style=style,
        visual_mode=visual_mode,
        language=sim_lang,
        visual_archetype=archetype,
        scenes=scenes,
        narration_enabled=narration_enabled,
        subtitles_enabled=subtitles_enabled,
    )


def build_simulation_html(spec: SimulationSpec) -> str:
    """Build a complete, self-contained HTML5 Canvas + Web Speech TTS + WebM Export simulation."""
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
    border: 1px solid rgba(110, 168, 254, 0.22);
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 0 14px 36px rgba(6, 15, 32, 0.42);
  }}
  .studio-header {{
    padding: 14px 20px 10px 20px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    background: rgba(12, 26, 48, 0.85);
  }}
  .header-meta {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11px;
    letter-spacing: 0.06em;
    color: #7cc4fa;
    font-weight: 700;
    margin-bottom: 5px;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .header-meta-right {{
    color: #9fb3c8;
    font-weight: 600;
  }}
  .scene-title {{
    font-size: 18px;
    font-weight: 700;
    color: #ffffff;
    line-height: 1.35;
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
    padding: 12px 32px 6px 32px;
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
    width: 30px;
    height: 30px;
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
    padding: 6px 18px 10px 18px;
    position: relative;
  }}
  canvas#simCanvas {{
    width: 100%;
    height: 350px;
    display: block;
    border-radius: 12px;
    background: #0a1628;
  }}
  .subtitle-box {{
    margin: 0 22px 12px 22px;
    padding: 12px 18px;
    border-radius: 10px;
    background: rgba(5, 11, 22, 0.86);
    border: 1px solid rgba(148, 163, 184, 0.18);
    color: #f1f5f9;
    font-size: {"15px" if is_ur else "14px"};
    line-height: {"1.85" if is_ur else "1.55"};
    text-align: center;
    direction: {dir_attr};
    min-height: 54px;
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
    gap: 8px;
    padding: 10px 16px;
    background: #081222;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }}
  .ctrl-group {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .cbtn {{
    background: #172740;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 8px;
    padding: 6px 11px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.18s ease;
  }}
  .cbtn:hover {{
    background: #223859;
  }}
  .cbtn.play-btn {{
    background: #3b9eff;
    color: #05162b;
    border-color: #6bc0ff;
    padding: 6px 16px;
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
    padding: 6px 10px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }}
  .voice-bar {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 9px 16px 12px 16px;
    background: #060e1c;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
    font-size: 12px;
    color: #7cc4fa;
    font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .export-status {{
    font-size: 11.5px;
    color: #68d391;
    margin-left: auto;
  }}
</style>
</head>
<body>
<div class="studio-shell">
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
      <button id="btnRestart" class="cbtn" title="Restart">↺</button>
      <button id="btnPrev" class="cbtn" title="Previous">⏮</button>
      <button id="btnPlay" class="cbtn play-btn">▶ {play_lbl}</button>
      <button id="btnNext" class="cbtn" title="Next">⏭</button>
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
  recording: false
}};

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

function resizeCanvas() {{
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(600, Math.floor(rect.width * dpr));
  canvas.height = Math.floor(rect.height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}}
window.addEventListener("resize", resizeCanvas);
resizeCanvas();

function speakStep(text) {{
  if (!state.narration || !("speechSynthesis" in window)) return;
  try {{
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = SIM.isUrdu ? "ur-PK" : "en-US";
    const voices = window.speechSynthesis.getVoices() || [];
    const targetPrefix = SIM.isUrdu ? "ur" : "en";
    const matched = voices.filter(v => (v.lang || "").toLowerCase().startsWith(targetPrefix));
    if (matched.length > 0) {{
      if (state.persona === "man" && matched.length > 1) utter.voice = matched[1];
      else utter.voice = matched[0];
    }}
    if (state.persona === "woman") {{ utter.pitch = 1.1; utter.rate = 0.96 * state.speed; }}
    else if (state.persona === "man") {{ utter.pitch = 0.86; utter.rate = 0.92 * state.speed; }}
    else {{ utter.pitch = 1.18; utter.rate = 1.04 * state.speed; }}
    window.speechSynthesis.speak(utter);
  }} catch (e) {{}}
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

  if (triggerVoice) speakStep(sc.narration);
}}

function scheduleNext() {{
  clearTimeout(state.stepTimer);
  if (!state.playing) return;
  const dur = Math.max(2600, Math.round(5200 / state.speed));
  state.stepTimer = setTimeout(() => {{
    if (!state.playing) return;
    if (state.step < SIM.scenes.length - 1) {{
      state.step += 1;
      syncUI(true);
      scheduleNext();
    }} else {{
      state.playing = false;
      syncUI(false);
    }}
  }}, dur);
}}

document.querySelectorAll(".step-dot").forEach(btn => {{
  btn.addEventListener("click", () => {{
    state.step = Number(btn.dataset.step);
    syncUI(true);
    if (state.playing) scheduleNext();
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
  if (state.playing) scheduleNext();
}});

document.getElementById("btnPrev").addEventListener("click", () => {{
  state.step = Math.max(0, state.step - 1);
  syncUI(true);
  if (state.playing) scheduleNext();
}});

document.getElementById("btnNext").addEventListener("click", () => {{
  state.step = Math.min(SIM.scenes.length - 1, state.step + 1);
  syncUI(true);
  if (state.playing) scheduleNext();
}});

btnPlay.addEventListener("click", () => {{
  state.playing = !state.playing;
  if (state.playing && state.step === SIM.scenes.length - 1) state.step = 0;
  syncUI(state.playing);
  if (state.playing) scheduleNext();
  else {{
    clearTimeout(state.stepTimer);
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }}
}});

document.getElementById("speedSel").addEventListener("change", e => {{
  state.speed = parseFloat(e.target.value) || 1.0;
  if (state.playing) scheduleNext();
}});

btnNarration.addEventListener("click", () => {{
  state.narration = !state.narration;
  if (!state.narration && "speechSynthesis" in window) window.speechSynthesis.cancel();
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
  const wasOff = !state.narration;
  state.narration = true;
  syncUI(false);
  speakStep(SIM.scenes[state.step].narration);
  if (wasOff) state.narration = true;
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

// --- Canvas Drawing Helpers ---
function roundRect(c, x, y, w, h, r) {{
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}}

function drawGrid(w, h) {{
  ctx.save();
  ctx.strokeStyle = "rgba(124, 196, 250, 0.06)";
  ctx.lineWidth = 1;
  const step = 28;
  for (let x = 0; x < w; x += step) {{
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }}
  for (let y = 0; y < h; y += step) {{
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }}
  ctx.restore();
}}

function drawBottomPills(cardX, cardY, cardW, cardH) {{
  const n = SIM.scenes.length;
  const padX = 18;
  const gap = 14;
  const pillW = (cardW - padX * 2 - gap * (n - 1)) / n;
  const pillH = 28;
  const y = cardY + cardH - 42;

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
    ctx.font = "600 11.5px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const label = SIM.scenes[i].pill;
    ctx.fillText(label.length > 14 ? label.slice(0, 13) + "…" : label, x + pillW / 2, y + pillH / 2);

    if (i < n - 1) {{
      ctx.fillStyle = "rgba(124, 196, 250, 0.65)";
      ctx.font = "700 12px sans-serif";
      ctx.fillText("→", x + pillW + gap / 2, y + pillH / 2);
    }}
  }}
}}

function drawCellDiagram(cx, cy, t) {{
  const pulse = 1 + 0.04 * Math.sin(t * 3.2);
  // Outer cell wall
  ctx.save();
  roundRect(ctx, cx - 150, cy - 82, 300, 152, 26);
  ctx.fillStyle = "rgba(38, 92, 54, 0.72)";
  ctx.fill();
  ctx.strokeStyle = state.step === 0 || state.step === 1 ? "#68d391" : "#38a169";
  ctx.lineWidth = 3;
  ctx.stroke();

  // Inner membrane (dashed)
  ctx.setLineDash([6, 4]);
  roundRect(ctx, cx - 138, cy - 70, 276, 128, 20);
  ctx.strokeStyle = "rgba(198, 246, 213, 0.75)";
  ctx.lineWidth = 1.6;
  ctx.stroke();
  ctx.setLineDash([]);

  // Nucleus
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

  // Chloroplasts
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
    ctx.fillText(SIM.isUrdu ? "مرکزہ" : "Nucleus", cx - 52, cy - 4);
    ctx.font = "600 10.5px sans-serif";
    ctx.fillText(SIM.isUrdu ? "کلوروپلاسٹ" : "Chloroplast", cx + 62, cy - 28 + chlorOffset);

    ctx.fillStyle = "#9ae6b4";
    ctx.font = "600 12px sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(SIM.isUrdu ? "خلوی دیوار ←" : "Cell Wall →", cx - 160, cy - 42);
    ctx.textAlign = "left";
    ctx.fillText(SIM.isUrdu ? "→ سائٹوپلازم" : "← Cytoplasm", cx + 160, cy + 36);
  }}
  ctx.restore();
}}

function drawChemistryDiagram(cx, cy, t) {{
  ctx.save();
  // Orbit rings
  for (let i = 0; i < 3; i++) {{
    ctx.save();
    ctx.translate(cx, cy - 6);
    ctx.rotate((i * Math.PI) / 3 + t * 0.25);
    ctx.beginPath();
    ctx.ellipse(0, 0, 115, 42, 0, 0, Math.PI * 2);
    ctx.strokeStyle = i === state.step % 3 ? "rgba(82, 178, 255, 0.85)" : "rgba(124, 196, 250, 0.35)";
    ctx.lineWidth = 1.8;
    ctx.stroke();
    // Orbiting electron
    const ang = t * (1.8 + i * 0.4) + i * 2;
    const ex = Math.cos(ang) * 115;
    const ey = Math.sin(ang) * 42;
    ctx.beginPath();
    ctx.arc(ex, ey, 6, 0, Math.PI * 2);
    ctx.fillStyle = "#38d9a9";
    ctx.fill();
    ctx.restore();
  }}
  // Nucleus core
  ctx.beginPath();
  ctx.arc(cx, cy - 6, 28, 0, Math.PI * 2);
  ctx.fillStyle = "#805ad5";
  ctx.fill();
  ctx.strokeStyle = "#e9d8fd";
  ctx.lineWidth = 2;
  ctx.stroke();
  if (state.labels) {{
    ctx.fillStyle = "#ffffff";
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "ایٹم / مالیکیول" : "Core / Nucleus", cx, cy - 6);
    ctx.fillStyle = "#68d391";
    ctx.fillText(SIM.isUrdu ? "الیکٹران / ردِعمل" : "Active Particles", cx + 145, cy - 48);
  }}
  ctx.restore();
}}

function drawMathBars(cx, cy, t) {{
  ctx.save();
  const bars = [0.25, 0.5, 0.75, 1.0];
  const labels = ["1/4 (25%)", "1/2 (50%)", "3/4 (75%)", "1 (100%)"];
  const barW = 280;
  const startX = cx - barW / 2;
  const startY = cy - 68;
  for (let i = 0; i < bars.length; i++) {{
    const y = startY + i * 32;
    roundRect(ctx, startX, y, barW, 22, 6);
    ctx.fillStyle = "rgba(30, 58, 95, 0.75)";
    ctx.fill();
    const animFill = bars[i] * (0.85 + 0.15 * Math.sin(t * 2 + i));
    const fillW = Math.min(barW, barW * (i <= state.step ? bars[i] : animFill * 0.5));
    roundRect(ctx, startX, y, fillW, 22, 6);
    ctx.fillStyle = i === state.step % 4 ? "#4fd1c5" : "#4299e1";
    ctx.fill();
    if (state.labels) {{
      ctx.fillStyle = "#f8fafc";
      ctx.font = "600 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(labels[i], startX + barW + 12, y + 14);
    }}
  }}
  ctx.restore();
}}

function drawMathGeo(cx, cy, t) {{
  ctx.save();
  const pulse = 1 + 0.04 * Math.sin(t * 2.5);
  // Triangle
  ctx.beginPath();
  ctx.moveTo(cx - 110, cy + 45);
  ctx.lineTo(cx - 45, cy - 55 * pulse);
  ctx.lineTo(cx + 15, cy + 45);
  ctx.closePath();
  ctx.fillStyle = "rgba(79, 209, 197, 0.32)";
  ctx.fill();
  ctx.strokeStyle = "#4fd1c5";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Rectangle
  roundRect(ctx, cx + 45, cy - 45, 110, 90, 8);
  ctx.fillStyle = "rgba(99, 179, 237, 0.3)";
  ctx.fill();
  ctx.strokeStyle = "#63b3ed";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  if (state.labels) {{
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "700 11.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(SIM.isUrdu ? "مثلث (زاویے)" : "Triangle (Angles)", cx - 45, cy + 62);
    ctx.fillText(SIM.isUrdu ? "مستطیل (احاطہ و رقبہ)" : "Rectangle (Area & Perimeter)", cx + 100, cy + 62);
  }}
  ctx.restore();
}}

function drawComputerDiagram(cx, cy, t) {{
  ctx.save();
  const boxes = [
    {{ x: cx - 180, y: cy - 30, w: 96, h: 56, lbl: SIM.isUrdu ? "ان پٹ" : "Input", col: "#4299e1" }},
    {{ x: cx - 50, y: cy - 38, w: 108, h: 72, lbl: SIM.isUrdu ? "سی پی یو / منطق" : "CPU / Logic", col: "#805ad5" }},
    {{ x: cx + 92, y: cy - 30, w: 96, h: 56, lbl: SIM.isUrdu ? "آؤٹ پٹ" : "Output", col: "#38b2ac" }}
  ];
  boxes.forEach((b, i) => {{
    roundRect(ctx, b.x, b.y, b.w, b.h, 12);
    ctx.fillStyle = b.col + (state.step % 3 === i ? "cc" : "55");
    ctx.fill();
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = state.step % 3 === i ? 2.4 : 1.2;
    ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(b.lbl, b.x + b.w / 2, b.y + b.h / 2 + 4);
    }}
  }});
  // Animated data packet
  const p = (t * 0.6) % 1;
  const px = cx - 84 + p * 176;
  ctx.beginPath();
  ctx.arc(px, cy - 2, 6, 0, Math.PI * 2);
  ctx.fillStyle = "#fbd38d";
  ctx.fill();
  ctx.restore();
}}

function drawConceptCardsVisual(cx, cy, t) {{
  ctx.save();
  const sc = SIM.scenes[state.step];
  const floatY = Math.sin(t * 2.4) * 4;
  roundRect(ctx, cx - 195, cy - 78 + floatY, 390, 146, 16);
  const g = ctx.createLinearGradient(cx - 195, cy - 78, cx + 195, cy + 68);
  g.addColorStop(0, "rgba(44, 122, 123, 0.55)");
  g.addColorStop(1, "rgba(66, 153, 225, 0.35)");
  ctx.fillStyle = g;
  ctx.fill();
  ctx.strokeStyle = "#7cc4fa";
  ctx.lineWidth = 2;
  ctx.stroke();

  // Badge
  roundRect(ctx, cx - 175, cy - 62 + floatY, 110, 24, 12);
  ctx.fillStyle = "#52b2ff";
  ctx.fill();
  ctx.fillStyle = "#061529";
  ctx.font = "700 11px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(sc.pill, cx - 120, cy - 46 + floatY);

  // Title & Keywords inside card
  ctx.fillStyle = "#ffffff";
  ctx.font = "700 15px sans-serif";
  ctx.textAlign = "center";
  const shortTitle = sc.title.length > 42 ? sc.title.slice(0, 41) + "…" : sc.title;
  ctx.fillText(shortTitle, cx, cy - 10 + floatY);

  if (state.labels) {{
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "500 12px sans-serif";
    const snip = sc.subtitle.length > 62 ? sc.subtitle.slice(0, 61) + "…" : sc.subtitle;
    ctx.fillText(snip, cx, cy + 24 + floatY);
  }}
  ctx.restore();
}}

function drawWorkedExampleVisual(cx, cy, t) {{
  ctx.save();
  const sc = SIM.scenes[state.step];
  // Chalkboard style step card
  roundRect(ctx, cx - 210, cy - 78, 420, 148, 14);
  ctx.fillStyle = "rgba(15, 42, 46, 0.85)";
  ctx.fill();
  ctx.strokeStyle = "#4fd1c5";
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.fillStyle = "#81e6d9";
  ctx.font = "700 12px sans-serif";
  ctx.textAlign = "left";
  ctx.fillText(`STEP ${{state.step + 1}} / 6 · ${{sc.pill}}`, cx - 190, cy - 52);

  // Step progress bars
  for (let i = 0; i < 6; i++) {{
    roundRect(ctx, cx - 190 + i * 64, cy - 38, 56, 6, 3);
    ctx.fillStyle = i <= state.step ? "#4fd1c5" : "rgba(148, 163, 184, 0.25)";
    ctx.fill();
  }}

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 14px sans-serif";
  ctx.textAlign = "center";
  const line1 = sc.title.length > 48 ? sc.title.slice(0, 47) + "…" : sc.title;
  ctx.fillText(line1, cx, cy + 2);

  if (state.labels) {{
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "500 12px sans-serif";
    const line2 = sc.example_snippet.length > 64 ? sc.example_snippet.slice(0, 63) + "…" : sc.example_snippet;
    ctx.fillText(line2, cx, cy + 34);
  }}
  ctx.restore();
}}

function drawProcessNodesDiagram(cx, cy, t) {{
  ctx.save();
  const nodes = [
    {{ x: cx - 170, y: cy - 12, r: 34, col: "#4299e1", lbl: SIM.scenes[0].pill }},
    {{ x: cx - 58, y: cy - 38, r: 36, col: "#805ad5", lbl: SIM.scenes[1].pill }},
    {{ x: cx + 58, y: cy + 16, r: 36, col: "#38a169", lbl: SIM.scenes[3].pill }},
    {{ x: cx + 170, y: cy - 12, r: 34, col: "#38b2ac", lbl: SIM.scenes[5].pill }}
  ];
  // Connectors
  ctx.strokeStyle = "rgba(124, 196, 250, 0.5)";
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  nodes.forEach((n, i) => i === 0 ? ctx.moveTo(n.x, n.y) : ctx.lineTo(n.x, n.y));
  ctx.stroke();

  // Animated pulse dot along path
  const seg = Math.floor((t * 0.7) % 3);
  const frac = (t * 0.7) % 1;
  const px = nodes[seg].x + (nodes[seg + 1].x - nodes[seg].x) * frac;
  const py = nodes[seg].y + (nodes[seg + 1].y - nodes[seg].y) * frac;
  ctx.beginPath();
  ctx.arc(px, py, 6, 0, Math.PI * 2);
  ctx.fillStyle = "#fbd38d";
  ctx.fill();

  nodes.forEach((n, i) => {{
    const active = Math.min(3, Math.floor((state.step / 5) * 3.5)) === i;
    const rad = n.r * (active ? 1.08 + 0.03 * Math.sin(t * 4) : 1);
    ctx.beginPath();
    ctx.arc(n.x, n.y, rad, 0, Math.PI * 2);
    ctx.fillStyle = n.col + (active ? "dd" : "77");
    ctx.fill();
    ctx.strokeStyle = active ? "#ffffff" : "rgba(255,255,255,0.4)";
    ctx.lineWidth = active ? 2.5 : 1.2;
    ctx.stroke();
    if (state.labels) {{
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 10.5px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(n.lbl.slice(0, 11), n.x, n.y + 4);
    }}
  }});
  ctx.restore();
}}

function renderFrame() {{
  state.t += 0.016 * state.speed;
  const rect = canvas.getBoundingClientRect();
  const w = rect.width;
  const h = rect.height;

  ctx.clearRect(0, 0, w, h);
  drawGrid(w, h);

  // Card transform based on 2D / 2.5D / 3D mode
  const cardW = Math.min(w - 56, 760);
  const cardH = h - 34;
  const cardX = (w - cardW) / 2;
  const cardY = 16;

  ctx.save();
  ctx.translate(w / 2, h / 2);
  if (state.mode === "2.5D") {{
    ctx.rotate(-0.012);
    ctx.scale(0.985, 0.975);
  }} else if (state.mode === "3D") {{
    const sway = Math.sin(state.t * 0.9) * 0.022;
    ctx.rotate(sway);
    ctx.transform(1, Math.sin(state.t * 0.9) * 0.02, Math.cos(state.t * 0.9) * 0.015, 0.96, 0, 0);
  }}
  ctx.translate(-w / 2, -h / 2);

  // Stage floating glass card
  roundRect(ctx, cardX, cardY, cardW, cardH, 16);
  ctx.fillStyle = "rgba(13, 27, 48, 0.92)";
  ctx.shadowColor = state.mode === "2D" ? "transparent" : "rgba(0, 0, 0, 0.48)";
  ctx.shadowBlur = state.mode === "3D" ? 32 : 20;
  ctx.shadowOffsetY = state.mode === "3D" ? 14 : 8;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  ctx.strokeStyle = state.mode === "3D" ? "rgba(82, 178, 255, 0.45)" : "rgba(124, 196, 250, 0.22)";
  ctx.lineWidth = 1.4;
  ctx.stroke();

  const cx = w / 2;
  const cy = cardY + (cardH - 52) / 2;

  // Dispatch diagram by style & archetype
  if (SIM.style === "concept_cards") {{
    drawConceptCardsVisual(cx, cy, state.t);
  }} else if (SIM.style === "worked_example") {{
    drawWorkedExampleVisual(cx, cy, state.t);
  }} else if (SIM.archetype === "cell") {{
    drawCellDiagram(cx, cy, state.t);
  }} else if (SIM.archetype === "chemistry") {{
    drawChemistryDiagram(cx, cy, state.t);
  }} else if (SIM.archetype === "math_bars") {{
    drawMathBars(cx, cy, state.t);
  }} else if (SIM.archetype === "math_geo") {{
    drawMathGeo(cx, cy, state.t);
  }} else if (SIM.archetype === "computer") {{
    drawComputerDiagram(cx, cy, state.t);
  }} else {{
    drawProcessNodesDiagram(cx, cy, state.t);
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
