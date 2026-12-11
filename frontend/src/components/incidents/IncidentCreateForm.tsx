import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  Loader2,
  Save,
  ShieldCheck,
  Sparkles,
  Wand2,
} from "lucide-react";
import type {
  IncidentAnalysis,
  IncidentConfig,
  IncidentCreatePayload,
  IncidentCreateResponse,
  IncidentPreviewResponse,
  IncidentRecord,
  UserInfo,
} from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import Modal from "../Modal";
import {
  INCIDENT_CATEGORIES,
  INCIDENT_GROUPS,
  INCIDENT_IMPACTS,
  INCIDENT_PRIORITIES,
  INCIDENT_SEVERITIES,
  INCIDENT_STATES,
  INCIDENT_URGENCIES,
  percent,
  severityClass,
  stateClass,
} from "./incidentUtils";

interface IncidentCreateFormProps {
  user: UserInfo | null;
  config: IncidentConfig | null;
  analysis: IncidentAnalysis | null;
  onCreated: (incident: IncidentRecord) => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

type FormState = Omit<IncidentCreatePayload, "confirm">;

const EMPTY_FORM: FormState = {
  short_description: "",
  description: "",
  caller: "",
  category: "Inquiry / Help",
  subcategory: "",
  cmdb_ci: "",
  severity: "Moderate",
  priority: "3 - Moderate",
  state: "New",
  impact: "Medium",
  urgency: "Medium",
  assignment_group: "Service Desk",
  assigned_to: "",
  work_notes: "",
  comments: "",
};

function formFromAnalysis(analysis: IncidentAnalysis | null, user: UserInfo | null): FormState {
  if (!analysis) {
    return { ...EMPTY_FORM, caller: user?.display_name ?? "WorkPilot User" };
  }
  return {
    ...EMPTY_FORM,
    short_description: analysis.short_description,
    description: analysis.description,
    caller: user?.display_name ?? "WorkPilot User",
    category: analysis.category,
    subcategory: analysis.subcategory ?? "",
    severity: analysis.severity,
    priority: analysis.priority,
    impact: analysis.impact,
    urgency: analysis.urgency,
    assignment_group: analysis.assignment_group,
    work_notes: analysis.suggested_work_notes,
  };
}

function payloadForPreview(form: FormState): IncidentCreatePayload {
  return {
    ...form,
    caller: form.caller.trim() || "WorkPilot User",
    short_description: form.short_description.trim(),
    description: form.description.trim(),
    assigned_to: form.assigned_to?.trim() || null,
    subcategory: form.subcategory?.trim() || null,
    cmdb_ci: form.cmdb_ci?.trim() || null,
    work_notes: form.work_notes?.trim() || null,
    comments: form.comments?.trim() || null,
  };
}

function fieldLabel(value: string): string {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export default function IncidentCreateForm({
  user,
  config,
  analysis,
  onCreated,
  onNotify,
}: IncidentCreateFormProps) {
  const [form, setForm] = useState<FormState>(() => formFromAnalysis(analysis, user));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<IncidentAnalysis | null>(analysis);
  const [preview, setPreview] = useState<IncidentPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<IncidentCreateResponse | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((previous) => ({ ...previous, [key]: value }));
    setErrors((previous) => {
      if (!previous[key]) return previous;
      const next = { ...previous };
      delete next[key];
      return next;
    });
  };

  const validate = (): boolean => {
    const next: Record<string, string> = {};
    if (form.short_description.trim().length < 3) {
      next.short_description = "Add a short description of at least 3 characters.";
    }
    if (form.description.trim().length < 5) {
      next.description = "Describe what happened in at least 5 characters.";
    }
    if (!form.caller.trim()) next.caller = "A caller is required.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleAnalyze = async () => {
    if (form.description.trim().length < 5) {
      setErrors((previous) => ({
        ...previous,
        description: "Add more detail before requesting AI triage.",
      }));
      return;
    }
    setAnalyzing(true);
    try {
      const result = await api.analyzeIncident({
        short_description: form.short_description,
        description: form.description,
        caller: form.caller,
        category: form.category,
        cmdb_ci: form.cmdb_ci,
        assignment_group: form.assignment_group,
      });
      setAnalysisResult(result);
      onNotify("success", "AI triage recommendation is ready for review.");
    } catch (analysisError) {
      onNotify("error", getErrorMessage(analysisError));
    } finally {
      setAnalyzing(false);
    }
  };

  const applyAnalysis = () => {
    if (!analysisResult) return;
    setForm((previous) => ({
      ...previous,
      short_description: analysisResult.short_description || previous.short_description,
      category: analysisResult.category,
      subcategory: analysisResult.subcategory ?? "",
      severity: analysisResult.severity,
      priority: analysisResult.priority,
      impact: analysisResult.impact,
      urgency: analysisResult.urgency,
      assignment_group: analysisResult.assignment_group,
      work_notes: analysisResult.suggested_work_notes,
    }));
    onNotify("info", "AI recommendations applied. Review every field before submission.");
  };

  const handlePreview = async () => {
    if (!validate()) {
      onNotify("error", "Complete the required fields before previewing.");
      return;
    }
    setPreviewing(true);
    try {
      const result = await api.previewIncident(payloadForPreview(form));
      setPreview(result);
    } catch (previewError) {
      onNotify("error", getErrorMessage(previewError));
    } finally {
      setPreviewing(false);
    }
  };

  const handleCreate = async () => {
    if (!preview?.ready || creating) return;
    setCreating(true);
    try {
      const result = await api.createIncident({ ...payloadForPreview(form), confirm: true });
      setCreated(result);
      setPreview(null);
      onCreated(result.incident);
      onNotify(
        result.servicenow_created ? "success" : "info",
        result.message,
      );
    } catch (createError) {
      onNotify("error", getErrorMessage(createError));
    } finally {
      setCreating(false);
    }
  };

  const modeLabel = useMemo(() => {
    if (config?.mode === "live") {
      return config.servicenow_connected
        ? "Live ServiceNow connection"
        : "Live mode — credentials incomplete";
    }
    return "Mock mode — no ServiceNow write";
  }, [config]);

  const reset = () => {
    setCreated(null);
    setForm(formFromAnalysis(null, user));
    setAnalysisResult(null);
    setErrors({});
  };

  if (created) {
    return (
      <div className="incident-page">
        <div className="incident-card" style={{ maxWidth: 760, margin: "40px auto", padding: 30, textAlign: "center" }}>
          <div
            style={{
              display: "grid",
              height: 58,
              width: 58,
              margin: "0 auto 14px",
              placeItems: "center",
              borderRadius: 16,
              background: "var(--inc-green-soft)",
              color: "var(--inc-green)",
            }}
          >
            <CheckCircle2 size={28} />
          </div>
          <p className="incident-eyebrow">Incident recorded</p>
          <h2 style={{ margin: "5px 0 8px", fontSize: 23, letterSpacing: "-0.03em" }}>
            {created.incident.number}
          </h2>
          <p style={{ maxWidth: 580, margin: "0 auto", color: "var(--inc-ink-soft)", fontSize: 13, lineHeight: 1.6 }}>
            {created.message}
          </p>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "center",
              gap: 8,
              marginTop: 18,
            }}
          >
            <span className={`incident-badge ${severityClass(created.incident.severity)}`}>
              {created.incident.severity}
            </span>
            <span className={`incident-badge ${stateClass(created.incident.state)}`}>
              {created.incident.state}
            </span>
            <span className="incident-badge moderate">
              {created.servicenow_created ? "ServiceNow live" : "Mock record"}
            </span>
          </div>
          {created.warnings.length > 0 && (
            <div className="incident-banner warn" style={{ marginTop: 18, textAlign: "left" }}>
              <AlertTriangle />
              <span>{created.warnings.join(" ")}</span>
            </div>
          )}
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 8, marginTop: 20 }}>
            <button type="button" className="incident-button" onClick={() => onCreated(created.incident)}>
              <Eye /> Open incident
            </button>
            <button type="button" className="incident-button primary" onClick={reset}>
              Create another
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="incident-page">
      <div className="incident-page-head">
        <div className="incident-page-head-copy">
          <p className="incident-eyebrow">New record</p>
          <h2>Create incident</h2>
          <p>
            Capture the report, use historical context and AI recommendations, then review the
            exact ServiceNow payload before anything is submitted.
          </p>
        </div>
        <div className="incident-actions">
          <button type="button" className="incident-button" onClick={() => void handleAnalyze()} disabled={analyzing}>
            {analyzing ? <Loader2 className="incident-spin" /> : <Sparkles />}
            AI triage
          </button>
          <button type="button" className="incident-button primary" onClick={() => void handlePreview()} disabled={previewing}>
            {previewing ? <Loader2 className="incident-spin" /> : <Eye />}
            Preview
          </button>
        </div>
      </div>

      <div className={`incident-banner ${config?.mode === "live" ? "" : "warn"}`}>
        <ShieldCheck />
        <span>
          <strong>{modeLabel}.</strong>{" "}
          {config?.mode === "live"
            ? "A confirmation dialog shows the mapped Table API fields. No record is created until you confirm."
            : "Created records are labelled mock and never claim a real ServiceNow incident number."}
        </span>
      </div>

      <div className="incident-ai-layout">
        <div className="incident-card">
          <div className="incident-section-title">
            <AlertTriangle /> Request details
          </div>
          <div className="incident-card-body incident-form">
            <div className="incident-form-grid">
              <div className="incident-field full">
                <label htmlFor="incident-short">
                  Short description <span>*</span>
                </label>
                <input
                  id="incident-short"
                  className="incident-input"
                  value={form.short_description}
                  onChange={(event) => set("short_description", event.target.value)}
                  maxLength={255}
                  placeholder="e.g. Checkout API returns HTTP 500 for all customers"
                />
                {errors.short_description && <span className="incident-field-error">{errors.short_description}</span>}
              </div>
              <div className="incident-field full">
                <label htmlFor="incident-description">
                  Description <span>*</span>
                </label>
                <textarea
                  id="incident-description"
                  className="incident-textarea"
                  value={form.description}
                  onChange={(event) => set("description", event.target.value)}
                  placeholder="What happened, who is affected, when it started, and what evidence is available?"
                  style={{ minHeight: 150 }}
                />
                {errors.description && <span className="incident-field-error">{errors.description}</span>}
                <span className="incident-field-hint">
                  Include the application or service, error text, scope, and any recent changes.
                </span>
              </div>
              <div className="incident-field">
                <label htmlFor="incident-caller">
                  Caller <span>*</span>
                </label>
                <input
                  id="incident-caller"
                  className="incident-input"
                  value={form.caller}
                  onChange={(event) => set("caller", event.target.value)}
                  maxLength={120}
                />
                {errors.caller && <span className="incident-field-error">{errors.caller}</span>}
              </div>
              <div className="incident-field">
                <label htmlFor="incident-ci">Configuration item</label>
                <input
                  id="incident-ci"
                  className="incident-input"
                  value={form.cmdb_ci ?? ""}
                  onChange={(event) => set("cmdb_ci", event.target.value)}
                  placeholder="e.g. checkout-api"
                />
              </div>
            </div>
          </div>

          <div className="incident-section-title">
            <ShieldCheck /> Classification and routing
          </div>
          <div className="incident-card-body incident-form">
            <div className="incident-form-grid three">
              <div className="incident-field">
                <label htmlFor="incident-category">Category</label>
                <select
                  id="incident-category"
                  className="incident-select"
                  value={form.category}
                  onChange={(event) => set("category", event.target.value)}
                >
                  {INCIDENT_CATEGORIES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </div>
              <div className="incident-field">
                <label htmlFor="incident-subcategory">Subcategory</label>
                <input
                  id="incident-subcategory"
                  className="incident-input"
                  value={form.subcategory ?? ""}
                  onChange={(event) => set("subcategory", event.target.value)}
                  placeholder="Optional"
                />
              </div>
              <div className="incident-field">
                <label htmlFor="incident-state">State</label>
                <select
                  id="incident-state"
                  className="incident-select"
                  value={form.state}
                  onChange={(event) => set("state", event.target.value)}
                >
                  {INCIDENT_STATES.filter((state) => state !== "Closed").map((state) => (
                    <option key={state} value={state}>
                      {state}
                    </option>
                  ))}
                </select>
              </div>
              <div className="incident-field">
                <label htmlFor="incident-severity">Severity</label>
                <select
                  id="incident-severity"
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
                <label htmlFor="incident-impact">Impact</label>
                <select
                  id="incident-impact"
                  className="incident-select"
                  value={form.impact}
                  onChange={(event) => set("impact", event.target.value)}
                >
                  {INCIDENT_IMPACTS.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </div>
              <div className="incident-field">
                <label htmlFor="incident-urgency">Urgency</label>
                <select
                  id="incident-urgency"
                  className="incident-select"
                  value={form.urgency}
                  onChange={(event) => set("urgency", event.target.value)}
                >
                  {INCIDENT_URGENCIES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </div>
              <div className="incident-field">
                <label htmlFor="incident-priority">Priority</label>
                <select
                  id="incident-priority"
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
                <label htmlFor="incident-group">Assignment group</label>
                <select
                  id="incident-group"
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
              <div className="incident-field">
                <label htmlFor="incident-assignee">Assigned to</label>
                <input
                  id="incident-assignee"
                  className="incident-input"
                  value={form.assigned_to ?? ""}
                  onChange={(event) => set("assigned_to", event.target.value)}
                  placeholder="Optional"
                />
              </div>
            </div>
          </div>

          <div className="incident-section-title">
            <Save /> Notes
          </div>
          <div className="incident-card-body incident-form">
            <div className="incident-field">
              <label htmlFor="incident-work-notes">Work notes</label>
              <textarea
                id="incident-work-notes"
                className="incident-textarea"
                value={form.work_notes ?? ""}
                onChange={(event) => set("work_notes", event.target.value)}
                placeholder="Internal investigation notes and next steps."
              />
            </div>
            <div className="incident-field">
              <label htmlFor="incident-comments">Additional comments</label>
              <textarea
                id="incident-comments"
                className="incident-textarea"
                value={form.comments ?? ""}
                onChange={(event) => set("comments", event.target.value)}
                placeholder="Customer-visible context, if any."
                style={{ minHeight: 84 }}
              />
            </div>
          </div>

          <div className="incident-form-footer">
            <span className="incident-form-footer-note">
              Nothing is submitted until you preview and confirm.
            </span>
            <button type="button" className="incident-button primary" onClick={() => void handlePreview()} disabled={previewing}>
              {previewing ? <Loader2 className="incident-spin" /> : <Eye />}
              Preview incident
            </button>
          </div>
        </div>

        <div className="incident-card">
          <div className="incident-card-head">
            <div>
              <h3>AI triage recommendation</h3>
              <p>Similar history first, then a reviewable recommendation.</p>
            </div>
            {analysisResult && (
              <span className="incident-badge moderate">
                {analysisResult.demo_mode ? "Demo rules" : analysisResult.provider}
              </span>
            )}
          </div>
          <div className="incident-card-body">
            {!analysisResult ? (
              <div className="incident-empty" style={{ minHeight: 260 }}>
                <span className="incident-empty-icon">
                  <Wand2 />
                </span>
                <h3>No AI analysis yet</h3>
                <p>
                  Add the report details, then run AI triage to retrieve similar incidents and
                  recommend severity, priority, group and next steps.
                </p>
                <button type="button" className="incident-button primary" onClick={() => void handleAnalyze()} disabled={analyzing}>
                  {analyzing ? <Loader2 className="incident-spin" /> : <Sparkles />}
                  Analyze this report
                </button>
              </div>
            ) : (
              <div className="incident-ai-result">
                {analysisResult.warnings.length > 0 && (
                  <div className="incident-banner warn" style={{ marginBottom: 0 }}>
                    <AlertTriangle />
                    <span>{analysisResult.warnings.join(" ")}</span>
                  </div>
                )}
                <div className="incident-recommendation">
                  <div>
                    <span>Category</span>
                    <strong>{analysisResult.category}</strong>
                  </div>
                  <div>
                    <span>Assignment group</span>
                    <strong>{analysisResult.assignment_group}</strong>
                  </div>
                  <div>
                    <span>Severity</span>
                    <strong>{analysisResult.severity}</strong>
                  </div>
                  <div>
                    <span>Priority</span>
                    <strong>{analysisResult.priority}</strong>
                  </div>
                  <div>
                    <span>Impact</span>
                    <strong>{analysisResult.impact}</strong>
                  </div>
                  <div>
                    <span>Urgency</span>
                    <strong>{analysisResult.urgency}</strong>
                  </div>
                </div>

                <div className="incident-callout solution">{analysisResult.suggested_resolution}</div>
                <div className="incident-callout">{analysisResult.reasoning}</div>

                <div>
                  <p className="incident-eyebrow" style={{ marginBottom: 7 }}>
                    Similar historical incidents
                  </p>
                  {analysisResult.similar_incidents.length === 0 ? (
                    <p style={{ fontSize: 11.5, lineHeight: 1.55, color: "var(--inc-muted)" }}>
                      No strong historical match was found. Do not treat any recommendation as a
                      confirmed root cause.
                    </p>
                  ) : (
                    <div className="incident-similar">
                      {analysisResult.similar_incidents.map((incident) => (
                        <div className="incident-similar-item" key={incident.number}>
                          <div className="incident-similar-top">
                            <span className="incident-number">{incident.number}</span>
                            <span className="incident-similar-score">{percent(incident.similarity)} match</span>
                          </div>
                          <p>{incident.short_description}</p>
                          <div className="incident-similar-meta">
                            <span className={`incident-badge ${severityClass(incident.severity)}`}>
                              {incident.severity}
                            </span>
                            <span>{incident.priority}</span>
                            <span>{incident.assignment_group}</span>
                          </div>
                          {incident.resolution_notes && (
                            <p style={{ marginTop: 6 }}>{incident.resolution_notes}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <button type="button" className="incident-button primary" onClick={applyAnalysis}>
                  <CheckCircle2 /> Apply recommendations
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <Modal
        open={Boolean(preview)}
        onClose={() => {
          if (!creating) setPreview(null);
        }}
        title={preview?.mode === "live" ? "Confirm ServiceNow incident" : "Confirm mock incident"}
        description={
          preview?.mode === "live"
            ? "Review the exact field mapping. Confirming will call the ServiceNow Table API."
            : "Review the record. Confirming creates a local mock incident, not a ServiceNow record."
        }
        widthClass="max-w-2xl"
        footer={
          <>
            <button type="button" className="incident-button" onClick={() => setPreview(null)} disabled={creating}>
              Cancel
            </button>
            <button
              type="button"
              className="incident-button primary"
              onClick={() => void handleCreate()}
              disabled={!preview?.ready || creating}
            >
              {creating ? <Loader2 className="incident-spin" /> : <ShieldCheck />}
              {preview?.mode === "live" ? "Create in ServiceNow" : "Create mock incident"}
            </button>
          </>
        }
      >
        {preview && (
          <>
            <div className={`incident-banner ${preview.ready ? "" : "error"}`} style={{ marginBottom: 12 }}>
              <ShieldCheck />
              <span>{preview.message}</span>
            </div>
            {preview.warnings.length > 0 && (
              <div className="incident-banner warn">
                <AlertTriangle />
                <span>{preview.warnings.join(" ")}</span>
              </div>
            )}
            <div className="incident-preview-list">
              {Object.entries(preview.payload).map(([key, value]) => (
                <div className="incident-preview-row" key={key}>
                  <span>{fieldLabel(key)}</span>
                  <strong>{String(value ?? "—")}</strong>
                </div>
              ))}
            </div>
          </>
        )}
      </Modal>
    </div>
  );
}
