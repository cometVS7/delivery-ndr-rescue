"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { OpsShell } from "../../../components/OpsShell";
import {
  ACTION_STATUS_STYLES,
  LANGUAGE_LABELS,
  REASON_LABELS,
  STATE_STYLES,
  formatActionStatus,
  formatTimestamp,
  type Operator,
  type OpsCaseDetail,
} from "../../../lib/ops-types";

function CaseDetailContent({ operator }: { operator: Operator }) {
  const params = useParams<{ id: string }>();
  const cid = params.id;

  const [detail, setDetail] = useState<OpsCaseDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [replyText, setReplyText] = useState("");
  const [chatPath, setChatPath] = useState<string | null>(null);

  const loadDetail = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const res = await fetch(`/api/ops/conversations/${cid}`, {
          cache: "no-store",
        });
        if (res.status === 404) {
          setError("Case not found in your tenant.");
          return;
        }
        if (!res.ok) throw new Error("Failed to load case");
        setDetail(await res.json());
        setError(null);
      } catch {
        if (!silent) setError("Unable to load case details.");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [cid],
  );

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const res = await fetch(`/api/ops/conversations/${cid}`, {
          cache: "no-store",
        });
        if (res.status === 404) {
          if (active) setError("Case not found in your tenant.");
          return;
        }
        if (!res.ok) throw new Error("Failed to load case");
        const data = await res.json();
        if (active) {
          setDetail(data);
          setError(null);
        }
      } catch {
        if (active) setError("Unable to load case details.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        void loadDetail(true);
      }
    }, 4000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [cid, loadDetail]);

  async function handleOwnership(action: "claim" | "release") {
    if (!detail) return;
    setBusy(true);
    setActionError(null);
    try {
      const res = await fetch(`/api/ops/conversations/${cid}/${action}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ version: detail.conversation.version }),
      });
      if (res.status === 409) {
        setActionError("Case state changed concurrently. Refreshing...");
        await loadDetail(true);
        return;
      }
      if (!res.ok) throw new Error("Ownership update failed");
      await loadDetail(true);
    } catch {
      setActionError(`Unable to ${action} this conversation.`);
    } finally {
      setBusy(false);
    }
  }

  async function handleSendReply(e: React.FormEvent) {
    e.preventDefault();
    if (!replyText.trim()) return;
    setBusy(true);
    setActionError(null);
    try {
      const res = await fetch(`/api/ops/conversations/${cid}/messages`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ text: replyText.trim() }),
      });
      if (!res.ok) {
        setActionError(
          res.status === 409
            ? "Reply blocked: verify you own this case and customer is not opted out."
            : "Failed to send operator reply.",
        );
        return;
      }
      setReplyText("");
      await loadDetail(true);
    } catch {
      setActionError("Network error sending reply.");
    } finally {
      setBusy(false);
    }
  }

  async function handleOpenCustomerChat() {
    setActionError(null);
    try {
      const res = await fetch(`/api/ops/conversations/${cid}/chat-link`, {
        method: "POST",
      });
      if (!res.ok) throw new Error("Failed to generate chat link");
      const data = await res.json();
      setChatPath(data.chat_path);
      window.open(data.chat_path, "_blank", "noopener,noreferrer");
    } catch {
      setActionError("Unable to open customer web chat link.");
    }
  }

  if (loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-sm text-slate-500">
        Loading case detail...
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="space-y-4">
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {error ?? "Case unavailable."}
        </div>
        <Link href="/ops/inbox" className="text-sm font-medium text-sky-700 hover:underline">
          ← Back to NDR Inbox
        </Link>
      </div>
    );
  }

  const isOwnedByMe =
    detail.conversation.state === "claimed" &&
    detail.conversation.owner === operator.username;
  const isClaimedByOther =
    detail.conversation.state === "claimed" &&
    detail.conversation.owner !== operator.username;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/ops/inbox"
            className="text-xs font-medium text-slate-500 hover:text-slate-800"
          >
            ← Back to NDR Inbox
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <h1 className="font-mono text-2xl font-semibold text-slate-900">
              {detail.episode.awb}
            </h1>
            <span
              className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                STATE_STYLES[detail.conversation.state] ?? "bg-slate-100 text-slate-700"
              }`}
            >
              {detail.conversation.state}
            </span>
            {detail.episode.suppressed && (
              <span className="inline-flex rounded-full border border-rose-300 bg-rose-100 px-2.5 py-0.5 text-xs font-medium text-rose-900">
                STOP Suppressed
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleOpenCustomerChat}
            className="rounded-md border border-emerald-600 bg-emerald-50 px-3.5 py-2 text-sm font-medium text-emerald-900 hover:bg-emerald-100"
          >
            Open Customer Chat
          </button>

          {detail.conversation.owner === null && (
            <button
              type="button"
              disabled={busy}
              onClick={() => handleOwnership("claim")}
              className="rounded-md bg-[#0B1528] px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              Take Over Case
            </button>
          )}

          {isOwnedByMe && (
            <button
              type="button"
              disabled={busy}
              onClick={() => handleOwnership("release")}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Release to Automation
            </button>
          )}
        </div>
      </div>

      {chatPath && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          Customer demo chat URL:{" "}
          <Link href={chatPath} target="_blank" className="font-mono underline">
            {chatPath}
          </Link>
        </div>
      )}

      {actionError && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800">
          {actionError}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-slate-900">
                Conversation Transcript
              </h2>
              <span className="text-xs text-slate-500">
                {detail.conversation.owner
                  ? `Owned by @${detail.conversation.owner} (automation paused)`
                  : "Automated engine active"}
              </span>
            </div>

            <div className="max-h-[460px] space-y-3 overflow-y-auto bg-slate-50/50 p-5">
              {detail.messages.length === 0 ? (
                <p className="text-center text-sm text-slate-500">
                  No messages recorded yet.
                </p>
              ) : (
                detail.messages.map((m) => {
                  const isCustomer = m.role === "customer";
                  return (
                    <div
                      key={m.message_id}
                      className={`flex flex-col ${
                        isCustomer ? "items-start" : "items-end"
                      }`}
                    >
                      <div
                        className={`max-w-[85%] rounded-lg px-3.5 py-2.5 text-sm shadow-sm ${
                          isCustomer
                            ? "border border-slate-200 bg-white text-slate-900"
                            : m.role === "operator"
                              ? "bg-[#0B1528] text-white"
                              : "bg-sky-700 text-white"
                        }`}
                      >
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider opacity-75">
                          {m.role === "customer"
                            ? "Customer"
                            : m.role === "operator"
                              ? "Human Operator"
                              : "AI Assistant"}
                        </div>
                        <div className="whitespace-pre-wrap">{m.text}</div>
                      </div>
                      <span className="mt-1 text-[11px] text-slate-400">
                        {formatTimestamp(m.created_at)}
                      </span>
                    </div>
                  );
                })
              )}
            </div>

            <form
              onSubmit={handleSendReply}
              className="border-t border-slate-200 bg-white p-4"
            >
              {isClaimedByOther ? (
                <p className="text-xs text-amber-800">
                  This conversation is currently claimed by @{detail.conversation.owner}.
                </p>
              ) : !isOwnedByMe ? (
                <p className="text-xs text-slate-500">
                  Click <strong>Take Over Case</strong> above to pause automation and reply as an operator.
                </p>
              ) : detail.episode.suppressed ? (
                <p className="text-xs text-rose-700">
                  Customer opted out (STOP). Outbound replies are blocked.
                </p>
              ) : (
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    placeholder="Type an operator reply to the customer..."
                    className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={busy || !replyText.trim()}
                    className="rounded-md bg-[#0B1528] px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    Send Reply
                  </button>
                </div>
              )}
            </form>
          </div>
        </div>

        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Shipment & NDR Summary
            </h2>
            <dl className="mt-3 space-y-2 text-xs">
              <Row label="NDR ID" value={detail.episode.ndr_id} mono />
              <Row
                label="Reason"
                value={
                  detail.episode.reason_code
                    ? REASON_LABELS[detail.episode.reason_code] ??
                      detail.episode.reason_code
                    : "—"
                }
              />
              <Row label="Brand" value={detail.episode.brand ?? "—"} />
              <Row label="City" value={detail.episode.city ?? "—"} />
              <Row
                label="Language"
                value={
                  LANGUAGE_LABELS[detail.episode.language] ??
                  detail.episode.language
                }
              />
              <Row
                label="COD Amount"
                value={
                  detail.episode.cod_amount !== null
                    ? `₹${detail.episode.cod_amount}`
                    : "—"
                }
              />
              <Row
                label="Attempt #"
                value={detail.episode.attempt_no ?? "—"}
              />
              <Row
                label="Reminders Sent"
                value={detail.conversation.reminder_count}
              />
            </dl>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Collected Details (Masked)
            </h2>
            <dl className="mt-3 space-y-2 text-xs">
              <Row label="Active Flow" value={detail.collected_details.flow ?? "—"} />
              <Row label="Reattempt Date" value={detail.collected_details.date ?? "—"} />
              <Row label="Reattempt Slot" value={detail.collected_details.slot ?? "—"} />
              <Row
                label="Pincode"
                value={detail.collected_details.address?.pincode ?? "—"}
              />
              <Row
                label="Address Line"
                value={detail.collected_details.address?.line1_masked ?? "—"}
              />
              <Row
                label="Landmark"
                value={detail.collected_details.address?.landmark_masked ?? "—"}
              />
            </dl>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              TMS Write-Back & Action Timeline
            </h2>
            {detail.actions.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">
                No TMS actions proposed yet.
              </p>
            ) : (
              <ul className="mt-3 space-y-3">
                {detail.actions.map((a) => (
                  <li
                    key={a.action_key}
                    className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold uppercase text-slate-800">
                        {a.kind} (rev {a.revision})
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                          ACTION_STATUS_STYLES[a.status] ??
                          "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {formatActionStatus(a.status)}
                      </span>
                    </div>
                    <div className="mt-1 text-slate-600">
                      Updated: {formatTimestamp(a.updated_at)}
                    </div>
                  </li>
                ))}
              </ul>
            )}

            {detail.audit.length > 0 && (
              <div className="mt-4 border-t border-slate-200 pt-3">
                <div className="text-xs font-semibold text-slate-700">
                  Ownership Audit
                </div>
                <ul className="mt-2 space-y-1 text-xs text-slate-600">
                  {detail.audit.map((ev) => (
                    <li key={ev.event_id}>
                      @{ev.operator_id} {ev.operation} ·{" "}
                      {formatTimestamp(ev.created_at)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function Row({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string | number;
  mono?: boolean;
}) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-slate-500">{label}</dt>
      <dd className={`text-right font-medium text-slate-900 ${mono ? "font-mono" : ""}`}>
        {value}
      </dd>
    </div>
  );
}

export default function CaseDetailPage() {
  return <OpsShell>{(operator) => <CaseDetailContent operator={operator} />}</OpsShell>;
}
