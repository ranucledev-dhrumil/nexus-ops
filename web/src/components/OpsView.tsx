import React from "react";
import type { OpsMetrics } from "../api";

interface OpsViewProps {
  metrics: OpsMetrics | null;
  onInspectAudit: () => void;
}

export const OpsView: React.FC<OpsViewProps> = ({ metrics, onInspectAudit }) => {
  if (!metrics) {
    return (
      <section className="bg-surface border border-outline-variant rounded p-8 text-center">
        <p className="font-body text-body-sm text-on-surface-muted">
          Loading telemetry metrics...
        </p>
      </section>
    );
  }

  const overridePct = (metrics.override_rate * 100).toFixed(1);
  const thresholdPct = (metrics.override_threshold * 100).toFixed(1);
  const hasAlert =
    metrics.alerts.length > 0 || metrics.override_rate > metrics.override_threshold;
  const primaryAlert = metrics.alerts[0];

  const failureRate =
    metrics.total_runs > 0
      ? ((metrics.failures / metrics.total_runs) * 100).toFixed(2)
      : "0.00";

  const spendEntries = Object.entries(metrics.spend_by_department).sort(
    (a, b) => b[1] - a[1]
  );
  const totalSpend = spendEntries.reduce((acc, [, v]) => acc + v, 0);
  const maxSpend = spendEntries.length > 0 ? Math.max(...spendEntries.map(([, v]) => v), 0.000001) : 1;

  const workflowEntries = Object.entries(metrics.runs_by_workflow).sort(
    (a, b) => b[1] - a[1]
  );
  const maxWorkflowRuns =
    workflowEntries.length > 0 ? Math.max(...workflowEntries.map(([, v]) => v), 1) : 1;

  const barColor = (idx: number) => {
    if (idx <= 1) return "bg-primary";
    if (idx === 2) return "bg-secondary";
    return "bg-outline";
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Conditional Override-Rate Alert Banner */}
      {hasAlert && (
        <section
          aria-label="Active Governance Alert"
          className="p-4 rounded bg-warning-container border border-warning-border text-on-warning-container flex flex-wrap items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3 min-w-0">
            <span
              className="material-symbols-outlined text-warning text-[22px] shrink-0 mt-0.5"
              aria-hidden="true"
            >
              warning
            </span>
            <div className="flex flex-col gap-0.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-mono-sm px-2 py-0.5 rounded-xs bg-error-container text-on-error-container border border-error-border">
                  {primaryAlert?.code ?? "OVERRIDE_RATE_HIGH"}
                </span>
                <span className="font-title text-title-sm text-on-warning-container">
                  Human override rate exceeds governance threshold
                </span>
              </div>
              <p className="font-body text-body-sm text-on-warning-container tabular-nums">
                {primaryAlert?.message ??
                  `Current override rate is ${overridePct}% against the configured ceiling of ${thresholdPct}%.`}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onInspectAudit}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm bg-surface border border-warning-border text-on-warning-container hover:bg-surface-subtle transition-colors duration-state-change shrink-0"
          >
            <span className="font-label text-label-lg">Inspect Audit Log</span>
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              arrow_forward
            </span>
          </button>
        </section>
      )}

      {/* 5 KPI Cards */}
      <section
        aria-label="Key Performance Indicators"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 items-stretch"
      >
        <article className="h-full bg-surface border border-outline-variant rounded p-5 flex flex-col justify-between gap-3">
          <header className="flex items-center justify-between gap-2">
            <h2 className="font-label text-label-lg text-on-surface-muted">
              Total Runs
            </h2>
            <span className="material-symbols-outlined text-outline text-[18px]" aria-hidden="true">
              stacks
            </span>
          </header>
          <div className="flex items-center justify-between gap-2">
            <span className="font-headline text-display-lg text-on-surface tabular-nums">
              {metrics.total_runs.toLocaleString()}
            </span>
            <span className="font-mono text-mono-sm text-success tabular-nums">
              {metrics.reviewed_runs} rev
            </span>
          </div>
        </article>

        <article className="h-full bg-surface border border-outline-variant rounded p-5 flex flex-col justify-between gap-3">
          <header className="flex items-center justify-between gap-2">
            <h2 className="font-label text-label-lg text-on-surface-muted">
              Pending Approvals
            </h2>
            <span className="material-symbols-outlined text-warning text-[18px]" aria-hidden="true">
              pending_actions
            </span>
          </header>
          <div className="flex items-center justify-between gap-2">
            <span className="font-headline text-display-lg text-on-surface tabular-nums">
              {metrics.pending_approvals}
            </span>
            <span className="font-mono text-mono-sm text-warning">HITL</span>
          </div>
        </article>

        <article className="h-full bg-surface border border-outline-variant rounded p-5 flex flex-col justify-between gap-3">
          <header className="flex items-center justify-between gap-2">
            <h2 className="font-label text-label-lg text-on-surface-muted">
              Failures / Blocked
            </h2>
            <span className="material-symbols-outlined text-error text-[18px]" aria-hidden="true">
              gpp_bad
            </span>
          </header>
          <div className="flex items-center justify-between gap-2">
            <span className="font-headline text-display-lg text-on-surface tabular-nums">
              {metrics.failures}
            </span>
            <span className="font-mono text-mono-sm text-error tabular-nums">
              {failureRate}%
            </span>
          </div>
        </article>

        <article className="h-full bg-surface border border-outline-variant rounded p-5 flex flex-col justify-between gap-3">
          <header className="flex items-center justify-between gap-2">
            <h2 className="font-label text-label-lg text-on-surface-muted">
              Avg Latency (ms)
            </h2>
            <span className="material-symbols-outlined text-outline text-[18px]" aria-hidden="true">
              speed
            </span>
          </header>
          <div className="flex items-center justify-between gap-2">
            <span className="font-headline text-display-lg text-on-surface tabular-nums">
              {Math.round(metrics.avg_latency_ms)}
            </span>
            <span className="font-mono text-mono-sm text-on-surface-muted">
              ms avg
            </span>
          </div>
        </article>

        <article
          className={`h-full bg-surface rounded p-5 flex flex-col justify-between gap-3 border ${
            hasAlert ? "border-warning-border" : "border-outline-variant"
          }`}
        >
          <header className="flex items-center justify-between gap-2">
            <h2 className="font-label text-label-lg text-on-surface-muted">
              Override Rate (%)
            </h2>
            <span
              className={`material-symbols-outlined text-[18px] ${
                hasAlert ? "text-warning" : "text-outline"
              }`}
              aria-hidden="true"
            >
              rule
            </span>
          </header>
          <div className="flex items-center justify-between gap-2">
            <span
              className={`font-headline text-display-lg tabular-nums ${
                hasAlert ? "text-warning" : "text-on-surface"
              }`}
            >
              {overridePct}%
            </span>
            <span
              className={`font-mono text-mono-sm tabular-nums ${
                hasAlert ? "text-error" : "text-on-surface-muted"
              }`}
            >
              {hasAlert ? `>${thresholdPct}%` : `≤${thresholdPct}%`}
            </span>
          </div>
        </article>
      </section>

      {/* 2 Breakdown Panels */}
      <section
        aria-label="Department and Workflow Breakdowns"
        className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch"
      >
        {/* Spend by Department */}
        <article className="h-full bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5">
          <header className="flex items-center justify-between gap-2 pb-3 border-b border-outline-variant">
            <div>
              <h2 className="font-headline text-headline-md text-on-surface">
                Spend by Department
              </h2>
              <p className="font-body text-body-sm text-on-surface-muted">
                Cumulative model inference &amp; guardrail token cost (USD)
              </p>
            </div>
            <span className="font-mono text-mono-md text-on-surface tabular-nums">
              ${totalSpend.toFixed(6)}
            </span>
          </header>

          {spendEntries.length === 0 ? (
            <p className="font-body text-body-sm text-on-surface-muted py-4">
              No department spend recorded yet.
            </p>
          ) : (
            <div className="flex flex-col gap-4">
              {spendEntries.map(([dept, amount], idx) => {
                const pct = Math.max(4, Math.round((amount / maxSpend) * 100));
                return (
                  <div key={dept} className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-label text-label-lg text-on-surface">
                        {dept}
                      </span>
                      <span className="font-mono text-mono-sm text-on-surface tabular-nums">
                        ${amount.toFixed(6)}
                      </span>
                    </div>
                    <div className="w-full h-2.5 rounded-full bg-surface-muted overflow-hidden">
                      <div
                        className={`h-2.5 rounded-full ${barColor(idx)}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </article>

        {/* Runs by Workflow */}
        <article className="h-full bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5">
          <header className="flex items-center justify-between gap-2 pb-3 border-b border-outline-variant">
            <div>
              <h2 className="font-headline text-headline-md text-on-surface">
                Runs by Workflow
              </h2>
              <p className="font-body text-body-sm text-on-surface-muted">
                Execution volume across YAML-configured workflows
              </p>
            </div>
            <span className="font-mono text-mono-md text-on-surface tabular-nums">
              {metrics.total_runs.toLocaleString()} runs
            </span>
          </header>

          {workflowEntries.length === 0 ? (
            <p className="font-body text-body-sm text-on-surface-muted py-4">
              No workflow runs recorded yet.
            </p>
          ) : (
            <div className="flex flex-col gap-4">
              {workflowEntries.map(([wf, count], idx) => {
                const pct = Math.max(4, Math.round((count / maxWorkflowRuns) * 100));
                return (
                  <div key={wf} className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-mono-sm text-on-surface">
                        {wf}
                      </span>
                      <span className="font-mono text-mono-sm text-on-surface tabular-nums">
                        {count}
                      </span>
                    </div>
                    <div className="w-full h-2.5 rounded-full bg-surface-muted overflow-hidden">
                      <div
                        className={`h-2.5 rounded-full ${barColor(idx)}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </article>
      </section>
    </div>
  );
};
