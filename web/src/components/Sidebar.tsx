import React from "react";

export type NavTab = "workflows" | "ops" | "governance";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  pendingCount: number;
  hasOverrideAlert: boolean;
  apiConnected: boolean;
  personaLabel: string;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  pendingCount,
  hasOverrideAlert,
  apiConnected,
  personaLabel,
  mobileOpen,
  onCloseMobile,
}) => {
  const navBtnClass = (isActive: boolean) =>
    `w-full flex items-center justify-between gap-2 px-3 py-2 rounded-sm transition-colors duration-state-change text-left ${
      isActive
        ? "bg-sidebar-hover text-on-sidebar"
        : "text-sidebar-muted hover:bg-sidebar-hover hover:text-on-sidebar"
    }`;

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-on-surface/40 z-30 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-[240px] shrink-0 min-h-screen bg-sidebar text-on-sidebar border-r border-sidebar-border flex flex-col justify-between transform transition-transform duration-surface-enter ease-surface-enter lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex flex-col">
          {/* Brand Header */}
          <div className="px-5 py-5 border-b border-sidebar-border flex items-center gap-3">
            <div className="w-8 h-8 rounded-sm bg-primary text-on-primary flex items-center justify-center shrink-0">
              <span className="font-headline text-title-sm tracking-tight">NX</span>
            </div>
            <div className="min-w-0">
              <div className="font-headline text-title-sm text-on-sidebar truncate">
                NexusOps
              </div>
              <div className="font-label text-label-sm text-sidebar-muted truncate">
                Enterprise AI Hub
              </div>
            </div>
          </div>

          {/* Primary Navigation */}
          <nav aria-label="Primary" className="p-3 flex flex-col gap-1">
            <button
              type="button"
              onClick={() => {
                onSelectTab("workflows");
                onCloseMobile();
              }}
              aria-current={activeTab === "workflows" ? "page" : undefined}
              className={navBtnClass(activeTab === "workflows")}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`material-symbols-outlined text-[18px] shrink-0 ${
                    activeTab === "workflows" ? "text-primary-container" : ""
                  }`}
                  aria-hidden="true"
                >
                  account_tree
                </span>
                <span className="font-label text-label-lg truncate">
                  Workflows &amp; Approvals
                </span>
              </span>
              <span
                role="status"
                className="inline-flex items-center justify-center min-w-6 h-5 px-1.5 rounded-full bg-primary text-on-primary tabular-nums shrink-0"
              >
                <span className="font-label text-label-sm">{pendingCount}</span>
              </span>
            </button>

            <button
              type="button"
              onClick={() => {
                onSelectTab("ops");
                onCloseMobile();
              }}
              aria-current={activeTab === "ops" ? "page" : undefined}
              className={navBtnClass(activeTab === "ops")}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`material-symbols-outlined text-[18px] shrink-0 ${
                    activeTab === "ops" ? "text-primary-container" : ""
                  }`}
                  aria-hidden="true"
                >
                  monitoring
                </span>
                <span className="font-label text-label-lg truncate">
                  Ops Dashboard
                </span>
              </span>
              {hasOverrideAlert && (
                <span
                  role="status"
                  aria-label="Override rate alert active"
                  className="inline-block w-2 h-2 rounded-full bg-warning shrink-0"
                />
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                onSelectTab("governance");
                onCloseMobile();
              }}
              aria-current={activeTab === "governance" ? "page" : undefined}
              className={navBtnClass(activeTab === "governance")}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`material-symbols-outlined text-[18px] shrink-0 ${
                    activeTab === "governance" ? "text-primary-container" : ""
                  }`}
                  aria-hidden="true"
                >
                  verified_user
                </span>
                <span className="font-label text-label-lg truncate">
                  Governance &amp; Audit
                </span>
              </span>
            </button>
          </nav>
        </div>

        {/* Bottom Sidebar Footer */}
        <div className="p-4 border-t border-sidebar-border flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="font-label text-label-sm text-sidebar-muted">
              API Status
            </span>
            {apiConnected ? (
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-success-container text-on-success-container border border-success-border">
                <span className="w-1.5 h-1.5 rounded-full bg-success" aria-hidden="true" />
                <span className="font-label text-label-sm">Connected</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-error-container text-on-error-container border border-error-border">
                <span className="w-1.5 h-1.5 rounded-full bg-error" aria-hidden="true" />
                <span className="font-label text-label-sm">Offline</span>
              </span>
            )}
          </div>
          <div className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-sm bg-sidebar-hover">
            <div className="min-w-0">
              <div className="font-label text-label-sm text-sidebar-muted">
                Active Persona
              </div>
              <div className="font-mono text-mono-sm text-on-sidebar truncate">
                {personaLabel}
              </div>
            </div>
            <span
              className="material-symbols-outlined text-[16px] text-sidebar-muted shrink-0"
              aria-hidden="true"
            >
              badge
            </span>
          </div>
        </div>
      </aside>
    </>
  );
};
