import type { IncidentRecord } from "../../types";

export const INCIDENT_STATES = ["New", "In Progress", "On Hold", "Resolved", "Closed"];
export const INCIDENT_SEVERITIES = ["Critical", "High", "Moderate", "Low"];
export const INCIDENT_PRIORITIES = [
  "1 - Critical",
  "2 - High",
  "3 - Moderate",
  "4 - Low",
];
export const INCIDENT_IMPACTS = ["High", "Medium", "Low"];
export const INCIDENT_URGENCIES = ["High", "Medium", "Low"];
export const INCIDENT_CATEGORIES = [
  "Application",
  "Database",
  "Network",
  "Security",
  "Cloud Platform",
  "Access Management",
  "Email & Collaboration",
  "Hardware",
  "Service Request",
  "Inquiry / Help",
];
export const INCIDENT_GROUPS = [
  "Service Desk",
  "Application Support",
  "Database Operations",
  "Network Operations",
  "Cloud Platform",
  "Security Operations",
];
export const INCIDENT_PAGE_SIZE = 15;

export function severityClass(severity: string): string {
  const key = severity.toLowerCase();
  if (key === "critical") return "critical";
  if (key === "high") return "high";
  if (key === "low") return "low";
  return "moderate";
}

export function stateClass(state: string): string {
  return state.toLowerCase().replace(/\s+/g, "");
}

export function isResolved(incident: IncidentRecord): boolean {
  return incident.state === "Resolved" || incident.state === "Closed";
}

export function incidentInitials(name: string | null | undefined): string {
  if (!name) return "WP";
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function shortNumber(value: string): string {
  return value.length > 16 ? `${value.slice(0, 16)}…` : value;
}

export function percent(value: number): string {
  return `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%`;
}
