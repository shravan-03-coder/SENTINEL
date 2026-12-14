import React, { useState } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { ShieldAlert, Play } from "lucide-react";
import { api, fmtCurrency } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { BIOverview, Dataset, MLModelVersion, User } from "../types";

interface RiskMonitoringViewProps {
  user: User;
  dataset: Dataset;
  bi: BIOverview;
  anomalyModel: MLModelVersion | undefined;
  churnModel: MLModelVersion | undefined;
  demandModel: MLModelVersion | undefined;
  onRefreshModels: () => Promise<void>;
}

export const RiskMonitoringView: React.FC<RiskMonitoringViewProps> = ({
  user, dataset, bi, anomalyModel, churnModel, demandModel, onRefreshModels,
}) => {
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const canWrite = user.role !== "viewer";

  const handleRunAnomaly = async () => {
    setRunning(true);
    setErr(null);
    try {
      await api.post(`/api/ml/${dataset.id}/train/anomaly_detection`, {});
      await onRefreshModels();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Anomaly detection failed");
    } finally {
      setRunning(false);
    }
  };

  const ap = anomalyModel?.predictions;
  const txAnomalies = (ap?.transaction_anomalies || []) as Array<any>;
  const dailyAnomalies = (ap?.daily_anomalies || []) as Array<any>;

  const highChurnCount = churnModel?.predictions?.high_risk_count ?? 0;
  const revAtRisk = churnModel?.predictions?.expected_revenue_at_risk ?? 0;
  const riskyProducts = (demandModel?.predictions?.at_risk_unprofitable_products || bi.product_performance.filter((p) => p.unprofitability_risk)).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">Risk Monitoring & Anomaly Detection</h2>
            <EpistemicBadge type="OBSERVED" />
          </div>
          <p className="text-sm text-slate-400">Isolation Forest multivariate outlier detection, rolling Z-score revenue spikes/drops, and enterprise risk radar.</p>
        </div>
        {canWrite && (
          <button
            onClick={handleRunAnomaly}
            disabled={running}
            className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5" /> {running ? "Scanning..." : "Run Anomaly Detector"}
          </button>
        )}
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{err}</div>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Flagged Anomalous Transactions</div>
          <div className="text-2xl font-bold text-rose-400 mt-1">{ap ? ap.flagged_transaction_count : "—"}</div>
          <div className="text-[11px] text-slate-500 mt-1">Out of {ap ? ap.total_transactions_scanned.toLocaleString() : dataset.row_count.toLocaleString()} scanned</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Daily Revenue Outliers (|Z| &ge; 2.5)</div>
          <div className="text-2xl font-bold text-amber-300 mt-1">{ap ? ap.daily_anomaly_count : "—"}</div>
          <div className="text-[11px] text-slate-500 mt-1">Rolling 14-day Z-score detector</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Churn Exposure</div>
          <div className="text-2xl font-bold text-white mt-1">{fmtCurrency(revAtRisk)}</div>
          <div className="text-[11px] text-slate-500 mt-1">{highChurnCount} high-risk accounts</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Margin-Risk Products & Loss Tx</div>
          <div className="text-2xl font-bold text-white mt-1">{riskyProducts} SKUs / {bi.summary.loss_making_transactions} tx</div>
          <div className="text-[11px] text-slate-500 mt-1">Observed margin erosion alerts</div>
        </div>
      </div>

      {!anomalyModel ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-8 text-center space-y-3">
          <ShieldAlert className="w-8 h-8 text-rose-400 mx-auto" />
          <div className="text-sm font-semibold text-white">Run Anomaly Detection to Scan Transactions & Daily Revenue</div>
        </div>
      ) : (
        <>
          {dailyAnomalies.length > 0 && (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-white mb-4">Daily Revenue Anomaly Z-Scores (Spikes & Drops)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dailyAnomalies}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} />
                    <Bar dataKey="z_score" name="Z-Score">
                      {dailyAnomalies.map((d, idx) => (
                        <Cell key={idx} fill={d.direction === "spike" ? "#f59e0b" : "#f43f5e"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Top Multivariate Transaction Outliers</h3>
            <div className="overflow-x-auto max-h-80">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Tx ID</th>
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Product</th>
                    <th className="py-2 pr-3">Revenue</th>
                    <th className="py-2 pr-3">Score</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2">Diagnostic Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {txAnomalies.map((t) => (
                    <tr key={t.row_index}>
                      <td className="py-2 pr-3 font-medium text-white">{t.transaction_id}</td>
                      <td className="py-2 pr-3 text-slate-400">{t.date || "—"}</td>
                      <td className="py-2 pr-3 text-slate-300">{t.product || "—"}</td>
                      <td className="py-2 pr-3 font-semibold text-sky-300">{fmtCurrency(t.revenue)}</td>
                      <td className="py-2 pr-3 text-slate-300">{t.anomaly_score}</td>
                      <td className="py-2 pr-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                          t.severity === "critical" ? "bg-rose-500/20 text-rose-300" : "bg-amber-500/20 text-amber-300"
                        }`}>{t.severity}</span>
                      </td>
                      <td className="py-2 text-slate-300">{(t.reasons || []).join("; ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
