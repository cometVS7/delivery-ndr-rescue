"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { OpsShell } from "../components/OpsShell";
import { formatDuration, type OpsMetrics } from "../lib/ops-types";

function OverviewContent() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [seedNotice, setSeedNotice] = useState<string | null>(null);

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/ops/metrics", { cache: "no-store" });
      if (!res.ok) throw new Error("Failed to load metrics");
      setMetrics(await res.json());
    } catch {
      setError("Unable to load operational metrics from the backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const res = await fetch("/api/ops/metrics", { cache: "no-store" });
        if (!res.ok) throw new Error("Failed to load metrics");
        const data = await res.json();
        if (active) {
          setMetrics(data);
          setError(null);
        }
      } catch {
        if (active) setError("Unable to load operational metrics from the backend.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, []);

  async function handleSeedDemo() {
    setSeeding(true);
    setSeedNotice(null);
    try {
      const res = await fetch("/api/ops/demo/seed", { method: "POST" });
      if (!res.ok) throw new Error("Seed failed");
      const data = await res.json();
      setSeedNotice(
        data.seeded > 0
          ? `Seeded ${data.seeded} synthetic demo NDR episodes.`
          : "Synthetic demo episodes are already present for this tenant.",
      );
      await loadMetrics();
    } catch {
      setSeedNotice("Failed to seed synthetic demo data.");
    } finally {
      setSeeding(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            Operations Overview
          </h1>
          <p className="text-sm text-slate-600">
            Live tenant cohort metrics from PostgreSQL. Requested reattempts are tracked separately from confirmed deliveries.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleSeedDemo}
            disabled={seeding}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {seeding ? "Seeding..." : "Seed Synthetic Demo"}
          </button>
          <Link
            href="/ops/inbox"
            className="rounded-md bg-[#0B1528] px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            Open NDR Inbox
          </Link>
        </div>
      </div>

      {seedNotice && (
        <div className="rounded-md border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {seedNotice}
        </div>
      )}

      {loading && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div
              key={i}
              className="h-28 animate-pulse rounded-lg border border-slate-200 bg-white"
            />
          ))}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {error}
        </div>
      )}

      {!loading && !error && metrics && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Total NDR Episodes"
              value={metrics.summary.total_episodes}
              sub="Ingested for this tenant"
            />
            <KpiCard
              label="Open Cases"
              value={metrics.summary.open_cases}
              sub={`Claimed by desk: ${metrics.summary.claimed_cases}`}
            />
            <KpiCard
              label="Contacted Cases"
              value={metrics.summary.contacted_cases}
              sub="Outbound assistant or operator turn sent"
            />
            <KpiCard
              label="Resolved Cases"
              value={metrics.summary.resolved_cases}
              sub={`Confirmed TMS writes: ${metrics.summary.confirmed_tms_writes}`}
              tone="emerald"
            />
            <KpiCard
              label="Reattempts Requested"
              value={metrics.summary.reattempts_requested}
              sub="Distinct from confirmed field delivery"
            />
            <KpiCard
              label="Escalated Cases"
              value={metrics.summary.escalated_cases}
              sub={`Suppressed (STOP): ${metrics.summary.suppressed_cases}`}
              tone={metrics.summary.escalated_cases > 0 ? "amber" : "default"}
            />
            <KpiCard
              label="Pending Write-Back"
              value={metrics.summary.pending_write_back}
              sub="Awaiting TMS confirmation or reconciliation"
              tone={metrics.summary.pending_write_back > 0 ? "amber" : "default"}
            />
            <KpiCard
              label="TMS Resolution Rate"
              value={`${metrics.summary.rescue_percentage}%`}
              sub="Resolved / total episodes (not delivery rate)"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Time to Resolution (TMS Confirmed)
              </div>
              <div className="mt-3 flex items-baseline gap-8">
                <div>
                  <div className="text-3xl font-semibold text-slate-900">
                    {formatDuration(metrics.summary.median_resolution_seconds)}
                  </div>
                  <div className="text-xs text-slate-500">Median</div>
                </div>
                <div>
                  <div className="text-2xl font-semibold text-slate-700">
                    {formatDuration(metrics.summary.avg_resolution_seconds)}
                  </div>
                  <div className="text-xs text-slate-500">Average</div>
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Estimated vs. Realized RTO Cost Avoidance
              </div>
              <div className="mt-3 flex items-baseline gap-8">
                <div>
                  <div className="text-3xl font-semibold text-slate-900">
                    ₹{metrics.summary.estimated_rto_avoidance_inr.toLocaleString("en-IN")}
                  </div>
                  <div className="text-xs text-slate-500">
                    Estimated (@ ₹175/case assumption)
                  </div>
                </div>
                <div>
                  <div className="text-2xl font-semibold text-slate-400">
                    {metrics.summary.realized_rto_savings_inr !== null
                      ? `₹${metrics.summary.realized_rto_savings_inr}`
                      : "Pending delivery feed"}
                  </div>
                  <div className="text-xs text-slate-500">Realized savings</div>
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Metric Definitions & Assumptions
            </h2>
            <dl className="mt-3 space-y-2 text-xs text-slate-600">
              {Object.entries(metrics.definitions).map(([key, desc]) => (
                <div key={key} className="flex flex-col sm:flex-row sm:gap-2">
                  <dt className="font-mono font-semibold text-slate-800">{key}:</dt>
                  <dd>{desc}</dd>
                </div>
              ))}
            </dl>
          </div>
        </>
      )}
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string | number;
  sub: string;
  tone?: "default" | "emerald" | "amber";
}) {
  const accent =
    tone === "emerald"
      ? "border-l-4 border-l-emerald-500"
      : tone === "amber"
        ? "border-l-4 border-l-amber-500"
        : "";
  return (
    <div className={`rounded-lg border border-slate-200 bg-white p-4 shadow-sm ${accent}`}>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </div>
      <div className="mt-2 text-3xl font-semibold text-slate-900">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{sub}</div>
    </div>
  );
}

export default function OpsOverviewPage() {
  return <OpsShell>{() => <OverviewContent />}</OpsShell>;
}
