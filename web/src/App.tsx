import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AuditEvent,
  OpsMetrics,
  PendingApproval,
  PersonaRole,
  RagChunk,
  WorkflowDetail,
  getAuditEvents,
  getDevToken,
  getOpsMetrics,
  getPendingApprovals,
  getWorkflows,
  queryRag,
  resumeWorkflow,
  startWorkflow,
} from "./api";
import { GovernanceView } from "./components/GovernanceView";
import { OpsView } from "./components/OpsView";
import { NavTab, Sidebar } from "./components/Sidebar";
import { LatestRunResult, WorkflowsView } from "./components/WorkflowsView";

const PERSONAS: {
  role: PersonaRole;
  sub: string;
  department: string;
  label: string;
}[] = [
  { role: "FINANCE", sub: "fin-analyst-1", department: "finance", label: "FINANCE" },
  {
    role: "FINANCE_MANAGER",
    sub: "fin-mgr-1",
    department: "finance",
    label: "FINANCE_MANAGER",
  },
  { role: "DEVELOPER", sub: "dev-user-1", department: "it", label: "DEVELOPER" },
  { role: "IT_LEAD", sub: "it-lead-1", department: "it", label: "IT_LEAD" },
  { role: "GUEST", sub: "guest-1", department: "public", label: "GUEST" },
  { role: "ADMIN", sub: "admin-1", department: "platform", label: "ADMIN" },
];

const TAB_META: Record<NavTab, { title: string; subtitle: string }> = {
  workflows: {
    title: "Workflows & Approvals",
    subtitle:
      "Execute policy-governed AI workflows and review human-in-the-loop sign-offs.",
  },
  ops: {
    title: "Ops Dashboard",
    subtitle:
      "Real-time execution telemetry, LLM spend attribution, and override-rate guardrails.",
  },
  governance: {
    title: "Governance & Audit",
    subtitle:
      "Role-filtered policy RAG retrieval and immutable execution audit trail.",
  },
};

function buildDefaults(wf: WorkflowDetail | undefined): Record<string, string> {
  if (!wf) return {};
  const next: Record<string, string> = {};
  for (const field of wf.input_fields) {
    if (field.name === "description") {
      next[field.name] =
        wf.workflow_id === "it_change"
          ? "Deploy settlement retry upgrade"
          : "Turbine quote ACCT-9012-3401";
    } else {
      next[field.name] = String(field.default ?? "");
    }
  }
  return next;
}

export default function App() {
  const [persona, setPersona] = useState(PERSONAS[0]);
  const [token, setToken] = useState<string>("");
  const [activeTab, setActiveTab] = useState<NavTab>("workflows");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [apiConnected, setApiConnected] = useState(true);

  const [toast, setToast] = useState<{ type: "ok" | "err"; text: string } | null>(
    null
  );
  const [submitting, setSubmitting] = useState(false);

  // Dynamic workflows & form values
  const [workflowDetails, setWorkflowDetails] = useState<WorkflowDetail[]>([]);
  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>("procurement");
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [latestRun, setLatestRun] = useState<LatestRunResult | null>(null);

  // Dashboard data state
  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  // RAG query state
  const [ragQuery, setRagQuery] = useState("procurement approval threshold");
  const [ragDept, setRagDept] = useState("finance");
  const [ragChunks, setRagChunks] = useState<RagChunk[]>([]);
  const [ragCount, setRagCount] = useState<number | null>(null);

  const selectedWorkflow = useMemo(
    () =>
      workflowDetails.find((w) => w.workflow_id === selectedWorkflowId) ??
      workflowDetails[0],
    [workflowDetails, selectedWorkflowId]
  );

  const refreshData = useCallback(async (authToken: string) => {
    const [wfRes, p, m, a] = await Promise.all([
      getWorkflows(authToken),
      getPendingApprovals(authToken),
      getOpsMetrics(authToken),
      getAuditEvents(authToken, 50),
    ]);

    setApiConnected(true);
    setWorkflowDetails(wfRes.details ?? []);
    setPending(p);
    setMetrics(m);
    setAuditEvents(a);

    if (wfRes.details && wfRes.details.length > 0) {
      setSelectedWorkflowId((currentId) => {
        const found = wfRes.details.find((w) => w.workflow_id === currentId);
        const chosen = found ?? wfRes.details[0];
        setFormValues((prev) =>
          Object.keys(prev).length > 0 && found ? prev : buildDefaults(chosen)
        );
        return chosen.workflow_id;
      });
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const tok = await getDevToken(persona.sub, persona.role, persona.department);
        if (!active) return;
        setToken(tok);
        await refreshData(tok);
      } catch (err) {
        if (!active) return;
        setApiConnected(false);
        setToast({
          type: "err",
          text: err instanceof Error ? err.message : "Failed to initialize session",
        });
      }
    })();
    return () => {
      active = false;
    };
  }, [persona, refreshData]);

  const handleSelectWorkflow = (wfId: string) => {
    setSelectedWorkflowId(wfId);
    const wf = workflowDetails.find((w) => w.workflow_id === wfId);
    setFormValues(buildDefaults(wf));
  };

  const handleApplyPreset = (
    presetKey: "procurement_pii" | "critical_it" | "ops_vendor"
  ) => {
    const targetId =
      presetKey === "procurement_pii"
        ? "procurement"
        : presetKey === "critical_it"
        ? "it_change"
        : "ops_vendor_order";

    const wf = workflowDetails.find((w) => w.workflow_id === targetId);
    if (!wf) {
      setToast({
        type: "err",
        text: `Workflow '${targetId}' is not currently loaded on the backend.`,
      });
      return;
    }

    setSelectedWorkflowId(wf.workflow_id);
    const defaults = buildDefaults(wf);

    if (presetKey === "procurement_pii") {
      setFormValues({
        ...defaults,
        vendor: "Apex Industrial",
        amount: "45000",
        description: "Turbine quote ACCT-9012-3401",
      });
    } else if (presetKey === "critical_it") {
      setFormValues({
        ...defaults,
        system: "payment-gateway",
        change_type: "schema_migration",
        risk_hint: "critical",
        description: "Deploy settlement retry upgrade",
      });
    } else {
      setFormValues(defaults);
    }
    setToast({ type: "ok", text: `Loaded preset into ${wf.workflow_id}.` });
  };

  const handleStartWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !selectedWorkflow) return;
    setSubmitting(true);
    const runId = `run_${Math.random().toString(16).slice(2, 10)}`;

    try {
      const payload: Record<string, unknown> = {};
      for (const field of selectedWorkflow.input_fields) {
        const raw = formValues[field.name] ?? "";
        payload[field.name] =
          field.field_type === "number" ? Number(raw || 0) : raw;
      }

      const res = await startWorkflow(
        selectedWorkflow.workflow_id,
        runId,
        payload,
        token
      );
      const status = String(res.status ?? "COMPLETED");
      setLatestRun({
        run_id: String(res.run_id ?? runId),
        workflow_id: selectedWorkflow.workflow_id,
        status,
        risk_level: res.risk_level ? String(res.risk_level) : undefined,
        risk_reasons: Array.isArray(res.risk_reasons)
          ? res.risk_reasons.map(String)
          : undefined,
        execution_result:
          res.execution_result && typeof res.execution_result === "object"
            ? (res.execution_result as Record<string, unknown>)
            : null,
      });
      setToast({
        type: status === "BLOCKED" || status === "REJECTED" ? "err" : "ok",
        text: `Workflow ${selectedWorkflow.workflow_id} (${runId}) -> ${status}`,
      });
      await refreshData(token);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Workflow start failed";
      setLatestRun({
        run_id: runId,
        workflow_id: selectedWorkflow.workflow_id,
        status: "BLOCKED",
        risk_level: "HIGH",
        risk_reasons: [msg],
      });
      setToast({ type: "err", text: msg });
    } finally {
      setSubmitting(false);
    }
  };

  const handleResolveApproval = async (
    item: PendingApproval,
    approved: boolean,
    comment: string
  ) => {
    if (!token) return;
    setSubmitting(true);
    try {
      const res = await resumeWorkflow(
        item.workflow_id,
        item.run_id,
        approved,
        comment.trim() ||
          (approved ? "Approved in NexusOps UI" : "Rejected in NexusOps UI"),
        token
      );
      setToast({
        type: approved ? "ok" : "err",
        text: `${approved ? "Approved" : "Rejected"} ${item.run_id} -> ${String(
          res.status
        )}`,
      });
      await refreshData(token);
    } catch (err) {
      setToast({
        type: "err",
        text: err instanceof Error ? err.message : "Decision failed",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSearchPolicies = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    try {
      const res = await queryRag(ragQuery, ragDept || null, token);
      setRagChunks(res.chunks);
      setRagCount(res.count);
      setToast({
        type: res.count === 0 && persona.role === "GUEST" ? "err" : "ok",
        text: `Executed role-filtered RAG search for ${persona.role}: ${res.count} chunk(s) returned.`,
      });
    } catch (err) {
      setToast({
        type: "err",
        text: err instanceof Error ? err.message : "RAG query failed",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRefresh = async () => {
    if (!token) return;
    try {
      await refreshData(token);
      setToast({ type: "ok", text: "Synchronized workflows, metrics, and audit log." });
    } catch (err) {
      setApiConnected(false);
      setToast({
        type: "err",
        text: err instanceof Error ? err.message : "Refresh failed",
      });
    }
  };

  const hasOverrideAlert = Boolean(
    metrics &&
      (metrics.alerts.length > 0 ||
        metrics.override_rate > metrics.override_threshold)
  );

  const pageMeta = TAB_META[activeTab];

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-canvas text-on-canvas">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        pendingCount={pending.length}
        hasOverrideAlert={hasOverrideAlert}
        apiConnected={apiConnected}
        personaLabel={`${persona.role} (${persona.department})`}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Utility Bar */}
        <header className="bg-surface border-b border-outline-variant px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Toggle navigation"
              className="lg:hidden inline-flex items-center justify-center w-9 h-9 rounded-sm border border-outline-variant text-on-surface hover:bg-surface-muted"
            >
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                menu
              </span>
            </button>
            <div className="min-w-0">
              <h1 className="font-headline text-headline-lg text-on-surface">
                {pageMeta.title}
              </h1>
              <p className="font-body text-body-sm text-on-surface-muted">
                {pageMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 min-w-0 max-w-full">
            <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
              <label
                htmlFor="persona-select"
                className="font-label text-label-sm text-on-surface-muted"
              >
                Persona
              </label>
              <select
                id="persona-select"
                value={persona.role}
                onChange={(e) => {
                  const next = PERSONAS.find((p) => p.role === e.target.value);
                  if (next) {
                    setPersona(next);
                    setToast({
                      type: "ok",
                      text: `Switched active persona to ${next.role} (${next.department}).`,
                    });
                  }
                }}
                className="max-w-full px-3 py-1.5 rounded-sm bg-surface border border-outline-variant font-mono text-mono-sm text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
              >
                {PERSONAS.map((p) => (
                  <option key={p.role} value={p.role}>
                    {p.label} ({p.department})
                  </option>
                ))}
              </select>
              <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-outline-variant">
                <span className="font-mono text-mono-sm">{persona.department}</span>
              </span>
            </div>

            <button
              type="button"
              onClick={handleRefresh}
              className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-sm bg-surface border border-outline-variant text-on-surface hover:bg-surface-muted transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                refresh
              </span>
              <span className="font-label text-label-lg">Refresh</span>
            </button>
          </div>
        </header>

        {/* Non-intrusive Toast / Status Banner */}
        {toast && (
          <div
            role="status"
            className={`mx-6 mt-4 px-4 py-2.5 rounded-sm border flex items-center justify-between gap-3 ${
              toast.type === "err"
                ? "bg-error-container text-on-error-container border-error-border"
                : "bg-success-container text-on-success-container border-success-border"
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="material-symbols-outlined text-[18px] shrink-0"
                aria-hidden="true"
              >
                {toast.type === "err" ? "gpp_bad" : "check_circle"}
              </span>
              <span className="font-body text-body-sm">{toast.text}</span>
            </div>
            <button
              type="button"
              onClick={() => setToast(null)}
              aria-label="Dismiss status"
              className="inline-flex items-center justify-center w-6 h-6 rounded-sm hover:bg-surface-muted"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                close
              </span>
            </button>
          </div>
        )}

        {/* Main Workspace */}
        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">
          {activeTab === "workflows" && (
            <WorkflowsView
              personaRole={persona.role}
              workflowDetails={workflowDetails}
              selectedWorkflowId={selectedWorkflowId}
              onSelectWorkflow={handleSelectWorkflow}
              formValues={formValues}
              onChangeField={(name, value) =>
                setFormValues((prev) => ({ ...prev, [name]: value }))
              }
              onApplyPreset={handleApplyPreset}
              onStartWorkflow={handleStartWorkflow}
              isStarting={submitting}
              latestRun={latestRun}
              pendingApprovals={pending}
              onResolveApproval={handleResolveApproval}
              isResolving={submitting}
            />
          )}

          {activeTab === "ops" && (
            <OpsView
              metrics={metrics}
              onInspectAudit={() => setActiveTab("governance")}
            />
          )}

          {activeTab === "governance" && (
            <GovernanceView
              personaRole={persona.role}
              ragQuery={ragQuery}
              onChangeRagQuery={setRagQuery}
              ragDept={ragDept}
              onChangeRagDept={setRagDept}
              onSearchPolicies={handleSearchPolicies}
              isSearchingRag={submitting}
              ragChunks={ragChunks}
              ragCount={ragCount}
              auditEvents={auditEvents}
            />
          )}
        </main>
      </div>
    </div>
  );
}
