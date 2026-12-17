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

    # Biology cell topic -> cell diagram; Photosynthesis topic -> photosynthesis diagram!
    bio_topics = curr.list_all_topics(subject_id="biology")
    cell_topic = next((t for t in bio_topics if "cell" in t["title_en"].lower()), bio_topics[0])
    assert detect_visual_archetype("biology", cell_topic) == "cell"
    assert recommend_style_for_topic("biology", cell_topic) == "process_flow"
    photo_topic = next((t for t in bio_topics if "photosynthesis" in t["title_en"].lower()), bio_topics[1])
    assert detect_visual_archetype("biology", photo_topic) == "photosynthesis"

    # General Science -> States of Matter & Water Cycle
    gs_topics = curr.list_all_topics(subject_id="general_science")
    matter_topic = next(t for t in gs_topics if "states of matter" in t["title_en"].lower())
    assert detect_visual_archetype("general_science", matter_topic) == "states_of_matter"
    water_topic = next(t for t in gs_topics if "water cycle" in t["title_en"].lower())
    assert detect_visual_archetype("general_science", water_topic) == "water_cycle"

    # Chemistry -> pH scale for Acids/Bases, Atom for Elements/Atom
    chem_topics = curr.list_all_topics(subject_id="chemistry")
    ph_topic = next(t for t in chem_topics if "acid" in t["title_en"].lower())
    assert detect_visual_archetype("chemistry", ph_topic) == "chemistry_ph"

    # Math -> Place Value & Fractions
    math_topics = curr.list_all_topics(subject_id="math")
    pv_topic = next(t for t in math_topics if "place value" in t["title_en"].lower())
    assert detect_visual_archetype("math", pv_topic) == "math_place_value"
    frac_topic = next((t for t in math_topics if "fraction" in t["title_en"].lower()), math_topics[0])
    assert detect_visual_archetype("math", frac_topic) == "math_bars"
    assert recommend_style_for_topic("math", frac_topic) == "worked_example"

    # Physics -> Force/Motion
    phys_topics = curr.list_all_topics(subject_id="physics")
    assert detect_visual_archetype("physics", phys_topics[0]) == "physics_motion"

    # Computer Fundamentals -> computer & safety
    comp_topics = curr.list_all_topics(subject_id="computer_fundamentals")
    assert detect_visual_archetype("computer_fundamentals", comp_topics[0]) == "computer"
    safe_topic = next(t for t in comp_topics if "password" in t["title_en"].lower())
    assert detect_visual_archetype("computer_fundamentals", safe_topic) == "computer_safety"

    # Islamiat & Pakistan Studies & Urdu
    isl_topics = curr.list_all_topics(subject_id="islamiat")
    assert detect_visual_archetype("islamiat", isl_topics[0]) == "islamic_pillars"
    pak_topics = curr.list_all_topics(subject_id="pakistan_studies")
    assert detect_visual_archetype("pakistan_studies", pak_topics[0]) == "map_compass"
    urdu_topics = curr.list_all_topics(subject_id="urdu")
    assert detect_visual_archetype("urdu", urdu_topics[0]) == "language"
    assert recommend_style_for_topic("urdu", urdu_topics[0]) == "concept_cards"


def test_simulation_generator_process_uses_subject_chapter_topic_and_auto_generates_new_topics(tmp_path):
    from services.simulation_generator import SimulationGeneratorProcess

    curr = CurriculumService()
    gen = SimulationGeneratorProcess(registry_path=tmp_path / "sim_registry.json")

    # Whole-word matching fixes: Digestive & Respiratory must NOT map to photosynthesis!
    bio_subj = curr.get_subject("biology")
    bio_topics = {t["id"]: t for t in curr.list_all_topics(subject_id="biology")}
    assert gen.resolve_visual_archetype(bio_subj, None, bio_topics["bio_digestive"]) == "human_digestive"
    assert gen.resolve_visual_archetype(bio_subj, None, bio_topics["bio_respiratory"]) == "human_respiratory"
    assert gen.resolve_visual_archetype(bio_subj, None, bio_topics["bio_circulatory"]) == "human_circulatory"

    # Computer Fundamentals -> Intro to Spreadsheets & Tables
    comp_subj = curr.get_subject("computer_fundamentals")
    comp_topics = curr.list_all_topics(subject_id="computer_fundamentals")
    sheet_topic = next(t for t in comp_topics if "spreadsheet" in t["title_en"].lower())
    assert gen.resolve_visual_archetype(comp_subj, None, sheet_topic) == "spreadsheet_table"

    # Brand-new topic added to the system automatically gets a blueprint persisted in the registry!
    new_chapter = {"id": "ch_new_human", "title_en": "Chapter 5: Human Body Systems", "title_ur": "انسانی جسم"}
    new_topic = {
        "id": "bio_new_stomach",
        "subject_id": "biology",
        "chapter_id": "ch_new_human",
        "title_en": "How the Stomach Digests Food",
        "title_ur": "معدہ خوراک کیسے ہضم کرتا ہے",
        "explanation_en": "The stomach uses digestive juices to break down food.",
        "curriculum_version": 1,
    }
    bp = gen.ensure_topic_simulation(bio_subj, new_chapter, new_topic, persist=True)
    assert bp["visual_archetype"] == "human_digestive"
    assert bp["chapter_id"] == "ch_new_human"
    assert bp["subject_id"] == "biology"
    assert (tmp_path / "sim_registry.json").exists()


def test_interactive_graphical_demo_only_shows_where_applicable():
    from components.interactive_graph_demo import get_graphical_demo_type

    curr = CurriculumService()
    math_topics = {t["id"]: t for t in curr.list_all_topics(subject_id="math")}
    assert get_graphical_demo_type("math", math_topics["math_frac"]) == "fractions"
    assert get_graphical_demo_type("math", math_topics["math_pct"]) == "percentages"
    assert get_graphical_demo_type("math", math_topics["math_mult"]) == "multiplication"

    # Non-quantitative topics should return None so no irrelevant graph is shown
    urdu_topics = curr.list_all_topics(subject_id="urdu")
    assert get_graphical_demo_type("urdu", urdu_topics[0]) is None
    isl_topics = curr.list_all_topics(subject_id="islamiat")
    assert get_graphical_demo_type("islamiat", isl_topics[0]) is None
