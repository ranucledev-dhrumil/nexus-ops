const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export type PersonaRole =
  | "FINANCE"
  | "FINANCE_MANAGER"
  | "DEVELOPER"
  | "IT_LEAD"
  | "GUEST"
  | "ADMIN";

export interface PendingApproval {
  run_id: string;
  workflow_id: string;
  department: string;
  status: string;
  risk_level: string;
  risk_reasons: string[];
  approver_role: string;
  request: Record<string, unknown>;
  created_at: string;
}

export interface OpsAlert {
  code: string;
  severity: string;
  message: string;
  override_rate: number;
  threshold: number;
}

export interface OpsMetrics {
  total_runs: number;
  pending_approvals: number;
  failures: number;
  avg_latency_ms: number;
  reviewed_runs: number;
  human_overrides: number;
  override_rate: number;
  override_threshold: number;
  spend_by_department: Record<string, number>;
  runs_by_workflow: Record<string, number>;
  alerts: OpsAlert[];
}

export interface AuditEvent {
  id: number;
  run_id: string;
  workflow_id: string;
  actor_sub: string;
  actor_role: string;
  department: string;
  action: string;
  status: string;
  payload_json: Record<string, unknown>;
  created_at: string;
}

export interface RagChunk {
  id: number | null;
  source: string;
  department: string;
  section: string;
  content: string;
  score: number;
}

export interface WorkflowFieldSpec {
  name: string;
  label: string;
  field_type: "number" | "text";
  required: boolean;
  default: string | number;
}

export interface WorkflowDetail {
  workflow_id: string;
  name: string;
  department: string;
  allowed_roles: string[];
  approver_role: string;
  approval_amount_threshold: number | null;
  input_fields: WorkflowFieldSpec[];
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export async function getDevToken(
  sub: string,
  role: PersonaRole,
  department: string
): Promise<string> {
  const data = await requestJson<{ access_token: string }>("/auth/dev-token", {
    method: "POST",
    body: JSON.stringify({ sub, role, department }),
  });
  return data.access_token;
}

export async function startWorkflow(
  workflowId: string,
  runId: string,
  requestPayload: Record<string, unknown>,
  token: string
): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>(
    `/workflows/${workflowId}/start`,
    {
      method: "POST",
      body: JSON.stringify({ run_id: runId, request: requestPayload }),
    },
    token
  );
}

export async function resumeWorkflow(
  workflowId: string,
  runId: string,
  approved: boolean,
  comment: string,
  token: string
): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>(
    `/workflows/${workflowId}/resume`,
    {
      method: "POST",
      body: JSON.stringify({ run_id: runId, approved, comment }),
    },
    token
  );
}

export async function getWorkflows(
  token: string
): Promise<{ workflows: string[]; details: WorkflowDetail[] }> {
  return requestJson<{ workflows: string[]; details: WorkflowDetail[] }>(
    "/workflows",
    { method: "GET" },
    token
  );
}

export async function getPendingApprovals(token: string): Promise<PendingApproval[]> {
  const data = await requestJson<{ pending: PendingApproval[] }>(
    "/approvals/pending",
    { method: "GET" },
    token
  );
  return data.pending;
}

export async function getOpsMetrics(token: string): Promise<OpsMetrics> {
  return requestJson<OpsMetrics>("/ops/metrics", { method: "GET" }, token);
}

export async function getAuditEvents(token: string, limit = 50): Promise<AuditEvent[]> {
  const data = await requestJson<{ events: AuditEvent[] }>(
    `/audit?limit=${limit}`,
    { method: "GET" },
    token
  );
  return data.events;
}

export async function queryRag(
  query: string,
  department: string | null,
  token: string
): Promise<{ chunks: RagChunk[]; count: number }> {
  return requestJson<{ chunks: RagChunk[]; count: number }>(
    "/rag/query",
    {
      method: "POST",
      body: JSON.stringify({ query, department: department || null, top_k: 5 }),
    },
    token
  );
}
