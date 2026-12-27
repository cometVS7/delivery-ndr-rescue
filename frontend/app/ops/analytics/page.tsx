"use client";

import { useEffect, useState } from "react";
import { OpsShell } from "../../components/OpsShell";
import {
  LANGUAGE_LABELS,
  REASON_LABELS,
  formatDuration,
  type OpsMetrics,
} from "../../lib/ops-types";

function AnalyticsContent() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const res = await fetch("/api/ops/metrics", { cache: "no-store" });
        if (!res.ok) throw new Error("Failed");
        setMetrics(await res.json());
      } catch {
        setError("Unable to load analytics.");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-sm text-slate-500">
        Loading cohort analytics...
      </div>
    );
  }

  if (error || !metrics) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error ?? "Analytics unavailable."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Cohort Analytics
        </h1>
        <p className="text-sm text-slate-600">
          Calculated directly from persisted PostgreSQL episodes, conversations, and TMS actions.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <DistributionCard
          title="Outcome Distribution (Conversation State)"
          data={metrics.distributions.by_state}
          total={metrics.summary.total_episodes}
        />
        <DistributionCard
          title="Language Distribution"
          data={metrics.distributions.by_language}
          labels={LANGUAGE_LABELS}
          total={metrics.summary.total_episodes}
        />
        <DistributionCard
          title="NDR Reason Distribution"
          data={metrics.distributions.by_reason}
          labels={REASON_LABELS}
          total={metrics.summary.total_episodes}
        />
        <DistributionCard
          title="TMS Actions by Kind"
          data={metrics.distributions.by_action_kind}
          total={Object.values(metrics.distributions.by_action_kind).reduce(
            (a, b) => a + b,
            0,
          )}
        />
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">
          Resolution Performance & RTO Cost Avoidance
        </h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <div className="text-xs text-slate-500">Median Resolution Time</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">
              {formatDuration(metrics.summary.median_resolution_seconds)}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Average Resolution Time</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">
              {formatDuration(metrics.summary.avg_resolution_seconds)}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-500">
              Estimated RTO Avoidance (@ ₹175/case)
            </div>
            <div className="mt-1 text-2xl font-semibold text-emerald-700">
              ₹{metrics.summary.estimated_rto_avoidance_inr.toLocaleString("en-IN")}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function DistributionCard({
  title,
  data,
  labels = {},
  total,
}: {
  title: string;
  data: Record<string, number>;
  labels?: Record<string, string>;
  total: number;
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
      {entries.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">No records yet.</p>
      ) : (
        <div className="mt-4 space-y-3">
          {entries.map(([key, count]) => {
            const pct = total > 0 ? Math.round((count / total) * 100) : 0;
            return (
              <div key={key}>
                <div className="flex justify-between text-xs">
                  <span className="font-medium text-slate-700">
                    {labels[key] ?? key}
                  </span>
                  <span className="text-slate-600">
                    {count} ({pct}%)
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-[#0B1528]"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function OpsAnalyticsPage() {
  return <OpsShell>{() => <AnalyticsContent />}</OpsShell>;
}
