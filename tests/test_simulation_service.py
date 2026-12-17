"""Tests for the Bilingual Educational Simulation Studio service."""

from __future__ import annotations

from services.curriculum_service import CurriculumService
from services.simulation_service import (
    SIMULATION_STYLES,
    build_simulation_html,
    build_simulation_spec,
    detect_visual_archetype,
    recommend_style_for_topic,
)


def test_simulation_generates_six_bilingual_scenes_for_all_styles():
    curr = CurriculumService()
    bio_subj = curr.get_subject("biology")
    bio_topics = curr.list_all_topics(subject_id="biology")
    assert bio_subj and bio_topics
    topic = bio_topics[0]

    for style_key in SIMULATION_STYLES:
        for lang in ("en", "ur"):
            spec = build_simulation_spec(
                topic=topic,
                subject=bio_subj,
                style=style_key,
                visual_mode="2.5D",
                language=lang,
            )
            assert len(spec.scenes) == 6
            assert spec.language == lang
            assert spec.style == style_key
            html_doc = build_simulation_html(spec)
            assert "<!DOCTYPE html>" in html_doc
            assert '<canvas id="simCanvas"></canvas>' in html_doc
            assert "speechSynthesis" in html_doc
            assert "MediaRecorder" in html_doc
            assert "btnFullscreen" in html_doc
            assert "drawProcessFlowStyle" in html_doc
            assert "drawWorkedExampleStyle" in html_doc
            assert "drawConceptCardsStyle" in html_doc
            assert "drawQuickRecallStyle" in html_doc
            assert "drawMathEqualGroupsLab" in html_doc
            assert "audioB64" in html_doc
            if lang == "ur":
                assert 'lang="ur"' in html_doc
                assert "direction: rtl" in html_doc
            else:
                assert 'lang="en"' in html_doc


def test_visual_archetype_and_style_recommendations_match_subjects():
    curr = CurriculumService()

    # Biology cell topic -> cell diagram
    bio_topics = curr.list_all_topics(subject_id="biology")
    cell_topic = next((t for t in bio_topics if "cell" in t["title_en"].lower()), bio_topics[0])
    assert detect_visual_archetype("biology", cell_topic) == "cell"
    assert recommend_style_for_topic("biology", cell_topic) == "process_flow"

    # Math -> worked_example recommended
    math_topics = curr.list_all_topics(subject_id="math")
    frac_topic = next((t for t in math_topics if "fraction" in t["title_en"].lower()), math_topics[0])
    assert detect_visual_archetype("math", frac_topic) == "math_bars"
    assert recommend_style_for_topic("math", frac_topic) == "worked_example"

    # Chemistry -> chemistry atom/molecule diagram
    chem_topics = curr.list_all_topics(subject_id="chemistry")
    assert detect_visual_archetype("chemistry", chem_topics[0]) == "chemistry"

    # Computer Fundamentals -> computer data flow diagram
    comp_topics = curr.list_all_topics(subject_id="computer_fundamentals")
    assert detect_visual_archetype("computer_fundamentals", comp_topics[0]) == "computer"

    # Urdu -> concept_cards recommended & language archetype
    urdu_topics = curr.list_all_topics(subject_id="urdu")
    assert detect_visual_archetype("urdu", urdu_topics[0]) == "language"
    assert recommend_style_for_topic("urdu", urdu_topics[0]) == "concept_cards"
