import React, { useState } from "react";
import {
  ComposedChart, Line, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend
} from "recharts";
import { Play, Activity } from "lucide-react";
import { api, fmtCurrency } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { Dataset, MLModelVersion, User } from "../types";

interface RevenueForecastViewProps {
  user: User;
  dataset: Dataset;
  model: MLModelVersion | undefined;
  onRefreshModels: () => Promise<void>;
}

export const RevenueForecastView: React.FC<RevenueForecastViewProps> = ({ user, dataset, model, onRefreshModels }) => {
  const [horizon, setHorizon] = useState(6);
  const [training, setTraining] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const canWrite = user.role !== "viewer";

  const handleTrain = async () => {
    setTraining(true);
    setErr(null);
    try {
      await api.post(`/api/ml/${dataset.id}/train/revenue_forecast`, { horizon_periods: horizon });
      await onRefreshModels();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Training failed");
    } finally {
      setTraining(false);
    }
  };

  const hist = (model?.predictions?.historical || []) as Array<{ period: string; actual: number; fitted: number; split: string }>;
  const fc = (model?.predictions?.forecast || []) as Array<{ period: string; predicted_revenue: number; ci_lower_95: number; ci_upper_95: number }>;

  const chartData = [
    ...hist.map((h) => ({
      period: h.period,
      actual: h.actual,
      fitted: h.fitted,
      forecast: null as number | null,
      ciRange: null as [number, number] | null,
    })),
    ...fc.map((f) => ({
      period: f.period,
      actual: null as number | null,
      fitted: null as number | null,
      forecast: f.predicted_revenue,
      ciRange: [f.ci_lower_95, f.ci_upper_95] as [number, number],
    })),
  ];

  const ev = model?.evaluation;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">Revenue Forecasting</h2>
            <EpistemicBadge type="PREDICTION" />
          </div>
          <p className="text-sm text-slate-400">Chronological time-series modeling with out-of-sample holdout validation and 95% confidence intervals.</p>
        </div>

        {canWrite && (
          <div className="flex items-center gap-3">
            <label className="text-xs text-slate-300 flex items-center gap-2">
              Horizon:
              <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="px-2 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white">
                <option value={3}>3 periods</option>
                <option value={6}>6 periods</option>
                <option value={12}>12 periods</option>
              </select>
            </label>
            <button
              onClick={handleTrain}
              disabled={training}
              className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-1.5"
            >
              <Play className="w-3.5 h-3.5" /> {training ? "Training..." : model ? "Retrain Forecaster" : "Train Forecaster"}
            </button>
          </div>
        )}
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{err}</div>}

      {!model ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-8 text-center space-y-3">
          <Activity className="w-8 h-8 text-sky-400 mx-auto" />
          <div className="text-sm font-semibold text-white">No Revenue Forecasting Model Trained Yet</div>
          <p className="text-xs text-slate-400">Click "Train Forecaster" to evaluate Holt-Winters and Ridge Seasonal Trend models chronologically.</p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Champion Algorithm</div>
              <div className="text-sm font-bold text-white mt-1">{model.algorithm}</div>
              <div className="text-[11px] text-slate-500 mt-1">Version v{model.version}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Projected Next {fc.length} Periods</div>
              <div className="text-xl font-bold text-sky-300 mt-1">{fmtCurrency(model.predictions.projected_total_next_horizon)}</div>
              <div className="text-[11px] text-slate-500 mt-1">Model prediction (not guaranteed)</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Out-of-Sample Test RMSE / MAE</div>
              <div className="text-lg font-bold text-white mt-1">{fmtCurrency(ev?.rmse)} / {fmtCurrency(ev?.mae)}</div>
              <div className="text-[11px] text-slate-500 mt-1">{ev?.split_strategy}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Test MAPE</div>
              <div className="text-xl font-bold text-emerald-300 mt-1">{ev?.mape ?? "—"}%</div>
              <div className="text-[11px] text-slate-500 mt-1">Walk-forward CV MAE: {fmtCurrency(ev?.cv_scores?.expanding_window_mae)}</div>
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-white mb-4">Historical Actuals vs Predicted Trajectory & 95% Confidence Band</h3>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} />
                  <Legend />
                  <Area dataKey="ciRange" name="95% Confidence Interval" fill="#38bdf8" fillOpacity={0.18} stroke="none" />
                  <Line type="monotone" dataKey="actual" name="Observed Actual" stroke="#10b981" strokeWidth={2.5} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="fitted" name="In-Sample Fit" stroke="#64748b" strokeDasharray="4 4" dot={false} />
                  <Line type="monotone" dataKey="forecast" name="Predicted Revenue" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 4 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-white mb-3">Forecast Horizon Table</h3>
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Period</th>
                    <th className="py-2">Predicted</th>
                    <th className="py-2">95% CI Lower</th>
                    <th className="py-2">95% CI Upper</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {fc.map((r) => (
                    <tr key={r.period}>
                      <td className="py-2 font-medium text-white">{r.period}</td>
                      <td className="py-2 text-sky-300 font-semibold">{fmtCurrency(r.predicted_revenue)}</td>
                      <td className="py-2 text-slate-400">{fmtCurrency(r.ci_lower_95)}</td>
                      <td className="py-2 text-slate-400">{fmtCurrency(r.ci_upper_95)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-white mb-3">Candidate Model Comparison (Holdout Set)</h3>
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Algorithm</th>
                    <th className="py-2">RMSE</th>
                    <th className="py-2">MAE</th>
                    <th className="py-2">MAPE %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(ev?.model_comparison || []).map((c) => (
                    <tr key={c.algorithm}>
                      <td className="py-2 font-medium text-white">{c.algorithm}</td>
                      <td className="py-2 text-slate-300">{fmtCurrency(c.metrics.rmse)}</td>
                      <td className="py-2 text-slate-300">{fmtCurrency(c.metrics.mae)}</td>
                      <td className="py-2 text-slate-300">{c.metrics.mape}%</td>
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
