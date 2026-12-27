export interface Operator {
  operator_id: string;
  tenant_id: string;
  username: string;
  display_name: string;
  role: string;
}

export interface OpsConversationItem {
  conversation_id: string;
  ndr_id: string;
  awb: string;
  reason_code: string | null;
  brand: string | null;
  city: string | null;
  language: string;
  attempt_no: number | null;
  cod_amount: number | null;
  state: string;
  owner: string | null;
  version: number;
  reminder_count: number;
  action_kind: string | null;
  action_status: string | null;
  created_at: string;
  latest_activity_at: string;
}

export interface OpsCaseDetail {
  episode: {
    ndr_id: string;
    awb: string;
    reason_code: string | null;
    brand: string | null;
    city: string | null;
    attempt_no: number | null;
    cod_amount: number | null;
    language: string;
    suppressed: boolean;
    created_at: string;
  };
  conversation: {
    conversation_id: string;
    state: string;
    owner: string | null;
    version: number;
    reminder_count: number;
    reminded_at: string | null;
    created_at: string;
  };
  collected_details: {
    flow?: string;
    lang?: string;
    expected?: string;
    date?: string;
    slot?: string;
    address?: {
      city?: string | null;
      pincode?: string | null;
      line1_masked?: string | null;
      landmark_masked?: string | null;
    } | null;
    last_activity?: string;
    pending_review?: boolean;
    opt_out_review?: boolean;
  };
  messages: Array<{
    message_id: string;
    role: "customer" | "assistant" | "operator";
    text: string;
    created_at: string;
  }>;
  actions: Array<{
    action_key: string;
    kind: string;
    revision: number;
    status: string;
    details: Record<string, string | null | undefined>;
    created_at: string;
    updated_at: string;
  }>;
  audit: Array<{
    event_id: string;
    operator_id: string;
    operation: string;
    created_at: string;
  }>;
}

export interface OpsMetrics {
  summary: {
    total_episodes: number;
    open_cases: number;
    contacted_cases: number;
    resolved_cases: number;
    reattempts_requested: number;
    confirmed_tms_writes: number;
    escalated_cases: number;
    claimed_cases: number;
    suppressed_cases: number;
    closed_cases: number;
    pending_write_back: number;
    rescue_percentage: number;
    median_resolution_seconds: number | null;
    avg_resolution_seconds: number | null;
    estimated_rto_avoidance_inr: number;
    realized_rto_savings_inr: number | null;
  };
  definitions: Record<string, string>;
  distributions: {
    by_state: Record<string, number>;
    by_action_kind: Record<string, number>;
    by_language: Record<string, number>;
    by_reason: Record<string, number>;
  };
}

export const STATE_STYLES: Record<string, string> = {
  waiting: "bg-sky-100 text-sky-800 border-sky-200",
  collecting: "bg-indigo-100 text-indigo-800 border-indigo-200",
  authorization: "bg-violet-100 text-violet-800 border-violet-200",
  pending: "bg-amber-100 text-amber-900 border-amber-300",
  escalated: "bg-orange-100 text-orange-900 border-orange-300",
  claimed: "bg-blue-100 text-blue-900 border-blue-300",
  resolved: "bg-emerald-100 text-emerald-900 border-emerald-200",
  closed: "bg-slate-200 text-slate-700 border-slate-300",
  suppressed: "bg-rose-100 text-rose-900 border-rose-200",
};

export const ACTION_STATUS_STYLES: Record<string, string> = {
  proposed: "bg-slate-100 text-slate-700 border-slate-200",
  authorized: "bg-amber-100 text-amber-900 border-amber-300",
  dispatching: "bg-amber-100 text-amber-900 border-amber-300",
  uncertain: "bg-amber-100 text-amber-900 border-amber-300",
  confirmed: "bg-emerald-100 text-emerald-900 border-emerald-200",
  failed: "bg-rose-100 text-rose-900 border-rose-200",
};

export const REASON_LABELS: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "Customer Unreachable",
  ADDRESS_ISSUE: "Address Issue",
  FUTURE_DELIVERY_REQUESTED: "Future Delivery",
  CUSTOMER_REFUSED: "Customer Refused",
  COD_NOT_READY: "COD Not Ready",
};

export const LANGUAGE_LABELS: Record<string, string> = {
  en: "English",
  hi: "Hindi (Devanagari)",
  hinglish: "Hinglish",
  ta: "Tamil",
};

export function formatActionStatus(status: string | null | undefined): string {
  if (!status) return "None";
  if (status === "authorized" || status === "dispatching" || status === "uncertain") {
    return `Pending (${status})`;
  }
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.round(seconds / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = (seconds / 3600).toFixed(1);
  return `${hrs}h`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}
