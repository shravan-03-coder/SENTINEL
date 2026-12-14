import React, { useEffect, useState } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { Sliders, Play, AlertCircle } from "lucide-react";
import { api, fmtCurrency } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { Dataset, ScenarioResult } from "../types";

interface ScenarioSimulatorViewProps {
  dataset: Dataset;
}

export const ScenarioSimulatorView: React.FC<ScenarioSimulatorViewProps> = ({ dataset }) => {
  const [name, setName] = useState("Pricing & Retention Strategy");
  const [pricePct, setPricePct] = useState(10);
  const [mktPct, setMktPct] = useState(20);
  const [churnPts, setChurnPts] = useState(-5);
  const [deliveryPct, setDeliveryPct] = useState(0);
  const [priceElasticity, setPriceElasticity] = useState(-0.85);
  const [mktElasticity, setMktElasticity] = useState(0.22);
  const [mcRuns, setMcRuns] = useState(1000);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ScenarioResult | null>(null);
  const [history, setHistory] = useState<ScenarioResult[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<{ scenarios: ScenarioResult[] }>(`/api/simulator/${dataset.id}/history`)
      .then((res) => {
        setHistory(res.scenarios);
        if (res.scenarios.length > 0 && !result) {
          setResult(res.scenarios[0]);
        }
      })
      .catch(() => {});
  }, [dataset.id]);

  const handleRun = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setRunning(true);
    setErr(null);
    try {
      const res = await api.post<ScenarioResult>(`/api/simulator/${dataset.id}/run`, {
        name,
        price_change_pct: pricePct,
        marketing_change_pct: mktPct,
        churn_change_pts: churnPts,
        delivery_cost_change_pct: deliveryPct,
        price_elasticity: priceElasticity,
        marketing_elasticity: mktElasticity,
        monte_carlo_runs: mcRuns,
      });
      setResult(res);
      setHistory((prev) => [res, ...prev.slice(0, 14)]);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Simulation failed");
    } finally {
      setRunning(false);
    }
  };

  const applyPreset = (preset: { name: string; p: number; m: number; c: number; d: number }) => {
    setName(preset.name);
    setPricePct(preset.p);
    setMktPct(preset.m);
    setChurnPts(preset.c);
    setDeliveryPct(preset.d);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">What-If Business Simulator</h2>
            <EpistemicBadge type="HYPOTHETICAL" />
          </div>
          <p className="text-sm text-slate-400">Transparent elasticity equations, baseline comparison, sensitivity tornado, and Monte Carlo uncertainty bands.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => applyPreset({ name: "Price Increase +10%", p: 10, m: 0, c: 0, d: 0 })} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200">+10% Price</button>
          <button type="button" onClick={() => applyPreset({ name: "Marketing Boost +20%", p: 0, m: 20, c: 0, d: 0 })} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200">+20% Marketing</button>
          <button type="button" onClick={() => applyPreset({ name: "Churn Reduction -5 pts", p: 0, m: 0, c: -5, d: 0 })} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200">-5% Churn</button>
          <button type="button" onClick={() => applyPreset({ name: "Delivery Shock +25%", p: 0, m: 0, c: 0, d: 25 })} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200">+25% Delivery Cost</button>
        </div>
      </div>

      <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-center gap-2">
        <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
        <span>
          <strong>Transparency Notice:</strong> Baseline values are <strong>observed</strong> from historical data; simulated impacts and Monte Carlo intervals are <strong>hypothetical projections</strong> conditioned on your elasticity parameters and are not guaranteed outcomes.
        </span>
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form onSubmit={handleRun} className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Sliders className="w-4 h-4 text-amber-400" /> Scenario Configuration
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Scenario Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} required className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-300">Price Change (%)</span>
              <span className="font-semibold text-sky-300">{pricePct > 0 ? "+" : ""}{pricePct}%</span>
            </div>
            <input type="range" min={-30} max={50} step={1} value={pricePct} onChange={(e) => setPricePct(Number(e.target.value))} className="w-full accent-sky-500" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-300">Marketing Spend Change (%)</span>
              <span className="font-semibold text-sky-300">{mktPct > 0 ? "+" : ""}{mktPct}%</span>
            </div>
            <input type="range" min={-50} max={100} step={5} value={mktPct} onChange={(e) => setMktPct(Number(e.target.value))} className="w-full accent-sky-500" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-300">Customer Churn Change (percentage pts)</span>
              <span className="font-semibold text-emerald-300">{churnPts > 0 ? "+" : ""}{churnPts} pts</span>
            </div>
            <input type="range" min={-20} max={20} step={1} value={churnPts} onChange={(e) => setChurnPts(Number(e.target.value))} className="w-full accent-emerald-500" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-300">Delivery Cost Change (%)</span>
              <span className="font-semibold text-amber-300">{deliveryPct > 0 ? "+" : ""}{deliveryPct}%</span>
            </div>
            <input type="range" min={-30} max={80} step={5} value={deliveryPct} onChange={(e) => setDeliveryPct(Number(e.target.value))} className="w-full accent-amber-500" />
          </div>

          <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-800">
            <div>
              <label className="block text-[10px] text-slate-400 mb-1">Price Elasticity</label>
              <input type="number" step="0.05" min={-3} max={0} value={priceElasticity} onChange={(e) => setPriceElasticity(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-xs text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-slate-400 mb-1">Mkt Elasticity</label>
              <input type="number" step="0.02" min={0} max={1} value={mktElasticity} onChange={(e) => setMktElasticity(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-xs text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-slate-400 mb-1">MC Trials</label>
              <input type="number" step={200} min={200} max={5000} value={mcRuns} onChange={(e) => setMcRuns(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-xs text-white" />
            </div>
          </div>

          <button
            type="submit"
            disabled={running}
            className="w-full py-2.5 rounded-lg bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center justify-center gap-2"
          >
            <Play className="w-3.5 h-3.5" /> {running ? "Running Monte Carlo..." : "Run Scenario Simulation"}
          </button>
        </form>

        <div className="lg:col-span-2 space-y-6">
          {result ? (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs text-slate-400">Baseline Profit</span>
                    <EpistemicBadge type="OBSERVED" label="OBSERVED" />
                  </div>
                  <div className="text-xl font-bold text-white">{fmtCurrency(result.baseline.profit)}</div>
                  <div className="text-[11px] text-slate-400 mt-1">Rev {fmtCurrency(result.baseline.revenue)} · Margin {result.baseline.margin_pct}%</div>
                </div>
                <div className="bg-slate-900 border border-amber-500/30 rounded-xl p-4">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs text-slate-400">Simulated Profit</span>
                    <EpistemicBadge type="HYPOTHETICAL" label="HYPOTHETICAL" />
                  </div>
                  <div className="text-xl font-bold text-amber-300">{fmtCurrency(result.scenario.profit)}</div>
                  <div className={`text-[11px] font-semibold mt-1 ${result.scenario.profit_delta >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                    Delta: {result.scenario.profit_delta >= 0 ? "+" : ""}{fmtCurrency(result.scenario.profit_delta)} ({result.scenario.profit_delta_pct >= 0 ? "+" : ""}{result.scenario.profit_delta_pct}%)
                  </div>
                </div>
                <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
                  <div className="text-xs text-slate-400 mb-1">Monte Carlo ({result.monte_carlo.iterations} trials)</div>
                  <div className="text-xl font-bold text-sky-300">{result.monte_carlo.prob_profit_improves_pct}%</div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    P10 {fmtCurrency(result.monte_carlo.profit_p10)} · P90 {fmtCurrency(result.monte_carlo.profit_p90)}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
                  <h3 className="text-sm font-semibold text-white mb-3">Monte Carlo Profit Distribution</h3>
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.monte_carlo.histogram}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="bin_label" stroke="#94a3b8" fontSize={10} />
                        <YAxis stroke="#94a3b8" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} />
                        <Bar dataKey="count" name="Simulations" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
                  <h3 className="text-sm font-semibold text-white mb-3">Profit Sensitivity Tornado</h3>
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.sensitivity} layout="vertical">
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis type="number" stroke="#94a3b8" fontSize={10} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} />
                        <YAxis dataKey="lever" type="category" stroke="#94a3b8" fontSize={10} width={110} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} formatter={(v: number) => fmtCurrency(v)} />
                        <Legend />
                        <Bar dataKey="downside_profit_delta" name="Downside" fill="#f43f5e" />
                        <Bar dataKey="upside_profit_delta" name="Upside" fill="#10b981" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 text-[11px] text-slate-400 space-y-1">
                <div className="font-semibold text-slate-200">Transparent Model Equations</div>
                <div>• {result.model_equations.demand_price_response}</div>
                <div>• {result.model_equations.demand_marketing_response}</div>
                <div>• {result.model_equations.retention_response}</div>
              </div>
            </>
          ) : (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-xs text-slate-400">
              Adjust levers on the left and click "Run Scenario Simulation" to compare against the observed baseline.
            </div>
          )}

          {history.length > 0 && (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs font-semibold text-white mb-2">Recent Saved Scenarios</div>
              <div className="flex flex-wrap gap-2">
                {history.slice(0, 6).map((h, i) => (
                  <button
                    key={h.id || i}
                    onClick={() => setResult(h)}
                    className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 hover:border-amber-500/40 text-xs text-slate-300"
                  >
                    {h.name} ({h.scenario.profit_delta >= 0 ? "+" : ""}{fmtCurrency(h.scenario.profit_delta)})
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
