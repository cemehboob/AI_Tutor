---
doc_id: AI_TUTOR_DOC_01
title: AI Tutor — Product Requirements Document (PRD)
category: product
audience: product_managers, stakeholders, engineers, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [prd, product, requirements, features, personas, bilingual, zero-cost, faiss, v2]
---

# AI Tutor — Product Requirements Document (PRD) (v2.0.0)

## 1. Product Vision & Mission
**AI Tutor** is a free, bilingual (English & Urdu) self-learning web platform designed for out-of-school and underserved learners in Pakistan. It delivers mastery-based foundational education across 11 core subjects at **zero recurring AI cost**, combining deterministic pedagogy, interactive visual simulations, live graphical demonstrations, an independently verified Mathematics Question Solver, bilingual voice tutoring, an in-app FAISS documentation assistant (**"Tutor"**), and comprehensive administrative governance.

## 2. Target Personas
1. **Self-Learner (Student):** Ages 6–25+, studying independently in English or Urdu (including RTL script), potentially on low-bandwidth devices. Needs guided plans, visual explanations, voice input/output, bookmarks, and self-paced quizzes.
2. **Guest Explorer:** Unauthenticated visitor previewing published lessons, simulations, graphical demos, Math Solver, practice quizzes, and the **Tutor (App Help)** chatbot before creating an account.
3. **Platform & Curriculum Administrator (Admin):** Manages registered learners, per-user AI request/token limits, AI provider configs with live connection tests, Diagnostic & Plan Regeneration rate limits, nightly `00:00 UTC` automated quiz generation, approval queues, and application/curriculum audit logs.

## 3. Core Product Principles
- **Bilingual & Script-Aware RTL:** Full `EN | اُردو` toggle. **Urdu**, **Pakistan Studies**, and **Islamiat** always render in Urdu right-to-left (RTL) script; the remaining 8 subjects render in English (or Urdu when Urdu UI is active).
- **Zero-Cost First (`allow_paid_fallback = False`):** Lessons, deterministic quizzes, mastery calculations, Math Question Solver, Graphical Demonstrations, HTML5 Simulations, and FAISS Documentation Search work even when free AI quotas are exhausted.
- **Evidence-Based Mastery:** All mastery statuses, knowledge maps, and mentor coaching derive strictly from recorded learner evidence.
- **Accessibility & Comfort:** 3-level display font scaling (`A`, `A+`, `A++`), 4 soft themes (`Soft Sage`, `Warm Cream`, `Sky Mist`, `Lavender Calm`), English/Urdu voice STT & TTS, and downloadable offline HTML simulations.

## 4. Curriculum Scope
**11 published subjects**, **44 chapters**, **220 progressive bilingual topics**, **422 validated questions**, and **220 pre-generated simulation blueprints**:
`math`, `english`, `urdu` (RTL), `physics`, `biology`, `general_science`, `chemistry`, `social_studies`, `pakistan_studies` (RTL), `islamiat` (RTL), and `computer_fundamentals`.

## 5. Complete Functional Requirements (v2.0.0 As-Built)

### 5.1 Authentication, Guest Mode & Password Reset
- Email/password Sign Up (always `student` role), Log In, Log Out, and Continue as Guest.
- PKCE Password Reset via Supabase email link (`?code=` / `?token_hash=`) routing directly to a dedicated **Set New Password** view, with auth event logging to `app_audit_logs`.

### 5.2 Onboarding & Learner Profile
- Age range (for age-adaptive diagnostics & surprise tests), preferred language, daily study goal (minutes), learning mode (`Student-Led` ↔ `AI-Led`), goals/challenges, and single-click multi-subject checkbox grid.

### 5.3 Age-Adaptive Diagnostic & Personalized Learning Plan
- Varied, age-appropriate diagnostic questions covering **every** selected subject.
- Submitting automatically routes to Tab 2 (**Personalized Learning Plan**).
- Approving a plan locks the Approve button; retaking a diagnostic or regenerating a plan archives prior active/approved plans with a stop date and rationale note.
- Separate Admin-configurable rolling rate limits for Diagnostic Retakes and Plan Regenerations.

### 5.4 Subjects & Lessons
- Cascading searchable dropdowns: **1. Subject → 2. Chapter → 3. Topic** (filtered by chapter), plus Quick Bookmarks bar, Objectives, Explanation, Worked Examples, Action Bar (`Practice & Quiz`, `Ask AI Tutor`, `Bookmark`, `Prev`, `Next`).
- **Interactive Graphical Demonstration:** Live Plotly sliders above the Simulation Studio on 11 applicable quantitative/scientific domains (Fractions, Percentages, Multiplication, Place Value, Geometry, Algebra, Statistics/Spreadsheets, Physics Motion/Energy, Chemistry pH, States of Matter, Photosynthesis).
- **Educational Simulation Studio:** Driven by `SimulationGeneratorProcess` using **(Subject, Chapter, Topic)** with auto-generation for new topics; `2D`/`2.5D`/`3D` modes; 5 distinct styles (`Process and Flow Sim`, `Worked Example Walkthrough`, `Concept Cards`, `Interactive Visual Lab`, `Story & Check-In Sim`); 23+ illustrated topic diagrams with step-synchronized glowing active flow arrows and dimmed inactive gray lines; cached free gTTS English/Urdu narration + browser fallback; synchronized subtitles; 3 voice personas; Fullscreen; WebM export; Saved Simulations pills; Download Offline Simulation (HTML).
- **Mathematics Question Solver & Interactive Simulation (Math-only):** Quick-jump button under Subject when Mathematics is selected; Manual (12-symbol keypad + 8 quick examples), PDF/Image Upload, and Camera Scan (free Gemini Vision with 404 auto-upgrade + Groq Vision fallback); deterministic plug-back verified solver + live Plotly simulations.

### 5.5 Practice, Quizzes & Exact Bookmarks
- Deterministic objective grading (`MCQ`, `True/False`, `Fill-in-Blank`) + schema-validated advisory subjective AI feedback.
- Exact lesson and mid-quiz bookmarking (question number + saved draft answers) with one-click **Continue Here**.

### 5.6 Curriculum AI Tutor (Voice + Bounded RAG + Open-Context Mode)
- Cascading **Subject → Topic** selector with **`❓ Subject/topic not clear`** in both dropdowns.
- Specific lesson mode enforces Out-of-Context detection → learner confirmation → explicit announcement. **`Subject/topic not clear`** mode (`open_context=True`) answers directly without flagging out of context.
- Bilingual voice input (Groq Whisper STT → Gemini audio fallback) and gTTS spoken replies.

### 5.7 In-App "Tutor" Documentation Help Chatbot (New in v2.0.0)
- Accessible to **Welcome, Guest, Student, and Admin** users via **`💬 Tutor (App Help)`** in the sidebar.
- Indexes all files in `documentation/` via **`faiss-cpu` (`IndexFlatIP`)** and pure-NumPy LSA embeddings.
- Answers how-to and administration questions in English or Urdu strictly grounded in retrieved documentation, displays expandable **`📚 Sources Retrieved via FAISS`** with similarity scores, provides 4 bilingual starter questions, and works offline via direct FAISS chunk synthesis when AI quotas are exhausted.

### 5.8 Accumulated Study Timer & AI Surprise Test
- Login-gated daily timer accumulating across same-day sessions (`learning_sessions`): normal (<90%), green/white (90–99%), light-red blinking black text (≥100%, `Daily Goal Reached!`).
- AI Surprise Test (`Auto`, `Quiz`, `Written Test`, `Reading Test`) tailored to today's studied topics & age; prompts at ≥80% (distinct "20% left" vs. "daily study session time is completed" messages); 3-consecutive-miss warning; 4th-miss mandatory auto-launch; Plotly improvement graph.

### 5.9 Knowledge & Skills Map, AI Learning Mentor & Admin Curriculum Panel
- 4-row × 5-topic chapter-grouped Knowledge Map with legend & chapter filter; evidence-based AI Learning Mentor.
- 5-tab **Admin Curriculum Panel**: (1) Users, Activities & Per-User Token Controls, (2) Nightly `00:00 UTC` Quiz Job & Per-Subject Approval Rules, (3) Deduplicated Quiz Approval Queue (full options/answers/explanations) & Topic Editor, (4) AI Models (`🧪 Test Model Connection`) & Diagnostic/Regeneration Limits, (5) Application & Curriculum Audit Logs.
