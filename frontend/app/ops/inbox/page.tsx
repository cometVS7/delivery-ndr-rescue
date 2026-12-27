"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { OpsShell } from "../../components/OpsShell";
import {
  ACTION_STATUS_STYLES,
  LANGUAGE_LABELS,
  REASON_LABELS,
  STATE_STYLES,
  formatActionStatus,
  formatTimestamp,
  type OpsConversationItem,
} from "../../lib/ops-types";

const STATES = [
  "waiting",
  "collecting",
  "authorization",
  "pending",
  "escalated",
  "claimed",
  "resolved",
  "closed",
  "suppressed",
];

function InboxContent() {
  const [items, setItems] = useState<OpsConversationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [awb, setAwb] = useState("");
  const [status, setStatus] = useState("");
  const [reason, setReason] = useState("");
  const [language, setLanguage] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadInbox = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      offset: String(offset),
      limit: String(limit),
    });
    if (awb.trim()) params.set("awb", awb.trim());
    if (status) params.set("status", status);
    if (reason) params.set("reason", reason);
    if (language) params.set("language", language);

    try {
      const res = await fetch(`/api/ops/conversations?${params.toString()}`, {
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Failed to load inbox");
      const data = await res.json();
      setItems(data.items ?? []);
      setTotal(data.total ?? 0);
    } catch {
      setError("Failed to fetch NDR inbox from backend.");
    } finally {
      setLoading(false);
    }
  }, [offset, awb, status, reason, language]);

  useEffect(() => {
    let active = true;
    async function init() {
      const params = new URLSearchParams({
        offset: String(offset),
        limit: String(limit),
      });
      if (awb.trim()) params.set("awb", awb.trim());
      if (status) params.set("status", status);
      if (reason) params.set("reason", reason);
      if (language) params.set("language", language);

      try {
        const res = await fetch(`/api/ops/conversations?${params.toString()}`, {
          cache: "no-store",
        });
        if (!res.ok) throw new Error("Failed to load inbox");
        const data = await res.json();
        if (active) {
          setItems(data.items ?? []);
          setTotal(data.total ?? 0);
          setError(null);
        }
      } catch {
        if (active) setError("Failed to fetch NDR inbox from backend.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [offset, awb, status, reason, language]);

  function resetFilters() {
    setAwb("");
    setStatus("");
    setReason("");
    setLanguage("");
    setOffset(0);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">NDR Inbox</h1>
          <p className="text-sm text-slate-600">
            Tenant-scoped failed COD deliveries. Sensitive customer contacts are masked in list views.
          </p>
        </div>
        <button
          type="button"
          onClick={loadInbox}
          className="self-start rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-5">
        <input
          type="search"
          value={awb}
          onChange={(e) => {
            setAwb(e.target.value);
            setOffset(0);
          }}
          placeholder="Search AWB..."
          aria-label="Search AWB"
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
        />

        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setOffset(0);
          }}
          aria-label="Filter by status"
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
        >
          <option value="">All Statuses</option>
          {STATES.map((s) => (
            <option key={s} value={s}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </option>
          ))}
        </select>

        <select
          value={reason}
          onChange={(e) => {
            setReason(e.target.value);
            setOffset(0);
          }}
          aria-label="Filter by reason"
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
        >
          <option value="">All NDR Reasons</option>
          {Object.entries(REASON_LABELS).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </select>

        <select
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value);
            setOffset(0);
          }}
          aria-label="Filter by language"
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
        >
          <option value="">All Languages</option>
          {Object.entries(LANGUAGE_LABELS).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={resetFilters}
          className="rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
        >
          Clear Filters
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">AWB / Episode</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Language</th>
                <th className="px-4 py-3">State</th>
                <th className="px-4 py-3">TMS Write-Back</th>
                <th className="px-4 py-3">Owner</th>
                <th className="px-4 py-3">Latest Activity</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    Loading NDR episodes...
                  </td>
                </tr>
              )}
              {!loading && items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    No matching NDR episodes found.
                  </td>
                </tr>
              )}
              {!loading &&
                items.map((item) => (
                  <tr key={item.conversation_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-mono font-medium text-slate-900">
                        {item.awb}
                      </div>
                      <div className="text-xs text-slate-500">
                        {item.brand ?? "—"} · {item.city ?? "—"}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {item.reason_code
                        ? REASON_LABELS[item.reason_code] ?? item.reason_code
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {LANGUAGE_LABELS[item.language] ?? item.language}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                          STATE_STYLES[item.state] ?? "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {item.state}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {item.action_status ? (
                        <span
                          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                            ACTION_STATUS_STYLES[item.action_status] ??
                            "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {item.action_kind}: {formatActionStatus(item.action_status)}
                        </span>
                      ) : (
                        <span className="text-xs text-slate-400">No action yet</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {item.owner ? (
                        <span className="font-medium text-blue-800">@{item.owner}</span>
                      ) : (
                        <span className="text-slate-400">Automated</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {formatTimestamp(item.latest_activity_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/ops/cases/${item.conversation_id}`}
                        className="rounded-md bg-[#0B1528] px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        Open Case
                      </Link>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          <div>
            Showing {items.length === 0 ? 0 : offset + 1}–{offset + items.length} of{" "}
            {total}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
              className="rounded border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + limit >= total}
              onClick={() => setOffset(offset + limit)}
              className="rounded border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function OpsInboxPage() {
  return <OpsShell>{() => <InboxContent />}</OpsShell>;
}
