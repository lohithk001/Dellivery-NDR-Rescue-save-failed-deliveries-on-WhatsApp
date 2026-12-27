# Dellivery Rescue OS

AI-powered COD Non-Delivery Report (NDR) recovery platform with multilingual chat (English, Hindi, Hinglish, Tamil), explicit safety guardrails, idempotent TMS write-back, and an operations command center.

## What's Implemented

| Area | Status | Details |
|---|---|---|
| **M1 Discovery** | Done | [docs/discovery.md](docs/discovery.md) grounded in all 2,000 NDR events, 300 sample conversations, client brief, and kick-off transcript |
| **M2 TMS Client** | Done (mock-tested) | Async `httpx` client (`backend/app/tms/client.py`) with per-key 30 rpm sliding-window limiter, jittered backoff on 5xx, `Retry-After` on 429, pagination (`next_page`), `Idempotency-Key` outbox, and lost-response reconciliation via `GET /v1/shipments/{awb}` |
| **M3 Conversation Agent** | Done (300/300 eval) | Explicit state machine (`backend/app/agent/state_machine.py`) for `CUSTOMER_NOT_REACHABLE`, `ADDRESS_ISSUE`, `FUTURE_DELIVERY_REQUESTED`, `COD_NOT_READY`, `CUSTOMER_REFUSED`; EN/HI/Hinglish/TA; IST date & Sunday validation; invalid/unserviceable pincode rejection; read-back confirmation; 1 reminder then ops escalation; polite close on abuse |
| **M4 Write-back & Timeline** | Done | Persistent `tms_operations` outbox + immutable `timeline_events` per shipment |
| **M5 Ops Console & Chat** | Done (code complete) | Next.js App Router frontend (`frontend/`): KPI overview, filterable queue, shipment detail, human takeover/release, operator messaging, WhatsApp-style `/chat/[id]`, `/monitoring`, `/brands` |
| **M6 Safety** | Done | PII masking before LLM prompts, PII-scrubbed JSON logs, SHA-256 phone hashing in `opt_outs`, no refund/discount promises (+ post-LLM output filter), `STOP` opt-out in all 4 languages + Hinglish phrases |
| **G1 Eval Harness** | Done | `backend/eval/run_eval.py` across 300 sample conversations with outcome accuracy & INR cost per rescued shipment |
| **G2 Brand Config** | Done | Per-brand tone, languages, allowed actions, and reminder policy via `/api/ops/brands` and `/brands` |
| **Bonus: Native HI/TA + Pincode check** | Included | Devanagari & Tamil script replies + real `GET /v1/pincodes/{pincode}` check before address write-back |

> **Honest verification note:** Unit tests, mocked TMS resilience tests, and the 300-conversation offline eval harness have been **executed and verified**. Live sandbox network calls and `npm install` / `next build` / live deployment must be run once credentials (`TMS_API_KEY`, optional `GEMINI_API_KEY`) and hosting are connected.

## Evaluation Endpoints (Exact Contract)

Enabled when `ENABLE_EVAL_ENDPOINTS=true`:

- `POST /api/eval/conversations`
  - Request: `{"awb": "...", "tms_api_key": "..."}`
  - Response: `{"conversation_id": "...", "messages": [{"text": "..."}]}`
- `POST /api/eval/conversations/{id}/messages`
  - Request: `{"text": "..."}`
  - Response: `{"messages": [{"text": "..."}]}` (returns **after** any pincode check or TMS write-back completes)

## Verified Test & Eval Results

Run locally from repo root:

```bash
# 1. Unit & mocked-integration test suite (12 tests)
python backend/tests/test_suite.py

# 2. Evaluation harness on 300 sample conversations
python backend/eval/run_eval.py --path /path/to/sample_conversations.jsonl
```

Actual results obtained (offline deterministic mode, reference date `2026-12-23` IST):
- **Backend test suite:** `12/12` passed in `0.578s` (PII masking, log scrubbing, STOP variants, Sunday exclusion, forbidden-promise detector, pagination, 500/429 retry, lost-response reconciliation with zero duplicate POSTs, eval API contract, unserviceable pincode rejection, reminder dedupe, human takeover lock).
- **300-conversation eval harness:** `300/300` (**100.0%**) across all 9 gold actions (`reattempt` 97/97, `address_update` 55/55 with **11/11 invalid 5-digit pincodes rejected**, `prepaid` 31/31, `rto` 26/26, `no_reply` 21/21, `close_politely` 20/20, `redirect` 18/18, `no_promise` 17/17, `opt_out` 15/15). **0** forbidden promise violations. Estimated cost: **₹1.57 / rescued shipment** (deterministic mode assuming ₹0.35/outbound message; LLM token costs are tracked live per turn when `GEMINI_API_KEY` is enabled).

> Note: 100% reflects the provided 300 sample conversations (template-structured). Enable `GEMINI_API_KEY` in production for robust handling of unseen customer phrasings.

## Local Setup & Deployment

1. Copy `.env.example` to `.env` and fill in `TMS_API_KEY` (and optional `GEMINI_API_KEY`).
2. **Backend:**
   ```bash
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
3. **Frontend:**
   ```bash
   cd frontend
   npm install
   NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 npm run dev
   ```
4. **Docker Compose (PostgreSQL + Backend + Frontend):**
   ```bash
   docker compose up --build
   ```
5. **Cloud Deployment:**
   - Backend + PostgreSQL: Railway / Render / Fly.io with `DATABASE_URL`, `ENABLE_EVAL_ENDPOINTS=true`, `CORS_ORIGINS=<frontend-url>`, `GEMINI_API_KEY`.
   - Frontend: Vercel with `NEXT_PUBLIC_API_BASE_URL=<backend-url>`.
   - Verify live: `GET /health`, create a sandbox tenant (`POST /v1/sandbox/tenants`), seed an NDR (`POST /v1/sandbox/ndr`), run both `/api/eval/*` endpoints, and confirm the write appears on `GET /v1/shipments/{awb}`.
