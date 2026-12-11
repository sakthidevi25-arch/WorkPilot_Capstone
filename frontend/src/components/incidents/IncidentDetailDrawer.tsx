import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Building2,
  CalendarDays,
  Clock3,
  Loader2,
  Pencil,
  Save,
  ShieldAlert,
  Tag,
  UserRound,
  X,
} from "lucide-react";
import type { IncidentCreatePayload, IncidentRecord } from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import { formatDateTime, formatRelative } from "../../lib/format";
import {
  INCIDENT_GROUPS,
  INCIDENT_PRIORITIES,
  INCIDENT_SEVERITIES,
  INCIDENT_STATES,
  severityClass,
  stateClass,
} from "./incidentUtils";

interface IncidentDetailDrawerProps {
  incident: IncidentRecord | null;
  onClose: () => void;
  onUpdated: (incident: IncidentRecord) => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

interface UpdateForm {
  state: string;
  severity: string;
  priority: string;
  assignment_group: string;
  assigned_to: string;
  work_notes: string;
  comments: string;
}

function updateFormFrom(incident: IncidentRecord): UpdateForm {
  return {
    state: incident.state,
    severity: incident.severity,
    priority: incident.priority,
    assignment_group: incident.assignment_group,
    assigned_to: incident.assigned_to ?? "",
    work_notes: incident.work_notes ?? "",
    comments: incident.comments ?? "",
  };
}

export default function IncidentDetailDrawer({
  incident,
  onClose,
  onUpdated,
  onNotify,
}: IncidentDetailDrawerProps) {
  const [record, setRecord] = useState<IncidentRecord | null>(incident);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<UpdateForm | null>(incident ? updateFormFrom(incident) : null);

  useEffect(() => {
    if (!incident) return;
    setRecord(incident);
    setForm(updateFormFrom(incident));
    setEditing(false);
    setError(null);
    setLoading(true);
    api
      .incident(incident.id)
      .then((response) => {
        setRecord(response);
        setForm(updateFormFrom(response));
      })
      .catch((loadError) => setError(getErrorMessage(loadError)))
      .finally(() => setLoading(false));
  }, [incident]);

  useEffect(() => {
    if (!incident) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [incident, onClose]);

  if (!incident || !record || !form) return null;

  const set = <K extends keyof UpdateForm>(key: K, value: UpdateForm[K]) => {
    setForm((previous) => (previous ? { ...previous, [key]: value } : previous));
  };

  const handleSave = async () => {
    if (!form || saving) return;
    setSaving(true);
    setError(null);
    const payload: Partial<IncidentCreatePayload> = {
      state: form.state,
      severity: form.severity,
      priority: form.priority,
      assignment_group: form.assignment_group,
      assigned_to: form.assigned_to.trim() || null,
      work_notes: form.work_notes.trim() || null,
      comments: form.comments.trim() || null,
    };
    try {
      const updated = await api.updateIncident(record.id, payload);
      setRecord(updated);
      setForm(updateFormFrom(updated));
      setEditing(false);
      onUpdated(updated);
      onNotify("success", `${updated.number} updated.`);
    } catch (updateError) {
      const message = getErrorMessage(updateError);
      setError(message);
      onNotify("error", message);
    } finally {
      setSaving(false);
    }
  };

  const modeLabel = record.mode === "live" ? "Live ServiceNow" : "Mock record";

  return (
    <div
      className="incident-drawer-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <aside className="incident-drawer" role="dialog" aria-modal="true" aria-label={`Incident ${record.number}`}>
        <header className="incident-drawer-head">
          <div>
            <span className="incident-number">{record.number}</span>
            <div className="incident-drawer-badges">
              <span className={`incident-badge ${severityClass(record.severity)}`}>{record.severity}</span>
              <span className={`incident-badge ${stateClass(record.state)}`}>{record.state}</span>
              <span className={`incident-badge ${record.mode === "live" ? "moderate" : "low"}`}>{modeLabel}</span>
              {record.sla_breached && (
                <span className="incident-badge critical">
                  <ShieldAlert size={10} /> SLA breached
                </span>
              )}
            </div>
          </div>
          <button type="button" className="incident-icon-button" onClick={onClose} aria-label="Close incident details">
            <X />
          </button>
        </header>

        <div className="incident-drawer-body">
          {loading && (
            <div className="incident-banner" style={{ marginBottom: 12 }}>
              <Loader2 className="incident-spin" />
              <span>Refreshing incident record…</span>
            </div>
          )}
          {error && (
            <div className="incident-banner error" style={{ marginBottom: 12 }}>
              <AlertTriangle />
              <span className="incident-fill">{error}</span>
            </div>
          )}

          <h3 className="incident-drawer-title">{record.short_description}</h3>
          <p className="incident-drawer-description">{record.description || "No description was supplied."}</p>

          <div className="incident-detail-grid">
            <div className="incident-detail-cell">
              <span>
                <Building2 /> Assignment group
              </span>
              <strong>{record.assignment_group}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <UserRound /> Assigned to
              </span>
              <strong>{record.assigned_to || "Unassigned"}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <Tag /> Priority
              </span>
              <strong>{record.priority}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <Tag /> Category
              </span>
              <strong>{record.subcategory ? `${record.category} / ${record.subcategory}` : record.category}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <UserRound /> Caller
              </span>
              <strong>{record.caller}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <Clock3 /> Configuration item
              </span>
              <strong>{record.cmdb_ci || "Not set"}</strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <CalendarDays /> Opened
              </span>
              <strong title={formatDateTime(record.opened_at ?? "")}>
                {record.opened_at ? formatRelative(record.opened_at) : "Unknown"}
              </strong>
            </div>
            <div className="incident-detail-cell">
              <span>
                <Clock3 /> Last updated
              </span>
              <strong title={formatDateTime(record.updated_at ?? "")}>
                {record.updated_at ? formatRelative(record.updated_at) : "Unknown"}
              </strong>
            </div>
          </div>

          {record.resolution_notes && (
            <div className="incident-drawer-section">
              <p className="incident-eyebrow">Resolution notes</p>
              <div className="incident-callout solution">{record.resolution_notes}</div>
            </div>
          )}

          {!editing ? (
            <>
              <div className="incident-drawer-section">
                <div className="incident-drawer-section-head">
                  <p className="incident-eyebrow">Work notes and comments</p>
                  <button type="button" className="incident-button" onClick={() => setEditing(true)}>
                    <Pencil /> Update
                  </button>
                </div>
                <div className="incident-drawer-notes">
                  <div>
                    <span>Work notes</span>
                    <p>{record.work_notes || "No internal notes yet."}</p>
                  </div>
                  <div>
                    <span>Additional comments</span>
                    <p>{record.comments || "No additional comments."}</p>
                  </div>
                </div>
              </div>
              <div className="incident-drawer-meta">
                <span>Source: {record.source || "unknown"}</span>
                {record.source_file && <span>File: {record.source_file}</span>}
                {record.servicenow_number && <span>ServiceNow: {record.servicenow_number}</span>}
              </div>
            </>
          ) : (
            <div className="incident-drawer-section">
              <p className="incident-eyebrow">Update incident</p>
              <div className="incident-form">
                <div className="incident-form-grid">
                  <div className="incident-field">
                    <label htmlFor="drawer-state">State</label>
                    <select
                      id="drawer-state"
                      className="incident-select"
                      value={form.state}
                      onChange={(event) => set("state", event.target.value)}
                    >
                      {INCIDENT_STATES.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="incident-field">
                    <label htmlFor="drawer-severity">Severity</label>
                    <select
                      id="drawer-severity"
                      className="incident-select"
                      value={form.severity}
                      onChange={(event) => set("severity", event.target.value)}
                    >
                      {INCIDENT_SEVERITIES.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="incident-field">
                    <label htmlFor="drawer-priority">Priority</label>
                    <select
                      id="drawer-priority"
                      className="incident-select"
                      value={form.priority}
                      onChange={(event) => set("priority", event.target.value)}
                    >
                      {INCIDENT_PRIORITIES.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="incident-field">
                    <label htmlFor="drawer-group">Assignment group</label>
                    <select
                      id="drawer-group"
                      className="incident-select"
                      value={form.assignment_group}
                      onChange={(event) => set("assignment_group", event.target.value)}
                    >
                      {INCIDENT_GROUPS.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="incident-field full">
                    <label htmlFor="drawer-assignee">Assigned to</label>
                    <input
                      id="drawer-assignee"
                      className="incident-input"
                      value={form.assigned_to}
                      onChange={(event) => set("assigned_to", event.target.value)}
                      placeholder="Unassigned"
                    />
                  </div>
                  <div className="incident-field full">
                    <label htmlFor="drawer-work-notes">Work notes</label>
                    <textarea
                      id="drawer-work-notes"
                      className="incident-textarea"
                      value={form.work_notes}
                      onChange={(event) => set("work_notes", event.target.value)}
                      placeholder="Add investigation progress, evidence, and next steps."
                    />
                  </div>
                  <div className="incident-field full">
                    <label htmlFor="drawer-comments">Additional comments</label>
                    <textarea
                      id="drawer-comments"
                      className="incident-textarea"
                      value={form.comments}
                      onChange={(event) => set("comments", event.target.value)}
                      placeholder="Customer-visible update."
                      style={{ minHeight: 78 }}
                    />
                  </div>
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                  <button
                    type="button"
                    className="incident-button"
                    onClick={() => {
                      setForm(updateFormFrom(record));
                      setEditing(false);
                    }}
                    disabled={saving}
                  >
                    Cancel
                  </button>
                  <button type="button" className="incident-button primary" onClick={() => void handleSave()} disabled={saving}>
                    {saving ? <Loader2 className="incident-spin" /> : <Save />}
                    Save changes
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
