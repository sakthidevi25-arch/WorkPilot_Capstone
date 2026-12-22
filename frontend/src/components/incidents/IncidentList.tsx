import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Download,
  Inbox,
  Loader2,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import type {
  IncidentListResponse,
  IncidentRecord,
  IncidentListParams,
  UserInfo,
} from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import { downloadBlob } from "../../lib/utils";
import {
  INCIDENT_GROUPS,
  INCIDENT_PAGE_SIZE,
  INCIDENT_SEVERITIES,
  INCIDENT_STATES,
  severityClass,
  stateClass,
} from "./incidentUtils";

type IncidentListMode = "all" | "assigned" | "resolved";

interface IncidentListProps {
  mode: IncidentListMode;
  user: UserInfo | null;
  refreshToken: number;
  onOpenIncident: (incident: IncidentRecord) => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
  onCreate: () => void;
}

const MODE_COPY: Record<IncidentListMode, { eyebrow: string; title: string; description: string }> = {
  all: {
    eyebrow: "Incident register",
    title: "All incidents",
    description:
      "Search the indexed production history, review recommendations, and open any incident for full details.",
  },
  assigned: {
    eyebrow: "Personal queue",
    title: "My assigned incidents",
    description:
      "Records assigned to you by name. Historical assignments are matched against your TechPilot display name.",
  },
  resolved: {
    eyebrow: "Service recovery",
    title: "Resolved incidents",
    description:
      "Review completed investigations and validated resolutions to reuse proven fixes.",
  },
};

export default function IncidentList({
  mode,
  user,
  refreshToken,
  onOpenIncident,
  onNotify,
  onCreate,
}: IncidentListProps) {
  const [data, setData] = useState<IncidentListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [severity, setSeverity] = useState("");
  const [group, setGroup] = useState("");
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search), 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [mode, debouncedSearch, stateFilter, severity, group]);

  const load = () => {
    setLoading(true);
    setError(null);
    const params: IncidentListParams = {
      page,
      page_size: INCIDENT_PAGE_SIZE,
      search: debouncedSearch || undefined,
      severity: severity || undefined,
      assignment_group: group || undefined,
    };
    if (mode === "resolved") {
      params.resolved_only = true;
    } else {
      if (stateFilter) params.state = stateFilter;
      if (mode === "assigned") params.assigned_to = user?.display_name ?? undefined;
    }
    api
      .incidents(params)
      .then(setData)
      .catch((loadError) => setError(getErrorMessage(loadError)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, debouncedSearch, stateFilter, severity, group, page, refreshToken]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const blob = await api.exportIncidents();
      downloadBlob("WorkPilot_Incidents.xlsx", blob);
      onNotify("success", "Incident register exported.");
    } catch (exportError) {
      onNotify("error", getErrorMessage(exportError));
    } finally {
      setExporting(false);
    }
  };

  const copy = MODE_COPY[mode];
  const items = data?.items ?? [];

  return (
    <div className="incident-page">
      <div className="incident-page-head">
        <div className="incident-page-head-copy">
          <p className="incident-eyebrow">{copy.eyebrow}</p>
          <h2>{copy.title}</h2>
          <p>{copy.description}</p>
        </div>
        <div className="incident-actions">
          <button type="button" className="incident-button" onClick={() => void handleExport()} disabled={exporting}>
            {exporting ? <Loader2 className="incident-spin" /> : <Download />}
            Export Excel
          </button>
          <button type="button" className="incident-button primary" onClick={onCreate}>
            <Plus /> Create
          </button>
        </div>
      </div>

      {mode === "assigned" && (
        <div className="incident-banner">
          <Inbox />
          <span>
            Filtering by assignee <strong>{user?.display_name ?? "current user"}</strong>. Historical
            incidents only match when the assignment name is present in the workbook.
          </span>
        </div>
      )}

      {error && (
        <div className="incident-banner error">
          <AlertTriangle />
          <span className="incident-fill">{error}</span>
          <button type="button" className="incident-button ghost" onClick={load}>
            <RefreshCw /> Retry
          </button>
        </div>
      )}

      <div className="incident-card incident-table-card">
        <div className="incident-toolbar">
          <div className="incident-search">
            <Search />
            <input
              className="incident-input"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search number, description, caller or CI…"
              aria-label="Search incidents"
            />
          </div>
          {mode !== "resolved" && (
            <select
              className="incident-select"
              value={stateFilter}
              onChange={(event) => setStateFilter(event.target.value)}
              aria-label="Filter by state"
            >
              <option value="">All states</option>
              {INCIDENT_STATES.map((state) => (
                <option key={state} value={state}>
                  {state}
                </option>
              ))}
            </select>
          )}
          <select
            className="incident-select"
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
            aria-label="Filter by severity"
          >
            <option value="">All severities</option>
            {INCIDENT_SEVERITIES.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          <select
            className="incident-select"
            value={group}
            onChange={(event) => setGroup(event.target.value)}
            aria-label="Filter by assignment group"
          >
            <option value="">All groups</option>
            {INCIDENT_GROUPS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </div>

        {loading && !data ? (
          <div style={{ padding: 16 }}>
            {Array.from({ length: 7 }).map((_, index) => (
              <div className="incident-skeleton" style={{ height: 42, marginBottom: 8 }} key={index} />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="incident-empty">
            <span className="incident-empty-icon">
              <Inbox />
            </span>
            <h3>No incidents found</h3>
            <p>
              {mode === "assigned"
                ? "No records currently match your display name. Use the AI assistant to triage a new report and assign it to yourself."
                : "Adjust the filters, import an Excel history from the dashboard, or create a new incident."}
            </p>
          </div>
        ) : (
          <div className="incident-table-wrap">
            <table className="incident-table">
              <thead>
                <tr>
                  <th>Number</th>
                  <th>Short description</th>
                  <th>Severity</th>
                  <th>Priority</th>
                  <th>State</th>
                  <th>Assignment group</th>
                  <th>Assigned to</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {items.map((incident) => (
                  <tr key={incident.id} onClick={() => onOpenIncident(incident)}>
                    <td>
                      <span className="incident-number">{incident.number}</span>
                    </td>
                    <td className="incident-title-cell">
                      <strong>{incident.short_description}</strong>
                      <span>
                        {incident.category}
                        {incident.cmdb_ci ? ` · ${incident.cmdb_ci}` : ""}
                      </span>
                    </td>
                    <td>
                      <span className={`incident-badge ${severityClass(incident.severity)}`}>
                        {incident.severity}
                      </span>
                    </td>
                    <td>
                      <span>{incident.priority}</span>
                      {incident.sla_breached && (
                        <span className="incident-badge sla" style={{ marginLeft: 6 }}>
                          SLA
                        </span>
                      )}
                    </td>
                    <td>
                      <span className={`incident-badge ${stateClass(incident.state)}`}>
                        {incident.state}
                      </span>
                    </td>
                    <td>{incident.assignment_group}</td>
                    <td>{incident.assigned_to || "Unassigned"}</td>
                    <td title={formatDateTime(incident.updated_at ?? "")}>
                      {formatDateTime(incident.updated_at ?? "")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && data.total > 0 && (
          <div className="incident-pagination">
            <span>
              Showing {(data.page - 1) * data.page_size + 1}–
              {Math.min(data.page * data.page_size, data.total)} of {data.total}
            </span>
            <div className="incident-pagination-actions">
              <button
                type="button"
                className="incident-button"
                onClick={() => setPage((value) => Math.max(1, value - 1))}
                disabled={page <= 1 || loading}
                aria-label="Previous page"
              >
                <ChevronLeft />
              </button>
              <span>
                Page {data.page} of {Math.max(1, data.pages)}
              </span>
              <button
                type="button"
                className="incident-button"
                onClick={() => setPage((value) => value + 1)}
                disabled={page >= data.pages || loading}
                aria-label="Next page"
              >
                <ChevronRight />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
