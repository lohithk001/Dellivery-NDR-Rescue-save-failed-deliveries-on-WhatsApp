"""Resilient async client for the Dellivery TMS API.

Features:
- Per-request tenant API key scoping (critical for /api/eval/conversations)
- Shared sliding-window rate limiter (<= 30 req/min per key)
- Bounded retries with exponential backoff + jitter on 5xx and timeouts
- Honors Retry-After on HTTP 429
- Idempotency-Key header on all mutating writes
- Lost-response reconciliation via GET /v1/shipments/{awb} before retrying writes
- PII-free request telemetry persisted to tms_request_logs when DB session is provided
"""

from __future__ import annotations

import asyncio
import random
import time
import uuid
from dataclasses import dataclass
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger, scrub_text
from app.db.models import TMSOperation, TMSRequestLog, TimelineEvent
from app.tms.idempotency import (
    build_idempotency_key,
    check_write_landed,
    parse_serviceability_response,
)
from app.tms.rate_limiter import SlidingWindowRateLimiter, get_shared_rate_limiter

logger = get_logger(__name__)

_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
_AMBIGUOUS_WRITE_STATUSES = frozenset({500, 502, 503, 504})


class TMSError(Exception):
    """Base error raised by the TMS client."""

    def __init__(self, message: str, status_code: int | None = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class TMSNotFoundError(TMSError):
    pass


class TMSValidationError(TMSError):
    pass


class TMSAmbiguousWriteError(TMSError):
    """Raised when a write timed out or returned 5xx and reconciliation could not confirm."""


@dataclass
class WriteResult:
    operation_id: str | None
    idempotency_key: str
    status: str  # SUCCEEDED | FAILED | AMBIGUOUS
    reconciled: bool
    deduplicated: bool
    attempts: int
    http_status: int | None
    response: dict[str, Any] | None
    error: str | None = None


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        return max(0.1, min(60.0, float(header_value.strip())))
    except ValueError:
        return None


def _path_pattern(path: str) -> str:
    """Normalize paths so telemetry never stores AWBs or pincodes."""
    parts = path.strip("/").split("/")
    out = []
    for i, part in enumerate(parts):
        if i > 0 and parts[i - 1] == "shipments":
            out.append("{awb}")
        elif i > 0 and parts[i - 1] == "pincodes":
            out.append("{pincode}")
        else:
            out.append(part)
    return "/" + "/".join(out)


class TMSClient:
    """Async client scoped to a base URL and tenant API key."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        backoff_base: float = 0.4,
        backoff_cap: float = 8.0,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.tms_base_url).rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.tms_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.tms_max_retries
        self.rate_limiter = rate_limiter or get_shared_rate_limiter(settings.tms_rate_limit_per_minute)
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self._transport = transport

    def _headers(self, *, correlation_id: str, idempotency_key: str | None = None, auth: bool = True) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Correlation-ID": correlation_id,
        }
        if auth and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _record_request_log(
        self,
        db: Session | None,
        *,
        method: str,
        path: str,
        status_code: int | None,
        latency_ms: int,
        attempt: int,
        correlation_id: str,
        error_summary: str | None = None,
    ) -> None:
        if db is None:
            return
        try:
            db.add(
                TMSRequestLog(
                    method=method,
                    path_pattern=_path_pattern(path),
                    status_code=status_code,
                    latency_ms=latency_ms,
                    attempt=attempt,
                    correlation_id=correlation_id,
                    error_summary=scrub_text(error_summary)[:240] if error_summary else None,
                )
            )
            db.flush()
        except Exception as exc:
            logger.warning("Failed to record TMSRequestLog", extra={"extra_data": {"error": str(exc)}})

    def _backoff_delay(self, attempt: int, retry_after: float | None = None) -> float:
        if retry_after is not None:
            return retry_after
        base = min(self.backoff_cap, self.backoff_base * (2 ** max(0, attempt - 1)))
        jitter = random.uniform(0.0, base * 0.35)
        return base + jitter

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        auth: bool = True,
        db: Session | None = None,
        correlation_id: str | None = None,
        max_retries_override: int | None = None,
    ) -> tuple[int, Any]:
        cid = correlation_id or uuid.uuid4().hex[:16]
        retries = self.max_retries if max_retries_override is None else max_retries_override
        url = f"{self.base_url}{path}"
        headers = self._headers(correlation_id=cid, idempotency_key=idempotency_key, auth=auth)

        last_exc: Exception | None = None
        async with httpx.AsyncClient(timeout=self.timeout_seconds, transport=self._transport) as client:
            for attempt in range(1, retries + 2):
                if auth:
                    await self.rate_limiter.acquire(self.api_key)
                t0 = time.monotonic()
                status_code: int | None = None
                try:
                    resp = await client.request(method, url, params=params, json=json_body, headers=headers)
                    status_code = resp.status_code
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    self._record_request_log(
                        db,
                        method=method,
                        path=path,
                        status_code=status_code,
                        latency_ms=latency_ms,
                        attempt=attempt,
                        correlation_id=cid,
                        error_summary=None if status_code < 400 else f"HTTP {status_code}",
                    )
                    if status_code < 400:
                        if not resp.content:
                            return status_code, {}
                        try:
                            return status_code, resp.json()
                        except ValueError:
                            return status_code, {"raw": resp.text}

                    if status_code == 404:
                        raise TMSNotFoundError(f"TMS 404 on {_path_pattern(path)}", status_code=404, payload=self._safe_json(resp))
                    if status_code in {400, 401, 403, 409, 422}:
                        raise TMSValidationError(
                            f"TMS {status_code} on {_path_pattern(path)}",
                            status_code=status_code,
                            payload=self._safe_json(resp),
                        )
                    if status_code in _RETRYABLE_STATUSES and attempt <= retries:
                        delay = self._backoff_delay(
                            attempt,
                            retry_after=_parse_retry_after(resp.headers.get("Retry-After")) if status_code == 429 else None,
                        )
                        logger.warning(
                            "TMS retryable response",
                            extra={
                                "extra_data": {
                                    "method": method,
                                    "path": _path_pattern(path),
                                    "status_code": status_code,
                                    "attempt": attempt,
                                    "sleep_s": round(delay, 2),
                                    "cid": cid,
                                }
                            },
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise TMSError(
                        f"TMS HTTP {status_code} on {_path_pattern(path)}",
                        status_code=status_code,
                        payload=self._safe_json(resp),
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    last_exc = exc
                    self._record_request_log(
                        db,
                        method=method,
                        path=path,
                        status_code=None,
                        latency_ms=latency_ms,
                        attempt=attempt,
                        correlation_id=cid,
                        error_summary=type(exc).__name__,
                    )
                    if attempt <= retries:
                        delay = self._backoff_delay(attempt)
                        logger.warning(
                            "TMS transport/timeout error; retrying",
                            extra={
                                "extra_data": {
                                    "method": method,
                                    "path": _path_pattern(path),
                                    "error": type(exc).__name__,
                                    "attempt": attempt,
                                    "sleep_s": round(delay, 2),
                                    "cid": cid,
                                }
                            },
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise TMSError(f"TMS network error after {attempt} attempts: {type(exc).__name__}") from last_exc

        raise TMSError(f"TMS request exhausted retries: {type(last_exc).__name__ if last_exc else 'unknown'}")

    @staticmethod
    def _safe_json(resp: httpx.Response) -> Any:
        try:
            return resp.json()
        except ValueError:
            return resp.text[:300]

    # ------------------------------------------------------------------
    # Sandbox helpers
    # ------------------------------------------------------------------
    async def create_sandbox_tenant(self, name: str) -> dict[str, Any]:
        _, data = await self._request("POST", "/v1/sandbox/tenants", json_body={"name": name}, auth=False)
        return data if isinstance(data, dict) else {"data": data}

    async def create_sandbox_ndr(
        self,
        *,
        reason_code: str,
        language: str | None = None,
        customer_name: str | None = None,
        db: Session | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"reason_code": reason_code}
        if language:
            body["language"] = language
        if customer_name:
            body["customer_name"] = customer_name
        _, data = await self._request("POST", "/v1/sandbox/ndr", json_body=body, db=db)
        return data if isinstance(data, dict) else {"data": data}

    # ------------------------------------------------------------------
    # Reads (paginated feed, shipment detail, pincode serviceability)
    # ------------------------------------------------------------------
    async def list_ndr(
        self,
        *,
        status: str = "open",
        page: int = 1,
        per_page: int = 50,
        awb: str | None = None,
        db: Session | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "per_page": min(50, max(1, per_page))}
        if awb:
            params["awb"] = awb
        else:
            params["status"] = status
        _, data = await self._request("GET", "/v1/ndr", params=params, db=db)
        return data if isinstance(data, dict) else {"items": data if isinstance(data, list) else [], "next_page": None}

    @staticmethod
    def extract_ndr_items(page_payload: dict[str, Any]) -> list[dict[str, Any]]:
        for key in ("items", "data", "results", "ndrs", "events"):
            val = page_payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        # Some APIs return a single NDR object directly on ?awb=
        if "awb" in page_payload and "reason_code" in page_payload:
            return [page_payload]
        return []

    async def iter_all_ndr(
        self,
        *,
        status: str = "open",
        per_page: int = 50,
        max_pages: int = 100,
        db: Session | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        page = 1
        seen_pages: set[int] = set()
        while page <= max_pages and page not in seen_pages:
            seen_pages.add(page)
            payload = await self.list_ndr(status=status, page=page, per_page=per_page, db=db)
            items = self.extract_ndr_items(payload)
            for item in items:
                yield item
            next_page = payload.get("next_page")
            if not next_page or not items:
                break
            try:
                page = int(next_page)
            except (TypeError, ValueError):
                break

    async def get_ndr_by_awb(self, awb: str, *, db: Session | None = None) -> dict[str, Any] | None:
        # Try both open and unspecified/closed filters cleanly
        for params in ({"awb": awb}, {"awb": awb, "status": "open"}, {"awb": awb, "status": "closed"}):
            try:
                _, data = await self._request("GET", "/v1/ndr", params=params, db=db)
                if isinstance(data, dict):
                    items = self.extract_ndr_items(data)
                    for item in items:
                        if str(item.get("awb", "")).strip() == awb.strip():
                            return item
                    if items:
                        return items[0]
            except TMSNotFoundError:
                continue
        return None

    async def get_shipment(self, awb: str, *, db: Session | None = None) -> dict[str, Any]:
        safe_awb = quote(awb.strip(), safe="")
        _, data = await self._request("GET", f"/v1/shipments/{safe_awb}", db=db)
        return data if isinstance(data, dict) else {"data": data}

    async def check_pincode(self, pincode: str, *, db: Session | None = None) -> tuple[bool | None, dict[str, Any]]:
        """Call GET /v1/pincodes/{pincode} and return (serviceable_bool_or_none, raw_response)."""
        safe_pin = quote(pincode.strip(), safe="")
        try:
            _, data = await self._request("GET", f"/v1/pincodes/{safe_pin}", db=db)
            raw = data if isinstance(data, dict) else {"raw": data}
            return parse_serviceability_response(raw), raw
        except TMSNotFoundError as exc:
            return False, {"serviceable": False, "error": str(exc)}

    async def register_webhook(self, url: str, *, db: Session | None = None) -> dict[str, Any]:
        _, data = await self._request("POST", "/v1/webhooks", json_body={"url": url}, db=db)
        return data if isinstance(data, dict) else {"data": data}

    # ------------------------------------------------------------------
    # Idempotent Writes with Lost-Response Reconciliation
    # ------------------------------------------------------------------
    async def execute_idempotent_write(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        operation_type: str,
        path: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        correlation_id: str | None = None,
    ) -> WriteResult:
        """Execute a TMS write with persistent outbox + reconciliation on ambiguous outcomes.

        Guarantees:
        - Duplicate calls with the same logical operation never fire a second write if already SUCCEEDED.
        - Dropped responses / timeouts / 5xx trigger a GET /v1/shipments/{awb} reconciliation check
          BEFORE retrying with the EXACT SAME Idempotency-Key.
        """
        cid = correlation_id or uuid.uuid4().hex[:16]
        idem_key = idempotency_key or build_idempotency_key(awb, operation_type, payload)

        op: TMSOperation | None = None
        if db is not None and shipment_id is not None:
            op = db.query(TMSOperation).filter(TMSOperation.idempotency_key == idem_key).first()
            if op is not None and op.status == "SUCCEEDED":
                logger.info(
                    "Deduplicated TMS write (already succeeded)",
                    extra={"extra_data": {"op_type": operation_type, "idem_key": idem_key, "cid": cid}},
                )
                return WriteResult(
                    operation_id=op.id,
                    idempotency_key=idem_key,
                    status="SUCCEEDED",
                    reconciled=op.reconciled,
                    deduplicated=True,
                    attempts=op.attempts,
                    http_status=op.last_http_status,
                    response=op.response_json,
                )
            if op is None:
                op = TMSOperation(
                    idempotency_key=idem_key,
                    shipment_id=shipment_id,
                    awb=awb,
                    operation_type=operation_type,
                    request_payload=payload,
                    status="PENDING",
                    attempts=0,
                    correlation_id=cid,
                )
                db.add(op)
                db.flush()

        max_write_attempts = self.max_retries + 1
        last_error: str | None = None
        last_status: int | None = None
        url = f"{self.base_url}{path}"
        headers = self._headers(correlation_id=cid, idempotency_key=idem_key, auth=True)

        async with httpx.AsyncClient(timeout=self.timeout_seconds, transport=self._transport) as client:
            for attempt in range(1, max_write_attempts + 1):
                if op is not None and db is not None:
                    op.status = "IN_FLIGHT"
                    op.attempts += 1
                    db.flush()
                    db.commit()

                await self.rate_limiter.acquire(self.api_key)
                t0 = time.monotonic()
                try:
                    resp = await client.post(url, json=payload, headers=headers)
                    last_status = resp.status_code
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    self._record_request_log(
                        db,
                        method="POST",
                        path=path,
                        status_code=last_status,
                        latency_ms=latency_ms,
                        attempt=attempt,
                        correlation_id=cid,
                        error_summary=None if last_status < 400 else f"HTTP {last_status}",
                    )

                    if last_status < 400:
                        data = self._safe_json(resp) if resp.content else {}
                        resp_dict = data if isinstance(data, dict) else {"data": data}
                        if op is not None and db is not None:
                            op.status = "SUCCEEDED"
                            op.last_http_status = last_status
                            op.response_json = resp_dict
                            op.last_error = None
                            db.add(
                                TimelineEvent(
                                    shipment_id=shipment_id,
                                    awb=awb,
                                    event_type="TMS_WRITE_SUCCEEDED",
                                    actor="TMS",
                                    execution_status="OK",
                                    correlation_id=cid,
                                    metadata_json={
                                        "operation_type": operation_type,
                                        "idempotency_key": idem_key,
                                        "http_status": last_status,
                                        "attempts": op.attempts,
                                    },
                                )
                            )
                            db.commit()
                        return WriteResult(
                            operation_id=op.id if op else None,
                            idempotency_key=idem_key,
                            status="SUCCEEDED",
                            reconciled=False,
                            deduplicated=False,
                            attempts=op.attempts if op else attempt,
                            http_status=last_status,
                            response=resp_dict,
                        )

                    # Rate limit: safe to wait and retry (request was NOT processed)
                    if last_status == 429 and attempt < max_write_attempts:
                        delay = self._backoff_delay(attempt, retry_after=_parse_retry_after(resp.headers.get("Retry-After")))
                        if op is not None and db is not None:
                            op.last_http_status = 429
                            op.last_error = "HTTP 429 rate limited"
                            db.commit()
                        await asyncio.sleep(delay)
                        continue

                    # Non-retryable 4xx
                    if last_status < 500:
                        last_error = f"HTTP {last_status}: {scrub_text(str(self._safe_json(resp)))[:200]}"
                        if op is not None and db is not None:
                            op.status = "FAILED"
                            op.last_http_status = last_status
                            op.last_error = last_error
                            db.add(
                                TimelineEvent(
                                    shipment_id=shipment_id,
                                    awb=awb,
                                    event_type="TMS_WRITE_FAILED",
                                    actor="TMS",
                                    execution_status="FAILED",
                                    correlation_id=cid,
                                    metadata_json={
                                        "operation_type": operation_type,
                                        "idempotency_key": idem_key,
                                        "http_status": last_status,
                                        "error": last_error,
                                    },
                                )
                            )
                            db.commit()
                        return WriteResult(
                            operation_id=op.id if op else None,
                            idempotency_key=idem_key,
                            status="FAILED",
                            reconciled=False,
                            deduplicated=False,
                            attempts=op.attempts if op else attempt,
                            http_status=last_status,
                            response=None,
                            error=last_error,
                        )

                    # 5xx on write is ambiguous (server may have committed before failing)
                    last_error = f"HTTP {last_status}"
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    last_error = type(exc).__name__
                    last_status = None
                    self._record_request_log(
                        db,
                        method="POST",
                        path=path,
                        status_code=None,
                        latency_ms=latency_ms,
                        attempt=attempt,
                        correlation_id=cid,
                        error_summary=last_error,
                    )

                # Mark AMBIGUOUS and reconcile against GET /v1/shipments/{awb} BEFORE any retry
                if op is not None and db is not None:
                    op.status = "AMBIGUOUS"
                    op.last_http_status = last_status
                    op.last_error = last_error
                    db.commit()

                logger.warning(
                    "Ambiguous TMS write outcome; reconciling via GET shipment",
                    extra={
                        "extra_data": {
                            "op_type": operation_type,
                            "idem_key": idem_key,
                            "attempt": attempt,
                            "error": last_error,
                            "cid": cid,
                        }
                    },
                )
                try:
                    snapshot = await self.get_shipment(awb, db=db)
                    if check_write_landed(operation_type, payload, snapshot):
                        if op is not None and db is not None:
                            op.status = "SUCCEEDED"
                            op.reconciled = True
                            op.response_json = {"reconciled_from_shipment": True}
                            db.add(
                                TimelineEvent(
                                    shipment_id=shipment_id,
                                    awb=awb,
                                    event_type="TMS_WRITE_RECONCILED",
                                    actor="TMS",
                                    execution_status="OK",
                                    correlation_id=cid,
                                    metadata_json={
                                        "operation_type": operation_type,
                                        "idempotency_key": idem_key,
                                        "attempts": op.attempts,
                                        "prior_error": last_error,
                                    },
                                )
                            )
                            db.commit()
                        return WriteResult(
                            operation_id=op.id if op else None,
                            idempotency_key=idem_key,
                            status="SUCCEEDED",
                            reconciled=True,
                            deduplicated=False,
                            attempts=op.attempts if op else attempt,
                            http_status=last_status,
                            response={"reconciled_from_shipment": True},
                        )
                except TMSError as recon_exc:
                    logger.warning(
                        "Reconciliation GET failed; will retry with same Idempotency-Key",
                        extra={"extra_data": {"op_type": operation_type, "error": str(recon_exc), "cid": cid}},
                    )

                if attempt < max_write_attempts:
                    await asyncio.sleep(self._backoff_delay(attempt))

        # Exhausted attempts; keep status AMBIGUOUS so ops console surfaces it clearly
        if op is not None and db is not None:
            op.status = "AMBIGUOUS"
            op.last_error = last_error
            db.add(
                TimelineEvent(
                    shipment_id=shipment_id,
                    awb=awb,
                    event_type="TMS_WRITE_AMBIGUOUS",
                    actor="TMS",
                    execution_status="FAILED",
                    correlation_id=cid,
                    metadata_json={
                        "operation_type": operation_type,
                        "idempotency_key": idem_key,
                        "error": last_error,
                    },
                )
            )
            db.commit()

        return WriteResult(
            operation_id=op.id if op else None,
            idempotency_key=idem_key,
            status="AMBIGUOUS",
            reconciled=False,
            deduplicated=False,
            attempts=op.attempts if op else max_write_attempts,
            http_status=last_status,
            response=None,
            error=last_error,
        )

    # ------------------------------------------------------------------
    # Typed write operations
    # ------------------------------------------------------------------
    async def schedule_reattempt(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        date: str,
        slot: str,
        note: str = "Confirmed via Dellivery NDR Rescue",
        correlation_id: str | None = None,
    ) -> WriteResult:
        payload = {"date": date, "slot": slot, "note": note}
        safe_awb = quote(awb.strip(), safe="")
        return await self.execute_idempotent_write(
            db=db,
            shipment_id=shipment_id,
            awb=awb,
            operation_type="REATTEMPT",
            path=f"/v1/shipments/{safe_awb}/reattempt",
            payload=payload,
            correlation_id=correlation_id,
        )

    async def update_address(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        line1: str,
        landmark: str,
        city: str,
        pincode: str,
        correlation_id: str | None = None,
    ) -> WriteResult:
        payload = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}
        safe_awb = quote(awb.strip(), safe="")
        return await self.execute_idempotent_write(
            db=db,
            shipment_id=shipment_id,
            awb=awb,
            operation_type="ADDRESS_UPDATE",
            path=f"/v1/shipments/{safe_awb}/address",
            payload=payload,
            correlation_id=correlation_id,
        )

    async def switch_to_prepaid(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        correlation_id: str | None = None,
    ) -> WriteResult:
        safe_awb = quote(awb.strip(), safe="")
        return await self.execute_idempotent_write(
            db=db,
            shipment_id=shipment_id,
            awb=awb,
            operation_type="PREPAID",
            path=f"/v1/shipments/{safe_awb}/payment-mode",
            payload={"mode": "prepaid"},
            correlation_id=correlation_id,
        )

    async def confirm_rto(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        reason: str = "Customer refused delivery",
        correlation_id: str | None = None,
    ) -> WriteResult:
        safe_awb = quote(awb.strip(), safe="")
        return await self.execute_idempotent_write(
            db=db,
            shipment_id=shipment_id,
            awb=awb,
            operation_type="RTO",
            path=f"/v1/shipments/{safe_awb}/rto",
            payload={"reason": reason},
            correlation_id=correlation_id,
        )

    async def opt_out(
        self,
        *,
        db: Session | None,
        shipment_id: str | None,
        awb: str,
        correlation_id: str | None = None,
    ) -> WriteResult:
        safe_awb = quote(awb.strip(), safe="")
        return await self.execute_idempotent_write(
            db=db,
            shipment_id=shipment_id,
            awb=awb,
            operation_type="OPT_OUT",
            path=f"/v1/shipments/{safe_awb}/opt-out",
            payload={},
            correlation_id=correlation_id,
        )
