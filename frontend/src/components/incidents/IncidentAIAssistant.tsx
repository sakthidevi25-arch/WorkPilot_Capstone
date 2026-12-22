import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  History,
  Loader2,
  Search,
  Sparkles,
} from "lucide-react";
import type { IncidentAnalysis, UserInfo } from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import {
  INCIDENT_CATEGORIES,
  percent,
  severityClass,
} from "./incidentUtils";

interface IncidentAIAssistantProps {
  user: UserInfo | null;
  onUseDraft: (analysis: IncidentAnalysis) => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

export default function IncidentAIAssistant({
  user,
  onUseDraft,
  onNotify,
}: IncidentAIAssistantProps) {
  const [shortDescription, setShortDescription] = useState("");
  const [description, setDescription] = useState("");
  const [caller, setCaller] = useState(user?.display_name ?? "TechPilot User");
  const [category, setCategory] = useState("");
  const [cmdbCi, setCmdbCi] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<IncidentAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleAnalyze = async () => {
    if (description.trim().length < 5) {
      setError("Describe the incident in at least 5 characters.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const response = await api.analyzeIncident({
        short_description: shortDescription,
        description,
        caller,
        category: category || null,
        cmdb_ci: cmdbCi || null,
      });
      setResult(response);
      onNotify("success", "Triage analysis completed.");
    } catch (analysisError) {
      const message = getErrorMessage(analysisError);
      setError(message);
      onNotify("error", message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="incident-page">
      <div className="incident-page-head">
        <div className="incident-page-head-copy">
          <p className="incident-eyebrow">Historical context + AI</p>
          <h2>AI incident assistant</h2>
          <p>
            Paste what happened. TechPilot searches the indexed incident history for similar
            cases, then recommends classification, priority, assignment and a validated next step.
          </p>
        </div>
      </div>

      <div className="incident-ai-layout">
        <div className="incident-card">
          <div className="incident-section-title">
            <Bot /> Describe the incident
          </div>
          <div className="incident-card-body incident-form">
            <div className="incident-form-grid">
              <div className="incident-field full">
                <label htmlFor="assistant-short">Short description</label>
                <input
                  id="assistant-short"
                  className="incident-input"
                  value={shortDescription}
                  onChange={(event) => setShortDescription(event.target.value)}
                  maxLength={255}
                  placeholder="Optional — the assistant will suggest one if omitted."
                />
              </div>
              <div className="incident-field full">
                <label htmlFor="assistant-description">
                  What happened? <span>*</span>
                </label>
                <textarea
                  id="assistant-description"
                  className="incident-textarea"
                  value={description}
                  onChange={(event) => {
                    setDescription(event.target.value);
                    setError(null);
                  }}
                  style={{ minHeight: 180 }}
                  placeholder="Include the affected application, symptoms, error text, user scope, timing and evidence."
                />
                {error && <span className="incident-field-error">{error}</span>}
              </div>
              <div className="incident-field">
                <label htmlFor="assistant-caller">Caller</label>
                <input
                  id="assistant-caller"
                  className="incident-input"
                  value={caller}
                  onChange={(event) => setCaller(event.target.value)}
                />
              </div>
              <div className="incident-field">
                <label htmlFor="assistant-ci">Configuration item</label>
                <input
                  id="assistant-ci"
                  className="incident-input"
                  value={cmdbCi}
                  onChange={(event) => setCmdbCi(event.target.value)}
                  placeholder="Optional"
                />
              </div>
              <div className="incident-field">
                <label htmlFor="assistant-category">Known category</label>
                <select
                  id="assistant-category"
                  className="incident-select"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  <option value="">Let AI infer</option>
                  {INCIDENT_CATEGORIES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
          <div className="incident-form-footer">
            <span className="incident-form-footer-note">
              AI recommendations are decision support. Confirm business impact before routing.
            </span>
            <button type="button" className="incident-button primary" onClick={() => void handleAnalyze()} disabled={loading}>
              {loading ? <Loader2 className="incident-spin" /> : <Sparkles />}
              Analyze incident
            </button>
          </div>
        </div>

        <div className="incident-card">
          <div className="incident-card-head">
            <div>
              <h3>Recommendation</h3>
              <p>History-grounded triage for the current report.</p>
            </div>
            {result && (
              <span className="incident-badge moderate">
                {result.demo_mode ? "Demo rules" : result.provider}
              </span>
            )}
          </div>
          <div className="incident-card-body">
            {!result ? (
              <div className="incident-empty" style={{ minHeight: 300 }}>
                <span className="incident-empty-icon">
                  <Search />
                </span>
                <h3>Ready when you are</h3>
                <p>
                  The assistant retrieves the closest historical incidents first. It will not
                  invent matches when the index has no evidence.
                </p>
              </div>
            ) : (
              <div className="incident-ai-result">
                {result.warnings.length > 0 && (
                  <div className="incident-banner warn" style={{ marginBottom: 0 }}>
                    <AlertTriangle />
                    <span>{result.warnings.join(" ")}</span>
                  </div>
                )}
                <div>
                  <p className="incident-eyebrow">Suggested short description</p>
                  <strong style={{ fontSize: 13, lineHeight: 1.5 }}>{result.short_description}</strong>
                </div>
                <div className="incident-recommendation">
                  <div>
                    <span>Category</span>
                    <strong>{result.category}</strong>
                  </div>
                  <div>
                    <span>Assignment group</span>
                    <strong>{result.assignment_group}</strong>
                  </div>
                  <div>
                    <span>Severity</span>
                    <strong>{result.severity}</strong>
                  </div>
                  <div>
                    <span>Priority</span>
                    <strong>{result.priority}</strong>
                  </div>
                  <div>
                    <span>Impact</span>
                    <strong>{result.impact}</strong>
                  </div>
                  <div>
                    <span>Urgency</span>
                    <strong>{result.urgency}</strong>
                  </div>
                </div>

                <div>
                  <p className="incident-eyebrow" style={{ marginBottom: 6 }}>
                    Suggested resolution
                  </p>
                  <div className="incident-callout solution">{result.suggested_resolution}</div>
                </div>
                <div>
                  <p className="incident-eyebrow" style={{ marginBottom: 6 }}>
                    Why this recommendation
                  </p>
                  <div className="incident-callout">{result.reasoning}</div>
                </div>

                <div>
                  <p className="incident-eyebrow" style={{ marginBottom: 7 }}>
                    <History size={11} style={{ display: "inline", verticalAlign: -1 }} /> Similar incidents
                  </p>
                  {result.similar_incidents.length === 0 ? (
                    <p style={{ fontSize: 11.5, lineHeight: 1.55, color: "var(--inc-muted)" }}>
                      No historical incident met the similarity threshold. Collect evidence before
                      changing code or closing the report.
                    </p>
                  ) : (
                    <div className="incident-similar">
                      {result.similar_incidents.map((incident) => (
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

                <button type="button" className="incident-button primary" onClick={() => onUseDraft(result)}>
                  Use in new incident <ArrowRight />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
