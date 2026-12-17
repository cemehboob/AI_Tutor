---
doc_id: AI_TUTOR_DOC_07
title: AI Tutor — User Acceptance Testing (UAT) Document
category: uat
audience: qa, product_managers, stakeholders, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [uat, acceptance-testing, test-cases, sign-off, end-to-end]
---

# AI Tutor — User Acceptance Testing (UAT) Document

## 1. UAT Scope & Environment
- **Target URL:** `https://ai-tutor2.streamlit.app` (or local `http://localhost:8501`)
- **Database:** Supabase (with migrations `001`–`004` applied)
- **Browsers:** Chrome / Edge / Safari (desktop & tablet), with microphone & camera permissions for voice/scan UAT cases.

## 2. End-to-End UAT Test Cases

| UAT ID | Feature Area | Precondition | Test Steps | Expected Result | Status |
|--------|--------------|--------------|------------|-----------------|--------|
| **UAT-01** | Sign Up, Login & Timer Gate | Logged out | 1. Verify no study timer runs on Welcome page. 2. Sign up as a new student & log in. | Timer does NOT appear before login. After login, account is created ("Account created successfully!"), timer starts accumulating. | ☐ |
| **UAT-02** | Password Reset Flow | Registered user | 1. Click `Reset Password` → enter email. 2. Click email link. 3. Enter new password & submit. | Redirects directly to `Set New Password` screen (not Welcome), updates password, logs in cleanly. | ☐ |
| **UAT-03** | Bilingual UI, Font & Themes | Logged in | 1. Toggle `EN \| اُردو`. 2. Click `A`, `A+`, `A++`. 3. Switch soft themes. | UI flips cleanly EN↔UR RTL; reading font scales without overlapping sidebar; theme palette updates smoothly. | ☐ |
| **UAT-04** | Onboarding & Multi-Subject Diagnostic | New student | 1. Select age range, 15m daily goal, and 5 subjects via checkboxes. 2. Run Diagnostic & submit. | Diagnostic includes age-appropriate questions across all 5 subjects; submitting auto-routes to Personalized Learning Plan tab. | ☐ |
| **UAT-05** | Plan Approval, Retake & Admin Limits | Plan generated | 1. Click **Approve Plan**. 2. Retake diagnostic / click **Regenerate Plan**. 3. Exceed Admin limit. | Approve button disables after approval. Old plan is archived with stop date. Breaching limit displays admin wait message. | ☐ |
| **UAT-06** | Subjects, Cascading Selectors & RTL Script | Logged in | 1. Open `Subjects & Lessons`. 2. Select **Urdu**, **Pakistan Studies**, **Islamiat**. 3. Select **Mathematics**. | Cascading Subject → Chapter → Topic filters cleanly. Urdu/Pak Studies/Islamiat render RTL Urdu script; Math renders English LTR. | ☐ |
| **UAT-07** | Interactive Graphical Demonstration | In `Subjects & Lessons` | 1. Open `Mathematics → Understanding Fractions`. 2. Move Denominator & Numerator sliders. 3. Open `Urdu → Joining Letters`. | Donut pie chart updates live above Simulation Studio on Fractions; hidden cleanly on non-quantitative Urdu grammar lesson. | ☐ |
| **UAT-08** | Educational Simulation Studio | In `Subjects & Lessons` | 1. Open `Biology → Photosynthesis` and `Biology → Human Digestive System`. 2. Test all 5 styles, 2D/2.5D/3D, EN & UR, Play (voice + glowing active arrows + gray inactive arrows), Fullscreen, WebM, Download Offline HTML. | Photosynthesis shows sunflower diagram with step-glowing arrows; Digestive shows Mouth→Esophagus→Stomach→Intestine. All 5 styles are visually distinct. Urdu & English voice narration plays clearly; full player visible with no cutoff. | ☐ |
| **UAT-09** | Mathematics Question Solver | `Mathematics` selected | 1. Click `Mathematics Question Solver` button under Subject. 2. Test Quick Examples (`Solve 2x + 4 = 12`, `Solve x² - 5x + 6 = 0`). 3. Upload handwritten `3/5 + 2/3` image & extract. 4. Switch to `Biology`. | Clicking button scrolls smoothly to solver frame. Verified answers + plug-back checks + interactive Plotly sliders work. Image upload extracts & solves `19/15`. Solver & button hide on non-Math subjects. | ☐ |
| **UAT-10** | Bookmarks (Lesson & Quiz) | Logged in | 1. Bookmark a lesson; bookmark a quiz mid-way on Q#3 with draft answers. 2. Navigate to Dashboard → click **Continue Here**. | Resumes directly at the exact bookmarked lesson or quiz question Q#3 with saved draft answers intact. | ☐ |
| **UAT-11** | AI Tutor (Context, Out-of-Context & Voice) | Logged in | 1. Select `Math → Fractions` and ask about cricket. 2. Confirm "Yes". 3. Switch to `❓ Subject/topic not clear` and ask any question. 4. Record voice in English & Urdu. | Step 1 warns out-of-context; Step 2 announces & answers; Step 3 answers directly without out-of-context warning; Voice STT & TTS work in EN & UR. | ☐ |
| **UAT-12** | Study Timer & Surprise Test Escalation | Daily goal = 15m | 1. Study across 2 logins (accumulated time). 2. Verify 90% green/white bar (no `≤10%` text) & 100% light-red blinking bar + "daily study session time is completed" banner. 3. Dismiss 3 times → verify warning; dismiss 4th time → verify auto-launch. 4. Submit Surprise Test. | Timer accumulates across logins, changes colors properly, escalates on 3rd & 4th miss, saves result without duplicate chart errors, displays improvement graph. | ☐ |
| **UAT-13** | Admin Panel & Nightly 00:00 Quiz Job | Admin account | 1. Inspect Users/Quotas. 2. Click `🧪 Test Model Connection` on Groq & Gemini. 3. Trigger Nightly Quiz Job → inspect Approval Queue (full options/answers/explanations, no duplicates) → Approve & Publish. 4. View App & Curriculum Audit Logs. | Live model tests succeed; Approval Queue shows full answer details with zero duplicates; Audit Logs populate accurately. | ☐ |

## 3. UAT Sign-Off Criteria
- 100% of Critical/High UAT cases (`UAT-01` through `UAT-13`) passed without blocking defects.
- Zero paid AI provider usage verified in `ai_usage_ledger`.
- Automated pytest suite (`47/47`) and curriculum validator (`valid=True`) passing.
