import React, { useState } from "react";
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend
} from "recharts";
import { Plus, Trash2, TrendingUp, DollarSign, Users, ShoppingBag } from "lucide-react";
import { api, fmtCurrency, fmtNum } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { BIOverview, Dataset, User } from "../types";

interface ExecutiveOverviewProps {
  user: User;
  dataset: Dataset;
  bi: BIOverview;
  onRefreshBI: () => Promise<void>;
}

export const ExecutiveOverview: React.FC<ExecutiveOverviewProps> = ({ user, dataset, bi, onRefreshBI }) => {
  const [showKpiForm, setShowKpiForm] = useState(false);
  const [kpiName, setKpiName] = useState("");
  const [kpiFormula, setKpiFormula] = useState("sum(profit) / sum(revenue) * 100");
  const [kpiUnit, setKpiUnit] = useState("%");
  const [kpiTarget, setKpiTarget] = useState("25");
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const canWrite = user.role !== "viewer";
  const s = bi.summary;

  const handleAddKpi = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    try {
      await api.post(`/api/bi/${dataset.id}/kpis`, {
        name: kpiName,
        formula: kpiFormula,
        unit: kpiUnit,
        target_value: kpiTarget ? Number(kpiTarget) : null,
      });
      setKpiName("");
      setShowKpiForm(false);
      await onRefreshBI();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to save custom KPI");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteKpi = async (dbId: number) => {
    await api.del(`/api/bi/${dataset.id}/kpis/${dbId}`);
    await onRefreshBI();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold text-white">Executive Overview</h2>
            <EpistemicBadge type="OBSERVED" />
          </div>
          <p className="text-sm text-slate-400">Real-time historical performance computed directly from <span className="text-slate-200 font-medium">{dataset.name}</span>.</p>
        </div>
        {canWrite && (
          <button
            onClick={() => setShowKpiForm((v) => !v)}
            className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4" /> Configure Custom KPI
          </button>
        )}
      </div>

      {showKpiForm && canWrite && (
        <form onSubmit={handleAddKpi} className="bg-slate-900 border border-sky-500/40 rounded-xl p-5 space-y-3">
          <div className="text-sm font-semibold text-white">Create Custom KPI (Safe AST Formula Evaluator)</div>
          <p className="text-xs text-slate-400">
            Supported functions: <code>sum(col)</code>, <code>avg(col)</code>, <code>min(col)</code>, <code>max(col)</code>, <code>count(col)</code>, <code>nunique(col)</code> with <code>+ - * /</code>.
          </p>
          {err && <div className="text-xs text-rose-400">{err}</div>}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input required value={kpiName} onChange={(e) => setKpiName(e.target.value)} placeholder="KPI Name (e.g. Net Margin %)" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
            <input required value={kpiFormula} onChange={(e) => setKpiFormula(e.target.value)} placeholder="sum(profit) / sum(revenue) * 100" className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white md:col-span-2 font-mono" />
            <div className="flex gap-2">
              <input value={kpiUnit} onChange={(e) => setKpiUnit(e.target.value)} placeholder="Unit" className="w-20 px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
              <input value={kpiTarget} onChange={(e) => setKpiTarget(e.target.value)} placeholder="Target" type="number" step="any" className="flex-1 px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white" />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowKpiForm(false)} className="px-3 py-1.5 rounded-lg bg-slate-800 text-xs text-slate-300">Cancel</button>
            <button type="submit" disabled={saving} className="px-4 py-1.5 rounded-lg bg-sky-600 text-xs font-semibold text-white">Save KPI</button>
          </div>
        </form>
      )}

      {/* Top Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Revenue</span>
            <DollarSign className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">{fmtCurrency(s.total_revenue)}</div>
          <div className="text-xs text-slate-400 mt-1">MoM Growth: <span className={s.revenue_growth_mom_pct >= 0 ? "text-emerald-400" : "text-rose-400"}>{s.revenue_growth_mom_pct >= 0 ? "+" : ""}{s.revenue_growth_mom_pct}%</span></div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Profit & Margin</span>
            <TrendingUp className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">{fmtCurrency(s.total_profit)}</div>
          <div className="text-xs text-slate-400 mt-1">Net Margin: <span className="text-sky-300 font-semibold">{s.profit_margin_pct}%</span> · {s.loss_making_transactions} loss tx</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Orders & Average Order Value</span>
            <ShoppingBag className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">{fmtNum(s.total_orders)}</div>
          <div className="text-xs text-slate-400 mt-1">AOV: {fmtCurrency(s.avg_order_value)} · {fmtNum(s.total_units)} units</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Customers & Retention</span>
            <Users className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">{fmtNum(s.total_customers)}</div>
          <div className="text-xs text-slate-400 mt-1">
            Rev/Cust: {fmtCurrency(s.revenue_per_customer)}
            {bi.customer_analysis.retention_rate_pct !== null ? ` · Retention ${bi.customer_analysis.retention_rate_pct}%` : ""}
          </div>
        </div>
      </div>

      {/* KPI Monitoring Strip */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
        <div className="text-sm font-semibold text-white mb-3">KPI Monitor (Built-in & Custom Configured)</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {bi.kpis.map((k) => (
            <div key={k.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex flex-col justify-between">
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-medium text-slate-300">{k.name}</span>
                <div className="flex items-center gap-1">
                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                    k.status === "healthy" ? "bg-emerald-500/15 text-emerald-300" :
                    k.status === "critical" ? "bg-rose-500/15 text-rose-300" :
                    "bg-amber-500/15 text-amber-300"
                  }`}>{k.status}</span>
                  {k.is_custom && k.db_id && canWrite && (
                    <button onClick={() => handleDeleteKpi(k.db_id!)} className="text-slate-500 hover:text-rose-400">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
              <div className="text-lg font-bold text-white mt-2">
                {k.unit === "$" ? fmtCurrency(k.value) : `${fmtNum(k.value)}${k.unit}`}
              </div>
              {k.formula && <div className="text-[10px] text-slate-500 font-mono truncate mt-1">{k.formula}</div>}
            </div>
          ))}
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold text-white mb-4">Monthly Revenue & Profit Trajectory</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={bi.monthly_trends}>
                <defs>
                  <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="profGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} formatter={(v: number) => fmtCurrency(v)} />
                <Legend />
                <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#38bdf8" fill="url(#revGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="profit" name="Profit" stroke="#10b981" fill="url(#profGrad)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Regional Revenue & Profit</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bi.regional_performance} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" fontSize={11} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} />
                <YAxis dataKey="region" type="category" stroke="#94a3b8" fontSize={11} width={95} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: "12px" }} formatter={(v: number) => fmtCurrency(v)} />
                <Bar dataKey="revenue" name="Revenue" fill="#38bdf8" radius={[0, 4, 4, 0]} />
                <Bar dataKey="profit" name="Profit" fill="#10b981" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
