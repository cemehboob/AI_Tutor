# Free AI Provider Feasibility Report & Limits

> **Policy:** AI Tutor enforces a strict zero-cost AI policy (`allow_paid_fallback = FALSE`). No paid OpenAI, Anthropic, embedding, or speech APIs are used.

## 1. Provider Evaluation (Verified for Pakistan & Global Free-Tier Access)

| Priority | Provider | Eligible Free Models | Typical Free-Tier Quotas | Regional Availability (Pakistan) | Data & Terms Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1 (Primary)** | **Groq** (`console.groq.com`) | `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3-32b` | ~10–30 RPM, ~8,000 TPM, ~100–1,000 RPD (organization-level; verify live at `console.groq.com/settings/limits`) | Available globally | Very low latency; 8,000 TPM bottleneck requires concise bounded prompts (enforced by `AIOrchestrator`). |
| **2 (Fallback)** | **Google Gemini** (`aistudio.google.com`) | `gemini-2.5-flash`, `gemini-2.5-flash-lite` | Per-project RPM/TPM/RPD limits (reset midnight Pacific Time; no credit card required) | Available in Pakistan with standard global quotas | Free-tier inputs/outputs may be processed by Google to improve products — AI Tutor minimizes personal data in prompts. |

## 2. How AI Tutor Protects Zero-Cost Operation

1. **Deterministic First:** Objective scoring, mastery calculation, prerequisite checks, learning plan generation, and progress charts run 100% in Python with **zero AI calls**.
2. **Bounded Context & Token Caps:** `AIOrchestrator` caps learner questions, sends at most 3 short retrieved curriculum chunks, and enforces `AI_MAX_TOKENS_PER_REQUEST=800`.
3. **Quota Controller (`AIProviderManager`):** Tracks per-user per-minute and daily request counts in `ai_usage_ledger`.
4. **Free-Only Fallback:** On Groq timeout, 5xx, or HTTP 429, the manager falls back strictly to free-tier Gemini. If all free providers fail or quotas are reached, AI calls stop cleanly and learners receive published curriculum excerpts while every non-AI feature remains fully usable.
5. **No Paid Embeddings:** Initial RAG uses keyword + metadata retrieval (and PostgreSQL `tsvector` full-text search) over published curriculum only.
