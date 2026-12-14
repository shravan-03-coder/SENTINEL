import React, { useEffect, useState } from "react";
import {
  LayoutDashboard, TrendingUp, Users, Package, ShieldAlert,
  Sliders, Bot, Award, Database, LogOut, ShieldCheck, ChevronDown
} from "lucide-react";
import { api, getToken, setToken } from "./api";
import { AuthPage } from "./pages/AuthPage";
import { IngestionView } from "./pages/IngestionView";
import { ExecutiveOverview } from "./pages/ExecutiveOverview";
import { RevenueForecastView } from "./pages/RevenueForecastView";
import { CustomerIntelligenceView } from "./pages/CustomerIntelligenceView";
import { ProductIntelligenceView } from "./pages/ProductIntelligenceView";
import { RiskMonitoringView } from "./pages/RiskMonitoringView";
import { ScenarioSimulatorView } from "./pages/ScenarioSimulatorView";
import { AdvisorView } from "./pages/AdvisorView";
import { ModelsReportsView } from "./pages/ModelsReportsView";
import { BIOverview, Dataset, MLModelVersion, User } from "./types";

type TabId =
  | "ingestion"
  | "overview"
  | "revenue_forecast"
  | "customers"
  | "products"
  | "risk"
  | "simulator"
  | "advisor"
  | "models_reports";

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "ingestion", label: "Data Ingestion", icon: Database },
  { id: "overview", label: "Executive Overview", icon: LayoutDashboard },
  { id: "revenue_forecast", label: "Revenue Forecast", icon: TrendingUp },
  { id: "customers", label: "Customer Intelligence", icon: Users },
  { id: "products", label: "Product Intelligence", icon: Package },
  { id: "risk", label: "Risk Monitoring", icon: ShieldAlert },
  { id: "simulator", label: "What-If Simulator", icon: Sliders },
  { id: "advisor", label: "AI Business Advisor", icon: Bot },
  { id: "models_reports", label: "Models & Reports", icon: Award },
];

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [tab, setTab] = useState<TabId>("overview");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [activeDataset, setActiveDataset] = useState<Dataset | null>(null);
  const [bi, setBi] = useState<BIOverview | null>(null);
  const [models, setModels] = useState<Record<string, MLModelVersion>>({});
  const [loadingData, setLoadingData] = useState(false);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api
      .get<User>("/api/auth/me")
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setAuthChecked(true));
  }, []);

  const refreshDatasets = async (selectId?: number) => {
    const res = await api.get<{ datasets: Dataset[] }>("/api/datasets");
    setDatasets(res.datasets);
    if (selectId) {
      const found = res.datasets.find((d) => d.id === selectId) || res.datasets[0] || null;
      setActiveDataset(found);
    } else if (!activeDataset || !res.datasets.some((d) => d.id === activeDataset.id)) {
      setActiveDataset(res.datasets[0] || null);
    } else {
      const updated = res.datasets.find((d) => d.id === activeDataset.id) || null;
      setActiveDataset(updated);
    }
  };

  const refreshBI = async (dsId?: number) => {
    const id = dsId ?? activeDataset?.id;
    if (!id) {
      setBi(null);
      return;
    }
    const overview = await api.get<BIOverview>(`/api/bi/${id}/overview`);
    setBi(overview);
  };

  const refreshModels = async (dsId?: number) => {
    const id = dsId ?? activeDataset?.id;
    if (!id) {
      setModels({});
      return;
    }
    const res = await api.get<{ active_models: Record<string, MLModelVersion> }>(`/api/ml/${id}/models`);
    setModels(res.active_models);
  };

  useEffect(() => {
    if (user) {
      refreshDatasets().then(() => {}).catch(() => {});
    }
  }, [user]);

  useEffect(() => {
    if (!user || !activeDataset) {
      setBi(null);
      setModels({});
      return;
    }
    setLoadingData(true);
    Promise.all([refreshBI(activeDataset.id), refreshModels(activeDataset.id)])
      .catch(() => {})
      .finally(() => setLoadingData(false));
  }, [activeDataset?.id, user]);

  useEffect(() => {
    if (user && datasets.length === 0 && authChecked) {
      setTab("ingestion");
    }
  }, [datasets.length, user, authChecked]);

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
        Initializing SENTINEL...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={(u) => setUser(u)} />;
  }

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setDatasets([]);
    setActiveDataset(null);
    setBi(null);
    setModels({});
  };

  const needsDataset = tab !== "ingestion" && !activeDataset;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col lg:flex-row">
      {/* Sidebar */}
      <aside className="w-full lg:w-64 bg-slate-900 border-b lg:border-b-0 lg:border-r border-slate-800 flex flex-col shrink-0">
        <div className="p-5 border-b border-slate-800 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-sky-500/20 border border-sky-400/30 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-sky-400" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wide text-white">SENTINEL</div>
            <div className="text-[10px] text-slate-400 uppercase tracking-wider">Decision Intelligence</div>
          </div>
        </div>

        {/* Active Dataset Selector */}
        <div className="p-4 border-b border-slate-800">
          <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1.5">Active Dataset</label>
          <div className="relative">
            <select
              value={activeDataset?.id || ""}
              onChange={(e) => {
                const found = datasets.find((d) => d.id === Number(e.target.value)) || null;
                setActiveDataset(found);
              }}
              className="w-full appearance-none px-3 py-2 pr-8 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white focus:outline-none focus:border-sky-500"
            >
              {datasets.length === 0 ? (
                <option value="">No datasets available</option>
              ) : (
                datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} (v{d.version})
                  </option>
                ))
              )}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2.5 top-2.5 pointer-events-none" />
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-3 space-y-1 overflow-x-auto lg:overflow-y-auto flex lg:flex-col">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                  active
                    ? "bg-sky-600/20 text-sky-300 border border-sky-500/30"
                    : "text-slate-400 hover:text-white hover:bg-slate-800/60"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* User footer */}
        <div className="p-4 border-t border-slate-800 flex items-center justify-between">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-white truncate">{user.full_name}</div>
            <div className="text-[11px] text-slate-400 capitalize">{user.role}</div>
          </div>
          <button
            onClick={handleLogout}
            className="p-2 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10"
            title="Sign Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-6 lg:p-8 overflow-y-auto max-w-[1600px]">
        {needsDataset ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center space-y-4 max-w-lg mx-auto mt-12">
            <Database className="w-10 h-10 text-sky-400 mx-auto" />
            <h2 className="text-lg font-bold text-white">No Historical Dataset Connected</h2>
            <p className="text-xs text-slate-400">
              Upload your CSV, Excel, or JSON business data, connect a database, or load the 24-month Enterprise Sample dataset to activate BI, ML forecasting, simulations, and AI advisory.
            </p>
            <button
              onClick={() => setTab("ingestion")}
              className="px-5 py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white"
            >
              Go to Data Ingestion
            </button>
          </div>
        ) : loadingData && tab !== "ingestion" ? (
          <div className="p-12 text-center text-sm text-slate-400">Computing live analytics for {activeDataset?.name}...</div>
        ) : (
          <>
            {tab === "ingestion" && (
              <IngestionView
                user={user}
                datasets={datasets}
                activeDataset={activeDataset}
                onSelectDataset={(d) => setActiveDataset(d)}
                onRefreshDatasets={refreshDatasets}
              />
            )}
            {tab === "overview" && activeDataset && bi && (
              <ExecutiveOverview user={user} dataset={activeDataset} bi={bi} onRefreshBI={() => refreshBI()} />
            )}
            {tab === "revenue_forecast" && activeDataset && (
              <RevenueForecastView
                user={user}
                dataset={activeDataset}
                model={models.revenue_forecast}
                onRefreshModels={() => refreshModels()}
              />
            )}
            {tab === "customers" && activeDataset && bi && (
              <CustomerIntelligenceView
                user={user}
                dataset={activeDataset}
                bi={bi}
                churnModel={models.churn_prediction}
                segModel={models.customer_segmentation}
                onRefreshModels={() => refreshModels()}
              />
            )}
            {tab === "products" && activeDataset && bi && (
              <ProductIntelligenceView
                user={user}
                dataset={activeDataset}
                bi={bi}
                demandModel={models.demand_forecast}
                onRefreshModels={() => refreshModels()}
              />
            )}
            {tab === "risk" && activeDataset && bi && (
              <RiskMonitoringView
                user={user}
                dataset={activeDataset}
                bi={bi}
                anomalyModel={models.anomaly_detection}
                churnModel={models.churn_prediction}
                demandModel={models.demand_forecast}
                onRefreshModels={() => refreshModels()}
              />
            )}
            {tab === "simulator" && activeDataset && (
              <ScenarioSimulatorView dataset={activeDataset} />
            )}
            {tab === "advisor" && activeDataset && (
              <AdvisorView dataset={activeDataset} />
            )}
            {tab === "models_reports" && activeDataset && (
              <ModelsReportsView
                user={user}
                dataset={activeDataset}
                onRefreshModels={() => refreshModels()}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
