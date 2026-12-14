import React, { useEffect, useState } from "react";
import { Database, FileUp, Sparkles, CheckCircle2, AlertTriangle, Trash2, RefreshCw, Table } from "lucide-react";
import { api } from "../api";
import { Dataset, User } from "../types";

interface IngestionViewProps {
  user: User;
  datasets: Dataset[];
  activeDataset: Dataset | null;
  onSelectDataset: (ds: Dataset) => void;
  onRefreshDatasets: (selectId?: number) => Promise<void>;
}

const CANONICAL_ROLES = [
  "date", "revenue", "cost", "profit", "quantity", "unit_price",
  "customer_id", "product", "category", "region", "churned",
  "marketing_spend", "delivery_cost", "discount_pct", "support_tickets", "tenure_months"
];

export const IngestionView: React.FC<IngestionViewProps> = ({
  user,
  datasets,
  activeDataset,
  onSelectDataset,
  onRefreshDatasets,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [uploadName, setUploadName] = useState("");
  const [sharedOrg, setSharedOrg] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [preview, setPreview] = useState<{ columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [showDbForm, setShowDbForm] = useState(false);
  const [dbForm, setDbForm] = useState({
    name: "External DB Import",
    db_type: "postgresql",
    host: "localhost",
    port: 5432,
    database: "analytics",
    username: "postgres",
    password: "",
    table_name: "",
    select_query: "",
  });
  const [mappingDraft, setMappingDraft] = useState<Record<string, string>>({});

  const canWrite = user.role !== "viewer";

  useEffect(() => {
    if (!activeDataset) {
      setPreview(null);
      return;
    }
    const initMap: Record<string, string> = {};
    for (const r of CANONICAL_ROLES) {
      initMap[r] = activeDataset.column_mapping?.[r] || "";
    }
    setMappingDraft(initMap);

    api
      .get<{ columns: string[]; rows: Record<string, unknown>[] }>(`/api/datasets/${activeDataset.id}/preview?limit=15`)
      .then(setPreview)
      .catch(() => setPreview(null));
  }, [activeDataset]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", uploadName);
      fd.append("is_shared_org", String(sharedOrg));
      const ds = await api.post<Dataset>("/api/datasets/upload", fd);
      setFile(null);
      setUploadName("");
      await onRefreshDatasets(ds.id);
      setMsg({ type: "ok", text: `Uploaded '${ds.name}' (${ds.row_count.toLocaleString()} rows, quality score ${ds.profile.quality_score}/100).` });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Upload failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleLoadSample = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const ds = await api.post<Dataset>("/api/datasets/load-sample");
      await onRefreshDatasets(ds.id);
      setMsg({ type: "ok", text: `Loaded '${ds.name}' with ${ds.row_count.toLocaleString()} historical transactions.` });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to load sample dataset" });
    } finally {
      setBusy(false);
    }
  };

  const handleDbImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const ds = await api.post<Dataset>("/api/datasets/db-import", {
        ...dbForm,
        table_name: dbForm.table_name || null,
        select_query: dbForm.select_query || null,
      });
      setShowDbForm(false);
      await onRefreshDatasets(ds.id);
      setMsg({ type: "ok", text: `Imported '${ds.name}' from ${dbForm.db_type} (${ds.row_count} rows).` });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "DB import failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleAutoClean = async () => {
    if (!activeDataset) return;
    setBusy(true);
    setMsg(null);
    try {
      const cleaned = await api.post<Dataset & { cleaning_actions_applied?: string[] }>(`/api/datasets/${activeDataset.id}/clean`);
      await onRefreshDatasets(cleaned.id);
      setMsg({
        type: "ok",
        text: `Created cleaned v${cleaned.version}: ${(cleaned.cleaning_actions_applied || []).join(" ")}`,
      });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Cleaning failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveMapping = async () => {
    if (!activeDataset) return;
    setBusy(true);
    setMsg(null);
    try {
      const payload: Record<string, string | null> = {};
      for (const [k, v] of Object.entries(mappingDraft)) {
        payload[k] = v || null;
      }
      const updated = await api.put<Dataset>(`/api/datasets/${activeDataset.id}/mapping`, { column_mapping: payload });
      await onRefreshDatasets(updated.id);
      setMsg({ type: "ok", text: "Column mapping and statistical profile updated." });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Mapping update failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: number) => {
    setBusy(true);
    setMsg(null);
    try {
      await api.del(`/api/datasets/${id}`);
      await onRefreshDatasets();
      setMsg({ type: "ok", text: `Dataset #${id} deleted.` });
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Delete failed" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Data Ingestion & Profiling</h2>
          <p className="text-sm text-slate-400">Upload CSV, Excel, or JSON files, connect PostgreSQL/MySQL, inspect data quality, and manage historical versions.</p>
        </div>
        {canWrite && (
          <div className="flex flex-wrap gap-2">
            <button
              onClick={handleLoadSample}
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-2"
            >
              <Sparkles className="w-4 h-4" /> Load Enterprise Sample (24 Mo)
            </button>
            <button
              onClick={() => setShowDbForm((v) => !v)}
              className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 flex items-center gap-2 border border-slate-700"
            >
              <Database className="w-4 h-4 text-sky-400" /> {showDbForm ? "Hide DB Connector" : "Connect PostgreSQL / MySQL"}
            </button>
          </div>
        )}
      </div>

      {msg && (
        <div className={`p-3 rounded-xl border text-xs flex items-center gap-2 ${
          msg.type === "ok" ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300" : "bg-rose-500/10 border-rose-500/30 text-rose-300"
        }`}>
          {msg.type === "ok" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
          <span>{msg.text}</span>
        </div>
      )}

      {canWrite && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleUpload} className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <FileUp className="w-4 h-4 text-sky-400" /> File Upload (CSV, Excel .xlsx/.xls, JSON)
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                value={uploadName}
                onChange={(e) => setUploadName(e.target.value)}
                placeholder="Dataset name (optional)"
                className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white"
              />
              <input
                type="file"
                accept=".csv,.xlsx,.xls,.json"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-slate-800 file:text-sky-300 hover:file:bg-slate-700"
              />
            </div>
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-xs text-slate-400">
                <input type="checkbox" checked={sharedOrg} onChange={(e) => setSharedOrg(e.target.checked)} className="rounded" />
                Share within organization workspace
              </label>
              <button
                type="submit"
                disabled={!file || busy}
                className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-xs font-semibold text-white"
              >
                {busy ? "Processing..." : "Upload & Profile"}
              </button>
            </div>
          </form>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <div className="text-sm font-semibold text-white mb-3">Historical Datasets ({datasets.length})</div>
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {datasets.length === 0 ? (
                <p className="text-xs text-slate-500">No datasets uploaded yet. Upload a file or load the sample dataset above.</p>
              ) : (
                datasets.map((d) => (
                  <div
                    key={d.id}
                    onClick={() => onSelectDataset(d)}
                    className={`p-3 rounded-lg border cursor-pointer flex items-center justify-between transition ${
                      activeDataset?.id === d.id
                        ? "bg-sky-500/10 border-sky-500/50"
                        : "bg-slate-950/60 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div>
                      <div className="text-xs font-semibold text-white flex items-center gap-2">
                        {d.name}
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-300">v{d.version}</span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-sky-300 uppercase">{d.source_type}</span>
                      </div>
                      <div className="text-[11px] text-slate-400 mt-0.5">
                        {d.row_count.toLocaleString()} rows × {d.col_count} cols · Quality {d.profile?.quality_score ?? "—"}/100
                      </div>
                    </div>
                    {canWrite && (
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); handleDelete(d.id); }}
                        className="p-1.5 rounded text-slate-500 hover:text-rose-400 hover:bg-rose-500/10"
                        title="Delete dataset"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {showDbForm && canWrite && (
        <form onSubmit={handleDbImport} className="bg-slate-900 border border-sky-500/30 rounded-xl p-5 space-y-4">
          <div className="text-sm font-semibold text-white">External Database Connector (Read-Only Parameterized Import)</div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input value={dbForm.name} onChange={(e) => setDbForm({ ...dbForm, name: e.target.value })} placeholder="Dataset Name" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" required />
            <select
              value={dbForm.db_type}
              onChange={(e) => setDbForm({ ...dbForm, db_type: e.target.value, port: e.target.value === "postgresql" ? 5432 : 3306 })}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white"
            >
              <option value="postgresql">PostgreSQL</option>
              <option value="mysql">MySQL</option>
            </select>
            <input value={dbForm.host} onChange={(e) => setDbForm({ ...dbForm, host: e.target.value })} placeholder="Host" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" required />
            <input type="number" value={dbForm.port} onChange={(e) => setDbForm({ ...dbForm, port: Number(e.target.value) })} placeholder="Port" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" required />
            <input value={dbForm.database} onChange={(e) => setDbForm({ ...dbForm, database: e.target.value })} placeholder="Database Name" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" required />
            <input value={dbForm.username} onChange={(e) => setDbForm({ ...dbForm, username: e.target.value })} placeholder="Username" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" required />
            <input type="password" value={dbForm.password} onChange={(e) => setDbForm({ ...dbForm, password: e.target.value })} placeholder="Password" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
            <input value={dbForm.table_name} onChange={(e) => setDbForm({ ...dbForm, table_name: e.target.value })} placeholder="Table name (e.g. orders)" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white">
              Connect & Import
            </button>
          </div>
        </form>
      )}

      {activeDataset && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 lg:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-white">Data Quality Profile — {activeDataset.name}</h3>
                <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                  activeDataset.profile.quality_score >= 80
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-amber-500/15 text-amber-300"
                }`}>
                  Quality Score: {activeDataset.profile.quality_score}/100
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-[11px] text-slate-400">Rows</div>
                  <div className="text-lg font-bold text-white">{activeDataset.row_count.toLocaleString()}</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-[11px] text-slate-400">Columns</div>
                  <div className="text-lg font-bold text-white">{activeDataset.col_count}</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-[11px] text-slate-400">Missing %</div>
                  <div className="text-lg font-bold text-white">{activeDataset.profile.missing_pct}%</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-[11px] text-slate-400">Duplicates</div>
                  <div className="text-lg font-bold text-white">{activeDataset.profile.duplicate_rows}</div>
                </div>
              </div>

              <div className="overflow-x-auto max-h-64">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Column</th>
                      <th className="py-2 pr-3">Role</th>
                      <th className="py-2 pr-3">Type</th>
                      <th className="py-2 pr-3">Missing</th>
                      <th className="py-2 pr-3">Unique</th>
                      <th className="py-2">Summary</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {activeDataset.profile.columns.map((c) => (
                      <tr key={c.name}>
                        <td className="py-2 pr-3 font-medium text-white">{c.name}</td>
                        <td className="py-2 pr-3">
                          {c.inferred_role ? (
                            <span className="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 text-[10px]">{c.inferred_role}</span>
                          ) : "—"}
                        </td>
                        <td className="py-2 pr-3 text-slate-400">{c.dtype}</td>
                        <td className="py-2 pr-3 text-slate-300">{c.missing_count} ({c.missing_pct}%)</td>
                        <td className="py-2 pr-3 text-slate-300">{c.unique_count}</td>
                        <td className="py-2 text-slate-400">
                          {c.stats
                            ? `min ${c.stats.min}, med ${c.stats.median}, max ${c.stats.max}`
                            : c.date_range
                            ? `${c.date_range.min} → ${c.date_range.max}`
                            : c.top_values?.slice(0, 2).map((t) => t.value).join(", ") || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-white">Cleaning Recommendations</h3>
                  {canWrite && (
                    <button
                      onClick={handleAutoClean}
                      disabled={busy}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-[11px] font-semibold text-white flex items-center gap-1"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Auto-Clean (New Version)
                    </button>
                  )}
                </div>
                <div className="space-y-2 max-h-72 overflow-y-auto">
                  {activeDataset.cleaning_recommendations.length === 0 ? (
                    <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">
                      No data hygiene issues detected. Ready for BI & ML training.
                    </div>
                  ) : (
                    activeDataset.cleaning_recommendations.map((rec) => (
                      <div key={rec.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white">{rec.column}</span>
                          <span className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-semibold ${
                            rec.severity === "high" ? "bg-rose-500/20 text-rose-300" : "bg-amber-500/20 text-amber-300"
                          }`}>{rec.severity}</span>
                        </div>
                        <p className="text-slate-300">{rec.issue}</p>
                        <p className="text-slate-400">{rec.recommendation}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-semibold text-white">Semantic Column Mapping</h3>
              {canWrite && (
                <button onClick={handleSaveMapping} disabled={busy} className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white">
                  Save Mapping
                </button>
              )}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
              {CANONICAL_ROLES.map((role) => (
                <div key={role}>
                  <label className="block text-[11px] text-slate-400 mb-1">{role}</label>
                  <select
                    disabled={!canWrite}
                    value={mappingDraft[role] || ""}
                    onChange={(e) => setMappingDraft({ ...mappingDraft, [role]: e.target.value })}
                    className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-xs text-white"
                  >
                    <option value="">(unmapped)</option>
                    {activeDataset.columns.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </div>

          {preview && (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
                <Table className="w-4 h-4 text-sky-400" /> Data Preview (First {preview.rows.length} Rows)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      {preview.columns.map((col) => (
                        <th key={col} className="py-2 pr-4 whitespace-nowrap">{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/50">
                    {preview.rows.map((r, i) => (
                      <tr key={i}>
                        {preview.columns.map((col) => (
                          <td key={col} className="py-1.5 pr-4 whitespace-nowrap text-slate-300">
                            {String(r[col] ?? "")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
