"use client";

import { DecisionsChart } from "@/components/dashboard/decisions-chart";
import { ExceptionsChart } from "@/components/dashboard/exceptions-chart";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useMetricsSummary } from "@/hooks/use-invoices";

export default function DashboardPage() {
  const { data, isLoading } = useMetricsSummary();

  const total = data?.total ?? 0;
  const pct = data ? `${(data.auto_approval_rate * 100).toFixed(1)}%` : "—";
  const avgSeconds = data?.avg_processing_seconds;
  const avgLabel = avgSeconds == null ? "—" : `${avgSeconds.toFixed(1)}s`;

  return (
    <div className="px-8 py-6">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Real-time view of invoices processed by the AP agent.
        </p>
      </header>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Total invoices"
          value={total}
          loading={isLoading}
          hint="All time"
        />
        <MetricCard
          label="Auto-approval rate"
          value={pct}
          loading={isLoading}
          hint={`${data?.auto_approved ?? 0} auto-approved · ${data?.approved ?? 0} approved`}
        />
        <MetricCard
          label="Pending review"
          value={data?.pending ?? 0}
          loading={isLoading}
          hint="Awaiting human action"
        />
        <MetricCard
          label="Avg processing time"
          value={avgLabel}
          loading={isLoading}
          hint="From upload to decision"
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <DecisionsChart />
        </div>
        <ExceptionsChart />
      </div>
    </div>
  );
}
