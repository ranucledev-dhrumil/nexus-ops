import React, { useState } from "react";
import type { AuditEvent, PersonaRole, RagChunk } from "../api";
import { RedactedText } from "./RedactedText";

interface GovernanceViewProps {
  personaRole: PersonaRole;
  ragQuery: string;
  onChangeRagQuery: (q: string) => void;
  ragDept: string;
  onChangeRagDept: (dept: string) => void;
  onSearchPolicies: (e: React.FormEvent) => void;
  isSearchingRag: boolean;
  ragChunks: RagChunk[];
  ragCount: number | null;
  auditEvents: AuditEvent[];
}

const AUDIT_FILTERS = [
  "ALL",
  "COMPLETED",
  "AWAITING_APPROVAL",
  "BLOCKED",
  "REJECTED",
] as const;

function auditStatusBadgeClass(status: string): string {
  switch (status.toUpperCase()) {
    case "COMPLETED":
    case "ALLOWED":
      return "bg-success-container text-on-success-container border-success-border";
    case "AWAITING_APPROVAL":
      return "bg-warning-container text-on-warning-container border-warning-border";
    case "BLOCKED":
    case "REJECTED":
    case "FAILED":
      return "bg-error-container text-on-error-container border-error-border";
    default:
      return "bg-surface-muted text-on-surface-subtle border-outline-variant";
  }
}

export const GovernanceView: React.FC<GovernanceViewProps> = ({
  personaRole,
  ragQuery,
  onChangeRagQuery,
  ragDept,
  onChangeRagDept,
  onSearchPolicies,
  isSearchingRag,
  ragChunks,
  ragCount,
  auditEvents,
}) => {
  const [statusFilter, setStatusFilter] = useState<string>("ALL");

  const filteredEvents =
    statusFilter === "ALL"
      ? auditEvents
      : auditEvents.filter((ev) => ev.status.toUpperCase() === statusFilter);

  const displayCount = ragCount ?? ragChunks.length;

  return (
    <div className="flex flex-col gap-6">
      {/* Card 1: Role-Filtered Policy RAG Explorer */}
      <section
        aria-labelledby="rag-heading"
        className="bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5"
      >
        <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-outline-variant">
          <div className="flex items-center gap-2">
            <span
              className="material-symbols-outlined text-primary text-[20px]"
              aria-hidden="true"
            >
              policy
            </span>
            <h2
              id="rag-heading"
              className="font-headline text-headline-md text-on-surface"
            >
              Role-Filtered Policy RAG Explorer
            </h2>
          </div>
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-outline-variant tabular-nums">
            <span className="font-mono text-mono-sm">
              {displayCount} chunks returned
            </span>
          </span>
        </header>

        <form onSubmit={onSearchPolicies} className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <span
              className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-outline text-[18px] pointer-events-none"
              aria-hidden="true"
            >
              search
            </span>
            <input
              type="search"
              value={ragQuery}
              onChange={(e) => onChangeRagQuery(e.target.value)}
              placeholder="Search enterprise governance policies..."
              className="w-full pl-9 pr-3 py-2 rounded-sm bg-surface border border-outline-variant font-body text-body-md text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
            />
          </div>

          <select
            aria-label="Department filter"
            value={ragDept}
            onChange={(e) => onChangeRagDept(e.target.value)}
            className="px-3 py-2 rounded-sm bg-surface border border-outline-variant font-body text-body-md text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
          >
            <option value="">Department: All</option>
            <option value="finance">finance</option>
            <option value="it">it</option>
            <option value="operations">operations</option>
            <option value="hr">hr</option>
          </select>

          <button
            type="submit"
            disabled={isSearchingRag}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-sm bg-primary text-on-primary hover:bg-on-primary-container disabled:opacity-60 transition-colors duration-state-change"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              manage_search
            </span>
            <span className="font-label text-label-lg">
              {isSearchingRag ? "Searching..." : "Search Policies"}
            </span>
          </button>
        </form>

        {ragChunks.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {ragChunks.map((chunk, idx) => (
              <article
                key={chunk.id ?? `${chunk.source}-${idx}`}
                className="bg-surface-subtle border border-outline-variant rounded p-4 flex flex-col gap-2.5"
              >
                <header className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-mono-sm text-on-surface">
                      {chunk.source}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-primary-container text-on-primary-container font-mono text-mono-sm">
                      {chunk.department}
                    </span>
                  </div>
                  <span className="font-mono text-mono-sm text-success tabular-nums">
                    score {chunk.score.toFixed(2)}
                  </span>
                </header>
                <div className="font-label text-label-sm text-on-surface-muted">
                  {chunk.section}
                </div>
                <p className="font-body text-body-sm text-on-surface-subtle">
                  {chunk.content}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <div className="py-8 px-4 rounded-sm border border-dashed border-error-border bg-error-container text-on-error-container text-center flex flex-col items-center gap-2">
            <span
              className="material-symbols-outlined text-error text-[26px]"
              aria-hidden="true"
            >
              lock
            </span>
            <div className="font-mono text-mono-md">
              0 chunks returned for role {personaRole}
            </div>
            <p className="font-body text-body-sm">
              Policy corpus access is restricted by RBAC department entitlements.
              Run a search or switch to an authorized persona to inspect internal
              policy chunks.
            </p>
          </div>
        )}
      </section>

      {/* Card 2: Audit Log Card */}
      <section
        aria-labelledby="audit-heading"
        className="bg-surface border border-outline-variant rounded p-6 flex flex-col gap-5"
      >
        <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-outline-variant">
          <div className="flex items-center gap-2">
            <span
              className="material-symbols-outlined text-on-surface-muted text-[20px]"
              aria-hidden="true"
            >
              receipt_long
            </span>
            <h2
              id="audit-heading"
              className="font-headline text-headline-md text-on-surface"
            >
              Audit Log
            </h2>
          </div>

          <div
            className="flex flex-wrap items-center gap-1.5"
            role="group"
            aria-label="Filter audit log by status"
          >
            {AUDIT_FILTERS.map((filter) => {
              const active = statusFilter === filter;
              return (
                <button
                  key={filter}
                  type="button"
                  onClick={() => setStatusFilter(filter)}
                  className={
                    active
                      ? "px-2.5 py-1 rounded-full bg-primary text-on-primary font-mono text-mono-sm"
                      : "px-2.5 py-1 rounded-full bg-surface-subtle border border-outline-variant text-on-surface-subtle hover:border-primary font-mono text-mono-sm"
                  }
                >
                  {filter}
                </button>
              );
            })}
          </div>
        </header>

        <div className="border border-outline-variant rounded overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-surface-subtle border-b border-outline-variant">
              <tr>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">
                    Timestamp
                  </span>
                </th>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">Action</span>
                </th>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">
                    Actor Role
                  </span>
                </th>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">
                    Workflow / Run ID
                  </span>
                </th>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">Status</span>
                </th>
                <th scope="col" className="px-4 py-3 text-on-surface-muted">
                  <span className="font-label text-label-sm uppercase">Payload</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-outline-variant">
              {filteredEvents.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-8 text-center font-body text-body-sm text-on-surface-muted"
                  >
                    No audit events match the selected filter.
                  </td>
                </tr>
              ) : (
                filteredEvents.map((ev) => (
                  <tr
                    key={ev.id}
                    className="hover:bg-surface-subtle transition-colors duration-state-change"
                  >
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="font-mono text-mono-sm text-on-surface-muted tabular-nums">
                        {new Date(ev.created_at)
                          .toISOString()
                          .replace("T", " ")
                          .slice(0, 19)}
                        Z
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="font-body text-body-sm text-on-surface font-medium">
                        {ev.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="font-mono text-mono-sm text-on-surface-subtle">
                        {ev.actor_role}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="font-mono text-mono-sm text-on-surface tabular-nums">
                        {ev.workflow_id} · {ev.run_id}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2.5 py-0.5 rounded-full border font-mono text-mono-sm ${auditStatusBadgeClass(
                          ev.status
                        )}`}
                      >
                        {ev.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 max-w-md">
                      <span className="font-mono text-mono-sm text-on-surface-subtle break-words">
                        <RedactedText text={JSON.stringify(ev.payload_json)} />
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
