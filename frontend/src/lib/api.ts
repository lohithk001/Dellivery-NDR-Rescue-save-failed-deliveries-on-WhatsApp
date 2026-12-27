// Empty default uses same-origin relative URLs (matches Vercel Services /api/* rewrite).
// Set NEXT_PUBLIC_API_BASE_URL only when running frontend and backend on separate origins.
const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "").replace(/\/$/, "");

export interface OpsMetrics {
  total_ndrs: number;
  contacted: number;
  resolved: number;
  rescued: number;
  rescue_pct: number;
  rto_confirmed: number;
  opted_out: number;
  escalated: number;
  pending: number;
  human_takeover_active: number;
  avg_time_to_resolve_minutes: number | null;
  median_time_to_resolve_minutes: number | null;
  total_cost_inr: number;
  cost_per_rescued_inr: number | null;
  by_reason: Record<string, number>;
  by_status: Record<string, number>;
  by_outcome: Record<string, number>;
  by_brand: Record<string, number>;
  tms_ops: {
    succeeded: number;
    reconciled: number;
    ambiguous: number;
    failed: number;
  };
  definitions: Record<string, string>;
}

export interface ShipmentRow {
  id: string;
  awb: string;
  ndr_id: string;
  brand: string;
  reason_code: string;
  courier_remark: string;
  attempt_no: number;
  attempted_at: string | null;
  payment_mode: string;
  cod_amount: number;
  customer_name: string;
  customer_phone_masked: string;
  city: string;
  pincode: string;
  status: string;
  outcome: string | null;
  opted_out: boolean;
  is_eval: boolean;
  language: string;
  conversation_id: string | null;
  conversation_state: string | null;
  conversation_owner: string | null;
  reminder_count: number;
  first_contacted_at: string | null;
  resolved_at: string | null;
  updated_at: string | null;
}

export interface ShipmentListResponse {
  items: ShipmentRow[];
  total: number;
  page: number;
  per_page: number;
  next_page: number | null;
}

export interface ChatMessage {
  id: string;
  sender: "CUSTOMER" | "BOT" | "OPERATOR" | "SYSTEM";
  text: string;
  language: string;
  is_reminder: boolean;
  operator_name?: string | null;
  llm_model?: string | null;
  cost_inr?: number;
  created_at: string;
}

export interface TimelineEventItem {
  id: string;
  event_type: string;
  actor: string;
  execution_status: string;
  correlation_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface TMSOperationItem {
  id: string;
  idempotency_key: string;
  operation_type: string;
  status: string;
  attempts: number;
  last_http_status: number | null;
  last_error: string | null;
  reconciled: boolean;
  created_at: string;
  updated_at: string;
}

export interface ShipmentDetailResponse {
  shipment: ShipmentRow & {
    address_line1: string;
    address_landmark: string;
    items: Array<{ sku?: string; name?: string; qty?: number }>;
  };
  conversation: {
    id: string;
    language: string;
    state: string;
    owner: "BOT" | "HUMAN";
    assigned_operator: string | null;
    outcome: string | null;
    pending_action: Record<string, unknown> | null;
    reminder_count: number;
    opted_out: boolean;
    messages: ChatMessage[];
  } | null;
  timeline: TimelineEventItem[];
  tms_operations: TMSOperationItem[];
}

export interface MonitoringResponse {
  failed_tms_requests: Array<{
    id: string;
    method: string;
    path_pattern: string;
    status_code: number | null;
    latency_ms: number;
    attempt: number;
    correlation_id: string | null;
    error_summary: string | null;
    created_at: string;
  }>;
  pending_or_failed_operations: Array<{
    id: string;
    awb: string;
    operation_type: string;
    status: string;
    attempts: number;
    last_http_status: number | null;
    last_error: string | null;
    reconciled: boolean;
    idempotency_key: string;
    updated_at: string;
  }>;
  escalations: Array<{
    conversation_id: string;
    awb: string;
    state: string;
    owner: string;
    outcome: string | null;
    reminder_count: number;
    updated_at: string;
  }>;
  reminders_sent_total: number;
}

export interface BrandConfigItem {
  brand_name: string;
  tone: string;
  allowed_languages: string[];
  allowed_actions: string[];
  reminder_enabled: boolean;
  max_reminders: number;
  escalation_policy: string;
  support_contact: string;
  updated_at: string;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${errText || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getMetrics: () => fetchJson<OpsMetrics>("/api/ops/metrics"),
  listShipments: (params: Record<string, string>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    return fetchJson<ShipmentListResponse>(`/api/ops/shipments?${qs.toString()}`);
  },
  getShipmentDetail: (awb: string) =>
    fetchJson<ShipmentDetailResponse>(`/api/ops/shipments/${encodeURIComponent(awb)}`),
  takeover: (conversationId: string, operator_name: string) =>
    fetchJson(`/api/ops/conversations/${conversationId}/takeover`, {
      method: "POST",
      body: JSON.stringify({ operator_name }),
    }),
  release: (conversationId: string, operator_name: string) =>
    fetchJson(`/api/ops/conversations/${conversationId}/release`, {
      method: "POST",
      body: JSON.stringify({ operator_name }),
    }),
  sendOperatorMessage: (conversationId: string, text: string, operator_name: string) =>
    fetchJson(`/api/ops/conversations/${conversationId}/message`, {
      method: "POST",
      body: JSON.stringify({ text, operator_name }),
    }),
  triggerReminder: (conversationId: string) =>
    fetchJson<{ sent: boolean; message: string | null; state: string; reminder_count: number }>(
      `/api/ops/conversations/${conversationId}/reminder`,
      { method: "POST" }
    ),
  pollTms: () => fetchJson<{ status: string; ingested: number; conversations_started?: number; error?: string }>("/api/ops/poll", { method: "POST" }),
  getMonitoring: () => fetchJson<MonitoringResponse>("/api/ops/monitoring"),
  listBrands: () => fetchJson<BrandConfigItem[]>("/api/ops/brands"),
  saveBrand: (brandName: string, body: Omit<BrandConfigItem, "brand_name" | "updated_at">) =>
    fetchJson(`/api/ops/brands/${encodeURIComponent(brandName)}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getChat: (conversationId: string) =>
    fetchJson<{
      conversation_id: string;
      awb: string;
      brand: string;
      reason_code: string;
      cod_amount: number;
      language: string;
      state: string;
      owner: string;
      outcome: string | null;
      opted_out: boolean;
      messages: ChatMessage[];
    }>(`/api/chat/conversations/${conversationId}`),
  sendChatMessage: (conversationId: string, text: string) =>
    fetchJson<{
      conversation_id: string;
      language: string;
      state: string;
      owner: string;
      outcome: string | null;
      opted_out: boolean;
      messages: ChatMessage[];
      replies: Array<{ text: string }>;
    }>(`/api/chat/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
};
