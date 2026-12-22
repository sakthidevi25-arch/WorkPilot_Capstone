const WORKSPACE_KEY = "workpilot.workspace";
const SIDEBAR_KEY = "workpilot.sidebar.collapsed";
const SESSION_KEY = "workpilot.session";

export interface StoredSession {
  email: string;
  displayName: string;
  role: "admin" | "member";
  backendIdentity: boolean;
}

export function loadSession(): StoredSession | null {
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredSession> | null;
    if (!parsed || typeof parsed.email !== "string" || !parsed.email.trim()) return null;
    const email = parsed.email.trim().toLowerCase();
    return {
      email,
      displayName:
        typeof parsed.displayName === "string" && parsed.displayName.trim()
          ? parsed.displayName.trim()
          : email.split("@")[0],
      role: parsed.role === "admin" ? "admin" : "member",
      backendIdentity: parsed.backendIdentity === true,
    };
  } catch {
    return null;
  }
}

export function saveSession(session: StoredSession): void {
  try {
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Storage can be unavailable in private windows; the in-memory session still works.
  }
}

export function clearSession(): void {
  try {
    window.localStorage.removeItem(SESSION_KEY);
  } catch {
    // Ignore storage failures.
  }
}

export function loadWorkspace(fallback: string): string {
  try {
    const stored = window.localStorage.getItem(WORKSPACE_KEY);
    if (stored === "WorkPilot Capstone") return "TechPilot Capstone";
    return stored || fallback;
  } catch {
    return fallback;
  }
}

export function saveWorkspace(workspace: string): void {
  try {
    window.localStorage.setItem(WORKSPACE_KEY, workspace);
  } catch {
    // Storage can be unavailable in private windows; the in-memory value still works.
  }
}

export function loadSidebarCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_KEY) === "true";
  } catch {
    return false;
  }
}

export function saveSidebarCollapsed(collapsed: boolean): void {
  try {
    window.localStorage.setItem(SIDEBAR_KEY, String(collapsed));
  } catch {
    // Ignore storage failures.
  }
}
