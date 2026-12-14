import React, { useEffect, useState } from "react";
import { Award, Download, FileSpreadsheet, FileText, Play, ShieldCheck, CheckCircle2 } from "lucide-react";
import { api } from "../api";
import { Dataset, MLModelVersion, User } from "../types";

interface ModelsReportsViewProps {
  user: User;
  dataset: Dataset;
  onRefreshModels: () => Promise<void>;
}

interface ReportRecord {
  id: number;
  report_type: string;
  format: string;
  download_url: string;
  created_at: string;
}

export const ModelsReportsView: React.FC<ModelsReportsViewProps> = ({ user, dataset, onRefreshModels }) => {
  const [versions, setVersions] = useState<MLModelVersion[]>([]);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const canWrite = user.role !== "viewer";

  const loadAll = async () => {
    const [mRes, rRes] = await Promise.all([
      api.get<{ versions: MLModelVersion[] }>(`/api/ml/${dataset.id}/history`),
      api.get<{ reports: ReportRecord[] }>(`/api/reports/${dataset.id}/list`),
    ]);
    setVersions(mRes.versions);
    setReports(rRes.reports);
    if (user.role === "admin") {
      api.get<{ logs: any[] }>("/api/admin/audit-logs?limit=25").then((a) => setAuditLogs(a.logs)).catch(() => {});
    }
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, [dataset.id]);

  const handleTrainAll = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.post<{ trained: Record<string, unknown>; skipped_or_errors: Record<string, string> }>(`/api/ml/${dataset.id}/train-all`, {});
      await onRefreshModels();
      await loadAll();
      setMsg(`Trained ${Object.keys(res.trained).length} models successfully.`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Batch training failed");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateReport = async (report_type: string, format: "pdf" | "xlsx") => {
    setBusy(true);
    setMsg(null);
    try {
      const rec = await api.post<ReportRecord>(`/api/reports/${dataset.id}/generate`, { report_type, format });
      await loadAll();
      await api.downloadFile(rec.download_url, `sentinel_${report_type}_ds${dataset.id}.${format}`);
      setMsg(`Generated & downloaded ${report_type.toUpperCase()} (${format.toUpperCase()}) report.`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Report generation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Model Performance, Governance & Reports</h2>
          <p className="text-sm text-slate-400">Versioned ML model evaluations, data leakage audits, documented limitations, and Executive PDF/Excel exports.</p>
        </div>
        {canWrite && (
          <button
            onClick={handleTrainAll}
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5" /> {busy ? "Running Suite..." : "Train & Evaluate All 5 ML Models"}
          </button>
        )}
      </div>

      {msg && (
        <div className="p-3 rounded-xl bg-sky-500/10 border border-sky-500/30 text-xs text-sky-200 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {msg}
        </div>
      )}

      {/* Report Generator Cards */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-white">Executive & Analytical Report Export Center</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { key: "executive", label: "Executive Summary", desc: "KPIs, Revenue/Profit, Products, Regions" },
            { key: "forecast", label: "Forecast Report", desc: "Revenue Horizon, 95% CI & Product Demand" },
            { key: "customer_risk", label: "Customer Risk Report", desc: "Churn Probabilities & Anomaly Outliers" },
            { key: "scenario", label: "Scenario Comparison", desc: "Baseline vs What-If & Monte Carlo P10/P90" },
          ].map((item) => (
            <div key={item.key} className="p-4 rounded-lg bg-slate-950 border border-slate-800 flex flex-col justify-between space-y-3">
              <div>
                <div className="text-xs font-semibold text-white">{item.label}</div>
                <div className="text-[11px] text-slate-400 mt-1">{item.desc}</div>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => handleGenerateReport(item.key, "pdf")}
                  disabled={busy}
                  className="flex-1 py-1.5 rounded bg-rose-600/90 hover:bg-rose-500 text-[11px] font-semibold text-white flex items-center justify-center gap-1"
                >
                  <FileText className="w-3.5 h-3.5" /> PDF
                </button>
                <button
                  onClick={() => handleGenerateReport(item.key, "xlsx")}
                  disabled={busy}
                  className="flex-1 py-1.5 rounded bg-emerald-600/90 hover:bg-emerald-500 text-[11px] font-semibold text-white flex items-center justify-center gap-1"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5" /> Excel
                </button>
              </div>
            </div>
          ))}
        </div>

        {reports.length > 0 && (
          <div className="pt-2 border-t border-slate-800">
            <div className="text-xs font-semibold text-slate-300 mb-2">Generated Report Archive ({reports.length})</div>
            <div className="flex flex-wrap gap-2">
              {reports.slice(0, 8).map((r) => (
                <button
                  key={r.id}
                  onClick={() => api.downloadFile(r.download_url, `sentinel_${r.report_type}_${r.id}.${r.format}`)}
                  className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 hover:border-sky-500/40 text-xs text-slate-300 flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5 text-sky-400" />
                  {r.report_type} ({r.format.toUpperCase()})
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Model Versions & Evaluations */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Award className="w-4 h-4 text-sky-400" /> Trained Model Versions & Evaluation Metrics ({versions.length})
        </div>
        {versions.length === 0 ? (
          <p className="text-xs text-slate-400">No models trained yet for this dataset.</p>
        ) : (
          <div className="space-y-4">
            {versions.map((v) => {
              const ev = v.evaluation;
              return (
                <div key={v.id} className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-white">{v.model_name}</span>
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-[11px] text-sky-300">v{v.version}</span>
                      {v.is_active && <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[10px] font-semibold">ACTIVE</span>}
                    </div>
                    <span className="text-xs text-slate-400">{v.algorithm} · Train {v.training_rows} / Test {v.test_rows}</span>
                  </div>

                  {ev && (
                    <div className="flex flex-wrap gap-3 text-xs">
                      <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-300">Split: {ev.split_strategy}</span>
                      {ev.rmse !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-sky-300">RMSE: {ev.rmse}</span>}
                      {ev.mae !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-sky-300">MAE: {ev.mae}</span>}
                      {ev.mape !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-emerald-300">MAPE: {ev.mape}%</span>}
                      {ev.roc_auc !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-emerald-300">ROC-AUC: {ev.roc_auc}</span>}
                      {ev.precision !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-200">Precision: {ev.precision}</span>}
                      {ev.recall !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-200">Recall: {ev.recall}</span>}
                      {ev.f1_score !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-200">F1: {ev.f1_score}</span>}
                      {ev.silhouette_score !== null && <span className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-indigo-300">Silhouette: {ev.silhouette_score}</span>}
                    </div>
                  )}

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px]">
                    <div className="space-y-1">
                      <div className="font-semibold text-emerald-300 flex items-center gap-1"><ShieldCheck className="w-3.5 h-3.5" /> Leakage Prevention Checks</div>
                      {v.leakage_checks.map((lc, idx) => (
                        <div key={idx} className="text-slate-400">• [{lc.passed ? "PASS" : "FAIL"}] {lc.detail}</div>
                      ))}
                    </div>
                    <div className="space-y-1">
                      <div className="font-semibold text-amber-300">Documented Model Limitations</div>
                      {v.limitations.map((lim, idx) => (
                        <div key={idx} className="text-slate-400">• {lim}</div>
                      ))}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {user.role === "admin" && auditLogs.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-3">Security & Governance Audit Log (Admin)</h3>
          <div className="overflow-x-auto max-h-56">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">User ID</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Resource</th>
                  <th className="py-2">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-1.5 pr-3 text-slate-400">{l.created_at}</td>
                    <td className="py-1.5 pr-3 text-slate-300">{l.user_id ?? "—"}</td>
                    <td className="py-1.5 pr-3 font-medium text-sky-300">{l.action}</td>
                    <td className="py-1.5 pr-3 text-slate-300">{l.resource_type} #{l.resource_id}</td>
                    <td className="py-1.5 text-slate-400">{JSON.stringify(l.details)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
