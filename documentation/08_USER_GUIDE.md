---
doc_id: AI_TUTOR_DOC_08
title: AI Tutor — Student & End-User Guide
category: user_guide
audience: students, parents, end_users, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [user-guide, student, how-to, faq, lessons, simulation, math-solver, voice-tutor, surprise-test, faiss-tutor, v2]
---

# AI Tutor — Student & End-User Guide (v2.0.0)

Welcome to **AI Tutor**, your free bilingual (English & Urdu) self-learning platform! *(For an exhaustive object-by-object reference with 12 screenshots including the Admin Curriculum Panel, see `11_COMPLETE_USER_MANUAL.md`.)*

## 1. Getting Started: Sign Up, Log In, or Guest Mode
1. Open the app (`https://ai-tutor2.streamlit.app`).
2. **Sign Up:** Enter your name, email, and a password (min 8 characters), then log in.
3. **Log In:** Enter your credentials. Your daily study timer begins automatically once logged in.
4. **Reset Password:** Use the `Reset Password` tab, click the link sent to your email, and set your new password directly on the dedicated **Set New Password** page.
5. **Continue as Guest:** Explore published lessons, simulations, graphical demos, the Math Solver, practice quizzes, and **`💬 Tutor (App Help)`** without creating an account.

## 2. Sidebar Controls
- **Language (`EN | اُردو`):** Switch interface between English and Urdu (RTL). *(Urdu, Pakistan Studies, and Islamiat lessons always display in Urdu RTL script.)*
- **Text Size (`A | A+ | A++`):** Scale reading text across 3 comfortable sizes.
- **Theme (`🎨 Theme`):** Pick from `Soft Sage`, `Warm Cream`, `Sky Mist`, or `Lavender Calm`.
- **💬 Tutor (App Help):** Open the built-in **Tutor** documentation chatbot anytime to ask how any feature in the app works!

## 3. Onboarding, Diagnostic & Personalized Learning Plan
1. Complete **Onboarding & Profile** (Age Range, Daily Study Goal, Learning Mode `Student-Led`/`AI-Led`, and multi-subject checkboxes).
2. Complete **Diagnostic Assessment** (age-adaptive questions across all selected subjects). Submitting takes you automatically to **Personalized Learning Plan**.
3. Click **Approve Plan** (locks once approved) or **Regenerate Plan** (archives prior plan with stop date, subject to Admin rate limits).

## 4. Subjects & Lessons
1. Choose **1. Select Subject → 2. Select Chapter → 3. Select Topic**.
2. Read **Learning Objectives**, **Explanation**, and **Worked Examples**, and use **Practice & Quiz**, **Ask AI Tutor**, **Bookmark**, and **Prev / Next**.
3. **📊 Interactive Graphical Demonstration:** Appears above the Simulation Studio on quantitative & scientific topics (Fractions, Percentages, Multiplication, Place Value, Geometry, Algebra, Statistics/Spreadsheets, Physics Motion/Energy, Chemistry pH, States of Matter, Photosynthesis).
4. **🎞️ Educational Simulation Studio:** Watch 6-scene animated demonstrations in **2D / 2.5D / 3D** across **5 styles** (`Process and Flow Sim`, `Worked Example Walkthrough`, `Concept Cards`, `Interactive Visual Lab`, `Story & Check-In Sim`) in **English or Urdu** with glowing active flow arrows, natural voice narration, subtitles, **Fullscreen**, **Export WebM**, and **Download Offline Simulation (HTML)**.
5. **🧮 Mathematics Question Solver (Mathematics only):** Click **`🧮 Mathematics Question Solver`** under Subject to jump to the bottom solver. Use **Manual** (12-symbol keypad + 8 Quick Examples), **Upload (PDF/Image)**, or **Scan Camera** to get verified answers (`✓`), step-by-step solutions, and live Plotly simulations.

## 5. Curriculum AI Tutor (`🤖 AI Tutor`) vs. App Help Chatbot (`💬 Tutor`)
- **`🤖 AI Tutor` (Study Tutor):** Helps you understand school lessons. Select **Subject → Topic**, or select **`❓ Subject/topic not clear`** to ask open questions without out-of-context warnings. Supports **English & Urdu voice input (STT)** and **Read Replies Aloud (TTS)**.
- **`💬 Tutor (App Help)` (FAISS App Guide):** Powered by FAISS search over the full `documentation/` folder. Ask **"Tutor"** how to use any button, simulation, bookmark, timer, Math Solver, or Admin Panel feature—complete with clickable quick questions and **`📚 Sources Retrieved via FAISS`**.

## 6. Daily Study Timer, AI Surprise Tests, Knowledge Map & Mentor
- **Daily Study Timer:** Accumulates across logins for today; turns **green/white** at 90–99% and **light-red blinking** at 100%+ (`Daily Goal Reached!`).
- **AI Surprise Test:** Prompts at ≥80% of daily goal (Quiz, Written, or Reading Test based on today's study). Missing 3 consecutive tests shows a persistent warning; missing a 4th launches a mandatory test until attempted.
- **Knowledge & Skills Map & AI Learning Mentor:** Track chapter-by-chapter mastery and receive evidence-based coaching.
