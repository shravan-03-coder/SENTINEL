import React, { useEffect, useState } from "react";
import { Bot, Send, CheckCircle2, Layers } from "lucide-react";
import { api } from "../api";
import { EpistemicBadge } from "../components/Badge";
import { AdvisorResult, Dataset } from "../types";

interface AdvisorViewProps {
  dataset: Dataset;
}

const PRESET_QUESTIONS = [
  "Which products are likely to become unprofitable next quarter?",
  "Which customers have the highest churn probability?",
  "What should management investigate first?",
  "How sensitive is profit to a 10% price increase vs reducing churn?",
];

export const AdvisorView: React.FC<AdvisorViewProps> = ({ dataset }) => {
  const [question, setQuestion] = useState(PRESET_QUESTIONS[0]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<AdvisorResult | null>(null);
  const [history, setHistory] = useState<AdvisorResult[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<{ sessions: AdvisorResult[] }>(`/api/advisor/${dataset.id}/history`)
      .then((res) => {
        setHistory(res.sessions);
        if (res.sessions.length > 0 && !result) {
          setResult(res.sessions[0]);
        }
      })
      .catch(() => {});
  }, [dataset.id]);

  const handleAsk = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q) return;
    setQuestion(q);
    setLoading(true);
    setErr(null);
    try {
      const res = await api.post<AdvisorResult>(`/api/advisor/${dataset.id}/ask`, { question: q });
      setResult(res);
      setHistory((prev) => [res, ...prev.slice(0, 9)]);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Advisor workflow failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white flex items-center gap-2">
            <Bot className="w-6 h-6 text-sky-400" /> AI Business Advisor (LangGraph 6-Agent Workflow)
          </h2>
          <p className="text-sm text-slate-400">Multi-agent synthesis grounded strictly in verified BI metrics, trained ML outputs, and scenario simulations.</p>
        </div>
        {result && (
          <span className="px-3 py-1 rounded-full bg-slate-800 border border-slate-700 text-xs text-slate-300">
            Synthesis Mode: <strong className="text-sky-300">{result.llm_mode}</strong>
          </span>
        )}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap gap-2">
          {PRESET_QUESTIONS.map((pq) => (
            <button
              key={pq}
              type="button"
              onClick={() => handleAsk(pq)}
              disabled={loading}
              className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 hover:border-sky-500/50 text-xs text-slate-300 text-left transition"
            >
              {pq}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => { e.preventDefault(); handleAsk(); }}
          className="flex gap-3"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask an executive decision intelligence question..."
            className="flex-1 px-4 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-sky-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-semibold text-white flex items-center gap-2"
          >
            <Send className="w-4 h-4" /> {loading ? "Running Agents..." : "Ask Advisor"}
          </button>
        </form>
        {err && <div className="text-xs text-rose-400">{err}</div>}
      </div>

      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: 6-Agent Execution Trace */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Layers className="w-4 h-4 text-indigo-400" /> LangGraph Agent Pipeline
            </div>
            <div className="space-y-3">
              {result.agent_trace.map((step, i) => (
                <div key={i} className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-sky-300">{i + 1}. {step.agent}</span>
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  </div>
                  <p className="text-[11px] text-slate-300 leading-relaxed">{step.summary}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Right: Structured Decision Report */}
          <div className="lg:col-span-2 space-y-5">
            <div className="bg-slate-900 border border-sky-500/30 rounded-xl p-5 space-y-3">
              <div className="text-xs uppercase tracking-wider text-sky-400 font-semibold">Direct Executive Answer</div>
              <p className="text-sm text-white leading-relaxed font-medium">{result.report.direct_answer}</p>
              <p className="text-xs text-slate-400 leading-relaxed border-t border-slate-800 pt-3">{result.report.executive_summary}</p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-2">
                <EpistemicBadge type="OBSERVED" />
                <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-4">
                  {result.report.observed_facts.map((f, i) => <li key={i}>{f}</li>)}
                </ul>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-2">
                <EpistemicBadge type="PREDICTION" />
                <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-4">
                  {result.report.model_predictions.map((f, i) => <li key={i}>{f}</li>)}
                </ul>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-2">
                <EpistemicBadge type="HYPOTHETICAL" />
                <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-4">
                  {result.report.hypothetical_scenarios.map((f, i) => <li key={i}>{f}</li>)}
                </ul>
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white">Prioritized Recommendations</h3>
              <div className="space-y-3">
                {result.report.recommendations.map((rec, i) => (
                  <div key={i} className="p-4 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-xs font-bold">{rec.priority}</span>
                        <span className="text-sm font-semibold text-white">{rec.title}</span>
                      </div>
                      <EpistemicBadge
                        type={
                          rec.epistemic_basis === "OBSERVED"
                            ? "OBSERVED"
                            : rec.epistemic_basis === "MODEL_PREDICTION"
                            ? "PREDICTION"
                            : "HYPOTHETICAL"
                        }
                        label={rec.epistemic_basis}
                      />
                    </div>
                    <p className="text-xs text-slate-200"><strong>Action:</strong> {rec.action}</p>
                    <p className="text-xs text-slate-400"><strong>Evidence:</strong> {rec.evidence}</p>
                    <p className="text-xs text-emerald-300/90"><strong>Expected Impact:</strong> {rec.expected_impact}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {history.length > 1 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <div className="text-xs font-semibold text-white mb-2">Previous Advisor Sessions</div>
          <div className="flex flex-wrap gap-2">
            {history.slice(0, 6).map((h, i) => (
              <button
                key={h.id || i}
                onClick={() => setResult(h)}
                className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 hover:border-sky-500/40 text-xs text-slate-300"
              >
                {h.question.slice(0, 60)}{h.question.length > 60 ? "..." : ""}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
