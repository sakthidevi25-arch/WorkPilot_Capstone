import { useState } from "react";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Code2,
  FlaskConical,
  Loader2,
  MessageSquare,
  Pencil,
  Plus,
  Search,
  Settings,
  ShieldAlert,
  Database,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import type { ConversationSummary, TaskMode, UserInfo } from "../types";
import { TASK_MODES, WORKSPACES } from "../lib/constants";
import { formatRelative } from "../lib/format";
import { cn } from "../lib/utils";

interface SidebarProps {
  conversations: ConversationSummary[];
  conversationsLoading: boolean;
  conversationsError: string | null;
  selectedId: string | null;
  search: string;
  onSearchChange: (value: string) => void;
  onSelectConversation: (id: string) => void;
  onNewChat: () => void;
  mode: TaskMode;
  onModeChange: (mode: TaskMode) => void;
  workspace: string;
  onWorkspaceChange: (workspace: string) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onRenameConversation: (conversation: ConversationSummary) => void;
  onDeleteConversation: (conversation: ConversationSummary) => void;
  onOpenSettings: () => void;
  onOpenKnowledge: () => void;
  incidentOpen: boolean;
  onOpenIncidents: () => void;
  sqlOpen: boolean;
  onOpenSql: () => void;
  codingOpen: boolean;
  onOpenCoding: () => void;
  demoMode: boolean;
  user: UserInfo | null;
}

export default function Sidebar({
  conversations,
  conversationsLoading,
  conversationsError,
  selectedId,
  search,
  onSearchChange,
  onSelectConversation,
  onNewChat,
  mode,
  onModeChange,
  workspace,
  onWorkspaceChange,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onRenameConversation,
  onDeleteConversation,
  onOpenSettings,
  onOpenKnowledge,
  incidentOpen,
  onOpenIncidents,
  sqlOpen,
  onOpenSql,
  codingOpen,
  onOpenCoding,
  demoMode,
  user,
}: SidebarProps) {
  const userInitials =
    (user?.display_name ?? "")
      .trim()
      .split(/\s+/)
      .map((part) => part[0])
      .filter(Boolean)
      .slice(0, 2)
      .join("")
      .toUpperCase() || "WP";

  const [openSections, setOpenSections] = useState({
    operations: true,
    recent: true,
  });
  const [searchOpen, setSearchOpen] = useState(false);

  const toggleSection = (section: keyof typeof openSections) => {
    setOpenSections((previous) => ({ ...previous, [section]: !previous[section] }));
  };

  const handleSearchToggle = () => {
    if (collapsed) onToggleCollapse();
    if (searchOpen && search) onSearchChange("");
    setSearchOpen((value) => !value);
  };

  return (
    <>
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-slate-900/30 backdrop-blur-sm lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={cn(
           "fixed inset-y-0 left-0 z-40 flex h-full w-[286px] shrink-0 flex-col border-r border-[#E5E0F5] bg-[#F0EDFF] transition-all duration-300 lg:static lg:z-auto",
          collapsed ? "lg:w-[84px]" : "lg:w-[286px]",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
        aria-label="Primary navigation"
      >
        <div
          className={cn(
             "flex h-16 shrink-0 items-center gap-2.5 border-b border-slate-200 px-4",
            collapsed && "lg:justify-center lg:gap-1 lg:px-2",
          )}
        >
           <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-blue-600 shadow-sm">
             <Sparkles className="h-4.5 w-4.5 text-white" />
          </div>
          <div className={cn("min-w-0 flex-1", collapsed && "lg:hidden")}>
             <p className="truncate text-sm font-semibold tracking-tight text-slate-900">TechPilot</p>
             <p className="truncate text-[10px] uppercase tracking-wider text-slate-500">
              AI engineering copilot
            </p>
          </div>
          <button
            type="button"
            onClick={onToggleCollapse}
            className={cn("icon-button hidden lg:inline-flex", collapsed && "h-7 w-7 rounded-lg")}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={onCloseMobile}
            className="icon-button lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="sidebar-scroll flex-1 overflow-y-auto px-3 py-4">
          <div className={cn("px-1", collapsed && "lg:hidden")}>
            <label
              htmlFor="workspace-select"
               className="mb-1.5 block px-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500"
            >
              Workspace
            </label>
            <select
              id="workspace-select"
              value={workspace}
              onChange={(event) => onWorkspaceChange(event.target.value)}
              className="field cursor-pointer appearance-none bg-[#FBF9FF] py-2 text-xs"
            >
              {WORKSPACES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>

          <div className={cn("mt-3 flex items-center gap-2", collapsed && "lg:flex-col")}>
            <button
              type="button"
              onClick={onNewChat}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-blue-600 text-white shadow-sm transition hover:bg-blue-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60"
              title="New chat"
              aria-label="New chat"
            >
              <Plus className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={handleSearchToggle}
              aria-expanded={searchOpen}
              className={cn(
                "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] border bg-[#FBF9FF] text-slate-500 shadow-sm transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40",
                searchOpen ? "border-blue-200 bg-blue-50 text-blue-700" : "border-slate-200",
              )}
              title="Search conversations"
              aria-label="Search conversations"
            >
              <Search className="h-4 w-4" />
            </button>
          </div>

          {searchOpen && (
            <div className={cn("relative mt-2", collapsed && "lg:hidden")}>
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9b97b5]" />
              <input
                type="search"
                value={search}
                onChange={(event) => onSearchChange(event.target.value)}
                placeholder="Search conversations…"
                className="field py-2 pl-8 pr-8 text-xs [&::-webkit-search-cancel-button]:hidden"
                aria-label="Search conversations"
                autoFocus
              />
              {search && (
                <button
                  type="button"
                  onClick={() => onSearchChange("")}
                  className="absolute right-1.5 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-md text-slate-400 hover:bg-[#FBF9FF] hover:text-slate-900"
                  aria-label="Clear search"
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </div>
          )}

          <div className={cn("mt-5 px-1", collapsed && "lg:hidden")}>
            <label
              htmlFor="sidebar-task-mode"
              className="mb-1.5 block px-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500"
            >
              Task mode
            </label>
            <div className="relative">
              <select
                id="sidebar-task-mode"
                value={mode}
                onChange={(event) => onModeChange(event.target.value as TaskMode)}
                className="field cursor-pointer appearance-none bg-[#FBF9FF] py-2 pr-8 text-xs"
              >
                {TASK_MODES.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            </div>
          </div>

          <div className="mt-5">
            <button
              type="button"
              onClick={() => toggleSection("operations")}
              aria-expanded={openSections.operations}
              className={cn(
                "mb-1.5 flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500 transition hover:bg-[#FBF9FF] hover:text-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                collapsed && "lg:hidden",
              )}
            >
              <span>Operations</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform",
                  openSections.operations && "rotate-180",
                )}
              />
            </button>
            {(openSections.operations || collapsed) && (
            <nav className="space-y-0.5" aria-label="Operations">
              <button
                type="button"
                onClick={onOpenIncidents}
                title={collapsed ? "Incident Management" : "Service operations workspace"}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-xl px-2 py-1.5 text-left text-[13px] transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                  incidentOpen
                    ? "bg-[#FBF9FF] font-semibold text-brand-700 shadow-[0_10px_24px_-18px_rgba(115,87,232,0.7)]"
                    : "text-slate-600 hover:bg-[#FBF9FF] hover:text-slate-900",
                  collapsed && "lg:justify-center lg:px-0",
                )}
                aria-pressed={incidentOpen}
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-sky-100 text-sky-600">
                  <ShieldAlert className="h-4 w-4" />
                </span>
                <span className={cn("min-w-0 flex-1 truncate", collapsed && "lg:hidden")}>
                  Incident Management
                </span>
                {incidentOpen && (
                  <span
                    className={cn(
                      "h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500",
                      collapsed && "lg:hidden",
                    )}
                  />
                )}
              </button>
              <button
                type="button"
                onClick={onOpenSql}
                title={collapsed ? "SQL Database Assistant" : "Explore and query the SQL Assistant database"}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-xl px-2 py-1.5 text-left text-[13px] transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                  sqlOpen ? "bg-[#FBF9FF] font-semibold text-brand-700 shadow-sm ring-1 ring-slate-200" : "text-slate-600 hover:bg-[#FBF9FF] hover:text-slate-900",
                  collapsed && "lg:justify-center lg:px-0",
                )}
                aria-pressed={sqlOpen}
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-100 text-blue-600"><Database className="h-4 w-4" /></span>
                <span className={cn("min-w-0 flex-1 truncate", collapsed && "lg:hidden")}>SQL Database Assistant</span>
                {sqlOpen && <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500", collapsed && "lg:hidden")} />}
              </button>
              <button
                type="button"
                onClick={onOpenCoding}
                title={collapsed ? "Coding Agent" : "Import GitHub code, review diffs and approve changes"}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-xl px-2 py-1.5 text-left text-[13px] transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                  codingOpen ? "bg-[#FBF9FF] font-semibold text-brand-700 shadow-sm ring-1 ring-slate-200" : "text-slate-600 hover:bg-[#FBF9FF] hover:text-slate-900",
                  collapsed && "lg:justify-center lg:px-0",
                )}
                aria-pressed={codingOpen}
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-100 text-blue-600"><Code2 className="h-4 w-4" /></span>
                <span className={cn("min-w-0 flex-1 truncate", collapsed && "lg:hidden")}>Coding Agent</span>
                {codingOpen && <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500", collapsed && "lg:hidden")} />}
              </button>
            </nav>
            )}
          </div>

          <div className="mt-5">
            <button
              type="button"
              onClick={() => toggleSection("recent")}
              aria-expanded={openSections.recent}
              className={cn(
                "mb-1.5 flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500 transition hover:bg-[#FBF9FF] hover:text-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                collapsed && "lg:hidden",
              )}
            >
              <span className="flex items-center gap-1.5">
                Recent
                <span className="text-[10px] font-normal text-[#9b97b5]">
                  {conversations.length}
                </span>
              </span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform",
                  openSections.recent && "rotate-180",
                )}
              />
            </button>

            {(openSections.recent || collapsed) && (
            <>
            {conversationsLoading && conversations.length === 0 && (
              <div
                className={cn(
                  "flex items-center gap-2 px-2 py-3 text-xs text-slate-500",
                  collapsed && "lg:justify-center lg:px-0",
                )}
              >
                <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
                <span className={cn(collapsed && "lg:hidden")}>Loading…</span>
              </div>
            )}

            {conversationsError && (
              <p className={cn("px-2 py-2 text-[11px] leading-4 text-rose-600", collapsed && "lg:hidden")}>
                {conversationsError}
              </p>
            )}

            {!conversationsLoading && !conversationsError && conversations.length === 0 && (
              <p
                className={cn(
                  "px-2 py-3 text-[11px] leading-5 text-slate-500",
                  collapsed && "lg:hidden",
                )}
              >
                {search ? "No matching conversations." : "No conversations yet. Start with a prompt."}
              </p>
            )}

            <div className="space-y-0.5">
              {conversations.map((conversation) => {
                const active = conversation.id === selectedId;
                return (
                  <div key={conversation.id} className="group relative">
                    <button
                      type="button"
                      onClick={() => onSelectConversation(conversation.id)}
                      title={conversation.title}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-xl px-2 py-2 text-left transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
                        active
                          ? "bg-[#FBF9FF] text-slate-900 shadow-sm ring-1 ring-slate-200"
                          : "text-slate-600 hover:bg-[#FBF9FF] hover:text-slate-900",
                        collapsed && "lg:justify-center lg:px-0",
                      )}
                    >
                      <MessageSquare
                        className={cn(
                          "h-4 w-4 shrink-0",
                          active ? "text-brand-500" : "text-[#9b97b5]",
                        )}
                      />
                      <span className={cn("min-w-0 flex-1", collapsed && "lg:hidden")}>
                        <span className="block truncate text-[12.5px] font-medium">
                          {conversation.title}
                        </span>
                        <span className="block truncate text-[10px] text-[#9b97b5]">
                          {conversation.message_count} msg · {formatRelative(conversation.updated_at)}
                        </span>
                      </span>
                    </button>
                    <div
                      className={cn(
                        "absolute right-1 top-1/2 flex -translate-y-1/2 items-center gap-0.5 opacity-0 transition group-hover:opacity-100 focus-within:opacity-100",
                        collapsed && "lg:hidden",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => onRenameConversation(conversation)}
                        className="flex h-6 w-6 items-center justify-center rounded-md text-[#9b97b5] hover:bg-[#FBF9FF] hover:text-brand-600"
                        aria-label={`Rename ${conversation.title}`}
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDeleteConversation(conversation)}
                        className="flex h-6 w-6 items-center justify-center rounded-md text-[#9b97b5] hover:bg-rose-50 hover:text-rose-600"
                        aria-label={`Delete ${conversation.title}`}
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
            </>
            )}
          </div>

          <div className={cn("mt-4 px-2", collapsed && "lg:hidden")}>
            <button
              type="button"
              onClick={onOpenKnowledge}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-[#d8ceff] bg-[#FBF9FF]/60 px-2 py-2 text-[11px] font-medium text-brand-600 transition hover:border-brand-300 hover:bg-[#FBF9FF]"
            >
              Manage knowledge base
            </button>
          </div>
        </div>

        <div className="shrink-0 border-t border-slate-200 p-3">
          <button
            type="button"
            onClick={onOpenSettings}
            title="Settings"
            className={cn(
              "flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-slate-600 transition hover:bg-[#FBF9FF] hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40",
              collapsed && "lg:justify-center lg:px-0",
            )}
          >
            <Settings className="h-4 w-4 shrink-0 text-slate-500" />
            <span className={cn("flex-1", collapsed && "lg:hidden")}>Settings</span>
          </button>

          <div
            className={cn(
              "mt-1 flex items-center gap-2.5 rounded-xl px-2.5 py-2",
              collapsed && "lg:justify-center lg:px-0",
            )}
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-600 text-[10px] font-bold text-white shadow-sm">
              {userInitials}
            </div>
            <div className={cn("min-w-0 flex-1", collapsed && "lg:hidden")}>
              <p className="truncate text-xs font-medium text-slate-900">
                {user?.display_name ?? "Local workspace"}
              </p>
              <p className="flex items-center gap-1 truncate text-[10px] text-slate-500">
                {demoMode ? (
                  <>
                    <FlaskConical className="h-2.5 w-2.5 shrink-0 text-amber-500" />
                    Demo session
                  </>
                ) : (
                  <>
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-teal-500" />
                    Live session
                  </>
                )}
                {user?.email ? <span className="truncate">· {user.email}</span> : null}
              </p>
            </div>
          </div>

        </div>
      </aside>
    </>
  );
}
