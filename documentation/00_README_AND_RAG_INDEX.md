---
doc_id: AI_TUTOR_DOC_00
title: AI Tutor — Documentation Index & RAG Knowledge Base Guide
category: index
audience: developers, admins, product_managers, rag_chatbot
version: 1.0.0
last_updated: 2026-12-17
tags: [index, rag, chatbot, glossary, overview, ai-tutor]
---

# AI Tutor — Master Documentation Index & RAG Knowledge Base Guide

## 1. Purpose of This Documentation Suite
This `documentation/` directory is a complete, reverse-engineered technical and functional knowledge base for **AI Tutor** — a free, bilingual (English & Urdu with RTL support) self-learning platform built with Python, Streamlit, Plotly, Supabase (Auth + PostgreSQL + RLS), and free-tier AI providers (Groq & Google Gemini).

Every document in this folder is written directly from the live production codebase and structured specifically for **Retrieval-Augmented Generation (RAG)** chatbot ingestion:
- Clear YAML frontmatter metadata (`doc_id`, `title`, `category`, `audience`, `tags`) for metadata filtering.
- Self-contained H2/H3 sections optimized for 400–800 token semantic chunking.
- Explicit references to exact file paths, database tables, RPC functions, environment variables, and UI workflows.

## 2. Document Catalog

| # | File | Document Type | Primary Audience | Key Topics Covered |
|---|------|---------------|------------------|--------------------|
| 00 | `00_README_AND_RAG_INDEX.md` | Index & RAG Guide | All / RAG Pipeline | Document map, RAG chunking strategy, domain glossary, quick FAQ |
| 01 | `01_PRODUCT_REQUIREMENTS_DOCUMENT.md` | Product Document (PRD) | Product, Stakeholders | Vision, personas, full feature specs, bilingual & zero-cost rules |
| 02 | `02_HIGH_LEVEL_ARCHITECTURE_HLD.md` | Architecture (HLD) | Architects, Developers | Layered architecture, data flow, dual storage, deployment topology |
| 03 | `03_LOW_LEVEL_DESIGN_LLD.md` | Low-Level Design (LLD) | Engineers | Module-by-module design, 37+ DB tables, RPCs, state machines |
| 04 | `04_INTEGRATION_DOCUMENT.md` | Integration Document | Engineers, DevOps | Supabase Auth/DB, Groq, Gemini, gTTS, GitHub Actions, Streamlit Cloud |
| 05 | `05_IMPLEMENTATION_DOCUMENT.md` | Implementation Guide | Developers | Local setup, coding patterns, curriculum schema, simulation generator |
| 06 | `06_TEST_DOCUMENT.md` | Test Document | QA, Developers | 14 pytest suites (47 tests), coverage matrix, mocking & CI |
| 07 | `07_UAT_DOCUMENT.md` | UAT Document | QA, Product, Users | End-to-end acceptance scripts for Student, Guest, and Admin flows |
| 08 | `08_USER_GUIDE.md` | End-User Guide | Students, Parents | Step-by-step instructions for every student-facing screen & feature |
| 09 | `09_ADMIN_AND_OPERATIONS_GUIDE.md` | Admin & Ops Guide | Admins, SRE | Admin panel, nightly 00:00 quiz job, limits, logs, deployment runbook |
| 10 | `10_SECURITY_PRIVACY_AND_COMPLIANCE.md` | Security & Privacy | Security, Admins | RLS policies, anti-escalation, prompt-injection defense, zero-cost policy |
| 11 | `11_COMPLETE_USER_MANUAL.md` | Complete User Manual (with Screenshots) | Students, Admins, RAG | Object-by-object reference with 12 screenshots covering every Student, Guest, and Admin Curriculum Panel feature & control |

## 3. Recommended RAG Ingestion & Chunking Settings
When indexing `documentation/*.md` into a vector database or keyword RAG retriever for a chatbot:
- **Chunking Strategy:** Split on Markdown H2 (`##`) and H3 (`###`) headings with a target chunk size of **500–750 tokens** and **80-token overlap**.
- **Metadata Extraction:** Parse the YAML frontmatter (`doc_id`, `category`, `audience`, `tags`) and prepend `[Document: <title> | Section: <heading>]` to each chunk before embedding.
- **Routing Hints by User Intent:**
  - *"How do I use...?"* / *"Where is...?"* → filter `category: user_guide` (`08_USER_GUIDE.md`).
  - *"How does the system work internally?"* / *"Which table stores...?"* → filter `category: lld` or `hld` (`02`, `03`).
  - *"How do I configure Groq / Gemini / Supabase / Secrets?"* → filter `category: integration` or `admin_ops` (`04`, `09`).
  - *"What are the test cases / UAT steps?"* → filter `category: testing` or `uat` (`06`, `07`).

## 4. Core Domain Glossary (RAG Reference)
- **AI Tutor:** The bilingual (English & Urdu) self-learning platform (`app.py`, deployed at `https://ai-tutor2.streamlit.app`).
- **Student-Led Mode vs. AI-Led Mode:** Two switchable learning modes that share the same persistent learning history and mastery records.
- **Diagnostic Assessment:** An age-adaptive, multi-subject placement test covering all subjects selected during onboarding.
- **Personalized Learning Plan:** A versioned, subject-by-subject study plan generated from diagnostic results; can be Approved (locks button) or Regenerated (archives old plan with stop date, governed by Admin limits).
- **Educational Simulation Studio:** A client-side HTML5 Canvas + gTTS interactive 6-scene simulation studio under Subjects & Lessons supporting 2D/2.5D/3D modes, 5 simulation styles, English/Urdu narration, subtitles, Fullscreen, WebM export, and offline HTML download.
- **SimulationGeneratorProcess:** The automated process (`services/simulation_generator.py`) that generates simulation blueprints using three parameters: **Subject, Chapter, and Topic**, automatically generating simulations whenever new topics are added.
- **Interactive Graphical Demonstration:** A live Plotly slider-driven visualization displayed above the Educational Simulation Studio on quantitative/scientific topics (e.g., Fractions, Percentages, Multiplication, Physics, pH, States of Matter, Photosynthesis).
- **Mathematics Question Solver:** A deterministic, independently validated math solver and interactive Plotly simulator displayed at the bottom of Subjects & Lessons only when Mathematics is selected, supporting Manual entry, Image/PDF upload, and Camera scanning.
- **AI Surprise Test:** A tailored 5-question check-up (Quiz, Written Test, or Reading Test) based on today's studied topics, subject, and age; prompts at 80% of daily study time, warns after 3 consecutive misses, and auto-launches mandatorily on the 4th miss.
- **Zero-Cost Policy:** A strict architectural invariant (`allow_paid_fallback = False`) guaranteeing that no paid AI APIs are ever invoked and all core lessons, quizzes, simulations, and math solver features work offline/deterministically even if free AI quotas are exhausted.
