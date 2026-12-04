import React, { useState } from "react";
import type { PendingApproval, PersonaRole, WorkflowDetail } from "../api";
import { RedactedText } from "./RedactedText";

export interface LatestRunResult {
  run_id: string;
  workflow_id: string;
  status: string;
  risk_level?: string;
  risk_reasons?: string[];
  execution_result?: Record<string, unknown> | null;
}

interface WorkflowsViewProps {
  personaRole: PersonaRole;
  workflowDetails: WorkflowDetail[];
  selectedWorkflowId: string;
  onSelectWorkflow: (wfId: string) => void;
  formValues: Record<string, string>;
  onChangeField: (name: string, value: string) => void;
  onApplyPreset: (presetKey: "procurement_pii" | "critical_it" | "ops_vendor") => void;
  onStartWorkflow: (e: React.FormEvent) => void;
  isStarting: boolean;
  latestRun: LatestRunResult | null;
  pendingApprovals: PendingApproval[];
  onResolveApproval: (
    item: PendingApproval,
    approved: boolean,
    comment: string
  ) => void;
  isResolving: boolean;
}

function statusPillClass(status: string): string {
  switch (status.toUpperCase()) {
    case "COMPLETED":
    case "APPROVED":
      return "bg-success-container text-on-success-container border-success-border";
    case "AWAITING_APPROVAL":
      return "bg-warning-container text-on-warning-container border-warning-border";
    case "BLOCKED":
    case "REJECTED":
    case "FAILED":
      return "bg-error-container text-on-error-container border-error-border";
    default:
      return "bg-primary-container text-on-primary-container border-outline-variant";
  }
}

function riskPillClass(risk: string): string {
  switch (risk.toUpperCase()) {
    case "HIGH":
    case "CRITICAL":
      return "bg-error-container text-on-error-container border-error-border";
    case "MEDIUM":
      return "bg-warning-container text-on-warning-container border-warning-border";
    default:
      return "bg-surface border-outline-variant text-on-surface-subtle";
  }
}

function formatExecutionSummary(res: Record<string, unknown>): string {
  return Object.entries(res)
    .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(" · ");
}

export const WorkflowsView: React.FC<WorkflowsViewProps> = ({
  personaRole,
  workflowDetails,
  selectedWorkflowId,
  onSelectWorkflow,
  formValues,
  onChangeField,
  onApplyPreset,
  onStartWorkflow,
  isStarting,
  latestRun,
  pendingApprovals,
  onResolveApproval,
  isResolving,
}) => {
  const [comments, setComments] = useState<Record<string, string>>({});

  const selectedWorkflow =
    workflowDetails.find((w) => w.workflow_id === selectedWorkflowId) ??
    workflowDetails[0];

  const isEligible = selectedWorkflow
    ? selectedWorkflow.allowed_roles.includes("*") ||
      selectedWorkflow.allowed_roles.includes(personaRole)
    : true;

  const thresholdDisplay =
    selectedWorkflow?.approval_amount_threshold != null
      ? `$${selectedWorkflow.approval_amount_threshold.toLocaleString("en-US", {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })}`
      : "Policy-based";

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
      {/* Left Column: Dynamic Workflow Launcher Card */}
      <section
        aria-labelledby="launcher-heading"
        className="xl:col-span-6 bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5"
      >
        <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-outline-variant">
          <div className="flex items-center gap-2">
            <span
              className="material-symbols-outlined text-primary text-[20px]"
              aria-hidden="true"
            >
              play_circle
            </span>
            <h2
              id="launcher-heading"
              className="font-headline text-headline-md text-on-surface"
            >
              Run Workflow
            </h2>
          </div>

          {selectedWorkflow &&
            (isEligible ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-success-container text-on-success-container border border-success-border">
                <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                  verified
                </span>
                <span className="font-label text-label-sm">
                  Eligible: {personaRole}
                </span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-error-container text-on-error-container border border-error-border">
                <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                  block
                </span>
                <span className="font-label text-label-sm">
                  Blocked for {personaRole} — needs{" "}
                  {selectedWorkflow.allowed_roles.join(", ")}
                </span>
              </span>
            ))}
        </header>

        {/* Quick Demo Presets Pill Bar */}
        <div className="flex flex-col gap-2">
          <span className="font-label text-label-sm text-on-surface-muted">
            Quick Demo Presets
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onApplyPreset("procurement_pii")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-surface-subtle border border-outline-variant hover:border-primary text-on-surface transition-colors duration-state-change"
            >
              <span
                className="material-symbols-outlined text-[14px] text-primary"
                aria-hidden="true"
              >
                shield_lock
              </span>
              <span className="font-label text-label-lg">Procurement + PII</span>
            </button>

            <button
              type="button"
              onClick={() => onApplyPreset("critical_it")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-surface-subtle border border-outline-variant hover:border-primary text-on-surface transition-colors duration-state-change"
            >
              <span
                className="material-symbols-outlined text-[14px] text-warning"
                aria-hidden="true"
              >
                terminal
              </span>
              <span className="font-label text-label-lg">Critical IT Change</span>
            </button>

            <button
              type="button"
              onClick={() => onApplyPreset("ops_vendor")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-surface-subtle border border-outline-variant hover:border-primary text-on-surface transition-colors duration-state-change"
            >
              <span
                className="material-symbols-outlined text-[14px] text-outline"
                aria-hidden="true"
              >
                inventory_2
              </span>
              <span className="font-label text-label-lg">Ops Vendor Order</span>
            </button>
          </div>
        </div>

        {/* Dynamic Workflow Form */}
        <form onSubmit={onStartWorkflow} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1.5">
            <span className="font-label text-label-lg text-on-surface">Workflow</span>
            <select
              value={selectedWorkflow?.workflow_id ?? selectedWorkflowId}
              onChange={(e) => onSelectWorkflow(e.target.value)}
              className="w-full px-3 py-2 rounded-sm bg-surface border border-outline-variant font-body text-body-md text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
            >
              {workflowDetails.map((wf) => (
                <option key={wf.workflow_id} value={wf.workflow_id}>
                  {wf.name} ({wf.workflow_id} · {wf.department})
                </option>
              ))}
            </select>
          </label>

          {/* Dynamic Input Fields */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {(selectedWorkflow?.input_fields ?? []).map((field) => (
              <label key={field.name} className="flex flex-col gap-1.5">
                <span className="font-label text-label-lg text-on-surface">
                  {field.label}
                  {field.required ? " *" : ""}
                </span>
                <input
                  name={field.name}
                  type={field.field_type}
                  required={field.required}
                  value={formValues[field.name] ?? ""}
                  onChange={(e) => onChangeField(field.name, e.target.value)}
                  className="w-full px-3 py-2 rounded-sm bg-surface border border-outline-variant font-body text-body-md text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
                />
              </label>
            ))}
          </div>

          {/* Metadata Footer & Primary Submit */}
          <div className="pt-4 border-t border-outline-variant flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-5">
              <div>
                <div className="font-label text-label-sm text-on-surface-muted">
                  Approver Role
                </div>
                <div className="font-mono text-mono-sm text-on-surface">
                  {selectedWorkflow?.approver_role ?? "—"}
                </div>
              </div>
              <div>
                <div className="font-label text-label-sm text-on-surface-muted">
                  Escalation Threshold
                </div>
                <div className="font-mono text-mono-sm text-on-surface tabular-nums">
                  {thresholdDisplay}
                </div>
              </div>
            </div>

            <button
              type="submit"
              disabled={isStarting || !selectedWorkflow}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-sm bg-primary text-on-primary hover:bg-on-primary-container disabled:opacity-60 transition-colors duration-state-change"
            >
              <span
                className={`material-symbols-outlined text-[18px] ${
                  isStarting ? "animate-spin" : ""
                }`}
                aria-hidden="true"
              >
                {isStarting ? "progress_activity" : "play_arrow"}
              </span>
              <span className="font-label text-label-lg">
                {isStarting ? "Running..." : "Start Workflow"}
              </span>
            </button>
          </div>
        </form>

        {/* Latest Run Result Callout */}
        {latestRun && (
          <div className="p-4 rounded-sm bg-surface-subtle border border-outline-variant flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-label text-label-sm text-on-surface-muted">
                  Latest Run
                </span>
                <span className="font-mono text-mono-sm text-on-surface tabular-nums">
                  {latestRun.run_id}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`inline-flex items-center px-2.5 py-0.5 rounded-full border ${statusPillClass(
                    latestRun.status
                  )}`}
                >
                  <span className="font-mono text-mono-sm">{latestRun.status}</span>
                </span>
                {latestRun.risk_level && (
                  <span
                    className={`inline-flex items-center px-2.5 py-0.5 rounded-full border ${riskPillClass(
                      latestRun.risk_level
                    )}`}
                  >
                    <span className="font-mono text-mono-sm">
                      RISK: {latestRun.risk_level.toUpperCase()}
                    </span>
                  </span>
                )}
              </div>
            </div>

            {latestRun.risk_reasons && latestRun.risk_reasons.length > 0 && (
              <p className="font-body text-body-sm text-on-surface-subtle">
                {latestRun.risk_reasons.join("; ")}
              </p>
            )}

            {latestRun.execution_result &&
              Object.keys(latestRun.execution_result).length > 0 && (
                <div className="px-3 py-2 rounded-sm bg-surface border border-outline-variant flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-mono-sm text-on-surface-muted">
                    execution_result
                  </span>
                  <span className="font-mono text-mono-sm text-on-surface tabular-nums break-all">
                    {formatExecutionSummary(latestRun.execution_result)}
                  </span>
                </div>
              )}
          </div>
        )}
      </section>

      {/* Right Column: Pending Approvals Queue Card */}
      <section
        aria-labelledby="approvals-heading"
        className="xl:col-span-6 bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5"
      >
        <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-outline-variant">
          <div className="flex items-center gap-2">
            <span
              className="material-symbols-outlined text-warning text-[20px]"
              aria-hidden="true"
            >
              pending_actions
            </span>
            <h2
              id="approvals-heading"
              className="font-headline text-headline-md text-on-surface"
            >
              Pending Approvals Queue
            </h2>
          </div>
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-warning-container text-on-warning-container border border-warning-border tabular-nums whitespace-nowrap">
            <span className="font-label text-label-sm">
              {pendingApprovals.length} awaiting sign-off
            </span>
          </span>
        </header>

        {pendingApprovals.length === 0 ? (
          <div className="py-10 px-4 rounded-sm border border-dashed border-outline-variant bg-surface-subtle text-center flex flex-col items-center gap-2">
            <span
              className="material-symbols-outlined text-success text-[28px]"
              aria-hidden="true"
            >
              task_alt
            </span>
            <div className="font-title text-title-sm text-on-surface">
              All caught up
            </div>
            <p className="font-body text-body-sm text-on-surface-muted">
              Zero workflow runs are currently awaiting human approval.
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {pendingApprovals.map((item) => {
              const commentVal = comments[item.run_id] ?? "";
              return (
                <article
                  key={item.run_id}
                  className="bg-surface-subtle border border-outline-variant rounded p-4 flex flex-col gap-3"
                >
                  <header className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex flex-col gap-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-mono-md text-on-surface tabular-nums">
                          {item.run_id}
                        </span>
                        <span className="px-2 py-0.5 rounded-sm bg-surface border border-outline-variant font-mono text-mono-sm text-on-surface-subtle">
                          {item.workflow_id}
                        </span>
                      </div>
                      <span className="font-body text-body-sm text-on-surface-muted tabular-nums">
                        Approver: {item.approver_role} · Created{" "}
                        {new Date(item.created_at).toISOString().replace("T", " ").slice(0, 19)}Z
                      </span>
                    </div>
                    <span
                      className={`inline-flex items-center px-2.5 py-0.5 rounded-full border ${riskPillClass(
                        item.risk_level
                      )}`}
                    >
                      <span className="font-mono text-mono-sm">
                        {item.risk_level.toUpperCase()} RISK
                      </span>
                    </span>
                  </header>

                  {item.risk_reasons.length > 0 && (
                    <p className="font-body text-body-sm text-on-surface-subtle">
                      <strong>Risk reasons:</strong> {item.risk_reasons.join("; ")}
                    </p>
                  )}

                  {/* Masked Request Payload Viewer */}
                  <div className="p-3 rounded-sm bg-surface border border-outline-variant flex flex-col gap-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-label text-label-sm text-on-surface-muted">
                        Masked Request Payload
                      </span>
                      <span className="font-mono text-mono-sm text-outline">
                        PII Redacted
                      </span>
                    </div>
                    <div className="font-mono text-mono-sm text-on-surface leading-relaxed break-words">
                      <RedactedText text={JSON.stringify(item.request)} />
                    </div>
                  </div>

                  <footer className="pt-2 flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={commentVal}
                      onChange={(e) =>
                        setComments((prev) => ({
                          ...prev,
                          [item.run_id]: e.target.value,
                        }))
                      }
                      placeholder="Optional approval or rejection comment..."
                      className="flex-1 min-w-[180px] px-3 py-1.5 rounded-sm bg-surface border border-outline-variant font-body text-body-sm text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
                    />
                    <button
                      type="button"
                      disabled={isResolving}
                      onClick={() => onResolveApproval(item, true, commentVal)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm bg-success text-on-success hover:opacity-90 disabled:opacity-60 transition-opacity duration-state-change"
                    >
                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                        check_circle
                      </span>
                      <span className="font-label text-label-lg">Approve</span>
                    </button>
                    <button
                      type="button"
                      disabled={isResolving}
                      onClick={() => onResolveApproval(item, false, commentVal)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm bg-error text-on-error hover:opacity-90 disabled:opacity-60 transition-opacity duration-state-change"
                    >
                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                        cancel
                      </span>
                      <span className="font-label text-label-lg">Reject</span>
                    </button>
                  </footer>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
};
