import React, { useState } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { Play, AlertTriangle, Package } from "lucide-react";
import { api, fmtCurrency, fmtNum } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { BIOverview, Dataset, MLModelVersion, User } from "../types";

interface ProductIntelligenceViewProps {
  user: User;
  dataset: Dataset;
  bi: BIOverview;
  demandModel: MLModelVersion | undefined;
  onRefreshModels: () => Promise<void>;
}

export const ProductIntelligenceView: React.FC<ProductIntelligenceViewProps> = ({
  user, dataset, bi, demandModel, onRefreshModels,
}) => {
  const [training, setTraining] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const canWrite = user.role !== "viewer";

  const handleTrainDemand = async () => {
    setTraining(true);
    setErr(null);
    try {
      await api.post(`/api/ml/${dataset.id}/train/demand_forecast`, { horizon_months: 3 });
      await onRefreshModels();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Demand model training failed");
    } finally {
      setTraining(false);
    }
  };

  const forecasts = (demandModel?.predictions?.product_forecasts || []) as Array<any>;
  const atRisk = (demandModel?.predictions?.at_risk_unprofitable_products || []) as Array<any>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">Product Intelligence & Demand Forecasting</h2>
            <EpistemicBadge type="OBSERVED" />
            {demandModel && <EpistemicBadge type="PREDICTION" />}
          </div>
          <p className="text-sm text-slate-400">Historical SKU margin dynamics paired with XGBoost/Ridge next-quarter demand & profitability projections.</p>
        </div>

        {canWrite && (
          <button
            onClick={handleTrainDemand}
            disabled={training}
            className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5" /> {training ? "Training Demand Model..." : "Train Product Demand Forecaster"}
          </button>
        )}
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{err}</div>}

      {atRisk.length > 0 && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          <div className="text-xs">
            <div className="font-semibold text-rose-200">Next-Quarter Unprofitability Warning ({atRisk.length} products)</div>
            <p className="text-rose-300/90 mt-1">
              {atRisk.map((p) => `${p.product} (projected margin ${p.projected_margin_pct}%, projected profit ${fmtCurrency(p.projected_profit)})`).join(" · ")}
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Observed Product Revenue & Profit</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bi.product_performance.slice(0, 10)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="product" stroke="#94a3b8" fontSize={10} angle={-20} textAnchor="end" height={60} />
                <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} formatter={(v: number) => fmtCurrency(v)} />
                <Legend />
                <Bar dataKey="revenue" name="Revenue" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="profit" name="Profit" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-white">Projected Next-Quarter Units vs Historical Monthly Avg</h3>
            {demandModel?.evaluation && <span className="text-xs text-sky-300">RMSE: {demandModel.evaluation.rmse} units</span>}
          </div>
          {forecasts.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={forecasts.slice(0, 10)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="product" stroke="#94a3b8" fontSize={10} angle={-20} textAnchor="end" height={60} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} />
                  <Legend />
                  <Bar dataKey="predicted_next_horizon_units" name="Projected 3-Mo Units" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-72 flex flex-col items-center justify-center text-xs text-slate-500 gap-2">
              <Package className="w-7 h-7 text-slate-600" />
              Train the Product Demand Forecaster to view unit projections.
            </div>
          )}
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Product Performance & Profitability Risk Matrix</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Observed Rev</th>
                <th className="py-2 pr-3">Observed Profit</th>
                <th className="py-2 pr-3">Overall Margin</th>
                <th className="py-2 pr-3">Recent 90d Margin</th>
                <th className="py-2 pr-3">Margin Trend</th>
                {forecasts.length > 0 && (
                  <>
                    <th className="py-2 pr-3">Proj. 3M Units</th>
                    <th className="py-2 pr-3">Proj. Margin</th>
                  </>
                )}
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {bi.product_performance.map((p) => {
                const fcItem = forecasts.find((f) => f.product === p.product);
                const risky = fcItem ? fcItem.unprofitability_risk : p.unprofitability_risk;
                return (
                  <tr key={p.product}>
                    <td className="py-2 pr-3 font-medium text-white">{p.product}</td>
                    <td className="py-2 pr-3 text-slate-400">{p.category}</td>
                    <td className="py-2 pr-3 text-slate-300">{fmtCurrency(p.revenue)}</td>
                    <td className="py-2 pr-3 text-slate-300">{fmtCurrency(p.profit)}</td>
                    <td className="py-2 pr-3 text-slate-300">{p.margin_pct}%</td>
                    <td className="py-2 pr-3 text-slate-300">{p.recent_margin_pct}%</td>
                    <td className={`py-2 pr-3 font-semibold ${p.margin_trend_pts < 0 ? "text-rose-400" : "text-emerald-400"}`}>
                      {p.margin_trend_pts >= 0 ? "+" : ""}{p.margin_trend_pts} pts
                    </td>
                    {forecasts.length > 0 && (
                      <>
                        <td className="py-2 pr-3 text-sky-300">{fcItem ? fmtNum(fcItem.predicted_next_horizon_units) : "—"}</td>
                        <td className="py-2 pr-3 text-sky-300">{fcItem ? `${fcItem.projected_margin_pct}%` : "—"}</td>
                      </>
                    )}
                    <td className="py-2">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        risky ? "bg-rose-500/20 text-rose-300" : "bg-emerald-500/20 text-emerald-300"
                      }`}>
                        {risky ? "AT RISK" : "HEALTHY"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
