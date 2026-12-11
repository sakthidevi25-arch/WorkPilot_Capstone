import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Download,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  ShieldAlert,
  TimerReset,
} from "lucide-react";
import type { IncidentConfig, IncidentDashboardResponse } from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import { downloadBlob } from "../../lib/utils";
import { BarList, TrendChart } from "./IncidentDashboard";

interface IncidentReportsProps {
  config: IncidentConfig | null;
  refreshToken: number;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

function metricValue(dashboard: IncidentDashboardResponse, label: string): number {
  return dashboard.metrics.find((metric) => metric.label === label)?.value ?? 0;
}

export default function IncidentReports({
  config,
  refreshToken,
  onNotify,
}: IncidentReportsProps) {
  const [dashboard, setDashboard] = useState<IncidentDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .incidentDashboard()
      .then(setDashboard)
      .catch((loadError) => setError(getErrorMessage(loadError)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshToken]);

  const handleExport = async () => {
    if (exporting) return;
    setExporting(true);
    try {
      const blob = await api.exportIncidents();
      downloadBlob("WorkPilot_Incident_Report.xlsx", blob);
      onNotify("success", "Incident report workbook downloaded.");
    } catch (exportError) {
      onNotify("error", getErrorMessage(exportError));
    } finally {
      setExporting(false);
    }
  };

  const total = dashboard?.total ?? 0;
  const resolved = dashboard ? metricValue(dashboard, "Resolved") : 0;
  const resolvedRate = total > 0 ? Math.round((resolved / total) * 100) : 0;
  const slaBreached = dashboard ? metricValue(dashboard, "SLA breached") : 0;
  const slaCompliance = total > 0 ? Math.max(0, Math.round(((total - slaBreached) / total) * 100)) : 100;

  return (
    <div className="incident-page">
      <div className="incident-page-head">
        <div className="incident-page-head-copy">
          <p className="incident-eyebrow">Operational reporting</p>
          <h2>Incident reports</h2>
          <p>
            Review resolution performance, SLA exposure and routing load across the indexed
            service history, then export the current register for offline analysis.
          </p>
        </div>
        <div className="incident-actions">
          <button type="button" className="incident-button" onClick={load} disabled={loading}>
            {loading ? <Loader2 className="incident-spin" /> : <RefreshCw />}
            Refresh
          </button>
          <button type="button" className="incident-button primary" onClick={() => void handleExport()} disabled={exporting}>
            {exporting ? <Loader2 className="incident-spin" /> : <Download />}
            Export workbook
          </button>
        </div>
      </div>

      {config && (
        <div className={`incident-banner ${config.mode === "live" ? "" : "warn"}`}>
          <FileSpreadsheet />
          <span>
            Reporting uses {config.record_count} indexed record{config.record_count === 1 ? "" : "s"}.
            {config.mode === "live"
              ? " Live creation is enabled for confirmed submissions."
              : " Mock-created incidents are included in local reporting and clearly labelled."}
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
          {Array.from({ length: 4 }).map((_, index) => (
            <div className="incident-skeleton" style={{ height: 109 }} key={index} />
          ))}
        </div>
      ) : dashboard ? (
        <>
          <div className="incident-report-summary">
            <div className="incident-report-stat">
              <span className="incident-report-icon blue">
                <Clock3 />
              </span>
              <div>
                <span>Open workload</span>
                <strong>{dashboard.open_count}</strong>
                <p>{total > 0 ? `${Math.round((dashboard.open_count / total) * 100)}% of history` : "No records yet"}</p>
              </div>
            </div>
            <div className="incident-report-stat">
              <span className="incident-report-icon green">
                <CheckCircle2 />
              </span>
              <div>
                <span>Resolution rate</span>
                <strong>{resolvedRate}%</strong>
                <p>{resolved} resolved records</p>
              </div>
            </div>
            <div className="incident-report-stat">
              <span className="incident-report-icon amber">
                <ShieldAlert />
              </span>
              <div>
                <span>SLA compliance</span>
                <strong>{slaCompliance}%</strong>
                <p>{slaBreached} breached records</p>
              </div>
            </div>
            <div className="incident-report-stat">
              <span className="incident-report-icon red">
                <TimerReset />
              </span>
              <div>
                <span>Critical exposure</span>
                <strong>{metricValue(dashboard, "Critical")}</strong>
                <p>{metricValue(dashboard, "High priority")} high priority</p>
              </div>
            </div>
          </div>

          <div className="incident-grid">
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Opened and resolved trend</h3>
                  <p>Fourteen-day service volume across the indexed history.</p>
                </div>
                <span className="incident-badge moderate">Rolling 14 days</span>
              </div>
              <div className="incident-card-body">
                <TrendChart data={dashboard.trend} />
              </div>
            </div>
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Lifecycle distribution</h3>
                  <p>Where incidents currently sit in the workflow.</p>
                </div>
              </div>
              <div className="incident-card-body">
                <BarList
                  data={dashboard.by_state}
                  colors={["#1f6fce", "#4f5fc7", "#d5851b", "#0f8f82", "#157f56", "#7c8a9e"]}
                />
              </div>
            </div>
          </div>

          <div className="incident-grid equal" style={{ marginTop: 14 }}>
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Severity and priority</h3>
                  <p>Exposure by impact classification.</p>
                </div>
              </div>
              <div className="incident-card-body">
                <div className="incident-report-split">
                  <div>
                    <p className="incident-eyebrow" style={{ marginBottom: 8 }}>
                      Severity
                    </p>
                    <BarList
                      data={dashboard.by_severity}
                      colors={["#b42318", "#d5851b", "#1f6fce", "#0f8f82"]}
                    />
                  </div>
                  <div>
                    <p className="incident-eyebrow" style={{ marginBottom: 8 }}>
                      Priority
                    </p>
                    <BarList
                      data={dashboard.by_priority}
                      colors={["#b42318", "#d5851b", "#1f6fce", "#0f8f82"]}
                    />
                  </div>
                </div>
              </div>
            </div>
            <div className="incident-card">
              <div className="incident-card-head">
                <div>
                  <h3>Assignment group load</h3>
                  <p>Incident volume owned by each support team.</p>
                </div>
              </div>
              <div className="incident-card-body">
                <BarList data={dashboard.by_group} />
              </div>
            </div>
          </div>

          <div className="incident-card" style={{ marginTop: 14 }}>
            <div className="incident-card-head">
              <div>
                <h3>Export and audit</h3>
                <p>The workbook contains the operational register with all mapped fields.</p>
              </div>
              <button type="button" className="incident-button primary" onClick={() => void handleExport()} disabled={exporting}>
                {exporting ? <Loader2 className="incident-spin" /> : <Download />}
                Download XLSX
              </button>
            </div>
            <div className="incident-card-body">
              <div className="incident-callout">
                Reporting currently reflects {total} indexed records. Excel import updates existing
                records by incident number and safely skips malformed rows. Mock records remain
                distinguishable by their incident number and source.
              </div>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
