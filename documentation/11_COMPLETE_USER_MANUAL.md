---
doc_id: AI_TUTOR_DOC_11
title: AI Tutor — Complete User Manual (Student, Guest & Administrator Reference)
category: user_manual
audience: students, parents, admins, educators, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [user-manual, student-guide, admin-guide, ui-objects, screenshots, admin-panel, simulation-studio, math-solver, ai-tutor]
---

# AI Tutor — Complete User Manual (Student, Guest & Administrator)

This comprehensive User Manual documents **every screen, UI object, button, dropdown, toggle, slider, chart, banner, and function** available in **AI Tutor** across both the **Student / Guest** experience and the **Administrator (`Admin Curriculum Panel`)** interface.

---

# PART 1: Global Interface & Navigation Objects

## 1.1 Left Sidebar Controls (Available on Every Screen)
![Welcome, Authentication & Sidebar Controls](./screenshots/01_welcome_auth_sidebar.jpg)

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **AI Tutor Logo & Title** | Brand Header | Displays the custom AI Tutor book-and-circuit icon (`assets/ai_tutor_icon.png`) and prominent **AI Tutor** title. |
| **Language Pill Toggle (`EN \| اُردو`)** | Segmented Toggle | Switches the entire application UI between **English (LTR)** and **Urdu (RTL)**. *(Note: Urdu, Pakistan Studies, and Islamiat lessons always render in Urdu RTL script for authenticity.)* |
| **Text Size (`A \| A+ \| A++`)** | 3-Level Font Selector | Scales reading text across 3 comfortable sizes (`15px`, `16.5px`, `18px`) in the main content area without disturbing sidebar layout. |
| **Theme (`🎨 Theme`)** | Dropdown | Switches between 4 soft, eye-friendly color palettes: `Soft Sage`, `Warm Cream`, `Sky Mist`, and `Lavender Calm`. |
| **User Identity & Role Badge** | Status Strip | Displays logged-in user's name and role pill (`🎒 Student` or `🛡️ Admin`). Hidden when logged out. |
| **Primary Navigation Buttons** | Button List | Routes to: `🏠 Dashboard`, `👤 Onboarding & Profile`, `🧭 Diagnostic Assessment`, `📚 Subjects & Lessons`, `📝 Practice & Quizzes`, `⚡ AI Surprise Test`, `🤖 AI Tutor`, `📊 Knowledge & Skills Map`, `🌱 AI Learning Mentor`, and *(Admin only)* `🛡️ Admin Curriculum Panel`. |
| **Log Out (`🚪 Log Out`)** | Action Button | Ends the authenticated session, flushes accumulated study time for the current session, and returns to the Welcome screen. |
| **Footer Status (`Storage \| Free-Only AI Policy`)** | Caption | Confirms active persistence backend (`supabase` or `local_sqlite`) and permanent `Free-Only AI Policy`. |

## 1.2 Top Daily Study Timer & AI Surprise Test Bar (Logged-In Students Only)
![Daily Study Timer & AI Surprise Test Prompt Banner](./screenshots/02_study_timer_and_surprise_banner.png)

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **Today's Study Time Bar (`⏱️ Today's Study Time: HH:MM:SS / Xm`)** | Live Timer | Starts **only after login** (never runs before login). Accumulates study time across multiple logins on the same calendar day (`learning_sessions`).<br>• **0%–89%:** Normal neutral styling.<br>• **90%–99%:** Turns **green background with white text**.<br>• **100%+:** Turns **light-red background with blinking black text** and displays `Daily Goal Reached!`. |
| **AI Surprise Test (`⚡ AI Surprise Test`)** | Quick-Launch Button | Opens the AI Surprise Test page immediately at any time. |
| **AI Surprise Test Prompt Banner** | Dynamic Alert | Appears automatically once **≥ 80%** of daily goal time is reached:<br>• **80%–99%:** *"⚡ Be Ready for Your AI Surprise Test! Only 20% of your daily study time is left."*<br>• **100%+:** *"⚡ Be Ready for Your AI Surprise Test! Your daily study session time is completed."* |
| **Start Surprise Test (`✅ Start Surprise Test`)** | Primary Button | Navigates immediately to the AI Surprise Test page. |
| **Maybe Later (`⏭️ Maybe Later`)** | Secondary Button | Dismisses the prompt and increments the student's consecutive missed-test counter.<br>• **3 consecutive misses:** Shows a persistent amber warning banner urging the student to take the test ASAP.<br>• **4th miss:** Automatically launches a **mandatory AI Surprise Test** until attempted. |

---

# PART 2: Student & Guest Interface Manual

## 2.1 Welcome, Authentication & Password Reset (`pages/welcome_auth.py`)
Refer to Screenshot 1 (`01_welcome_auth_sidebar.jpg`) above.

| UI Object | Function & Behavior |
|-----------|---------------------|
| **Log In Tab (`Email`, `Password`, `Log In`)** | Authenticates existing students or admins via Supabase Auth (or local SQLite) and routes to Dashboard (or Onboarding if first login). |
| **Sign Up Tab (`Your Name`, `Email`, `Password (min 8 chars)`, `Sign Up`)** | Creates a new `student` account (never admin), triggers profile creation, and displays *"Account created successfully!"*. |
| **Reset Password Tab (`Email`, `Send Password Reset Link`)** | Sends a Supabase password-reset email. Clicking the link in email routes directly to the dedicated **Set New Password** page (`New Password`, `Confirm New Password`, `Update Password`). All auth errors/events are logged to `app_audit_logs`. |
| **Continue as Guest (`👀 Continue as Guest`)** | Launches transient Guest Mode with read-only access to published lessons, simulations, graphical demos, Math Solver, and practice quizzes (no permanent data saved). |

## 2.2 Dashboard (`pages/dashboard.py`)
- **Greeting & Mode Badge:** Displays learner name and active learning mode (`Student-Led` or `AI-Led`).
- **KPI Strip:** Shows enrolled subjects count, completed lessons, average assessment score, and mastered topics.
- **🔖 Continue Where You Left Off (Bookmarks Card):** Lists saved lesson and mid-quiz bookmarks with one-click **`▶️ Continue Here`** (jumps directly to the exact lesson or exact paused quiz question with saved draft answers) and **`🗑️`** delete buttons.
- **Active Learning Plans Summary:** Displays approved/active subject plans with progress bars and direct links to the next pending activity.

## 2.3 Onboarding & Profile (`pages/onboarding.py`)
| UI Object | Function & Behavior |
|-----------|---------------------|
| **Age Range Dropdown** | Sets learner age group (e.g., `6–9`, `10–12`, `13–15`, `16–18`, `19+`) used to tailor Diagnostic Assessments, AI Tutor explanations, and AI Surprise Tests. |
| **Preferred Language** | Default UI language (`English` or `اردو`). |
| **Daily Study Goal (minutes)** | Sets target daily study minutes (drives the top Study Timer color transitions and 80% Surprise Test prompt). |
| **Learning Mode Radio** | Switch freely between **Student-Led Learning** and **AI-Led Learning** without losing any history or mastery data. |
| **Subject Selection Checkbox Grid** | Single-click checkboxes for all 11 subjects so learners can select multiple subjects at once without re-opening a dropdown. |
| **Learning Goals & Challenges Text Inputs** | Personalizes AI Tutor and AI Learning Mentor guidance. |
| **Save Profile Button** | Saves profile & enrollments and routes to Diagnostic Assessment. |

## 2.4 Diagnostic Assessment & Personalized Learning Plan (`pages/diagnostic_and_plan.py`)
![Personalized Learning Plan Controls](./screenshots/03_learning_plan_controls.jpg)

| UI Object | Function & Behavior |
|-----------|---------------------|
| **Tab 1 — Diagnostic Assessment** | Displays age-adaptive, varied diagnostic questions covering **every** subject the learner selected (never capped to 3 subjects). |
| **Submit Diagnostic Button** | Grades all subjects, records mastery evidence, archives any previously approved/active plans with a stop date and retake note, generates a fresh multi-subject plan, and **automatically switches to Tab 2 (Personalized Learning Plan)**. |
| **Diagnostic Retake Limit Guard** | Enforces Admin-configured limits (e.g., max attempts per day/week/15 days/month). If breached, shows the exact remaining wait time. |
| **Tab 2 — Personalized Learning Plan** | Displays the full subject-by-subject study roadmap with recommended topics, sequence order, difficulty, and rationale. |
| **Approve Plan Button** | Locks the plan as `approved`; once approved, the button becomes **disabled** (`✅ Plan Approved`) to prevent duplicate approvals. |
| **Regenerate Plan Button** | Checks the separate Admin **Plan Regeneration Limit**, sets a stop date on the current plan, and generates a new versioned plan. |

## 2.5 Subjects & Lessons (`pages/subjects_lessons.py`)
![Subjects & Lessons Cascading Selector](./screenshots/04_subjects_and_lessons.jpg)

| UI Object | Function & Behavior |
|-----------|---------------------|
| **Your Bookmarks Expander (`🔖 Your Bookmarks`)** | Quick jump list of saved lessons and paused quizzes (`▶️ Open` / `🗑️`). |
| **1. Select Subject (searchable)** | Searchable dropdown of all 11 published subjects. |
| **🧮 Mathematics Question Solver Button** | Appears **directly under Select Subject ONLY when Foundational Mathematics is selected**. Clicking it smoothly scrolls to the Math Question Solver frame at the bottom of the page. |
| **2. Select Chapter (searchable)** | Searchable dropdown of chapters belonging to the selected subject (4 chapters per subject). |
| **3. Select Topic (filtered by chapter)** | Searchable dropdown of topics filtered strictly to the selected chapter (5 topics per chapter). |
| **Lesson Display Card** | Shows breadcrumb (`Subject › Chapter (i/N)`), Topic Title, Difficulty & Est. Minutes, **Learning Objectives (`✅`)**, **Explanation**, and expandable **Worked Examples**. Automatically renders RTL Urdu script for Urdu, Pakistan Studies, and Islamiat. |
| **Action Bar Buttons** | • `📝 Practice & Quiz`: Opens quizzes for this exact topic.<br>• `🤖 Ask AI Tutor`: Opens AI Tutor pre-loaded with this exact Subject & Topic.<br>• `🔖 Bookmark / Bookmarked`: Saves or removes this lesson bookmark.<br>• `← Prev` / `Next →`: Moves to the previous or next topic in the chapter. |

## 2.6 Interactive Graphical Demonstration (`components/interactive_graph_demo.py`)
![Interactive Graphical Demonstration](./screenshots/05_interactive_graphical_demo.png)

Displayed **directly above** the Educational Simulation Studio **only on quantitative and scientific topics** where interactive graphing deepens understanding:

| Applicable Topic Domain | Interactive Controls (Sliders) | Live Plotly Visualization |
|-------------------------|--------------------------------|---------------------------|
| **Fractions / Decimals / Ratios** | `Equal Parts (Denominator)`, `Selected Parts (Numerator)` | Donut Pie Chart showing Selected vs. Remaining % and decimal value. |
| **Percentages** | `Percentage (%)`, `Total Amount` | Live proportion Donut Pie Chart. |
| **Multiplication / Division / Factors** | `Number of Groups`, `Items per Group` | Color-coded Equal-Groups Dot Grid (`G × I = Total`). |
| **Place Value / Addition / Subtraction** | `Hundreds (100s)`, `Tens (10s)`, `Ones (1s)` | Place-value contribution bar chart. |
| **Geometry (Area / Perimeter)** | `Length (l)`, `Width (w)` | Scaled rectangle with live Area & Perimeter annotation. |
| **Algebra / Equations** | `Slope (m)`, `Intercept (b)` | Live linear function graph `y = mx + b`. |
| **Statistics & Spreadsheets** | 4 Sample Value sliders (`Value 1..4`) | Bar chart with Sum, Mean dashed line, and Median readout. |
| **Physics (Motion, Forces, Energy)** | `Mass (kg)`, `Speed (m/s)` | Kinetic Energy (`½mv²`) curve with live speed marker & Earth Weight (`mg`). |
| **Chemistry (Acids, Bases & pH)** | `Solution pH Level (0–14)` | Rainbow pH scale with live indicator & Acid/Neutral/Base classification. |
| **General Science (States of Matter / Water Cycle)** | `Water Temperature (°C)` (`-20°C` to `120°C`) | Thermometer bar showing Solid (Ice) / Liquid (Water) / Gas (Steam) thresholds. |
| **Biology (Photosynthesis)** | `Sunlight Intensity (%)`, `Water & CO₂ Supply (%)` | Oxygen & Glucose production rate curve with live operating point. |

## 2.7 Educational Simulation Studio (`components/simulation_studio.py` + `services/simulation_service.py`)
![Educational Simulation Studio](./screenshots/06_educational_simulation_studio.jpg)

Powered by `SimulationGeneratorProcess` using all 3 parameters (**Subject · Chapter · Topic**), with automatic blueprint generation for newly added topics:

| UI Object | Function & Behavior |
|-----------|---------------------|
| **Hide Studio / Open Studio (`👁️ Hide Studio`)** | Collapses or expands the Simulation Studio panel. |
| **Visual Mode (`2D \| 2.5D \| 3D`)** | Switches stage perspective between flat crisp `2D`, elevated tilted `2.5D`, and animated parallax `3D`. |
| **Simulation Style Dropdown** | 5 visually distinct styles (`★` marks the recommended style for the subject):<br>1. **Process and Flow Sim:** Full topic-specific illustrated diagram (23+ models: Photosynthesis sunflower, Human Digestive tract, Respiratory lungs, Circulatory heart, Nervous brain, Skeleton, Food Chain, Cell anatomy, Water Cycle, States of Matter, Solar System, Physics Force/Energy, Chemistry pH, Atom/Beaker, Place Value, Equal-Groups Math, Fractions, Geometry, Spreadsheets, Cyber Shield, CPU/Binary, Language Blocks, Compass/Map, Five Pillars, Timeline) with **step-synchronized glowing active flow arrows** (inactive arrows dim to gray) + bottom flow strip (`1. Goal → 6. Summary`).<br>2. **Worked Example Walkthrough:** Split chalkboard showing Worked Example on the left and progressively revealed numbered solution steps `1–6` on the right.<br>3. **Concept Cards:** 3D-stacked animated flashcard deck with color-coded ribbons and mastery dots.<br>4. **Interactive Visual Lab:** Split view with scaled animated diagram on left and live `🔬 Lab Inspector` panel on right.<br>5. **Story & Check-In Sim:** Storyboard scenes → pulsing `?` Check-In Challenge → Emerald Answer Reveal → Golden Mastery Trophy. |
| **Simulation Language (`English` / `اردو`)** | Switches all scene titles, labels, subtitles (with RTL for Urdu), and voice narration between English and Urdu. |
| **Voice Narration & Synchronized Subtitles Checkboxes** | Enables/disables natural voice narration (cached free gTTS MP3 with browser TTS fallback) and live synchronized subtitle bar. |
| **Generate & Save Simulation (`✨`)** | Pins the current configuration to the **Saved Simulations** pill bar (`#1 · 2.5D · EN · process flow`, etc.) so learners can click between saved variants. |
| **Interactive Stepper (`1 — 2 — 3 — 4 — 5 — 6`)** | Click any numbered node to jump directly to that scene. |
| **Player Control Bar** | • `Restart`, `Prev`, `▶ Play / ⏸ Pause`, `Next` (auto-advances after each scene's narration finishes).<br>• Live `2D / 2.5D / 3D` toggle & Playback Speed (`0.75x`, `1x`, `1.25x`, `1.5x`).<br>• Toggle pills: `🔊 Narration`, `💬 Subtitles`, `🏷️ Labels`.<br>• `⬇ Export WebM`: Records a 5-second `.webm` video clip of the canvas.<br>• `⛶ Fullscreen`: Expands the studio to full screen. |
| **Voice Persona Bar** | Select `Woman (خاتون)`, `Man (مرد)`, or `Friendly (دوستانہ)` and click `🔊 Replay Step Voice`. |
| **Download Offline Simulation (HTML)** | Downloads a 100% self-contained `.html` file (including embedded gTTS audio!) that works offline in any browser. |

## 2.8 Mathematics Question Solver & Interactive Simulation (`components/math_solver_widget.py`)
![Mathematics Question Solver & Interactive Simulation](./screenshots/07_math_question_solver.png)

Displayed at the bottom of **Subjects & Lessons ONLY when Foundational Mathematics is selected**:

| UI Object | Function & Behavior |
|-----------|---------------------|
| **3 Input Mode Buttons** | • `⌨️ Enter Question Manually`: Type or build any equation.<br>• `📄 Upload Question (PDF / Image)`: Upload PNG/JPG/WEBP/PDF and click `🔍 Extract Question from File` (uses free Gemini Vision with automatic 404 model upgrade + free Groq Vision fallback).<br>• `📷 Scan Question Using Camera`: Capture a photo with device camera and click `🔍 Extract Question from Photo`. |
| **12-Symbol Math Keypad** | One-click insertion of `²`, `³`, `√`, `÷`, `×`, `π`, `°`, `=`, `+`, `-`, `(`, `)` into the question box. |
| **Question Text Area** | Editable input box for typed, pasted, or scanned questions. |
| **8 Quick Examples** | One-click load & solve for: `Solve 2x + 4 = 12`, `Calculate 25% of 200`, `Find the area of a rectangle...`, `Calculate 1/2 + 1/4`, `Solve x² - 5x + 6 = 0`, `Find the value of sin 30°`, `Draw the graph of y = 2x + 1`, and `8 + 5`. |
| **Validate & Solve Question (`✨`)** | Runs the deterministic pure-Python math engine (zero hallucination). |
| **Verified Answer Banner & Independent Check** | Green box displaying the exact verified answer + an independent mathematical plug-back / reverse check (`✓`). |
| **Step-by-Step Solution** | Numbered breakdown showing every algebraic or arithmetic step. |
| **Interactive Simulation (Plotly Sliders)** | Live parameter sliders + interactive Plotly graph tailored to the problem (linear intersection, parabola roots, slope-intercept line, percentage bar, scaled geometry shape, fraction bars, unit circle trig, or arithmetic visualizer). |

## 2.9 Practice & Quizzes (`pages/assessments_page.py`)
- **Subject & Topic Selector:** Choose any published topic to practice.
- **Question Runner:** Supports deterministic `MCQ`, `True/False`, `Fill-in-Blank`, and open-ended `Short Answer` (with schema-validated advisory AI feedback clearly marked as non-grading).
- **🔖 Bookmark This Question Button:** Saves the exact quiz question number and current draft answers so the student can pause and resume later via **Continue Here**.
- **Submit & Review:** Instant score breakdown, explanations for every question, and automatic mastery evidence recording.

## 2.10 AI Surprise Test (`pages/surprise_test_page.py`)
- **Test Mode Selector:** Choose `Auto (Recommended)`, `Quiz (MCQ)`, `Written Test`, or `Reading Test`.
- **Today-Prioritized Generation:** Builds a 5-question check-up prioritized by today's studied topics, enrolled subjects, and learner age.
- **Submit & Improvement Graph:** Grades immediately, resets the consecutive missed-test counter to `0`, displays per-question explanations, and plots a **Plotly Score & Improvement Trend Graph** across all Surprise Test attempts.

## 2.11 AI Tutor (`pages/tutor_page.py`)
![AI Tutor Interface](./screenshots/08_ai_tutor.jpg)

| UI Object | Function & Behavior |
|-----------|---------------------|
| **Provider & Quota Caption** | Shows active free-tier AI providers (`groq, gemini`) and remaining daily requests. |
| **Select Subject & Select Topic Dropdowns** | Cascading searchable context selectors. Includes **`❓ Subject/topic not clear`** (`❓ مضمون / موضوع واضح نہیں`) in both dropdowns. |
| **Read Replies Aloud (TTS) Toggle** | Automatically speaks AI Tutor responses in English or Urdu via free gTTS. |
| **Ask by Voice Expander (`🎙️`)** | Choose `Spoken Language` (`Auto`, `English`, `اردو`) and record via `st.audio_input` (transcribed by Groq Whisper STT → Gemini audio fallback). |
| **Chat History & `🔊 Listen` Buttons** | Displays topic-scoped (or open-context) conversation history with provider attribution and per-message audio playback. |
| **Out-of-Context Confirmation Buttons** | When a specific lesson is selected and the learner asks an unrelated question, displays a notice with `✅ Yes, please answer this out-of-context question anyway` and `❌ Cancel`. When **`Subject/topic not clear`** is selected, AI Tutor answers directly without flagging out of context. |
| **Chat Input Box** | Type any question in English or Urdu and press Enter. |

## 2.12 Progress, History & Knowledge & Skills Map (`pages/progress_and_map.py`)
![Knowledge & Skills Map](./screenshots/09_knowledge_skills_map.jpg)

- **Tab 1 — Knowledge & Skills Map:**
  - Subject dropdown + Chapter filter.
  - **4-Row × 5-Topic Chapter Grid (Plotly)** with color-coded mastery legend (`Not Started`, `Current` active plan topic, `Developing`, `Needs Revision`, `Mastered`).
  - **Accessible Topic & Prerequisite List:** Screen-reader-friendly cards showing mastery %, attempts, last studied date, prerequisites, and recommended next action.
- **Tab 2 — Progress & History:** Chronological activity feed of viewed lessons, completed quizzes, diagnostics, tutor questions, and plan updates.

## 2.13 AI Learning Mentor (`pages/mentor_page.py`)
- Displays an **Evidence Snapshot** of real mastery counts, weak topics, and recent study consistency.
- **`🌱 Get Personalized Mentor Guidance` Button:** Generates tailored, encouraging coaching and concrete next steps grounded strictly in recorded learner evidence.

---

# PART 3: Administrator Interface Manual (`🛡️ Admin Curriculum Panel`)

Access to **`pages/admin_panel.py`** is strictly restricted to users with `role = 'admin'` (non-admins receive `403 Forbidden`).

## 3.1 Top Aggregate KPI Strip
Displays 5 live platform-wide metrics without exposing private student chat transcripts:
1. **Students:** Total registered learner accounts.
2. **Onboarded:** Learners who completed onboarding.
3. **Assessments:** Total diagnostic, quiz, practice, and surprise test submissions.
4. **AI Requests:** Total free-tier AI requests recorded in `ai_usage_ledger`.
5. **Quota Events:** Count of rate-limit or daily-quota events.

---

## 3.2 Tab 1 — `👥 Users, Activities & Tokens`
Manages registered users, per-user AI access/token budgets, and recent academic activity:

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **User Expandable Cards (`👤 Name (email) \| Role \| Assessments \| 24h Tokens`)** | Expander List | Lists every registered user with age range, learning mode, preferred language, join date, assessment count, and 24-hour token usage. |
| **AI Access Enabled** | Checkbox | Enables or disables AI Tutor/Mentor access for that specific user. |
| **Daily AI Requests Limit** | Number Input (`0–500`) | Overrides the global daily request limit for that user (saved to `user_ai_quotas`). |
| **Daily AI Token Limit** | Number Input (`0–200,000`) | Sets the maximum daily AI token budget for that user. |
| **Save User AI Quota** | Primary Button | Persists the user's quota override and logs an audit entry. |
| **Recent Learner Activities (Academic Events)** | Activity Feed | Displays the 30 most recent academic events (`lesson_viewed`, `quiz_completed`, `diagnostic_completed`, `tutor_question`, etc.) with timestamp, user, subject, and topic. |

---

## 3.3 Tab 2 — `⏰ Nightly 00:00 Quiz Job`
Controls the automated daily midnight (`00:00 UTC`) quiz and practice test generator and per-subject publishing rules:

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **Execution Mode Radio (`00:00 UTC Daily Job`)** | Radio (`automatic` / `manual`) | • **Automatic:** GitHub Actions cron (`.github/workflows/nightly_quiz_generator.yml`) runs daily at `00:00 UTC` and generates fresh deduplicated quizzes & practice tests.<br>• **Manual Only:** Pauses scheduled runs until manually triggered by an Admin. |
| **Last Run Caption** | Timestamp | Displays the ISO timestamp of the most recent job execution. |
| **Run Generator Now (`▶️ Run Generator Now (Manual)`)** | Primary Button | Immediately runs `QuizGeneratorService.run_generation_job(...)` across enabled subjects, skips duplicates, and reports how many batches were created in review, auto-published, or skipped. |
| **Per-Subject Approval vs. Auto-Publish Form** | 11-Row Policy Table | For each of the 11 subjects:<br>• **Enable Generation** checkbox: Include/exclude this subject from nightly generation.<br>• **Require Admin Approval** checkbox: When **checked**, generated quizzes/practice tests wait in Tab 3 (`Approval Queue`) and NEVER publish automatically; when **unchecked**, they auto-publish directly. |
| **Save Subject Approval Policies** | Primary Button | Saves all 11 subject policies to `subject_generation_policies`. |

---

## 3.4 Tab 3 — `✅ Approval Queue & Curriculum`
![Admin Curriculum Panel — Pending Quiz & Practice Approval Queue](./screenshots/10_admin_approval_queue.jpg)

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **Pending Quiz & Practice Approval Queue** | Expander Cards | Displays every `in_review` batch generated by the nightly/manual job. Each card shows **Q# (EN)**, **Q# (UR)**, every answer option (`A–D` in EN & UR), highlighted **`✅ Correct Answer`**, and **Explanation (EN & UR)** so the Admin can fully verify accuracy before publishing. |
| **Approve & Publish (`✅ Approve & Publish`)** | Primary Button | Marks the batch `published`, makes the questions live for students, and records a `curriculum_audit_logs` entry. |
| **Reject (`❌ Reject`)** | Secondary Button | Marks the batch `rejected` so it is never shown to students. |
| **Curriculum Topic Editor (`Select Topic to Edit / Review / Publish`)** | Dropdown + Form | Selects any topic (including drafts) to edit:<br>• `Title (English)` & `Title (Urdu)`<br>• `Explanation (English)` & `Explanation (Urdu)`<br>• `Publication Status` (`draft`, `in_review`, `published`, `archived`)<br>• `Change Summary` |
| **Save Version & Update Status** | Primary Button | Increments `curriculum_version`, persists the override, logs a curriculum audit record, and **automatically triggers `SimulationGeneratorProcess`** to refresh the topic's simulation blueprint. |

---

## 3.5 Tab 4 — `⚙️ AI Models & Budgets`
![Admin Curriculum Panel — Limits & AI Model Configuration](./screenshots/11_admin_models_and_limits.jpg)

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **🧭 Diagnostic Retake Limit Form** | `Max Diagnostic Attempts` (`1–20`) + `Diagnostic Time Window` (`Per Day`, `Per Week`, `Per 15 Days`, `Per Month`) + `Save Diagnostic Limit` | Controls how many times a student may run a Diagnostic Assessment within the chosen rolling window. |
| **🔄 Plan Regeneration Limit Form** | `Max Plan Regenerations` (`1–20`) + `Regeneration Time Window` (`Per Day`, `Per Week`, `Per 15 Days`, `Per Month`) + `Save Regeneration Limit` | Separate control governing how often a student may regenerate their Personalized Learning Plan. |
| **Zero-Paid-Fallback Banner** | Info Notice | Confirms `allow_paid_fallback = FALSE` is permanently locked at the platform level. |
| **Provider Configuration Cards (`GROQ`, `GEMINI`)** | Per-Provider Form | For each provider:<br>• `Enabled` checkbox: Toggle provider active/inactive.<br>• `Priority Order (1 = first)`: Sets failover sequence.<br>• `Free-Tier Model ID`: Editable model ID (e.g., `openai/gpt-oss-20b` for Groq, `gemini-3.5-flash-lite` for Gemini).<br>• `Daily Request Limit`: Global daily request cap.<br>• `💾 Update Provider Config`: Persists changes to `ai_provider_config`.<br>• `🧪 Test Model Connection`: Sends a live health-check prompt to the configured model, displays latency (ms), token count, and response text (or exact redacted error), and logs the test to `app_audit_logs`. |

---

## 3.6 Tab 5 — `📜 App & Audit Logs`
![Admin Curriculum Panel — Application & Curriculum Audit Logs](./screenshots/12_admin_audit_logs.jpg)

| UI Object | Type | Function & Behavior |
|-----------|------|---------------------|
| **Application & Security Logs (Left Column)** | Live Audit Stream | Displays the 40 most recent entries from `app_audit_logs`: logins, sign-ups, password-reset attempts/errors, AI model connection tests, quota changes, and policy updates (`timestamp`, `action`, `resource`, `outcome`, `details_json`). |
| **Curriculum Audit Logs (Right Column)** | Live Audit Stream | Displays the 40 most recent entries from `curriculum_audit_logs`: topic edits, version bumps, status publications, and quiz batch approvals/rejections (`timestamp`, `action`, `entity_id`, `actor_id`). |
