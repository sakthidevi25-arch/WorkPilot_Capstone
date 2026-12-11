import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  FileSpreadsheet,
  Gauge,
  Inbox,
  Loader2,
  Plus,
  RefreshCw,
  Github,
  ShieldAlert,
  TimerReset,
  Upload,
  X,
} from "lucide-react";
import type {
  IncidentConfig,
  IncidentDashboardResponse,
  IncidentRecord,
} from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import { formatDateTime, formatRelative } from "../../lib/format";
import { downloadBlob } from "../../lib/utils";
import {
  severityClass,
  stateClass,
} from "./incidentUtils";

interface IncidentDashboardProps {
  config: IncidentConfig | null;
  refreshToken: number;
  onNavigate: (view: "all" | "create" | "reports") => void;
  onOpenIncident: (incident: IncidentRecord) => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
  onDataChanged: () => void;
}

const METRIC_STYLE: Record<string, { tint: string; color: string; icon: typeof Inbox }> = {
  "Total incidents": { tint: "#e9f2fc", color: "#1f6fce", icon: Inbox },
  Open: { tint: "#fff5e6", color: "#b26a00", icon: Clock3 },
  New: { tint: "#e9f2fc", color: "#1f6fce", icon: AlertTriangle },
  "In progress": { tint: "#eef2ff", color: "#4f5fc7", icon: Activity },
  Resolved: { tint: "#e9f8f1", color: "#157f56", icon: CheckCircle2 },
  Critical: { tint: "#feecea", color: "#b42318", icon: ShieldAlert },
  "High priority": { tint: "#fff5e6", color: "#b26a00", icon: Gauge },
  "SLA breached": { tint: "#feecea", color: "#b42318", icon: TimerReset },
};

export function TrendChart({ data }: { data: IncidentDashboardResponse["trend"] }) {
  const width = 620;
  const height = 190;
  const left = 34;
  const right = 12;
  const top = 14;
  const bottom = 30;
  const innerWidth = width - left - right;
  const innerHeight = height - top - bottom;
  const maxValue = Math.max(4, ...data.map((point) => Math.max(point.opened, point.resolved)));
  const x = (index: number) =>
    data.length <= 1 ? left : left + (index * innerWidth) / (data.length - 1);
  const y = (value: number) => top + innerHeight - (value / maxValue) * innerHeight;
  const line = (key: "opened" | "resolved") =>
    data.map((point, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${y(point[key])}`).join(" ");
  const area = `${line("opened")} L ${x(data.length - 1)} ${top + innerHeight} L ${left} ${
    top + innerHeight
  } Z`;

  return (
    <>
      <svg className="incident-trend" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="14 day incident trend">
        <defs>
          <linearGradient id="incident-trend-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1f6fce" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#1f6fce" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
          const value = Math.round(maxValue * (1 - ratio));
          const yPos = top + innerHeight * ratio;
          return (
            <g key={ratio}>
              <line className="grid-line" x1={left} y1={yPos} x2={width - right} y2={yPos} />
              <text x={8} y={yPos + 3}>
                {value}
              </text>
            </g>
          );
        })}
        {data.length > 0 && <path d={area} fill="url(#incident-trend-fill)" />}
        {data.length > 0 && <path className="opened-line" d={line("opened")} />}
        {data.length > 0 && <path className="resolved-line" d={line("resolved")} />}
        {data.map((point, index) =>
          index % 2 === 0 || index === data.length - 1 ? (
            <text key={point.date} x={x(index)} y={height - 8} textAnchor="middle">
              {new Date(`${point.date}T00:00:00`).toLocaleDateString([], {
                month: "short",
                day: "numeric",
              })}
            </text>
          ) : null,
        )}
      </svg>
      <div className="incident-legend">
        <span>
          <i /> Opened
        </span>
        <span>
          <i className="resolved" /> Resolved
        </span>
      </div>
    </>
  );
}

export function BarList({
  data,
  colors,
}: {
  data: IncidentDashboardResponse["by_severity"];
  colors?: string[];
}) {
  const max = Math.max(1, ...data.map((item) => item.value));
  return (
    <div className="incident-bar-list">
      {data.map((item, index) => (
        <div className="incident-bar-row" key={item.label}>
          <span className="incident-bar-label" title={item.label}>
            {item.label}
          </span>
          <div className="incident-bar-track">
            <div
              className="incident-bar-fill"
              style={{
                width: `${(item.value / max) * 100}%`,
                ["--bar-color" as string]: colors?.[index] ?? "#1f6fce",
              }}
            />
          </div>
          <span className="incident-bar-value">{item.value}</span>
        </div>
      ))}
    </div>
  );
}

export default function IncidentDashboard({
  config,
  refreshToken,
  onNavigate,
  onOpenIncident,
  onNotify,
  onDataChanged,
}: IncidentDashboardProps) {
  const [dashboard, setDashboard] = useState<IncidentDashboardResponse | null>(null);
  const [recent, setRecent] = useState<IncidentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [githubOpen, setGithubOpen] = useState(false);
  const [githubUrl, setGithubUrl] = useState("https://github.com/sakthidevi25-arch/WorkPilot");
  const [githubBranch, setGithubBranch] = useState("main");
  const [githubPath, setGithubPath] = useState("incident-history/WorkPilot_Dummy_Production_Incidents.xlsx");
  const [githubImporting, setGithubImporting] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const githubFileRef = useRef<HTMLInputElement | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([api.incidentDashboard(), api.incidents({ page: 1, page_size: 6 })])
      .then(([dashboardResponse, listResponse]) => {
        setDashboard(dashboardResponse);
        setRecent(listResponse.items);
      })
      .catch((loadError) => setError(getErrorMessage(loadError)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshToken]);

  const handleUpload = async (file: File) => {
    if (uploading) return;
    setUploading(true);
    try {
      const result = await api.uploadIncidentWorkbook(file);
      onNotify(
        "success",
        `Indexed ${result.imported} new and ${result.updated} updated incident records.`,
      );
      onDataChanged();
      load();
    } catch (uploadError) {
      onNotify("error", getErrorMessage(uploadError));
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleExport = async () => {
    if (exporting) return;
    setExporting(true);
    try {
      const blob = await api.exportIncidents();
      downloadBlob("WorkPilot_Incidents.xlsx", blob);
      onNotify("success", "Incident workbook downloaded.");
    } catch (exportError) {
      onNotify("error", getErrorMessage(exportError));
    } finally {
      setExporting(false);
    }
  };

  const handleGitHubImport = async () => {
    if (!githubUrl.trim() || githubImporting) return;
    setGithubImporting(true);
    try {
      const result = await api.importIncidentFromGitHub({
        repository_url: githubUrl.trim(),
        branch: githubBranch.trim() || "main",
        path: githubPath.trim(),
      });
      onNotify(
        "success",
        `Indexed ${result.imported} new and ${result.updated} updated incident records from GitHub history. Similar-incident search is ready.`,
      );
      setGithubOpen(false);
      onDataChanged();
      load();
    } catch (importError) {
      onNotify("error", getErrorMessage(importError));
    } finally {
      setGithubImporting(false);
    }
  };

  const handleGitHubUpload = async (file: File) => {
    if (githubImporting) return;
    setGithubImporting(true);
    try {
      const result = await api.uploadIncidentWorkbookToGitHub(file);
      onNotify(
        "success",
        `Uploaded ${file.name} to GitHub and indexed ${result.imported} new and ${result.updated} updated incident records. History search is ready.`,
      );
      onDataChanged();
      load();
    } catch (uploadError) {
      onNotify("error", getErrorMessage(uploadError));
    } finally {
      setGithubImporting(false);
      if (githubFileRef.current) githubFileRef.current.value = "";
    }
  };

  return (
    <div className="incident-page">
      <div className="incident-page-head">
        <div className="incident-page-head-copy">
          <p className="incident-eyebrow">Operations overview</p>
          <h2>Incident Command Center</h2>
          <p>
            Monitor service health, triage new reports, and use historical incidents and AI
            to recommend the right priority, group, and resolution path.
          </p>
        </div>
        <div className="incident-actions">
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.xlsm"
            className="incident-visually-hidden"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void handleUpload(file);
            }}
          />
          <button
            type="button"
            className="incident-button"
            onClick={() => fileRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? <Loader2 className="incident-spin" /> : <Upload />}
            Import Excel
          </button>
          <button type="button" className="incident-button" onClick={() => setGithubOpen(true)} disabled={githubImporting}>
            {githubImporting ? <Loader2 className="incident-spin" /> : <Github />}
            Import GitHub
          </button>
          <input
            ref={githubFileRef}
            type="file"
            accept=".xlsx,.xlsm"
            className="incident-visually-hidden"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void handleGitHubUpload(file);
            }}
          />
          <button type="button" className="incident-button" onClick={() => githubFileRef.current?.click()} disabled={githubImporting}>
            {githubImporting ? <Loader2 className="incident-spin" /> : <Github />}
            Upload to GitHub
          </button>
          <button type="button" className="incident-button" onClick={() => void handleExport()} disabled={exporting}>
            {exporting ? <Loader2 className="incident-spin" /> : <FileSpreadsheet />}
            Export
          </button>
          <button type="button" className="incident-button primary" onClick={() => onNavigate("create")}>
            <Plus /> Create incident
          </button>
        </div>
      </div>

      {githubOpen && (
        <div className="incident-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setGithubOpen(false); }}>
          <div className="incident-modal" role="dialog" aria-modal="true" aria-labelledby="github-import-title">
            <div className="incident-modal-head"><div><p className="incident-eyebrow">Remote history source</p><h3 id="github-import-title">Import incidents from GitHub</h3></div><button type="button" className="incident-icon-button" onClick={() => setGithubOpen(false)} aria-label="Close GitHub import"><X size={14} /></button></div>
            <p className="incident-modal-copy">The workbook will be downloaded, normalized, stored as incident history and indexed for AI similarity search. Leave the path empty to auto-discover the first incident workbook in the repository.</p>
            <div className="incident-form">
              <div className="incident-field"><label htmlFor="incident-github-url">Repository URL</label><input id="incident-github-url" className="incident-input" value={githubUrl} onChange={(event) => setGithubUrl(event.target.value)} placeholder="https://github.com/owner/repository" /></div>
              <div className="incident-form-grid"><div className="incident-field"><label htmlFor="incident-github-branch">Branch</label><input id="incident-github-branch" className="incident-input" value={githubBranch} onChange={(event) => setGithubBranch(event.target.value)} /></div><div className="incident-field"><label htmlFor="incident-github-path">Workbook path <span className="incident-field-hint">(optional)</span></label><input id="incident-github-path" className="incident-input" value={githubPath} onChange={(event) => setGithubPath(event.target.value)} placeholder="data/incidents/history.xlsx" /></div></div>
            </div>
            <div className="incident-modal-footer"><button type="button" className="incident-button ghost" onClick={() => setGithubOpen(false)} disabled={githubImporting}>Cancel</button><button type="button" className="incident-button primary" onClick={() => void handleGitHubImport()} disabled={githubImporting || !githubUrl.trim()}>{githubImporting && <Loader2 className="incident-spin" />} Import and index history</button></div>
          </div>
        </div>
      )}

      {config && (
        <div className={`incident-banner ${config.mode === "live" ? "" : "warn"}`}>
          <ShieldAlert />
          <span>
            <strong>{config.mode === "live" ? "Live ServiceNow mode." : "Mock ServiceNow mode."}</strong>{" "}
            {config.mode === "live"
              ? "Incident creation will call the configured ServiceNow Table API after confirmation."
              : "Created incidents are stored locally and clearly labelled as mock records."}{" "}
            {config.seed_file
              ? `Historical source: ${config.seed_file}`
              : "No seed workbook is loaded yet; upload an Excel history to enable similarity search."}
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

      {loading && !dashboard ? (
        <div className="incident-metrics">
          {Array.from({ length: 8 }).map((_, index) => (
            <div className="incident-skeleton" style={{ height: 109 }} key={index} />
          ))}
        </div>
      ) : dashboard ? (
        <>
          <div className="incident-metrics">
            {dashboard.metrics.map((metric) => {
              const style = METRIC_STYLE[metric.label] ?? METRIC_STYLE.Open;
              const Icon = style.icon;
              return (
                <div
                  className="incident-metric-card"
                  key={metric.label}
                  style={{
                    ["--metric-tint" as string]: style.tint,
                    ["--metric-color" as string]: style.color,
                  }}
                >
                  <div className="incident-metric-top">
                    <span className="incident-metric-label">{metric.label}</span>
                    <span className="incident-metric-icon">
                      <Icon />
                    </span>
                  </div>
                  <div className="incident-metric-value">{metric.value}</div>
                  <div className="incident-metric-hint">{metric.hint}</div>
                </div>
              );
            })}
          </div>

          <div className="incident-grid">
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>14-day incident trend</h3>
                  <p>Opened against resolved volume across the indexed history.</p>
                </div>
                <span className="incident-badge moderate">{dashboard.total} records</span>
              </div>
              <div className="incident-card-body">
                <TrendChart data={dashboard.trend} />
              </div>
            </div>

            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Severity mix</h3>
                  <p>Current distribution of indexed incidents.</p>
                </div>
              </div>
              <div className="incident-card-body">
                <BarList
                  data={dashboard.by_severity}
                  colors={["#b42318", "#d5851b", "#1f6fce", "#0f8f82"]}
                />
              </div>
            </div>
          </div>

          <div className="incident-grid equal" style={{ marginTop: 14 }}>
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Priority distribution</h3>
                  <p>Priority 1 and 2 records need active oversight.</p>
                </div>
              </div>
              <div className="incident-card-body">
                <BarList
                  data={dashboard.by_priority}
                  colors={["#b42318", "#d5851b", "#1f6fce", "#0f8f82"]}
                />
              </div>
            </div>
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Assignment groups</h3>
                  <p>Highest current workloads by group.</p>
                </div>
                <button type="button" className="incident-button ghost" onClick={() => onNavigate("all")}>
                  View all <ArrowRight />
                </button>
              </div>
              <div className="incident-card-body">
                <BarList data={dashboard.by_group} />
              </div>
            </div>
          </div>

          <div className="incident-card" style={{ marginTop: 14 }}>
            <div className="incident-card-head">
              <div>
                <h3>Recent incidents</h3>
                <p>Latest records from the operational history and local creation queue.</p>
              </div>
              <button type="button" className="incident-button ghost" onClick={() => onNavigate("all")}>
                Open register <ArrowRight />
              </button>
            </div>
            {recent.length === 0 ? (
              <div className="incident-empty">
                <span className="incident-empty-icon">
                  <Inbox />
                </span>
                <h3>No incidents indexed</h3>
                <p>Import an Excel workbook or create the first incident to start building history.</p>
              </div>
            ) : (
              <div className="incident-table-wrap">
                <table className="incident-table">
                  <thead>
                    <tr>
                      <th>Number</th>
                      <th>Short description</th>
                      <th>Severity</th>
                      <th>State</th>
                      <th>Group</th>
                      <th>Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recent.map((incident) => (
                      <tr key={incident.id} onClick={() => onOpenIncident(incident)}>
                        <td>
                          <span className="incident-number">{incident.number}</span>
                        </td>
                        <td className="incident-title-cell">
                          <strong>{incident.short_description}</strong>
                          <span>{incident.category}</span>
                        </td>
                        <td>
                          <span className={`incident-badge ${severityClass(incident.severity)}`}>
                            {incident.severity}
                          </span>
                        </td>
                        <td>
                          <span className={`incident-badge ${stateClass(incident.state)}`}>
                            {incident.state}
                          </span>
                        </td>
                        <td>{incident.assignment_group}</td>
                        <td title={formatDateTime(incident.updated_at ?? "")}>
                          {formatRelative(incident.updated_at ?? "")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
