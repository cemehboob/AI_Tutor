---
doc_id: AI_TUTOR_DOC_01
title: AI Tutor — Product Requirements Document (PRD)
category: product
audience: product_managers, stakeholders, engineers, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [prd, product, requirements, features, personas, bilingual, zero-cost]
---

# AI Tutor — Product Requirements Document (PRD)

## 1. Product Vision & Mission
**AI Tutor** is a free, bilingual (English & Urdu) self-learning web platform designed primarily for out-of-school and underserved learners in Pakistan. Its core mission is to deliver structured, mastery-based foundational education across 11 core school subjects at **zero recurring AI cost**, while combining deterministic pedagogy with free-tier AI tutoring, interactive visual simulations, voice accessibility, and full administrative governance.

## 2. Target User Personas
1. **Self-Learner (Student):** Age 6–25+, learning independently in English or Urdu (including RTL script), potentially on low-bandwidth connections or shared devices. Needs guided plans, visual explanations, voice input/output, and self-paced quizzes.
2. **Guest Explorer:** Unauthenticated visitor who wants to preview published lessons, interactive simulations, graphical demonstrations, math solver, and practice quizzes before creating an account.
3. **Curriculum & Platform Administrator (Admin):** Educator or platform operator who manages student accounts, AI token/request quotas, AI provider models, diagnostic & plan-regeneration rate limits, nightly automated quiz generation, content approval queues, and audit logs.

## 3. Core Product Principles
- **Bilingual & Script-Aware RTL:** Full English (`EN`) and Urdu (`اردو`) UI toggle. Subjects **Urdu**, **Pakistan Studies**, and **Islamiat** always render in Urdu right-to-left (RTL) script; the remaining 8 subjects render in English (or Urdu when Urdu UI mode is selected).
- **Zero-Cost First (`allow_paid_fallback = False`):** All lessons, deterministic quizzes, mastery calculations, math solver, graphical demonstrations, and HTML5 simulations work even when free AI quotas are exhausted.
- **Evidence-Based Mastery:** Every mastery badge, knowledge map status, and mentor recommendation is computed strictly from recorded learner work—never fabricated.
- **Accessibility & Visual Comfort:** 3-level display font scaling (`A`, `A+`, `A++`), soft eye-friendly color themes (`Soft Sage`, `Warm Cream`, `Sky Mist`, `Lavender Calm`), English/Urdu voice input (STT), and Text-to-Speech (TTS).

## 4. Curriculum Scope
The platform ships with **11 published subjects**, **44 chapters** (4 chapters per subject), **220 progressive bilingual topics** (20 per subject), and **422 validated questions**:
1. Foundational Mathematics (`math`)
2. English (`english`)
3. Urdu (`urdu` — RTL)
4. Physics (`physics`)
5. Biology (`biology`)
6. General Science (`general_science`)
7. Chemistry (`chemistry`)
8. Social Studies (`social_studies`)
9. Pakistan Studies (`pakistan_studies` — RTL)
10. Islamiat (`islamiat` — RTL)
11. Computer Fundamentals (`computer_fundamentals`)

## 5. Complete Functional Requirements (As-Built)

### 5.1 Authentication, Guest Mode & Password Reset
- Email/password Sign Up, Log In, Log Out, and Continue as Guest.
- Password reset via Supabase Auth email link (`?code=` / `?token_hash=`) routing directly to a dedicated **Set New Password** view, with auth error logging to `app_audit_logs`.
- Role isolation: standard sign-ups always receive `student` role; `admin` role can only be provisioned via trusted DB/CLI paths.

### 5.2 Onboarding & Learner Profile
- Collects learner age range (for age-adaptive diagnostics), preferred language, daily study goal (minutes), learning mode (`Student-Led` or `AI-Led`), learning goals, challenges, and multi-subject selection via a single-click checkbox grid.

### 5.3 Age-Adaptive Diagnostic Assessment & Personalized Learning Plan
- Generates varied, age-appropriate diagnostic questions across **every** subject selected by the learner.
- Upon submission, automatically routes to the **Personalized Learning Plan** tab showing a full multi-subject plan.
- **Plan Approval & Regeneration:** Approving a plan disables the Approve button. Retaking a diagnostic or regenerating a plan archives active/approved old plans with a stop date and rationale note.
- **Admin Rate Limits:** Separate Admin-configurable limits (count per day / week / 15 days / month) for (a) Diagnostic retakes and (b) Plan regenerations.

### 5.4 Subjects & Lessons
- Cascading searchable dropdowns: **1. Select Subject → 2. Select Chapter → 3. Select Topic** (filtered by chapter).
- Full-width bilingual lesson view with Learning Objectives, Explanation, Worked Examples, Practice & Quiz button, Ask AI Tutor button, Bookmark toggle, and Prev/Next topic navigation.
- **Interactive Graphical Demonstration:** Automatically displayed above the Simulation Studio on quantitative/scientific topics (Fractions, Percentages, Multiplication, Place Value, Geometry, Algebra, Statistics/Spreadsheets, Physics Motion/Energy, Chemistry pH, States of Matter, Photosynthesis).
- **Educational Simulation Studio:**
  - Driven by `SimulationGeneratorProcess` using **Subject + Chapter + Topic** (auto-generates simulations for newly added topics).
  - Visual Modes: `2D`, `2.5D`, `3D`.
  - 5 Distinct Simulation Styles: `Process and Flow Sim`, `Worked Example Walkthrough`, `Concept Cards`, `Interactive Visual Lab`, `Story & Check-In Sim`.
  - Step-synchronized glowing flow arrows (active flow glows & animates; inactive paths dim to gray).
  - Bilingual English & Urdu narration (cached free gTTS MP3 + browser TTS fallback), synchronized subtitles, 3 voice personas, Fullscreen mode, WebM video export, Saved Simulations history pills, and Download Offline Simulation (HTML).
- **Mathematics Question Solver & Interactive Simulation (Math-only):**
  - Quick-jump button **`Mathematics Question Solver`** under Subject when Mathematics is selected, smoothly scrolling to the solver frame at the bottom.
  - 3 input modes: Manual (with 12-symbol math keypad & 8 quick examples), Upload Question (PDF/Image), and Scan Question Using Camera.
  - Deterministic, independently validated solver (linear equations, quadratic equations, graphs, percentages, geometry, fractions, trigonometry, BODMAS arithmetic) with plug-back verification (`✓`), step-by-step solutions, and live Plotly interactive simulations.

### 5.5 Practice, Quizzes & Bookmarks
- Deterministic objective grading (`MCQ`, `True/False`, `Fill-in-Blank`) plus advisory AI feedback for open-ended questions.
- Exact bookmarking: bookmarking a lesson or a paused quiz saves the exact lesson or question number + draft answers and allows one-click **"Continue Here"** resumption.

### 5.6 AI Tutor (Bounded RAG + Voice + Out-of-Context Control)
- Cascading **Select Subject → Select Topic** context selector, plus **`Subject/topic not clear`** option in both dropdowns.
- Bounded curriculum RAG grounded strictly in published lessons.
- **Out-of-Context Guardrail:** When a specific lesson is selected and the learner asks an unrelated question, AI Tutor warns that the question is out of context and asks confirmation before answering with an explicit announcement. When **`Subject/topic not clear`** is selected, AI Tutor answers directly without flagging out of context.
- **Bilingual Voice:** English/Urdu microphone recording (Groq Whisper STT → Gemini audio fallback) and gTTS spoken replies (`Read Replies Aloud`).

### 5.7 Accumulated Study Timer & AI Surprise Test
- **Login-Gated Daily Study Timer:** Starts only after login, accumulates study time across multiple sessions in the same day via `learning_sessions`.
  - Normal (< 90%): neutral styling.
  - Approaching (90–99%): green background, white text.
  - Completed (≥ 100%): light-red background, blinking black text (`Daily Goal Reached!`).
- **AI Surprise Test:**
  - Supports `Auto`, `Quiz`, `Written Test`, and `Reading Test` prioritized by today's studied topics, subject, and age.
  - Prompts at ≥ 80% of daily goal (with distinct messaging for "20% left" vs. "daily study session time is completed").
  - **3-Miss Escalation:** Missing 3 consecutive surprise tests displays a persistent top warning; missing a 4th automatically launches a mandatory Surprise Test until attempted.
  - Displays a Plotly score & improvement trend graph.

### 5.8 Progress, Knowledge Map & AI Learning Mentor
- 4-row × 5-topic chapter-grouped **Knowledge & Skills Map** with legend (`Not Started`, `Current`, `Developing`, `Needs Revision`, `Mastered`), chapter filter, and accessible list.
- **AI Learning Mentor:** Evidence-based study coach providing personalized next-step recommendations grounded in actual mastery and history.

### 5.9 Admin Panel & Automated Nightly Quiz Generation
- 5-tab Admin interface:
  1. **Users, Activities & Token Control:** User overview, recent activities, per-user daily AI request & token overrides.
  2. **Nightly 00:00 Quiz Job & Subject Policies:** Automatic vs. Manual toggle, per-subject Auto-Publish vs. Admin-Approval-Required policy, manual trigger button.
  3. **Quiz Approval Queue & Curriculum Editor:** Deduplicated pending quiz/practice batches displaying full options, correct answers, and explanations before Approve & Publish or Reject; topic editor.
  4. **AI Models & Policy Limits:** Provider priority/model config, live **`Test Model Connection`** button, separate Diagnostic & Plan Regeneration rate-limit controls.
  5. **Application & Curriculum Audit Logs:** Filterable auth, admin, and curriculum change logs.

## 6. Non-Functional Requirements
- **Security:** Strict PostgreSQL Row-Level Security (RLS) on all learner tables; zero cross-user data leakage; prompt-injection isolation; secret redaction.
- **Reliability:** Graceful degradation to offline deterministic curriculum/fallback when AI providers time out or hit free-tier limits.
- **Performance:** Fast startup, cached gTTS simulation audio, lightweight client-side HTML5 Canvas animations.
- **Maintainability:** Modular separation across `pages/`, `components/`, `services/`, `ai_providers/`, `database/`, and `tests/` with 47 automated pytest tests.
