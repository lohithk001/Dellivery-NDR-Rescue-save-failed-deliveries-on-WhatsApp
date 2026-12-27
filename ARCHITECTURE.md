# Architecture — Dellivery Rescue OS

A modular monolith built for a 5-day FDE pilot. Designed for reliability over hype: no LangChain, no vector DB, no multi-agent graph, and zero LLM-driven backend side effects.

## 1. System Flow

```text
TMS Sandbox (30 rpm, 50/page, flaky 5xx, dropped write responses)
    ├── Reliable Poller (POST /api/ops/poll or background loop)
    ├── Webhook Receiver (POST /api/webhooks/tms)
    └── Eval Start Hook (POST /api/eval/conversations)
                │
                ▼
     Idempotent Ingestion (app/services/ingestion.py)
                │
                ▼
   Persistent DB (PostgreSQL in prod / SQLite in local tests)
   shipments · conversations · messages · timeline_events
   tms_operations (outbox) · opt_outs · tms_request_logs
   poller_cursors · brand_configs
                │
                ▼
   Explicit State Machine (app/agent/state_machine.py)
   ├── Safety Gates: Human lock → Opt-out → STOP → Abuse → No-promise → Redirect
   ├── Language Detection (EN / HI / Hinglish / TA)
   ├── Deterministic Validators (IST dates, no Sundays, slots, 6-digit pincode)
   ├── Optional Gemini API NLU (PII-masked prompt, JSON schema, cost tracking)
   └── Pincode Serviceability Check (GET /v1/pincodes/{pincode})
                │
                ▼
   Read-Back Confirmation → Idempotent TMS Write-Back (app/tms/client.py)
   ├── Sliding-window rate limiter (≤ 30 req/min per API key)
   ├── Exponential backoff + jitter on 5xx; Retry-After on 429
   ├── Deterministic Idempotency-Key header per logical operation
   └── Lost-response reconciliation via GET /v1/shipments/{awb} before retry
                │
                ▼
   Ops Command Center & WhatsApp-Style Chat (frontend/ Next.js)
```

## 2. Database Design
Schema mirrors `backend/migrations/001_initial_schema.sql` and `backend/app/db/models.py`:
- **`shipments`**: Core NDR record + operational lifecycle (`OPEN`, `CONTACTED`, `IN_PROGRESS`, `AWAITING_CONFIRMATION`, `RESOLVED`, `RTO_CONFIRMED`, `OPTED_OUT`, `CLOSED_ABUSE`, `ESCALATED_OPS`, `HUMAN_TAKEOVER`). Raw customer phone stored only here (never logged or sent to LLM).
- **`conversations`**: Explicit state machine (`AWAITING_ACTION`, `COLLECTING_DETAILS`, `AWAITING_CONFIRMATION`, `WRITING_TMS`, `RESOLVED_*`, `OPTED_OUT`, `CLOSED_ABUSE`, `ESCALATED_OPS`) and atomic `owner` (`BOT` | `HUMAN`) lock.
- **`messages`**: Full transcript with sender, language, `is_reminder`, `llm_model`, token counts, and `cost_inr`.
- **`timeline_events`**: Append-only audit log with `actor`, `execution_status`, `correlation_id`, and PII-scrubbed JSON metadata.
- **`tms_operations`**: Persistent idempotency outbox with unique `idempotency_key`, `attempts`, `status` (`PENDING`, `IN_FLIGHT`, `AMBIGUOUS`, `SUCCEEDED`, `FAILED`), and `reconciled` flag.
- **`opt_outs`**: Stores SHA-256 `phone_hash` (never raw phone) for permanent cross-shipment suppression.
- **`tms_request_logs`**: PII-free telemetry for outbound TMS requests (normalized path patterns like `/v1/shipments/{awb}`).
- **`brand_configs`**: Per-brand tone, languages, allowed actions, and reminder/escalation policies (G2).

## 3. Conversation State Machine & Safety Priority
Every inbound customer message passes through ordered deterministic gates before any NLU or action executes:
1. **`owner == "HUMAN"`**: Record message, stay silent (prevents bot/human collision).
2. **Already `OPTED_OUT`**: Record message, return `[]` (never message again).
3. **`STOP` / opt-out detection** (EN, HI, Hinglish incl. `"stop bhejna band karo"`, TA): Persist `OptOut` phone hash, call `POST /v1/shipments/{awb}/opt-out` with `Idempotency-Key`, send one polite confirmation, close permanently.
4. **Abuse / hostility**: Transition to `CLOSED_ABUSE`, **no TMS write-back**, close politely with ops support contact.
5. **Discount / refund / free-delivery bait**: Respond with strict refusal offering re-attempt or return.
6. **Off-topic query**: Redirect back to the delivery while preserving conversation state.
7. **Confirmation (`AWAITING_CONFIRMATION`)**: On YES → execute idempotent TMS write-back synchronously before returning. On NO → clear pending action and re-collect.
8. **Extraction + validation**: Reject invalid 5-digit pincodes, check serviceability via `GET /v1/pincodes/{pincode}`, reject Sundays and out-of-window dates (`today` to `+3 days` IST), ask one missing field at a time, read back for confirmation.
9. **Post-LLM output guardrail**: `contains_forbidden_promise()` blocks any reply containing unauthorized discount, refund, or free-delivery promises.

## 4. Lost-Response Idempotency Strategy
When a `POST` write encounters a timeout, dropped connection, or `5xx`:
1. `TMSOperation` transitions to `AMBIGUOUS` in Postgres (never silently dropped).
2. Client calls `GET /v1/shipments/{awb}` to check whether the write already landed in shipment status or timeline.
3. **If confirmed landed:** mark `SUCCEEDED` with `reconciled=True`, write `TMS_WRITE_RECONCILED` timeline event, return success — **zero duplicate `POST`**.
4. **If not confirmed landed:** retry with exponential backoff + jitter using the **exact same `Idempotency-Key` header** (`dlv-<op>-<sha256[:32]>`).
5. If retries exhaust, keep status `AMBIGUOUS`, transition conversation to `ESCALATED_OPS` (never pretend it succeeded), and surface it on `/monitoring`.

## 5. Known Limitations & Trade-Offs
- **TMS response-schema defensiveness:** Live sandbox tenant response shapes were not probed in this offline build; `extract_ndr_items`, `check_write_landed`, and `parse_serviceability_response` handle common documented shapes defensively and should be verified against a live sandbox key during deployment.
- **In-memory eval key map:** `/api/eval/conversations` keeps the caller-supplied `tms_api_key` in memory only (never stored in Postgres or logs). If the backend restarts mid-eval, it falls back to `TMS_API_KEY` from env.
- **Local vs. Prod DB:** Unit/eval tests run on SQLite for speed and zero setup; production uses PostgreSQL via `DATABASE_URL`.
- **Single-process rate limiter:** `SlidingWindowRateLimiter` is in-process; horizontally scaling to multiple backend workers would require a shared Redis token bucket.
- **LLM cost & fallback:** When `GEMINI_API_KEY` is unset, the agent uses deterministic parsing (`llm_model="deterministic_fallback"`). On unseen phrasings in live traffic, enable `GEMINI_API_KEY` for structured JSON extraction.
- **Voice calling:** Not implemented (no verified voice provider configured; excluded rather than faked).
