import { useCallback, useEffect, useState } from "react";
import {
  AuditEvent,
  OpsMetrics,
  PendingApproval,
  PersonaRole,
  RagChunk,
  getAuditEvents,
  getDevToken,
  getOpsMetrics,
  getPendingApprovals,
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

export default function App() {
  const [persona, setPersona] = useState(PERSONAS[0]);
  const [token, setToken] = useState<string>("");
  const [activeTab, setActiveTab] = useState<TabId>("approvals");
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Workflow run form state
  const [workflowId, setWorkflowId] = useState<"procurement" | "it_change">("procurement");
  const [vendorId, setVendorId] = useState("VND-1001");
  const [erpDept, setErpDept] = useState("FIN");
  const [amount, setAmount] = useState("150000");
  const [serviceName, setServiceName] = useState("payments-api");
  const [description, setDescription] = useState("Valve order ACCT-9012-3401");

  // Dashboard data state
  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  // RAG query state
  const [ragInput, setRagInput] = useState("procurement approval threshold");
  const [ragDept, setRagDept] = useState("finance");
  const [ragResults, setRagResults] = useState<RagChunk[]>([]);
  const [ragCount, setRagCount] = useState<number | null>(null);

  const refreshData = useCallback(
    async (activeToken: string) => {
      if (!activeToken) return;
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
    },
    []
  );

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

  const handleStartWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    const runId = `${workflowId}-${Date.now()}`;
    const payload =
      workflowId === "procurement"
        ? { vendor_id: vendorId, erp_dept: erpDept, amount: Number(amount), description }
        : { service_name: serviceName, description };

    try {
      const res = await startWorkflow(workflowId, runId, payload, token);
      setBanner({
        type: "ok",
        text: `Run ${runId} -> ${String(res.status)} (Risk: ${String(res.risk_level ?? "N/A")})`,
      });
      await refreshData(token);
    } catch (err) {
      setBanner({ type: "err", text: err instanceof Error ? err.message : "Start failed" });
      await refreshData(token);
    }
  };

  const applyProcurementHighPiiPreset = () => {
    setWorkflowId("procurement");
    setVendorId("VND-1001");
    setErpDept("FIN");
    setAmount("150000");
    setDescription("High-value turbine quote ACCT-9012-3401");
  };

  const applyItCriticalPreset = () => {
    setWorkflowId("it_change");
    setServiceName("payments-api");
    setDescription("Deploy settlement retry upgrade");
  };

  const handleDecision = async (item: PendingApproval, approved: boolean) => {
    if (!token) return;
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
    }
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    try {
      const res = await queryRag(ragInput, ragDept || null, token);
      setRagResults(res.chunks);
      setRagCount(res.count);
    } catch (err) {
      setBanner({ type: "err", text: err instanceof Error ? err.message : "RAG query failed" });
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">NexusOps</h1>
            <p className="text-xs text-slate-500">Governed Enterprise AI Hub</p>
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
              ["approvals", "Workflows & Approvals"],
              ["ops", "Ops Dashboard"],
              ["governance", "Governance & Audit"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`border-b-2 pb-3 text-sm font-medium ${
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
            className={`rounded-md border px-4 py-2.5 text-sm ${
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
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900">Run Workflow</h2>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={applyProcurementHighPiiPreset}
                    className="rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    Preset: High-Value Quote + PII
                  </button>
                  <button
                    type="button"
                    onClick={applyItCriticalPreset}
                    className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                  >
                    Preset: Critical IT Change
                  </button>
                </div>
              </div>
              <form onSubmit={handleStartWorkflow} className="grid gap-4 md:grid-cols-4">
                <div>
                  <label className="block text-xs font-medium text-slate-600">Workflow</label>
                  <select
                    value={workflowId}
                    onChange={(e) => setWorkflowId(e.target.value as "procurement" | "it_change")}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                  >
                    <option value="procurement">Procurement</option>
                    <option value="it_change">IT Change</option>
                  </select>
                </div>

                {workflowId === "procurement" ? (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-slate-600">Vendor ID</label>
                      <input
                        value={vendorId}
                        onChange={(e) => setVendorId(e.target.value)}
                        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-600">Amount (Rs)</label>
                      <input
                        type="number"
                        value={amount}
                        onChange={(e) => setAmount(e.target.value)}
                        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                      />
                    </div>
                  </>
                ) : (
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Service Name</label>
                    <input
                      value={serviceName}
                      onChange={(e) => setServiceName(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                )}

                <div>
                  <label className="block text-xs font-medium text-slate-600">Description</label>
                  <input
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                  />
                </div>

                <div className="md:col-span-4">
                  <button
                    type="submit"
                    className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    Start Workflow
                  </button>
                </div>
              </form>
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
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
                          <td className="py-2.5 pr-4">{item.workflow_id}</td>
                          <td className="py-2.5 pr-4 text-xs font-medium">{item.approver_role}</td>
                          <td className="py-2.5 pr-4 text-xs text-slate-600">
                            {item.risk_reasons.join("; ")}
                          </td>
                          <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                            {JSON.stringify(item.request)}
                          </td>
                          <td className="flex gap-2 py-2.5">
                            <button
                              type="button"
                              onClick={() => void handleDecision(item, true)}
                              className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDecision(item, false)}
                              className="rounded bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-rose-700"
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
                className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-900"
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
                  className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <p className="text-xs font-medium text-slate-500">{label}</p>
                  <p className="mt-1 text-2xl font-bold text-slate-900">{val}</p>
                </div>
              ))}
            </div>

            <div className="grid gap-6 md:grid-cols-2">
              <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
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

              <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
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
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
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
                  className="rounded-md bg-indigo-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700"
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
                    <div key={idx} className="rounded border border-slate-200 bg-slate-50 p-3 text-sm">
                      <p className="text-xs font-semibold text-slate-700">
                        {chunk.source} — {chunk.section}
                      </p>
                      <p className="mt-1 text-slate-700">{chunk.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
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
                          <span
                            className={`rounded px-2 py-0.5 text-xs font-semibold ${
                              ev.status === "BLOCKED"
                                ? "bg-rose-100 text-rose-800"
                                : "bg-slate-100 text-slate-800"
                            }`}
                          >
                            {ev.status}
                          </span>
                        </td>
                        <td className="py-2 pr-4 text-xs">{ev.workflow_id}</td>
                        <td className="py-2 font-mono text-xs text-slate-600">
                          {JSON.stringify(ev.payload_json)}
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
