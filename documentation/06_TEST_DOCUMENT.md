---
doc_id: AI_TUTOR_DOC_06
title: AI Tutor — Test Strategy & Automated Test Specification
category: testing
audience: qa, developers, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [testing, pytest, qa, unit-tests, integration-tests, faiss, regression, v2]
---

# AI Tutor — Test Strategy & Automated Test Specification (v2.0.0)

## 1. Test Execution & Verified Baseline
All automated tests run **100% offline** using temporary SQLite databases (`tmp_path`), in-memory FAISS indexes, and mocked HTTP/AI adapters:
```bash
.venv/bin/pytest -v -q
```
**Verified v2.0.0 Baseline:** **49 tests passing** across **15 test modules** (`0 failed`, ~1.8s execution time).

## 2. Automated Test Suite Inventory (`tests/` — 15 Modules, 49 Tests)

| # | Test File | Tests | Scope & Key Assertions |
|---|-----------|-------|------------------------|
| 1 | `tests/test_admin_controls_and_nightly_jobs.py` | 2 | Per-user AI quotas, nightly 00:00 quiz generation, deduplication, approval queue publish/reject, audit logs. |
| 2 | `tests/test_age_adaptive_diagnostic.py` | 3 | Age-group adaptive question selection, full multi-subject diagnostic coverage (>3 subjects), distinct questions per learner. |
| 3 | `tests/test_ai_providers_and_rag.py` | 7 | Groq→Gemini free-only fallback, strict rejection of `allow_paid_fallback=True`, quota exhaustion fallback, secret redaction, `<CURRICULUM_CONTEXT>` isolation, Out-of-Context warning→confirmation→announcement, `open_context=True` (`Subject/topic not clear`), Groq OpenAI `responses.create` API contract. |
| 4 | `tests/test_assessments_and_mastery.py` | 3 | Objective MCQ/TF/Fill-Blank grading, Pydantic advisory feedback validation, evidence-based mastery updates. |
| 5 | `tests/test_auth_and_isolation.py` | 3 | Sign-up/login/reset password, cross-user privacy isolation (`AuthorizationError`), non-admin RBAC denial. |
| 6 | `tests/test_curriculum.py` | 4 | JSON schema validation (11 subjects, 220 topics, 422 questions), Urdu RTL script helpers. |
| 7 | `tests/test_diagnostic_policy_and_plan_supersede.py` | 3 | Stop-date archiving of approved/active plans on diagnostic retake, separate Admin limits for diagnostic retakes and plan regenerations. |
| 8 | `tests/test_doc_rag_chatbot.py` | 2 | **FAISS `IndexFlatIP` (`index_backend == "faiss"`)** indexing of all `documentation/*.md` files, accurate retrieval for Student & Admin queries, AI-grounded answering (`<DOCUMENTATION_CONTEXT>`), and offline FAISS direct-answer fallback. |
| 9 | `tests/test_learning_plans_and_modes.py` | 2 | Multi-subject plan generation, Approve button lock, Student-Led ↔ AI-Led switching without history loss. |
| 10 | `tests/test_math_solver.py` | 4 | All 8 quick examples, verified plug-back checks across all solver categories, invalid input handling, deprecated Gemini 404 auto-upgrade + Groq Vision fallback. |
| 11 | `tests/test_simulation_service.py` | 4 | 6 bilingual scenes across all 5 styles (EN & UR RTL), 11-subject archetype mappings, `SimulationGeneratorProcess` whole-word `(subject, chapter, topic)` resolution & auto-generation for new topics, `Interactive Graphical Demonstration` applicability gating. |
| 12 | `tests/test_streamlit_ui.py` | 2 | Streamlit AppTest smoke rendering of Welcome/Guest screens without exceptions. |
| 13 | `tests/test_supabase_repository.py` | 2 | `SupabaseRepository` auth session handling, PKCE password reset, PostgREST query contracts. |
| 14 | `tests/test_surprise_test.py` | 4 | Today-prioritized Surprise Tests (`quiz`, `written`, `reading`), consecutive miss counting, 3-miss warning & 4th-miss mandatory escalation, improvement history. |
| 15 | `tests/test_voice_service.py` | 4 | Groq Whisper STT, Gemini audio fallback, `clean_text_for_tts`, and gTTS English/Urdu synthesis. |

## 3. Pre-Release Verification Commands
```bash
.venv/bin/pytest -v -q
.venv/bin/python curriculum/validator.py
```
Both must exit `0` (`49 passed` and `valid=True | subjects=11 | topics=220 | questions=422`) with no `.env` or `.db` files staged in `git status`.
