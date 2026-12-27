# Dellivery Rescue OS

AI-powered COD Non-Delivery Report (NDR) recovery platform with multilingual chat (English, Hindi, Hinglish, Tamil), context-aware Gemini NLU (`gemini-3.5-flash-lite`), explicit safety guardrails, idempotent TMS write-back with lost-response reconciliation, and a minimalist operations command center.

## What's Implemented

| Area | Status | Details |
|---|---|---|
| **M1 Discovery** | Done | [docs/discovery.md](docs/discovery.md) grounded in all 2,000 NDR events, 300 sample conversations, client brief, kick-off transcript, and verified live TMS response shapes |
| **M2 TMS Client** | Live-verified | Async `httpx` client (`backend/app/tms/client.py`) with per-key 30 rpm sliding-window limiter, jittered backoff on `5xx`, `Retry-After` on `429`, `next_page` pagination, `Idempotency-Key` outbox, and lost-response reconciliation via `GET /v1/shipments/{awb}` across all 5 write ops (including `PREPAID_PENDING`) |
| **M3 Conversation Agent** | Live-verified | Explicit state machine (`backend/app/agent/state_machine.py`) + context-aware Gemini NLU (`gemini-3.5-flash-lite`) with negation-aware deterministic fallback; EN/HI/Hinglish/TA; IST `today..+3` & Sunday exclusion; invalid 5-digit & unserviceable pincode rejection; read-back confirmation; 1-reminder cap; polite abuse close |
| **M4 Write-back & Timeline** | Live-verified | Persistent `tms_operations` outbox + immutable `timeline_events` per shipment (`126` confirmed live writes, `1,170` timeline events in local verification run) |
| **M5 Ops Console & Chat** | Verified (`tsc` 0 errors) | Next.js App Router frontend (`frontend/`) with `#F6F6F4`/`#FFFFFF`/`#EB6840` palette & expandable sidebar: Overview (`/`), NDR Management (`/ndr`), Shipments (`/shipments`), Shipment Details + inline takeover confirmation (`/shipments/[awb]`), Analytics (`/analytics`), Activity (`/monitoring`), Settings (`/brands`), Customer Chat (`/chat/[id]`) |
| **M6 Safety** | Live-verified | PII masking before LLM prompts, PII-scrubbed JSON logs, SHA-256 `phone_hash` in `opt_outs`, no refund/discount promises (+ post-LLM output filter), prompt-injection sanitization, `STOP` opt-out in all 4 languages + Hinglish phrases |
| **G1 Eval Harness** | Verified | `backend/eval/run_eval.py` across 300 sample conversations (`300/300`, est. ₹1.57 / rescued shipment in deterministic mode; Gemini token cost tracked live per turn) |
| **G2 Brand Config** | Done | Per-brand tone, languages, allowed actions, and reminder policy via `/api/ops/brands` and `/brands` |
| **Bonus: Native HI/TA + Pincode Check** | Live-verified | Devanagari & Tamil script replies (`DLVBFF3100005`, `DLVBFF3100006`) + real `GET /v1/pincodes/{pincode}` serviceability check before address write-back |

> **Honest status note:** Backend unit/integration tests, 300-conv eval, 248-shipment simulation, live `gemini-3.5-flash-lite` NLU tests, and live hosted TMS sandbox reads/writes are all **executed and verified**. Final cloud deployment (backend + PostgreSQL + Vercel frontend) and live URL smoke testing remain to be completed.

## Evaluation Endpoints (Exact Contract)

Enabled when `ENABLE_EVAL_ENDPOINTS=true`:

- `POST /api/eval/conversations`
  - Request: `{"awb": "...", "tms_api_key": "..."}`
  - Response: `{"conversation_id": "...", "messages": [{"text": "..."}]}`
- `POST /api/eval/conversations/{id}/messages`
  - Request: `{"text": "..."}`
  - Response: `{"messages": [{"text": "..."}]}` (returns **after** any pincode check or TMS write-back completes)

## Verified Test & Live Results

Run locally from repo root:

```bash
# 1. Unit & mocked-integration test suite (14 tests)
python backend/tests/test_suite.py

# 2. Evaluation harness on 300 sample conversations
python backend/eval/run_eval.py --path /path/to/sample_conversations.jsonl

# 3. Live TMS sandbox end-to-end verification
python backend/tests/live_tms_check.py

# 4. Live Gemini messy human-text understanding suite
python backend/tests/test_human_text.py live
```

Actual verified results:
- **Unit & mocked-integration suite (`test_suite.py`):** **`14/14` passed** (PII masking, log scrubbing, prompt-injection defense, `STOP` variants, Sunday/weekday validation, forbidden-promise detector, pagination, `500`/`429` retry, lost-response reconciliation on **all 5 write ops** incl. `PREPAID_PENDING`, eval API contract, unserviceable pincode rejection, reminder dedupe, human takeover lock).
- **300-conversation eval harness (`run_eval.py`):** **`300/300` (100.0%)** across all 9 gold actions (`reattempt` 97/97, `address_update` 55/55 with **11/11 invalid 5-digit pincodes rejected**, `prepaid` 31/31, `rto` 26/26, `no_reply` 21/21, `close_politely` 20/20, `redirect` 18/18, `no_promise` 17/17, `opt_out` 15/15); **0** promise violations; est. **₹1.57 / rescued shipment**.
- **Live HTTP backend smoke test (`smoke_test_server.py`):** **`23/23` passed** against real `uvicorn` (including Sunday rejection on `2026-12-27`, duplicate webhook idempotency, phone masking, live metrics).
- **Full isolated DB customer simulation (`test_all_shipments.py`):** **`248/248` passed**, `0` promise violations, `224` idempotent writes.
- **Live `gemini-3.5-flash-lite` human-text suite (`test_human_text.py live`):** **`7/7` passed** (negated slot + `"after 6 pm"`, inline confirm modification, casual `"sounds good, go ahead"`, negated RTO in EN & Hinglish, mixed promise + reschedule, unformatted address extraction).
- **Live TMS sandbox batch (`run_live_customer_batch.py` + `run_all_live.py`):** **`126` confirmed real TMS writes** (`61` reattempt, `24` address, `16` prepaid, `17` RTO, `8` opt-out); live **5 HTTP `500`s and 2 HTTP `429`s recovered automatically**; verified directly via `GET /v1/shipments/{awb}`.
- **Frontend check:** `tsc --noEmit` **0 errors** across all 8 routes.

## Local Setup & Deployment

1. Copy `.env.example` to `.env` and set `TMS_API_KEY` and `GEMINI_API_KEY` (`GEMINI_MODEL=gemini-3.5-flash-lite`).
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
   - Backend + PostgreSQL: Railway / Render / Fly.io with `DATABASE_URL`, `ENABLE_EVAL_ENDPOINTS=true`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `CORS_ORIGINS=<frontend-url>`.
   - Frontend: Vercel with `NEXT_PUBLIC_API_BASE_URL=<backend-url>`.
   - Verify live: `GET /health`, run both `/api/eval/*` endpoints against the deployed URL, and confirm write-back via `GET /v1/shipments/{awb}`.
