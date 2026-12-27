# Dellivery NDR Rescue — Discovery Note

**Status:** Verified end-to-end (Pilot pack + TMS API contract + **live sandbox response shapes & write-back verified**)  
**Pilot Owner:** Ritu Malhotra (Head of Last-Mile Operations, Dellivery) | **Engagement:** 5-day FDE pilot

---

## 1. Users & Stakeholders
- **NDR Customers (COD buyers across 10 cities):** Receive chat outreach after a failed delivery; reply in English, Hinglish (Roman script), Hindi (Devanagari), or Tamil (Tamil script). ~30.6% have no `preferred_language` recorded.
- **Gurugram NDR Desk Agents (40-person team) & Fatima (NDR Desk Lead):** Handle escalations, non-replies (after 1 reminder), abusive chats, and manual takeovers. Need a single filterable screen replacing spreadsheets.
- **Ritu Malhotra (Head of Last-Mile Ops):** Needs live rescue visibility, SLA tracking, and **cost per rescued shipment ≤ ₹10** to justify rollout to finance.
- **Karan (TMS Engineer):** Owns the rate-limited legacy TMS API (30 req/min, paginated at 50/page, intermittent 500s, unreliable webhooks).
- **D2C Brands (2,000 total; 10 in pilot seed data):** Absorb ₹150–₹200 two-way freight per RTO; strictly prohibit unauthorized discounts, refunds, or free-delivery promises.
- **Legal / Compliance:** Bans customer phone numbers and addresses in third-party AI logs; mandates immediate, permanent `STOP` opt-out.

## 2. Existing Workflow & Current Problems
1. Courier marks a COD shipment failed (NDR) in the TMS → ~18% of all COD orders fail on first attempt.
2. Gurugram ops desk pulls NDRs into a spreadsheet and manually phones customers.
3. **Only ~35% are reached**, often after the courier has already initiated return-to-origin (RTO).
4. Manual errors cause costly penalties: e.g., duplicate reschedule calls placed the same shipment twice in a courier's run; a desk agent once promised 10% off and the brand billed Dellivery.
5. **Key data baseline (`ndr_events.jsonl`, n = 2,000, verified):**
   - `reason_code`: `CUSTOMER_NOT_REACHABLE` 757 (37.9%), `ADDRESS_ISSUE` 462 (23.1% — pincode mismatch 176, missing house no. 151, landmark needed 135), `FUTURE_DELIVERY_REQUESTED` 270 (13.5%), `CUSTOMER_REFUSED` 266 (13.3% — refused at door 136, says not ordered 130), `COD_NOT_READY` 245 (12.2%).
   - `attempt_no`: Attempt 1 (985, 49.3%), Attempt 2 (1,015, 50.8%). `payment_mode`: 100% COD (₹199–₹1,649; median ₹899, mean ₹926.25).
   - `preferred_language`: `hi` 675 (33.8%), `null` 613 (30.6%), `en` 452 (22.6%), `ta` 260 (13.0%).
   - Coverage: 10 brands, 10 cities (Bengaluru, Chennai, Coimbatore, Delhi, Hyderabad, Jaipur, Lucknow, Mumbai, Patna, Pune), 7 SKU categories, 0 duplicate AWBs/NDR IDs, 0 malformed 10-digit mobiles/6-digit pincodes in seed events.

## 3. Proposed Workflow
`TMS Polling (50/page, 30 rpm cap) + optional Webhook` → `Durable Ingestion (Postgres)` → `PII-Redacted Multilingual Agent + Deterministic State Machine` → `WhatsApp-Style Customer Chat` → `Explicit Read-Back Confirmation` → `Idempotent TMS Write-Back (Idempotency-Key + Reconciliation)` → `Persistent Shipment Timeline & Ops Command Center`

- **Reason-specific recovery (`sample_conversations.jsonl`, n = 300, verified):**
  - `CUSTOMER_NOT_REACHABLE` / `FUTURE_DELIVERY_REQUESTED` → re-attempt slot (today to +3 days, **no Sundays**, `morning` / `afternoon` / `evening`).
  - `ADDRESS_ISSUE` → collect house number, landmark, and 6-digit pincode (verify serviceability via TMS pincode endpoint before writing; 11/55 sample address updates include invalid 5-digit pincodes to reject).
  - `COD_NOT_READY` → offer prepaid switch (TMS sends payment link; never collect payment credentials).
  - `CUSTOMER_REFUSED` (including *"not ordered"*) → clarify once if appropriate; never argue; confirm RTO if insisted.
  - Cross-cutting: 1 reminder on silence then escalate to ops; immediate opt-out on `STOP` (any language/case, including phrases like *"stop bhejna band karo"*); polite close without write-back on abuse; redirect off-topic queries; refuse refund/discount promises.

## 4. Success Metrics
| Metric | Baseline | 4-Week Pilot Target | Definition / Denominator |
|---|---|---|---|
| RTO rate (pilot brands) | 31% | **< 24%** | RTO-confirmed shipments / total COD shipments (pilot brands) |
| Re-attempt success | Unknown | **> 70%** | Delivered on next attempt / rescheduled re-attempts |
| First-contact SLA | Spreadsheet delay | **≤ 30 min** | NDR `attempted_at` to first outbound chat message |
| Median time to resolve | Manual/late | **< 2 hrs** | First outbound message to terminal outcome written to TMS |
| Ops rescue % (dashboard) | ~35% reached | Track live | Rescued (`reattempt`, `address_update`, `prepaid`) / contacted NDRs |
| Cost per rescued shipment | Manual desk | **≤ ₹10** | Total LLM API + messaging cost / rescued shipments |

## 5. Scope & Non-Scope
- **In Scope (5-day pilot):** TMS poller + resilient async client (retries, backoff, 30 rpm limiter, pagination, `Idempotency-Key` + lost-response reconciliation); WhatsApp-style web chat; multilingual agent (EN, HI, Hinglish, TA) with explicit state machine; exact read-back confirmation; TMS write-back + pincode check + opt-out + prepaid trigger (subject to verified TMS docs); persistent per-shipment timeline; Ops Console (overview metrics, filters, chat view, human takeover, monitoring); PII masking in LLM prompts/logs; safety guardrails & `STOP` opt-out; eval endpoints (`/api/eval/conversations`, `/{id}/messages`); eval harness over 300 sample conversations.
- **Non-Scope (5-day pilot):** Live Meta WhatsApp Business API approval / BSP onboarding; payment gateway integration (TMS sends payment link); automated refund/discount workflows; live outbound voice calling (unless a verified provider is configured post-MVP); brand ERP/OMS integrations; multi-agent frameworks or vector DBs.

## 6. Key Risks & Mitigations
| Risk | Mitigation |
|---|---|
| **Duplicate reschedule on dropped TMS write response** (courier penalty) | Deterministic `Idempotency-Key` per logical operation, persistent `tms_operations` state table, and read-before-retry reconciliation against TMS state. |
| **TMS rate limit (30 req/min) & random 500s** | Token-bucket/sliding-window limiter per API key, exponential backoff + jitter, bounded retries, durable cursor-based polling. |
| **PII leakage to third-party AI logs** | Mask phone, name, and address tokens before LLM calls and in structured logs; store raw PII only in Postgres. |
| **Unauthorized promises / prompt injection** | Deterministic policy guardrails post-LLM + strict Pydantic action validation; LLM never calls TMS directly. |
| **Missing `preferred_language` (30.6% null)** | Default neutral/bilingual opener (respecting city hint if needed), then dynamically lock to customer's reply language/script. |
| **Sunday / invalid slot or pincode writes** | Server-side date validator (`today..today+3`, no Sundays, fixed slots) and regex + TMS pincode serviceability check prior to write-back. |
| **Bot-human message collision during takeover** | Atomic `conversation_owner` lock (`BOT` vs `HUMAN`); orchestrator checks state before every send and eval reply. |
| **Eval cost overrun (> ₹10 / rescued)** | Deterministic fast-paths for exact `STOP`/confirmations, concise prompts, token/cost logging per turn in eval harness. |

## 7. Verified TMS Contract, Assumptions & Unresolved Questions
- **VERIFIED TMS Endpoints (`https://d2fx6o52qv8n2b.cloudfront.net`, auth `Authorization: Bearer <key>`, limit `30 req/min` per key with `429` + `Retry-After`, retry `5xx`, writes accept `Idempotency-Key`):**
  - `POST /v1/sandbox/tenants` `{"name"}` — create sandbox key; `POST /v1/sandbox/ndr` `{"reason_code","language","customer_name"}` — seed test NDR.
  - `GET /v1/ndr?status=open|closed&page=1&per_page=50` (`next_page: null` at end; `?awb=` filter); `GET /v1/shipments/{awb}`; `GET /v1/pincodes/{pincode}`.
  - Writes: `POST /v1/shipments/{awb}/reattempt` (`date`, `slot`, `note`), `/address` (`line1`, `landmark`, `city`, `pincode`), `/payment-mode` (`{"mode":"prepaid"}`), `/rto` (`{"reason"}`), `/opt-out` (`{}`); `POST /v1/webhooks` (`{"url"}` for `ndr.created`).
- **VERIFIED Live Sandbox Response Shapes (`2026-12-27`):**
  - `POST /v1/sandbox/tenants` → `{"tenant_id", "api_key", "ndr_events": 2000}`.
  - `GET /v1/ndr?status=open&page=1&per_page=N` → `{"data": [...], "page", "per_page", "total", "next_page"}`.
  - `GET /v1/pincodes/{pincode}` → `{"pincode", "valid", "serviceable"}` (`560038` → `true`, `999999` → `false`).
  - `GET /v1/shipments/{awb}` → `{"awb", "brand", "status", "payment_mode", "cod_amount", "address", "next_attempt": {"date","slot"}, "opted_out", "timeline": [{"at","event","detail"}]}`.
  - Live `POST /api/eval/conversations` + `/{id}/messages` confirmed `REATTEMPT_SCHEDULED` written to TMS (`DLVS45651A7C`, `2026-12-28 morning`).
- **UNKNOWN:** Webhook signature header; handling policy for `attempt_no >= 3`.
- **UNKNOWN:** Baseline re-attempt success rate and current cost per rescued shipment of the 40-person Gurugram desk.
- **ASSUMPTION:** Re-attempt dates (`today` to `+3 days` in `Asia/Kolkata`, excluding Sundays) drive validation; when `today + offset` lands on Sunday, the bot explains and offers the next valid day within the window.
- **ASSUMPTION:** `sample_conversations.jsonl` covers 5 of 10 seed brands (`Bewakoof`, `Mamaearth`, `Plum`, `Snitch`, `boAt`); behavior must generalize cleanly to the remaining 5 brands (`Bombay Shaving Co`, `Lenskart Lite`, `Sugar Cosmetics`, `The Souled Store`, `Wakefit`).
- **ASSUMPTION:** For `ADDRESS_ISSUE`, stored customer PII (name, phone, original address) is masked before LLM calls; new customer-provided address updates are extracted/validated cleanly (`line1`, `landmark`, 6-digit `pincode` checked via `/v1/pincodes/{pincode}`) and explicitly confirmed before TMS write-back.
