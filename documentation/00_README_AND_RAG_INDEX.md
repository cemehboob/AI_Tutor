---
doc_id: AI_TUTOR_DOC_00
title: AI Tutor — Documentation Index & RAG Knowledge Base Guide
category: index
audience: developers, admins, product_managers, rag_chatbot
version: 2.0.0
last_updated: 2026-12-17
tags: [index, rag, faiss, tutor-chatbot, glossary, overview, ai-tutor, v2]
---

# AI Tutor — Master Documentation Index & RAG Knowledge Base Guide (v2.0.0)

## 1. Purpose & Version 2.0.0 Changelog
This `documentation/` directory is the authoritative, reverse-engineered technical and functional knowledge base for **AI Tutor** — a free, bilingual (English & Urdu with RTL support) self-learning platform built with Python, Streamlit, Plotly, FAISS (`faiss-cpu`), Supabase (Auth + PostgreSQL + RLS), and free-tier AI providers (Groq & Google Gemini).

### What Is New in Documentation v2.0.0
- Added full architectural, LLD, integration, test, UAT, and user documentation for the **FAISS-Powered "Tutor" App Help Chatbot** (`services/doc_rag_service.py`, `pages/help_tutor_page.py`, `faiss-cpu` `IndexFlatIP`, pure-NumPy LSA dense embeddings, offline FAISS direct-answer fallback).
- Updated repository counts across all documents (**12 Streamlit pages**, **4 reusable components**, **17 domain services**, **15 pytest suites / 49 passing tests**, **11 subjects / 44 chapters / 220 topics / 422 questions / 220 pre-generated simulation blueprints**).
- Cross-referenced the screenshot-illustrated Complete User Manual (`11_COMPLETE_USER_MANUAL.md`) and `documentation/screenshots/` (12 live UI captures).

## 2. Document Catalog (v2.0.0)

| # | File | Document Type | Version | Primary Audience | Key Topics Covered |
|---|------|---------------|---------|------------------|--------------------|
| 00 | `00_README_AND_RAG_INDEX.md` | Index & RAG Guide | 2.0.0 | All / FAISS Tutor | Document map, live FAISS RAG pipeline specs, domain glossary |
| 01 | `01_PRODUCT_REQUIREMENTS_DOCUMENT.md` | Product Document (PRD) | 2.0.0 | Product, Stakeholders | Vision, personas, full feature specs incl. FAISS Tutor chatbot, bilingual & zero-cost rules |
| 02 | `02_HIGH_LEVEL_ARCHITECTURE_HLD.md` | Architecture (HLD) | 2.0.0 | Architects, Developers | Layered architecture, FAISS + Curriculum RAG data flows, dual storage, deployment topology |
| 03 | `03_LOW_LEVEL_DESIGN_LLD.md` | Low-Level Design (LLD) | 2.0.0 | Engineers | All 12 pages, 4 components, 17 services, 39 DB tables, 7 RPCs, state machines |
| 04 | `04_INTEGRATION_DOCUMENT.md` | Integration Document | 2.0.0 | Engineers, DevOps | Supabase Auth/DB, Groq, Gemini, gTTS, FAISS (`faiss-cpu`), GitHub Actions, Streamlit Cloud |
| 05 | `05_IMPLEMENTATION_DOCUMENT.md` | Implementation Guide | 2.0.0 | Developers | Local setup, coding patterns, curriculum schema, SimulationGeneratorProcess, FAISS index caching |
| 06 | `06_TEST_DOCUMENT.md` | Test Document | 2.0.0 | QA, Developers | 15 pytest suites (49 passing tests), coverage matrix, curriculum validator, CI checklist |
| 07 | `07_UAT_DOCUMENT.md` | UAT Document | 2.0.0 | QA, Product, Users | 14 end-to-end acceptance scripts (`UAT-01`–`UAT-14`) covering Student, Guest, FAISS Tutor & Admin |
| 08 | `08_USER_GUIDE.md` | End-User Guide | 2.0.0 | Students, Parents | Step-by-step instructions for every student/guest feature incl. `💬 Tutor (App Help)` + FAQ |
| 09 | `09_ADMIN_AND_OPERATIONS_GUIDE.md` | Admin & Ops Guide | 2.0.0 | Admins, SRE | Admin panel, nightly 00:00 quiz job, limits, logs, FAISS reboot/deploy checklist, runbook |
| 10 | `10_SECURITY_PRIVACY_AND_COMPLIANCE.md` | Security & Privacy | 2.0.0 | Security, Admins | RLS policies, anti-escalation, prompt-injection defense (Curriculum & Doc RAG), zero-cost policy |
| 11 | `11_COMPLETE_USER_MANUAL.md` | Complete User Manual | 1.0.0 | Students, Admins, RAG | Exhaustive object-by-object reference with 12 embedded UI screenshots |

## 3. Live In-App FAISS RAG Pipeline (`services/doc_rag_service.py`)
These documents are actively indexed at runtime by the in-app **`💬 Tutor (App Help)`** chatbot:
- **Chunker (`chunk_markdown_file`):** Parses YAML frontmatter (`title`, `category`, `tags`) and splits each file on H2/H3 headings into ~320-word semantic chunks with 40-word overlap for oversized sections.
- **Embeddings (`DocumentationFAISSIndex`):** Builds TF-IDF vectors (with title, section heading, and tag boosting) and projects them via pure-NumPy Truncated SVD (Latent Semantic Analysis) into 128-dim L2-normalized `float32` vectors.
- **Vector Store:** Indexed in **`faiss.IndexFlatIP`** (exact cosine similarity via inner product) cached across Streamlit reruns with `@st.cache_resource`, with an automatic NumPy cosine fallback if `faiss-cpu` is unavailable.

## 4. Core Domain Glossary
- **AI Tutor:** The bilingual (English & Urdu) self-learning platform (`app.py`, deployed at `https://ai-tutor2.streamlit.app`).
- **Tutor (App Help Chatbot):** The FAISS-powered documentation RAG assistant (`pages/help_tutor_page.py`, `services/doc_rag_service.py`) available in the sidebar (`💬 Tutor (App Help)`) for Guests, Students, and Admins to learn how to use or administer the app.
- **AI Tutor (Curriculum Tutor):** The subject/topic tutoring chat (`pages/tutor_page.py`) with cascading Subject → Topic selector, `❓ Subject/topic not clear` open-context mode, out-of-context guardrail, and English/Urdu voice (STT + TTS).
- **Educational Simulation Studio:** Client-side HTML5 Canvas + gTTS 6-scene animated studio (`components/simulation_studio.py`, `services/simulation_service.py`) driven by `SimulationGeneratorProcess` using **Subject + Chapter + Topic**, supporting 2D/2.5D/3D, 5 styles, step-synchronized glowing flow arrows, Fullscreen, WebM export, and offline HTML download.
- **Interactive Graphical Demonstration:** Live Plotly slider card (`components/interactive_graph_demo.py`) shown above the Simulation Studio on quantitative/scientific topics.
- **Mathematics Question Solver:** Deterministic, independently validated math solver (`services/math_solver_service.py`, `components/math_solver_widget.py`) displayed at the bottom of Subjects & Lessons only for Mathematics, supporting Manual (12-symbol keypad + 8 quick examples), PDF/Image Upload, and Camera Scan.
- **Zero-Cost Policy:** Permanent invariant (`allow_paid_fallback = False`) guaranteeing zero paid AI usage and full offline/deterministic core functionality.
