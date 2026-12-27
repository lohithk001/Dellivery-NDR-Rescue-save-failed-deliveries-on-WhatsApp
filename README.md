<p align="center">
  <img src="frontend/public/brand-banner.png" alt="Dellivery Rescue OS" width="100%" />
</p>

<h1 align="center">Dellivery Rescue OS</h1>

<p align="center">
  AI-powered Cash-on-Delivery (COD) Non-Delivery Report (NDR) recovery platform built for Dellivery's 5-day Forward Deployed Engineer pilot.
</p>

<p align="center">
  <img alt="Backend" src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLAlchemy-202020?style=flat-square" />
  <img alt="Frontend" src="https://img.shields.io/badge/Frontend-Next.js%2015%20%2B%20TypeScript-EB6840?style=flat-square" />
  <img alt="LLM" src="https://img.shields.io/badge/NLU-Gemini%203.5%20Flash%20Lite-2F7D57?style=flat-square" />
  <img alt="Tests" src="https://img.shields.io/badge/Tests-14%2F14%20Passing-2F7D57?style=flat-square" />
  <img alt="Eval" src="https://img.shields.io/badge/Sample%20Eval-300%2F300%20(100%25)-2F7D57?style=flat-square" />
</p>

---

## Problem & Overview

Dellivery fulfills COD orders for **2,000 D2C brands**. Roughly **18% of COD shipments fail on the first attempt** (unreachable customer, incorrect/incomplete address, COD not ready, refused, or `"not ordered"`). Each failed delivery that becomes a Return-to-Origin (RTO) costs the brand **₹150–₹200** in two-way freight.

Today, a 40-person NDR desk in Gurugram calls customers manually from spreadsheets and reaches only **~35%**, frequently after the courier has already initiated return. Manual retries have also caused duplicate reschedules and unauthorized discount promises.

**Dellivery Rescue OS** replaces manual calling with a reliable, auditable recovery pipeline:

1. Ingests NDR events from the rate-limited, flaky TMS (`50/page`, `30 req/min`, random `5xx`, dropped write responses).
2. Starts a reason-specific chat in **English, Hindi (Devanagari), Hinglish, or Tamil script**.
3. Collects & validates a structured outcome (`reattempt`, `address_update` with real pincode serviceability check, `prepaid`, or `rto`) with explicit read-back confirmation.
4. Writes back idempotently with **`Idempotency-Key`** and **lost-response reconciliation** via `GET /v1/shipments/{awb}`.
5. Gives ops a minimalist console with live metrics, full event timelines, and atomic human takeover.

Full discovery analysis (grounded in all 2,000 NDR events, 300 sample conversations, client brief, and kick-off transcript): [docs/discovery.md](docs/discovery.md).

---

## Architecture

```mermaid
flowchart LR
    TMS["TMS Sandbox\n(30 rpm · 50/page · flaky 5xx)"] -->|Poll + Webhook| ING["Idempotent Ingestion"]
    ING --> DB[("PostgreSQL / SQLite\nshipments · conversations\ntms_operations · timeline_events")]
    DB --> SM["Explicit State Machine\n+ Safety Gates"]
    SM <-->|PII-masked JSON| LLM["Gemini 3.5 Flash Lite\n(negation-aware fallback)"]
    SM <--> CHAT["Customer Chat\n(EN · HI · Hinglish · TA)"]
    SM -->|Idempotency-Key +\nGET Reconciliation| TMS
    DB --> OPS["Ops Command Center\n(Next.js 15)"]
```

- **Modular monolith** — zero LangChain, zero vector DB, zero multi-agent overhead.
- **Deterministic authority** — the LLM extracts intent/entities from PII-masked text; Python code enforces every safety rule, date/Sunday constraint, pincode check, confirmation turn, and TMS write.
- Deep dive: [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Core Requirements Coverage

| ID | Requirement | Status | Implementation |
| :--- | :--- | :--- | :--- |
| **M1** | Discovery note (`docs/discovery.md`, ≤ 2 pages) | Done | Verified pilot-pack stats, stakeholders, workflow, RTO/re-attempt/cost KPIs, scope, risks, live TMS schemas |
| **M2** | Resilient TMS client | Live-verified | Per-key `30 rpm` sliding-window limiter, exponential backoff + jitter, `Retry-After` on `429`, `next_page` pagination, `Idempotency-Key` outbox, lost-response `GET` reconciliation |
| **M3** | Multilingual conversation agent | Live-verified | Reason-specific openers, EN/HI/Hinglish/TA, IST `today..+3` & Sunday exclusion, invalid 5-digit & unserviceable pincode rejection, read-back confirmation, 1-reminder cap, polite abuse close |
| **M4** | Write-back & shipment timeline | Live-verified | Real TMS updates (`REATTEMPT_SCHEDULED`, updated `address`, `PREPAID_PENDING`, `RTO_CONFIRMED`, `opted_out`) + immutable per-shipment `timeline_events` |
| **M5** | Operations console | Verified | Filterable NDR Management table, Shipment Details, inline takeover confirmation, operator replies, live KPIs, Analytics, Activity/Monitoring, Customer Chat |
| **M6** | Safety & privacy | Live-verified | PII masked in LLM prompts & scrubbed in JSON logs, SHA-256 `phone_hash` opt-out registry, zero refund/discount promises (+ post-LLM filter), prompt-injection sanitization, `STOP` variants |
| **G1** | Eval harness & ₹/rescued | Verified | `backend/eval/run_eval.py` across 300 sample conversations with outcome accuracy & cost estimate |
| **G2** | Per-brand configuration | Done | Tone, languages, allowed actions, and reminder policy via `/api/ops/brands` and Settings UI |
| **Bonus** | Native HI/TA script + pincode check | Live-verified | Devanagari & Tamil script replies + real `GET /v1/pincodes/{pincode}` check before address writes |

---

## Evaluation API Contract

Gated by `ENABLE_EVAL_ENDPOINTS=true` (exact paths and schemas preserved):

### Start Conversation
```http
POST /api/eval/conversations
Content-Type: application/json

{ "awb": "DLVS45651A7C", "tms_api_key": "<tenant-key>" }
```
```json
{
  "conversation_id": "cnv_96a97b5ebc474db58367d3aa4062ae9f",
  "messages": [{ "text": "Hi! We missed you for your Wakefit order..." }]
}
```

### Send Customer Message (synchronous write-back)
```http
POST /api/eval/conversations/{id}/messages
Content-Type: application/json

{ "text": "Yes, correct" }
```
```json
{
  "messages": [{ "text": "Thank you! Your delivery has been rescheduled for 2026-12-28 (morning)." }]
}
```

---

## Verified Results

| Suite | Command | Result |
| :--- | :--- | :--- |
| Unit & mocked-integration tests | `python backend/tests/test_suite.py` | **14 / 14 passed** (incl. dropped-response reconciliation on all 5 write ops + prompt injection) |
| 300-conversation eval harness | `python backend/eval/run_eval.py --path <sample_conversations.jsonl>` | **300 / 300 (100.0%)**, 11/11 invalid pincodes rejected, **0** promise violations, est. **₹1.57 / rescued** |
| Live HTTP server smoke test | `python backend/tests/smoke_test_server.py` | **23 / 23 passed** (webhook dedupe, Sunday rejection, masked phones, takeover lock, metrics) |
| Full DB customer simulation | `python backend/tests/test_all_shipments.py` | **248 / 248 passed**, 0 promise violations, 224 idempotent writes |
| Live Gemini messy-text suite | `python backend/tests/test_human_text.py live` | **7 / 7 passed** (`gemini-3.5-flash-lite`: negations, `"after 6 pm"`, inline modify, messy address) |
| Live TMS sandbox verification | `python backend/tests/live_tms_check.py` + batch | **126 confirmed writes**; **5 HTTP `500`s & 2 HTTP `429`s recovered automatically**; verified via `GET /v1/shipments/{awb}` |
| Frontend type-check | `npx tsc --noEmit -p frontend/tsconfig.json` | **0 errors** across all routes |

> *Caveat:* `100%` on the 300-conversation harness reflects the template-structured sample dataset. For unseen real-world phrasings, keep `GEMINI_API_KEY` enabled (`gemini-3.5-flash-lite` passed `7/7` unseen messy inputs).

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, HTTPX |
| **Database** | PostgreSQL (production / Docker), SQLite (local dev & unit tests) |
| **AI / NLU** | Google GenAI SDK (`gemini-3.5-flash-lite`) with PII-masked JSON extraction + deterministic fallback |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide Icons |
| **Deployment** | Docker Compose, Railway / Render / Fly.io (backend + Postgres), Vercel (frontend) |

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/            # eval.py, ops.py, chat.py, webhooks.py, health.py
│   │   ├── agent/          # state_machine.py, llm.py, validators.py, guardrails.py, pii.py, language.py, templates.py
│   │   ├── tms/            # client.py, rate_limiter.py, idempotency.py
│   │   ├── services/       # ingestion.py, metrics.py, reminders.py
│   │   ├── core/           # config.py, logging.py (PII scrubber)
│   │   └── db/             # models.py, session.py
│   ├── migrations/         # 001_initial_schema.sql (PostgreSQL)
│   ├── eval/               # run_eval.py (300 sample conversations)
│   ├── tests/              # test_suite.py, smoke_test_server.py, live_tms_check.py, test_human_text.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── public/             # brand-banner.png, logo-full.png, logo-mark.png, favicon.ico
│   └── src/
│       ├── app/            # /, /ndr, /shipments, /shipments/[awb], /analytics, /monitoring, /brands, /chat/[id], icon.png, apple-icon.png
│       ├── components/     # AppShell.tsx (expandable sidebar), ShipmentsTable.tsx, StatusBadge.tsx
│       └── lib/            # api.ts
├── docs/
│   └── discovery.md        # M1 discovery note (≤ 2 pages)
├── ARCHITECTURE.md
├── docker-compose.yml
└── .env.example
```

---

## Quick Start

### 1. Environment Configuration
```bash
cp .env.example .env
```

| Variable | Required | Default | Purpose |
| :--- | :---: | :--- | :--- |
| `DATABASE_URL` | Yes | `sqlite:///./dellivery_rescue.db` | PostgreSQL DSN in production |
| `TMS_BASE_URL` | Yes | `https://d2fx6o52qv8n2b.cloudfront.net` | Dellivery TMS API root |
| `TMS_API_KEY` | Yes | — | Tenant key from `POST /v1/sandbox/tenants` |
| `GEMINI_API_KEY` | Recommended | — | Enables Gemini NLU (deterministic fallback if blank) |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Model used for structured NLU |
| `ENABLE_EVAL_ENDPOINTS` | Yes (prod) | `true` | Enables `/api/eval/*` grader endpoints |
| `CORS_ORIGINS` | Yes (prod) | `http://localhost:3000` | Allowed frontend origins (comma-separated) |

### 2. Run Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Run Frontend
```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Health check: [http://localhost:8000/health](http://localhost:8000/health).

### 4. Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```

---

## Production Deployment

1. **Backend + PostgreSQL** (Railway / Render / Fly.io):
   - Apply `backend/migrations/001_initial_schema.sql` (SQLAlchemy also initializes tables on startup).
   - Set `DATABASE_URL`, `TMS_BASE_URL`, `TMS_API_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `ENABLE_EVAL_ENDPOINTS=true`, and `CORS_ORIGINS=<vercel-url>`.
2. **Frontend** (Vercel):
   - Root directory: `frontend`.
   - Set `NEXT_PUBLIC_API_BASE_URL=<backend-url>`.
3. **Post-deploy verification:**
   - `GET <backend-url>/health` returns `{"status":"ok","database":"ok","eval_endpoints_enabled":true}`.
   - Test both `/api/eval/conversations` and `/{id}/messages` against the deployed URL and verify updated shipment state via `GET /v1/shipments/{awb}`.

---

## Safety & Privacy Guarantees

- **PII protection:** phone numbers, customer names, emails, and stored addresses are masked before any LLM call and scrubbed from JSON logs. Raw phones are never stored in `opt_outs` (only SHA-256 `phone_hash`).
- **No unauthorized promises:** deterministic refusal + post-LLM regex blocker prevent promising discounts, refunds, or free delivery.
- **`STOP` opt-out:** recognized across EN, HI, Hinglish (e.g., `"stop bhejna band karo"`), and TA; persisted globally, synced to TMS `POST /v1/shipments/{awb}/opt-out`, and suppresses all future messages.
- **Abuse & takeover:** abusive chats close politely with zero TMS write-backs; human takeover atomically locks `owner=HUMAN` so bot and operator never collide.

---

## Known Limitations

- **Single-process rate limiter:** `SlidingWindowRateLimiter` is in-process; horizontally scaling backend replicas requires a shared Redis token bucket.
- **Eval API key storage:** `/api/eval/conversations` keeps caller-supplied `tms_api_key` in memory only (never persisted to DB or logs); falls back to `TMS_API_KEY` after process restart.
- **Outbound voice calling:** intentionally omitted because no verified live voice provider is configured.
- **Courier name field:** the TMS NDR payload does not include a separate courier name, so the table displays `Brand` and detected language honestly.

---

## Documentation

- [docs/discovery.md](docs/discovery.md) — client brief analysis, dataset statistics, scope, metrics, risks
- [ARCHITECTURE.md](ARCHITECTURE.md) — state machine, database design, lost-response idempotency protocol
