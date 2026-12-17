---
doc_id: AI_TUTOR_DOC_06
title: AI Tutor — Test Strategy & Automated Test Specification
category: testing
audience: qa, developers, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [testing, pytest, qa, unit-tests, integration-tests, regression]
---

# AI Tutor — Test Strategy & Automated Test Specification

## 1. Test Strategy Overview
AI Tutor uses **pytest** with isolated temporary SQLite databases (`tmp_path`) and deterministic HTTP/AI adapter mocks so the entire test suite runs **100% offline in under 2 seconds** with zero external API cost or flaky network calls.

### Execution Command
```bash
.venv/bin/pytest -v -q
```
**Current Verified Baseline:** **47 tests passing** across **14 test modules** (`0 failed`).

## 2. Automated Test Suite Inventory (`tests/`)

| # | Test File | Tests | Scope & Key Assertions |
|---|-----------|-------|------------------------|
| 1 | `tests/test_admin_controls_and_nightly_jobs.py` | 2 | Per-user AI quota overrides, nightly 00:00 quiz generation, deduplication, approval queue publish/reject, audit logs. |
| 2 | `tests/test_age_adaptive_diagnostic.py` | 3 | Age-group adaptive question selection, multi-subject diagnostic coverage across >3 selected subjects, distinct questions per learner. |
| 3 | `tests/test_ai_providers_and_rag.py` | 7 | Groq→Gemini free-only fallback, strict rejection of `allow_paid_fallback=True`, quota exhaustion curriculum fallback, secret redaction, `<CURRICULUM_CONTEXT>` isolation, Out-of-Context warning→confirmation→announcement flow, `open_context=True` (`Subject/topic not clear`), Groq OpenAI `responses.create` API contract. |
| 4 | `tests/test_assessments_and_mastery.py` | 3 | Objective MCQ/TF/Fill-Blank grading, Pydantic advisory feedback schema validation, evidence-based mastery progression. |
| 5 | `tests/test_auth_and_isolation.py` | 3 | Sign-up/login/reset password, cross-user conversation/profile isolation (`AuthorizationError`), non-admin RBAC denial. |
| 6 | `tests/test_curriculum.py` | 4 | JSON schema validation across all 11 subjects, 220 topics, 422 questions, Urdu RTL script subject helpers. |
| 7 | `tests/test_diagnostic_policy_and_plan_supersede.py` | 3 | Archiving approved/active plans with stop dates on diagnostic retake, separate Admin rate limits for diagnostic retakes and plan regenerations. |
| 8 | `tests/test_learning_plans_and_modes.py` | 2 | Multi-subject plan generation, plan approval locking, Student-Led ↔ AI-Led mode switching without history loss. |
| 9 | `tests/test_math_solver.py` | 4 | All 8 quick examples, verified answers & plug-back checks across all solver categories, invalid input handling, deprecated Gemini 404 auto-upgrade + Groq Vision fallback. |
| 10 | `tests/test_simulation_service.py` | 4 | 6 bilingual scenes across all 5 styles (EN & UR RTL), visual archetype mappings across all 11 subjects, `SimulationGeneratorProcess` whole-word `(subject, chapter, topic)` resolution & auto-generation for new topics, `Interactive Graphical Demonstration` applicability gating. |
| 11 | `tests/test_streamlit_ui.py` | 2 | Streamlit AppTest smoke rendering of Welcome/Guest views without runtime exceptions. |
| 12 | `tests/test_supabase_repository.py` | 2 | `SupabaseRepository` auth session handling, PKCE password reset, and PostgREST query contract. |
| 13 | `tests/test_surprise_test.py` | 4 | Today-prioritized Surprise Test generation (`quiz`, `written`, `reading`), consecutive miss counting, 3-miss warning & 4th-miss mandatory escalation, grading & improvement history. |
| 14 | `tests/test_voice_service.py` | 4 | Groq Whisper STT, Gemini audio fallback, `clean_text_for_tts`, and gTTS English/Urdu synthesis. |

## 3. Curriculum & Seed Validation Check
In addition to pytest, run the curriculum validator before every release:
```bash
.venv/bin/python curriculum/validator.py
```
Verifies:
- All 11 subjects present in `subjects_catalog.json` and individual seed files.
- All 220 topics have valid bilingual `title_en`/`title_ur`, `explanation_en`/`explanation_ur`, `objectives`, and `examples`.
- All 422 questions pass JSON Schema validation with valid answer keys.

## 4. Regression Testing Checklist (Pre-Push)
1. `.venv/bin/pytest -v -q` passes 100% (all 47+ tests).
2. `.venv/bin/python curriculum/validator.py` prints `valid=True`.
3. No `.env`, API keys, or `.db` files staged in `git status`.
4. All new `st.plotly_chart(...)` calls have unique explicit `key=` arguments.
