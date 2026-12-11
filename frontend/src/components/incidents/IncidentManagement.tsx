import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  LayoutDashboard,
  List,
  Loader2,
  PlusCircle,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  UserCheck,
} from "lucide-react";
import type {
  IncidentAnalysis,
  IncidentConfig,
  IncidentRecord,
  UserInfo,
} from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import IncidentDashboard from "./IncidentDashboard";
import IncidentList from "./IncidentList";
import IncidentCreateForm from "./IncidentCreateForm";
import IncidentAIAssistant from "./IncidentAIAssistant";
import IncidentReports from "./IncidentReports";
import IncidentDetailDrawer from "./IncidentDetailDrawer";
import "./incidents.css";

type IncidentView =
  | "dashboard"
  | "all"
  | "create"
  | "assistant"
  | "assigned"
  | "resolved"
  | "reports";

interface IncidentManagementProps {
  user: UserInfo | null;
  onExit: () => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

const NAV_ITEMS: Array<{
  id: IncidentView;
  label: string;
  description: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "dashboard", label: "Dashboard", description: "Operational overview", icon: LayoutDashboard },
  { id: "all", label: "All Incidents", description: "Full incident register", icon: List },
  { id: "create", label: "Create Incident", description: "Capture and confirm", icon: PlusCircle },
  { id: "assistant", label: "AI Assistant", description: "Triage and similar history", icon: Sparkles },
  { id: "assigned", label: "My Assigned", description: "Personal work queue", icon: UserCheck },
  { id: "resolved", label: "Resolved", description: "Validated resolutions", icon: CheckCircle2 },
  { id: "reports", label: "Reports", description: "SLA and volume reporting", icon: BarChart3 },
];

export default function IncidentManagement({
  user,
  onExit,
  onNotify,
}: IncidentManagementProps) {
  const [view, setView] = useState<IncidentView>("dashboard");
  const [config, setConfig] = useState<IncidentConfig | null>(null);
  const [configLoading, setConfigLoading] = useState(true);
  const [configError, setConfigError] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);
  const [selected, setSelected] = useState<IncidentRecord | null>(null);
  const [analysisDraft, setAnalysisDraft] = useState<IncidentAnalysis | null>(null);
  const [draftRevision, setDraftRevision] = useState(0);

  const loadConfig = useCallback(async () => {
    setConfigLoading(true);
    try {
      const response = await api.incidentConfig();
      setConfig(response);
      setConfigError(null);
    } catch (loadError) {
      setConfigError(getErrorMessage(loadError));
    } finally {
      setConfigLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);

  const bumpRefresh = () => {
    setRefreshToken((token) => token + 1);
    void loadConfig();
  };

  const handleUseDraft = (analysis: IncidentAnalysis) => {
    setAnalysisDraft(analysis);
    setDraftRevision((revision) => revision + 1);
    setView("create");
  };

  const handleCreated = (incident: IncidentRecord) => {
    setSelected(incident);
    bumpRefresh();
  };

  const handleUpdated = (incident: IncidentRecord) => {
    setSelected(incident);
    bumpRefresh();
  };

  const openIncident = (incident: IncidentRecord) => setSelected(incident);

  return (
    <div className={`incident-app incident-module incident-view-${view}`}>
      <div className="incident-module-bar">
        <div className="incident-module-brand">
          <span className="incident-module-mark">
            <ShieldAlert />
          </span>
          <div>
            <p>Operations workspace</p>
            <h1>Incident Management</h1>
          </div>
        </div>
        <div className="incident-module-tools">
          {config && (
            <button
              type="button"
              className={`incident-connection ${config.mode === "live" ? "live" : "mock"}`}
              onClick={() => void loadConfig()}
              title="Refresh incident configuration"
            >
              <span />
              {config.mode === "live"
                ? config.servicenow_connected
                  ? "ServiceNow connected"
                  : "ServiceNow not configured"
                : "Mock ServiceNow"}
              {configLoading && <Loader2 className="incident-spin" size={11} />}
            </button>
          )}
          <button type="button" className="incident-button ghost" onClick={onExit}>
            <ArrowLeft /> Back to chat
          </button>
        </div>
      </div>

      <nav className="incident-subnav" aria-label="Incident management views">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = view === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`incident-subnav-item ${active ? "active" : ""}`}
              onClick={() => setView(item.id)}
              aria-current={active ? "page" : undefined}
              title={item.description}
            >
              <Icon />
              <span>{item.label}</span>
            </button>
          );
        })}
        <button type="button" className="incident-subnav-refresh" onClick={bumpRefresh} title="Refresh incident data">
          {configLoading ? <Loader2 className="incident-spin" /> : <RefreshCw />}
        </button>
      </nav>

      {configError && (
        <div className="incident-config-error">
          <ShieldAlert />
          <span className="incident-fill">{configError}</span>
          <button type="button" className="incident-button ghost" onClick={() => void loadConfig()}>
            Retry
          </button>
        </div>
      )}

      <div className="incident-module-body">
        {view === "dashboard" && (
          <IncidentDashboard
            config={config}
            refreshToken={refreshToken}
            onNavigate={(next) => setView(next)}
            onOpenIncident={openIncident}
            onNotify={onNotify}
            onDataChanged={bumpRefresh}
          />
        )}

        {view === "all" && (
          <IncidentList
            mode="all"
            user={user}
            refreshToken={refreshToken}
            onOpenIncident={openIncident}
            onNotify={onNotify}
            onCreate={() => setView("create")}
          />
        )}

        {view === "assigned" && (
          <IncidentList
            mode="assigned"
            user={user}
            refreshToken={refreshToken}
            onOpenIncident={openIncident}
            onNotify={onNotify}
            onCreate={() => setView("create")}
          />
        )}

        {view === "resolved" && (
          <IncidentList
            mode="resolved"
            user={user}
            refreshToken={refreshToken}
            onOpenIncident={openIncident}
            onNotify={onNotify}
            onCreate={() => setView("create")}
          />
        )}

        {view === "create" && (
          <IncidentCreateForm
            key={`draft-${draftRevision}`}
            user={user}
            config={config}
            analysis={analysisDraft}
            onCreated={handleCreated}
            onNotify={onNotify}
          />
        )}

        {view === "assistant" && (
          <IncidentAIAssistant user={user} onUseDraft={handleUseDraft} onNotify={onNotify} />
        )}

        {view === "reports" && (
          <IncidentReports config={config} refreshToken={refreshToken} onNotify={onNotify} />
        )}
      </div>

      <IncidentDetailDrawer
        incident={selected}
        onClose={() => setSelected(null)}
        onUpdated={handleUpdated}
        onNotify={onNotify}
      />
    </div>
  );
}
