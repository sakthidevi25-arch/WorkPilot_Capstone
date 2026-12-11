import { useEffect, useMemo, useState } from "react";
import { Check, ChevronDown, ChevronRight, Clock3, Database, Download, FileCode2, HardDrive, Play, RefreshCw, Search, ShieldCheck, Sparkles, Table2, X } from "lucide-react";
import type { SQLAssistantResponse, SQLDatabaseInfo, SQLExplorerItem, SQLExplorerResponse, SQLResult } from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import "./sql-assistant.css";

interface Props { onExit: () => void; onNotify: (kind: "success" | "error" | "info", message: string) => void; }

function ResultGrid({ result }: { result: SQLResult | null }) {
  if (!result) return <div className="sql-empty">Run a query to see database evidence here.</div>;
  return <div className="sql-result-wrap">
    <div className="sql-result-meta"><span>{result.rows.length} row(s) returned</span><span>{result.affected_rows} affected</span><span><Clock3 size={12} /> {result.execution_ms} ms</span></div>
    {result.columns.length === 0 ? <div className="sql-empty">Statement executed successfully.</div> : <div className="sql-table-scroll"><table className="sql-result-table"><thead><tr>{result.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{result.rows.map((row, index) => <tr key={index}>{result.columns.map((column) => <td key={column}>{String(row[column] ?? "")}</td>)}</tr>)}</tbody></table></div>}
  </div>;
}

export default function SQLAssistantWorkspace({ onExit, onNotify }: Props) {
  const [database, setDatabase] = useState<SQLDatabaseInfo | null>(null);
  const [explorer, setExplorer] = useState<SQLExplorerResponse | null>(null);
  const [query, setQuery] = useState("SELECT * FROM vw_EmployeeDetails ORDER BY EmployeeName;");
  const [result, setResult] = useState<SQLResult | null>(null);
  const [assistantInput, setAssistantInput] = useState("");
  const [assistantMessages, setAssistantMessages] = useState<Array<{ role: "user" | "assistant"; text: string; response?: SQLAssistantResponse }>>([]);
  const [pending, setPending] = useState<SQLAssistantResponse | null>(null);
  const [schema, setSchema] = useState<Record<string, unknown> | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({ tables: true, views: true, scripts: true });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    try { const [db, objects] = await Promise.all([api.sqlDatabase(), api.sqlExplorer()]); setDatabase(db); setExplorer(objects); setError(null); }
    catch (loadError) { setError(getErrorMessage(loadError)); }
  };
  useEffect(() => { void refresh(); }, []);

  const run = async () => {
    if (!query.trim() || loading) return;
    setLoading(true); setError(null);
    try { const response = await api.sqlExecute(query); if (response.result) setResult(response.result); if (response.approval_id) setPending(response); if (response.message) onNotify(response.approval_id ? "info" : "success", response.message); }
    catch (runError) { setError(getErrorMessage(runError)); onNotify("error", getErrorMessage(runError)); }
    finally { setLoading(false); }
  };

  const ask = async () => {
    const prompt = assistantInput.trim(); if (!prompt || loading) return;
    setAssistantInput(""); setLoading(true); setError(null);
    try { const response = await api.sqlAsk(prompt); setAssistantMessages((items) => [...items, { role: "user", text: prompt }, { role: "assistant", text: response.message, response }]); if (response.sql) setQuery(response.sql); if (response.result) setResult(response.result); if (response.approval_id) setPending(response); }
    catch (askError) { setError(getErrorMessage(askError)); }
    finally { setLoading(false); }
  };

  const approve = async () => {
    if (!pending?.approval_id) return;
    setLoading(true);
    try { const response = await api.sqlApprove(pending.approval_id); setResult(response.result ?? null); setPending(null); await refresh(); onNotify("success", response.message); }
    catch (approvalError) { setError(getErrorMessage(approvalError)); }
    finally { setLoading(false); }
  };

  const inspect = async (item: SQLExplorerItem) => {
    try { setSchema(await api.sqlTableSchema(item.name)); }
    catch (schemaError) { setError(getErrorMessage(schemaError)); }
  };

  const exportCsv = () => {
    if (!result?.columns.length) return;
    const csv = [result.columns, ...result.rows.map((row) => result.columns.map((column) => String(row[column] ?? "")))].map((row) => row.map((value) => `"${value.replaceAll('"', '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); const link = document.createElement("a"); link.href = url; link.download = "workpilot-sql-result.csv"; link.click(); URL.revokeObjectURL(url);
  };

  const sections = useMemo(() => [{ key: "tables", label: "Tables", icon: Table2, items: explorer?.tables ?? [] }, { key: "views", label: "Views", icon: Database, items: explorer?.views ?? [] }, { key: "indexes", label: "Indexes", icon: Search, items: explorer?.indexes ?? [] }, { key: "scripts", label: "SQL Scripts", icon: FileCode2, items: explorer?.scripts ?? [] }], [explorer]);

  return <div className="sql-assistant-app">
    <header className="sql-assistant-header"><div className="sql-brand"><span className="sql-brand-icon"><Database size={18} /></span><div><span>Data workspace</span><h1>SQL Database Assistant</h1></div></div><div className="sql-header-actions"><span className="sql-health"><i /> SQLite connected</span><button className="sql-ghost" onClick={() => void refresh()}><RefreshCw size={14} /> Refresh</button><button className="sql-ghost" onClick={onExit}><X size={14} /> Back to chat</button></div></header>
    <div className="sql-workbench">
      <aside className="sql-explorer"><div className="sql-panel-heading"><div><strong>Database Explorer</strong><small>{database?.name ?? "Loading database…"}</small></div><HardDrive size={16} /></div>{sections.map(({ key, label, icon: Icon, items }) => <div className="sql-explorer-section" key={key}><button className="sql-section-toggle" onClick={() => setExpanded((state) => ({ ...state, [key]: !state[key] }))}>{expanded[key] ? <ChevronDown size={13} /> : <ChevronRight size={13} />}<Icon size={14} /><span>{label}</span><em>{items.length}</em></button>{expanded[key] && <div className="sql-object-list">{items.map((item) => <button className="sql-object" key={item.name} onClick={() => key === "tables" || key === "views" ? void inspect(item) : item.sql_text ? setQuery(item.sql_text) : undefined}><span>{item.name}</span>{key === "tables" && <small>table</small>}</button>)}</div>}</div>)}<div className="sql-explorer-note"><ShieldCheck size={14} /><span>All writes are validated and approval-gated.</span></div></aside>
      <main className="sql-centre"><section className="sql-editor-panel"><div className="sql-panel-heading"><div><strong>SQL Editor</strong><small>One statement per execution · SQLite syntax</small></div><div className="sql-editor-actions"><button className="sql-tool" onClick={() => setQuery((value) => value.trim().replace(/\s+/g, " "))}>Format</button><button className="sql-tool" onClick={() => setQuery("")}>Clear</button><button className="sql-primary" onClick={() => void run()} disabled={loading}><Play size={13} /> Execute</button></div></div><textarea className="sql-editor" value={query} onChange={(event) => setQuery(event.target.value)} spellCheck={false} aria-label="SQL editor" /><div className="sql-editor-status"><span><i className="sql-status-dot" /> SQLite · foreign keys ON</span><span>Results limited to {500} rows</span></div></section><section className="sql-results-panel"><div className="sql-panel-heading"><div><strong>Query Results</strong><small>Validated execution evidence</small></div><button className="sql-tool" onClick={exportCsv} disabled={!result?.rows.length}><Download size={13} /> CSV</button></div><ResultGrid result={result} /></section>{schema && <section className="sql-schema-panel"><div className="sql-panel-heading"><div><strong>{String(schema.name)} schema</strong><small>Latest PRAGMA inspection</small></div><button className="sql-icon-button" onClick={() => setSchema(null)}><X size={14} /></button></div><pre>{JSON.stringify(schema, null, 2)}</pre></section>}</main>
      <aside className="sql-ai-panel"><div className="sql-panel-heading"><div><strong><Sparkles size={15} /> AI SQL Assistant</strong><small>Schema-grounded, approval-aware</small></div></div><div className="sql-ai-messages">{assistantMessages.length === 0 && <div className="sql-ai-empty"><span><Sparkles size={18} /></span><strong>Ask the database</strong><p>Try “show employees earning more than 50000” or “explain the Employee table”.</p></div>}{assistantMessages.map((message, index) => <div className={`sql-message ${message.role}`} key={index}><span>{message.role === "user" ? "You" : "Assistant"}</span><p>{message.text}</p>{message.response?.sql && <pre>{message.response.sql}</pre>}</div>)}</div>{pending && <div className="sql-approval"><div><ShieldCheck size={16} /><strong>Approval required</strong></div><p>{pending.inspection?.destructive ? "Destructive schema change. Confirm a recent backup exists before continuing." : "This operation changes database state."}</p><button className="sql-primary full" onClick={() => void approve()} disabled={loading}><Check size={14} /> Approve and execute</button></div>}<div className="sql-ai-compose"><textarea value={assistantInput} onChange={(event) => setAssistantInput(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(); } }} placeholder="Ask in natural language…" aria-label="Ask SQL Assistant" /><button className="sql-primary" onClick={() => void ask()} disabled={loading || !assistantInput.trim()}><Sparkles size={14} /> Ask</button></div></aside>
    </div>{error && <div className="sql-error">{error}<button onClick={() => setError(null)}><X size={13} /></button></div>}
  </div>;
}
