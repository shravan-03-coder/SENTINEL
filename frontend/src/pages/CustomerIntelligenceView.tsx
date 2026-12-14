import React, { useState } from "react";
import {
  BarChart, Bar, ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from "recharts";
import { Play, Users } from "lucide-react";
import { api, fmtCurrency } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { BIOverview, Dataset, MLModelVersion, User } from "../types";

interface CustomerIntelligenceViewProps {
  user: User;
  dataset: Dataset;
  bi: BIOverview;
  churnModel: MLModelVersion | undefined;
  segModel: MLModelVersion | undefined;
  onRefreshModels: () => Promise<void>;
}

const CLUSTER_COLORS = ["#38bdf8", "#10b981", "#f59e0b", "#f43f5e", "#a855f7", "#ec4899"];

export const CustomerIntelligenceView: React.FC<CustomerIntelligenceViewProps> = ({
  user, dataset, bi, churnModel, segModel, onRefreshModels,
}) => {
  const [busyTask, setBusyTask] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const canWrite = user.role !== "viewer";

  const handleTrain = async (task: "churn_prediction" | "customer_segmentation") => {
    setBusyTask(task);
    setErr(null);
    try {
      await api.post(`/api/ml/${dataset.id}/train/${task}`, {});
      await onRefreshModels();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Training failed");
    } finally {
      setBusyTask(null);
    }
  };

  const cp = churnModel?.predictions;
  const ce = churnModel?.evaluation;
  const sp = segModel?.predictions;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">Customer Intelligence</h2>
            <EpistemicBadge type="PREDICTION" />
          </div>
          <p className="text-sm text-slate-400">ML churn risk scoring, K-Means RFM segmentation, and quarterly cohort retention.</p>
        </div>
        {canWrite && (
          <div className="flex gap-2">
            <button
              onClick={() => handleTrain("churn_prediction")}
              disabled={busyTask !== null}
              className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
            >
              <Play className="w-3.5 h-3.5" /> {busyTask === "churn_prediction" ? "Training Churn..." : "Train Churn Model"}
            </button>
            <button
              onClick={() => handleTrain("customer_segmentation")}
              disabled={busyTask !== null}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
            >
              <Users className="w-3.5 h-3.5" /> {busyTask === "customer_segmentation" ? "Clustering..." : "Run K-Means Segments"}
            </button>
          </div>
        )}
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{err}</div>}

      {/* Churn Section */}
      {churnModel && cp ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Champion Churn Model</div>
              <div className="text-sm font-bold text-white mt-1">{churnModel.algorithm}</div>
              <div className="text-[11px] text-slate-500 mt-1">ROC-AUC: <span className="text-emerald-300 font-semibold">{ce?.roc_auc}</span> · F1: {ce?.f1_score}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">High-Risk Customers (&ge;65%)</div>
              <div className="text-2xl font-bold text-rose-400 mt-1">{cp.high_risk_count}</div>
              <div className="text-[11px] text-slate-500 mt-1">Out of {cp.total_customers_scored} scored</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Expected Revenue at Risk</div>
              <div className="text-2xl font-bold text-amber-300 mt-1">{fmtCurrency(cp.expected_revenue_at_risk)}</div>
              <div className="text-[11px] text-slate-500 mt-1">Probability-weighted spend</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Top 20% Customer Concentration</div>
              <div className="text-2xl font-bold text-white mt-1">{bi.customer_analysis.top_20_pct_revenue_share}%</div>
              <div className="text-[11px] text-slate-500 mt-1">Repeat rate: {bi.customer_analysis.repeat_customer_rate_pct}%</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-white mb-4">Churn Feature Importance</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cp.feature_importance} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                    <YAxis dataKey="feature" type="category" stroke="#94a3b8" fontSize={11} width={115} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} />
                    <Bar dataKey="importance" name="Relative Importance" fill="#f43f5e" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 lg:col-span-2">
              <h3 className="text-sm font-semibold text-white mb-3">Highest Churn Probability Customers</h3>
              <div className="overflow-x-auto max-h-72">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Customer ID</th>
                      <th className="py-2 pr-3">Churn Prob</th>
                      <th className="py-2 pr-3">Risk Tier</th>
                      <th className="py-2 pr-3">Total Spend</th>
                      <th className="py-2 pr-3">Orders</th>
                      <th className="py-2 pr-3">Support Tickets</th>
                      <th className="py-2">Tenure (mo)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {(cp.top_risk_customers || []).slice(0, 20).map((c: any) => (
                      <tr key={c.customer_id}>
                        <td className="py-2 pr-3 font-medium text-white">{c.customer_id}</td>
                        <td className="py-2 pr-3 font-semibold text-sky-300">{(c.churn_probability * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-3">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            c.risk_tier === "High" ? "bg-rose-500/20 text-rose-300" :
                            c.risk_tier === "Medium" ? "bg-amber-500/20 text-amber-300" :
                            "bg-emerald-500/20 text-emerald-300"
                          }`}>{c.risk_tier}</span>
                        </td>
                        <td className="py-2 pr-3 text-slate-300">{fmtCurrency(c.total_spend)}</td>
                        <td className="py-2 pr-3 text-slate-300">{c.total_orders}</td>
                        <td className="py-2 pr-3 text-slate-300">{c.support_tickets}</td>
                        <td className="py-2 text-slate-400">{c.tenure_months}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      ) : (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 text-xs text-slate-400">
          Train the Churn Model above to score customer attrition risk and inspect feature drivers.
        </div>
      )}

      {/* K-Means Segmentation */}
      {segModel && sp && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-white">K-Means Customer Segments (PCA Projection)</h3>
              <span className="text-xs text-emerald-300">Silhouette: {sp.silhouette_score}</span>
            </div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis type="number" dataKey="pca_x" name="PCA-1" stroke="#94a3b8" fontSize={11} />
                  <YAxis type="number" dataKey="pca_y" name="PCA-2" stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    cursor={{ strokeDasharray: "3 3" }}
                    contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }}
                    formatter={(_val: any, _name: any, props: any) => [
                      `${props?.payload?.customer_id} — ${props?.payload?.segment_name} (${fmtCurrency(props?.payload?.monetary)})`,
                      "Customer",
                    ]}
                  />
                  <Scatter data={sp.pca_points} name="Customers">
                    {(sp.pca_points || []).map((pt: any, i: number) => (
                      <Cell key={i} fill={CLUSTER_COLORS[pt.cluster_id % CLUSTER_COLORS.length]} />
                    ))}
                  </Scatter>
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Segment Comparison Profile</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-2">Segment</th>
                    <th className="py-2 pr-2">Accounts</th>
                    <th className="py-2 pr-2">Total Rev</th>
                    <th className="py-2 pr-2">Avg Spend</th>
                    <th className="py-2 pr-2">Freq</th>
                    <th className="py-2">Recency (d)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(sp.segments || []).map((seg: any) => (
                    <tr key={seg.cluster_id}>
                      <td className="py-2 pr-2 font-semibold text-white flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full inline-block" style={{ backgroundColor: CLUSTER_COLORS[seg.cluster_id % CLUSTER_COLORS.length] }} />
                        {seg.segment_name}
                      </td>
                      <td className="py-2 pr-2 text-slate-300">{seg.customer_count} ({seg.share_pct}%)</td>
                      <td className="py-2 pr-2 text-slate-300">{fmtCurrency(seg.total_revenue)}</td>
                      <td className="py-2 pr-2 text-slate-300">{fmtCurrency(seg.avg_monetary)}</td>
                      <td className="py-2 pr-2 text-slate-300">{seg.avg_frequency}</td>
                      <td className="py-2 text-slate-400">{seg.avg_recency_days}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Cohort Retention Matrix */}
      {bi.customer_analysis.cohorts.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 mb-3">
            <h3 className="text-sm font-semibold text-white">Quarterly Cohort Retention (%)</h3>
            <EpistemicBadge type="OBSERVED" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Cohort</th>
                  <th className="py-2 pr-3">Customers</th>
                  {["Q+0", "Q+1", "Q+2", "Q+3", "Q+4", "Q+5"].map((q) => (
                    <th key={q} className="py-2 pr-3">{q}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {bi.customer_analysis.cohorts.map((c) => (
                  <tr key={c.cohort}>
                    <td className="py-2 pr-3 font-semibold text-white">{c.cohort}</td>
                    <td className="py-2 pr-3 text-slate-300">{c.customers}</td>
                    {["Q+0", "Q+1", "Q+2", "Q+3", "Q+4", "Q+5"].map((q) => {
                      const val = c.retention[q];
                      return (
                        <td key={q} className="py-2 pr-3">
                          {val !== undefined ? (
                            <span
                              className="px-2 py-0.5 rounded text-[11px] font-medium"
                              style={{
                                backgroundColor: `rgba(56, 189, 248, ${Math.max(0.08, val / 100 * 0.45)})`,
                                color: "#e2e8f0",
                              }}
                            >
                              {val}%
                            </span>
                          ) : "—"}
                        </td>
                      );
                    })}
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
