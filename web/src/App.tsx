import { useCallback, useEffect, useMemo, useState } from "react";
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

type TabId = "approvals" | "ops" | "governance";

const PERSONAS: { role: PersonaRole; sub: string; department: string; label: string }[] = [
  { role: "FINANCE", sub: "fin-analyst-1", department: "finance", label: "FINANCE" },
  { role: "FINANCE_MANAGER", sub: "fin-mgr-1", department: "finance", label: "FINANCE_MANAGER" },
  { role: "DEVELOPER", sub: "dev-user-1", department: "it", label: "DEVELOPER" },
  { role: "IT_LEAD", sub: "it-lead-1", department: "it", label: "IT_LEAD" },
  { role: "GUEST", sub: "guest-1", department: "public", label: "GUEST" },
  { role: "ADMIN", sub: "admin-1", department: "platform", label: "ADMIN" },
];

const STATUS_BADGE_STYLES: Record<string, string> = {
  COMPLETED: "bg-emerald-100 text-emerald-800 border-emerald-200",
  AWAITING_APPROVAL: "bg-amber-100 text-amber-800 border-amber-200",
  REJECTED: "bg-rose-100 text-rose-800 border-rose-200",
  BLOCKED: "bg-red-100 text-red-900 border-red-300",
  ALLOWED: "bg-sky-100 text-sky-800 border-sky-200",
};

function StatusBadge({ status }: { status: string }) {
  const cls =
    STATUS_BADGE_STYLES[status] ?? "bg-slate-100 text-slate-800 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}
    >
      {status}
    </span>
  );
}

function MaskedJson({ data }: { data: Record<string, unknown> }) {
  const text = JSON.stringify(data);
  const parts = text.split(/(\[REDACTED:[A-Z_]+\])/g);
  return (
    <span className="font-mono text-xs text-slate-700 break-all">
      {parts.map((part, idx) =>
        part.startsWith("[REDACTED:") ? (
          <span
            key={idx}
            className="mx-0.5 inline-block rounded bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-900"
          >
            {part}
          </span>
        ) : (
          <span key={idx}>{part}</span>
        )
      )}
    </span>
  );
}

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
  const [activeTab, setActiveTab] = useState<TabId>("approvals");
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Dynamic workflows & form values
  const [workflowDetails, setWorkflowDetails] = useState<WorkflowDetail[]>([]);
  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>("procurement");
  const [formValues, setFormValues] = useState<Record<string, string>>({});

  // Dashboard data state
  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  // RAG query state
  const [ragInput, setRagInput] = useState("procurement approval threshold");
  const [ragDept, setRagDept] = useState("finance");
  const [ragResults, setRagResults] = useState<RagChunk[]>([]);
  const [ragCount, setRagCount] = useState<number | null>(null);

  const selectedWorkflow = useMemo(
    () => workflowDetails.find((w) => w.workflow_id === selectedWorkflowId) ?? workflowDetails[0],
    [workflowDetails, selectedWorkflowId]
  );

  const isRoleEligible = useMemo(() => {
    if (!selectedWorkflow) return true;
    return (
      selectedWorkflow.allowed_roles.includes("*") ||
      selectedWorkflow.allowed_roles.includes(persona.role)
    );
  }, [selectedWorkflow, persona.role]);

  const refreshData = useCallback(async (activeToken: string) => {
    if (!activeToken) return;
    try {
      const wfRes = await getWorkflows(activeToken);
      setWorkflowDetails(wfRes.details);
    } catch {
      // ignore if token failed
    }

    try {
      const [p, m, a] = await Promise.all([
        getPendingApprovals(activeToken),
        getOpsMetrics(activeToken),
        getAuditEvents(activeToken, 30),
      ]);
      setPending(p);
      setMetrics(m);
      setAuditEvents(a);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load dashboard data";
      setPending([]);
      setMetrics(null);
      setAuditEvents([]);
      setBanner({ type: "err", text: msg });
    }
  }, []);

  useEffect(() => {
    if (selectedWorkflow && Object.keys(formValues).length === 0) {
      setFormValues(buildDefaults(selectedWorkflow));
    }
  }, [selectedWorkflow, formValues]);

  useEffect(() => {
    let cancelled = false;
    getDevToken(persona.sub, persona.role, persona.department)
      .then((jwtToken) => {
        if (!cancelled) {
          setToken(jwtToken);
          setBanner({ type: "ok", text: `Signed in as ${persona.role} (${persona.sub})` });
          void refreshData(jwtToken);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setBanner({
            type: "err",
            text: err instanceof Error ? err.message : "Could not connect to API",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [persona, refreshData]);

  const handleSelectWorkflow = (wfId: string) => {
    setSelectedWorkflowId(wfId);
    const wf = workflowDetails.find((w) => w.workflow_id === wfId);
    setFormValues(buildDefaults(wf));
  };

  const applyPreset = (
    wfId: string,
    overrides: Record<string, string>
  ) => {
    const wf = workflowDetails.find((w) => w.workflow_id === wfId);
    setSelectedWorkflowId(wfId);
    setFormValues({ ...buildDefaults(wf), ...overrides });
  };

  const handleStartWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !selectedWorkflow) return;
    setSubmitting(true);
    const runId = `${selectedWorkflow.workflow_id}-${Date.now()}`;
    const payload: Record<string, unknown> = {};
    for (const field of selectedWorkflow.input_fields) {
      const raw = formValues[field.name] ?? "";
      payload[field.name] = field.field_type === "number" ? Number(raw || 0) : raw;
    }

    try {
      const res = await startWorkflow(selectedWorkflow.workflow_id, runId, payload, token);
      setBanner({
        type: "ok",
        text: `Run ${runId} -> ${String(res.status)} (Risk: ${String(res.risk_level ?? "N/A")})`,
      });
      await refreshData(token);
    } catch (err) {
      setBanner({ type: "err", text: err instanceof Error ? err.message : "Start failed" });
      await refreshData(token);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDecision = async (item: PendingApproval, approved: boolean) => {
    if (!token) return;
    setSubmitting(true);
    try {
      const res = await resumeWorkflow(
        item.workflow_id,
        item.run_id,
        approved,
        approved ? "Approved in dashboard" : "Rejected in dashboard",
        token
      );
      setBanner({
        type: "ok",
        text: `Run ${item.run_id} -> ${String(res.status)}`,
      });
      await refreshData(token);
    } catch (err) {
      setBanner({ type: "err", text: err instanceof Error ? err.message : "Decision failed" });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    try {
      const res = await queryRag(ragInput, ragDept || null, token);
      setRagResults(res.chunks);
      setRagCount(res.count);
    } catch (err) {
      setBanner({ type: "err", text: err instanceof Error ? err.message : "RAG query failed" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white shadow-sm">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
              NX
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-slate-900">NexusOps</h1>
              <p className="text-xs text-slate-500">Governed Enterprise AI Hub</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <label htmlFor="persona-select" className="text-xs font-medium text-slate-600">
              Persona
            </label>
            <select
              id="persona-select"
              value={persona.role}
              onChange={(e) => {
                const next = PERSONAS.find((p) => p.role === e.target.value);
                if (next) setPersona(next);
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 shadow-sm"
            >
              {PERSONAS.map((p) => (
                <option key={p.role} value={p.role}>
                  {p.label} ({p.department})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void refreshData(token)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              Refresh
            </button>
          </div>
        </div>
        <div className="mx-auto flex max-w-6xl gap-6 px-6">
          {(
            [
              ["approvals", `Workflows & Approvals (${pending.length})`],
              ["ops", "Ops Dashboard"],
              ["governance", "Governance & Audit"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`border-b-2 pb-3 text-sm font-medium transition-colors ${
                activeTab === id
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-6">
        {banner && (
          <div
            className={`rounded-lg border px-4 py-2.5 text-sm font-medium ${
              banner.type === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-rose-200 bg-rose-50 text-rose-800"
            }`}
          >
            {banner.text}
          </div>
        )}

        {activeTab === "approvals" && (
          <div className="space-y-6">
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <h2 className="text-base font-semibold text-slate-900">Run Workflow</h2>
                  {selectedWorkflow && (
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                        isRoleEligible
                          ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                          : "border-rose-200 bg-rose-50 text-rose-700"
                      }`}
                    >
                      {isRoleEligible
                        ? `Eligible: ${persona.role}`
                        : `Blocked for ${persona.role} (needs ${selectedWorkflow.allowed_roles.join(", ")})`}
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      applyPreset("procurement", {
                        vendor_id: "VND-1001",
                        erp_dept: "FIN",
                        amount: "150000",
                        description: "High-value turbine quote ACCT-9012-3401",
                      })
                    }
                    className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    Preset: Procurement + PII
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      applyPreset("it_change", {
                        service_name: "payments-api",
                        description: "Deploy settlement retry upgrade",
                      })
                    }
                    className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                  >
                    Preset: Critical IT Change
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      applyPreset("ops_vendor_order", {
                        vendor_id: "VND-1001",
                        amount: "6500",
                        description: "OPS conveyor sensor replacement ACCT-9012-3401",
                      })
                    }
                    className="rounded-md border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800 hover:bg-teal-100"
                  >
                    Preset: Ops Vendor Order
                  </button>
                </div>
              </div>

              <form onSubmit={handleStartWorkflow} className="grid gap-4 md:grid-cols-4">
                <div>
                  <label className="block text-xs font-medium text-slate-600">Workflow</label>
                  <select
                    value={selectedWorkflow?.workflow_id ?? selectedWorkflowId}
                    onChange={(e) => handleSelectWorkflow(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
                  >
                    {workflowDetails.map((wf) => (
                      <option key={wf.workflow_id} value={wf.workflow_id}>
                        {wf.name} ({wf.workflow_id})
                      </option>
                    ))}
                  </select>
                </div>

                {selectedWorkflow?.input_fields.map((field) => (
                  <div key={field.name}>
                    <label className="block text-xs font-medium text-slate-600">
                      {field.label}
                    </label>
                    <input
                      type={field.field_type}
                      required={field.required}
                      value={formValues[field.name] ?? ""}
                      onChange={(e) =>
                        setFormValues((prev) => ({ ...prev, [field.name]: e.target.value }))
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                ))}

                <div className="flex items-center justify-between md:col-span-4">
                  <p className="text-xs text-slate-500">
                    {selectedWorkflow
                      ? `Approver: ${selectedWorkflow.approver_role}${
                          selectedWorkflow.approval_amount_threshold !== null
                            ? ` · Escalates above ${selectedWorkflow.approval_amount_threshold.toLocaleString()}`
                            : ""
                        }`
                      : "Loading workflow schema..."}
                  </p>
                  <button
                    type="submit"
                    disabled={submitting || !selectedWorkflow}
                    className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    {submitting ? "Submitting..." : "Start Workflow"}
                  </button>
                </div>
              </form>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="mb-3 text-base font-semibold text-slate-900">
                Pending Approvals ({pending.length})
              </h2>
              {pending.length === 0 ? (
                <p className="text-sm text-slate-500">No workflows awaiting approval.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Run ID</th>
                        <th className="py-2 pr-4">Workflow</th>
                        <th className="py-2 pr-4">Approver</th>
                        <th className="py-2 pr-4">Reasons</th>
                        <th className="py-2 pr-4">Request (Masked)</th>
                        <th className="py-2">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {pending.map((item) => (
                        <tr key={item.run_id}>
                          <td className="py-2.5 pr-4 font-mono text-xs">{item.run_id}</td>
                          <td className="py-2.5 pr-4 font-medium">{item.workflow_id}</td>
                          <td className="py-2.5 pr-4 text-xs font-semibold text-slate-700">
                            {item.approver_role}
                          </td>
                          <td className="py-2.5 pr-4 text-xs text-slate-600">
                            {item.risk_reasons.join("; ")}
                          </td>
                          <td className="py-2.5 pr-4">
                            <MaskedJson data={item.request} />
                          </td>
                          <td className="flex gap-2 py-2.5">
                            <button
                              type="button"
                              disabled={submitting}
                              onClick={() => void handleDecision(item, true)}
                              className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              disabled={submitting}
                              onClick={() => void handleDecision(item, false)}
                              className="rounded bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                            >
                              Reject
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        )}

        {activeTab === "ops" && (
          <div className="space-y-6">
            {metrics?.alerts.map((alert) => (
              <div
                key={alert.code}
                className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-900 shadow-sm"
              >
                <p className="text-sm font-bold">ALERT: {alert.code}</p>
                <p className="text-sm">{alert.message}</p>
              </div>
            ))}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {[
                ["Total Runs", metrics?.total_runs ?? 0],
                ["Pending Approvals", metrics?.pending_approvals ?? 0],
                ["Failures / Blocked", metrics?.failures ?? 0],
                ["Avg Latency", `${metrics?.avg_latency_ms ?? 0} ms`],
                ["Override Rate", `${((metrics?.override_rate ?? 0) * 100).toFixed(1)}%`],
              ].map(([label, val]) => (
                <div
                  key={String(label)}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <p className="text-xs font-medium text-slate-500">{label}</p>
                  <p className="mt-1 text-2xl font-bold text-slate-900">{val}</p>
                </div>
              ))}
            </div>

            <div className="grid gap-6 md:grid-cols-2">
              <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <h2 className="mb-3 text-base font-semibold text-slate-900">Spend by Department</h2>
                <ul className="space-y-2 text-sm">
                  {Object.entries(metrics?.spend_by_department ?? {}).map(([dept, usd]) => (
                    <li key={dept} className="flex justify-between border-b border-slate-100 pb-1">
                      <span className="font-medium uppercase text-slate-700">{dept}</span>
                      <span className="font-mono text-slate-900">${usd.toFixed(6)}</span>
                    </li>
                  ))}
                  {Object.keys(metrics?.spend_by_department ?? {}).length === 0 && (
                    <li className="text-slate-500">No model spend recorded yet.</li>
                  )}
                </ul>
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <h2 className="mb-3 text-base font-semibold text-slate-900">Runs by Workflow</h2>
                <ul className="space-y-2 text-sm">
                  {Object.entries(metrics?.runs_by_workflow ?? {}).map(([wf, count]) => (
                    <li key={wf} className="flex justify-between border-b border-slate-100 pb-1">
                      <span className="font-medium text-slate-700">{wf}</span>
                      <span className="font-mono text-slate-900">{count}</span>
                    </li>
                  ))}
                  {Object.keys(metrics?.runs_by_workflow ?? {}).length === 0 && (
                    <li className="text-slate-500">No workflow runs recorded yet.</li>
                  )}
                </ul>
              </section>
            </div>
          </div>
        )}

        {activeTab === "governance" && (
          <div className="space-y-6">
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="mb-3 text-base font-semibold text-slate-900">
                Role-Filtered Policy RAG Query
              </h2>
              <form onSubmit={handleRagSearch} className="flex flex-wrap gap-3">
                <input
                  value={ragInput}
                  onChange={(e) => setRagInput(e.target.value)}
                  placeholder="Ask policy question..."
                  className="min-w-[260px] flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                />
                <input
                  value={ragDept}
                  onChange={(e) => setRagDept(e.target.value)}
                  placeholder="Department (finance / it)"
                  className="w-40 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-md bg-indigo-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  Query
                </button>
              </form>
              {ragCount !== null && (
                <div className="mt-4 space-y-2">
                  <p className="text-xs font-medium text-slate-500">
                    Returned {ragCount} chunk(s) for role {persona.role}
                  </p>
                  {ragResults.map((chunk, idx) => (
                    <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
                      <p className="text-xs font-semibold text-slate-700">
                        {chunk.source} — {chunk.section}
                      </p>
                      <p className="mt-1 text-slate-700">{chunk.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="mb-3 text-base font-semibold text-slate-900">
                Audit Log (PII-Masked)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-4">Action</th>
                      <th className="py-2 pr-4">Role</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2 pr-4">Workflow</th>
                      <th className="py-2">Payload</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditEvents.map((ev) => (
                      <tr key={ev.id}>
                        <td className="py-2 pr-4 font-mono text-xs">{ev.action}</td>
                        <td className="py-2 pr-4 text-xs font-medium">{ev.actor_role}</td>
                        <td className="py-2 pr-4">
                          <StatusBadge status={ev.status} />
                        </td>
                        <td className="py-2 pr-4 text-xs">{ev.workflow_id}</td>
                        <td className="py-2">
                          <MaskedJson data={ev.payload_json} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
