---
doc_id: AI_TUTOR_DOC_07
title: AI Tutor — User Acceptance Testing (UAT) Document
category: uat
audience: qa, product_managers, stakeholders, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [uat, acceptance-testing, test-cases, faiss, sign-off, end-to-end, v2]
---

# AI Tutor — User Acceptance Testing (UAT) Document (v2.0.0)

## 1. UAT Scope & Environment
- **Target URL:** `https://ai-tutor2.streamlit.app` (or local `http://localhost:8501`)
- **Database:** Supabase (migrations `001`–`004` applied)
- **Vector Index:** `faiss-cpu` (`IndexFlatIP`) over `documentation/*.md`
- **Browsers:** Chrome / Edge / Safari (desktop & tablet) with mic/camera permissions for voice & math-scan tests.

## 2. End-to-End UAT Test Cases (`UAT-01` – `UAT-14`)

| UAT ID | Feature Area | Precondition | Test Steps | Expected Result | Status |
|--------|--------------|--------------|------------|-----------------|--------|
| **UAT-01** | Sign Up, Login & Timer Gate | Logged out | 1. Confirm no study timer runs on Welcome page. 2. Sign up as new student & log in. | Timer does not start before login. Account created with clean message; timer begins accumulating after login. | ☐ |
| **UAT-02** | Password Reset (PKCE) | Registered user | 1. Click `Reset Password` → submit email. 2. Click email link. 3. Set new password. | Routes directly to `Set New Password` screen, updates password, logs in cleanly; auth events recorded in `app_audit_logs`. | ☐ |
| **UAT-03** | Bilingual UI, Font & Themes | Logged in | 1. Toggle `EN \| اُردو`. 2. Click `A`, `A+`, `A++`. 3. Switch soft themes. | Clean EN↔UR RTL switch; reading font scales without overlapping sidebar; theme updates cleanly. | ☐ |
| **UAT-04** | Onboarding & Multi-Subject Diagnostic | New student | 1. Set age range, 15m goal, select 5 subjects via checkboxes. 2. Run & submit Diagnostic. | Age-adaptive questions cover all 5 subjects; submit auto-routes to Personalized Learning Plan tab. | ☐ |
| **UAT-05** | Plan Approval, Retake & Admin Limits | Plan generated | 1. Click **Approve Plan**. 2. Retake diagnostic / click **Regenerate Plan**. 3. Exceed Admin limit. | Approve button disables after approval; old plan archived with stop date; breaching limit shows admin wait message. | ☐ |
| **UAT-06** | Subjects, Cascading Selectors & RTL | Logged in | 1. Open `Subjects & Lessons`. 2. Select **Urdu**, **Pakistan Studies**, **Islamiat**. 3. Select **Mathematics**. | Subject → Chapter → Topic filters cleanly; Urdu/Pak Studies/Islamiat render RTL Urdu script; Math renders English LTR. | ☐ |
| **UAT-07** | Interactive Graphical Demonstration | In `Subjects & Lessons` | 1. Open `Math → Understanding Fractions` & drag sliders. 2. Open `Urdu → Joining Letters`. | Live Donut Pie chart displays above Simulation Studio on Fractions; cleanly hidden on non-quantitative Urdu lesson. | ☐ |
| **UAT-08** | Educational Simulation Studio | In `Subjects & Lessons` | 1. Open `Biology → Photosynthesis` and `Biology → Human Digestive System`. 2. Test all 5 styles, 2D/2.5D/3D, EN/UR, Play (gTTS voice + glowing active arrows + gray inactive arrows), Fullscreen, WebM, Offline HTML. | Photosynthesis shows sunflower diagram with step-glowing arrows; Digestive shows Mouth→Esophagus→Stomach→Intestine. All 5 styles are distinct; full player visible with zero bottom clipping. | ☐ |
| **UAT-09** | Mathematics Question Solver | `Mathematics` selected | 1. Click `Mathematics Question Solver` under Subject. 2. Test Quick Examples. 3. Upload `3/5 + 2/3` photo & extract. 4. Switch to `Biology`. | Button scrolls smoothly to solver; verified answers + plug-back checks + Plotly sliders work; upload extracts & solves `19/15`; hidden on non-Math subjects. | ☐ |
| **UAT-10** | Bookmarks (Lesson & Mid-Quiz) | Logged in | 1. Bookmark a lesson & a quiz on Q#3 with draft answers. 2. Click **Continue Here** from Dashboard. | Resumes directly at the exact bookmarked lesson or quiz Q#3 with draft answers intact. | ☐ |
| **UAT-11** | Curriculum AI Tutor & Voice | Logged in | 1. Select `Math → Fractions`, ask about cricket → confirm Yes. 2. Select `❓ Subject/topic not clear` → ask any question. 3. Test EN & UR voice input & TTS. | Step 1 warns out-of-context then announces & answers; Step 2 answers directly without out-of-context warning; Voice STT & TTS work in EN & UR. | ☐ |
| **UAT-12** | Study Timer & Surprise Test Escalation | Daily goal = 15m | 1. Accumulate time across 2 logins. 2. Verify 90% green/white & 100% light-red blinking + "daily study session time is completed". 3. Dismiss 3 times → warning; 4th miss → mandatory launch. 4. Submit test. | Timer accumulates across logins, changes colors properly, escalates on 3rd & 4th miss, saves result & plots improvement graph. | ☐ |
| **UAT-13** | Admin Curriculum Panel & Nightly Job | Admin account | 1. Inspect Users/Tokens. 2. Click `🧪 Test Model Connection` on Groq & Gemini. 3. Run Nightly Quiz Job → inspect Approval Queue (full answers/explanations, zero duplicates) → Approve & Publish. 4. View Audit Logs. | Live model tests pass; Approval Queue shows full answer details with zero duplicates; Audit Logs populate accurately. | ☐ |
| **UAT-14** | **"Tutor" FAISS App Help Chatbot** | Welcome / Student / Admin | 1. Open `💬 Tutor (App Help)` from sidebar. 2. Verify `⚡ FAISS (IndexFlatIP)` badge. 3. Click a Quick Question & ask a custom Admin question (e.g., "How do I approve nightly quizzes?"). 4. Expand `📚 Sources Retrieved via FAISS`. | Returns accurate grounded answer citing exact `documentation/*.md` files & sections with similarity scores; Clear Chat resets cleanly; works even if AI quota is exhausted (offline FAISS fallback). | ☐ |

## 3. UAT Sign-Off Criteria
- 100% of UAT cases (`UAT-01`–`UAT-14`) passed with zero blocking defects.
- Automated pytest suite (`49/49`) and curriculum validator (`valid=True`) passing.
- Zero paid AI provider usage verified in `ai_usage_ledger`.
