"""LangGraph 6-Agent AI Business Advisor Workflow grounded in real BI/ML/Simulator outputs."""
from typing import Any, Dict, List, Optional, TypedDict
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.bi.service import compute_bi_overview
from backend.app.core.config import settings
from backend.app.core.logging_config import logger
from backend.app.db.models import CustomKPI, Dataset
from backend.app.ml.registry import get_active_models_map, train_and_register_model
from backend.app.simulator.service import run_what_if_simulation


class AdvisorRecommendationItem(BaseModel):
    priority: str = Field(description="P1, P2, or P3")
    title: str
    action: str
    evidence: str
    expected_impact: str
    epistemic_basis: str = Field(description="OBSERVED, MODEL_PREDICTION, or HYPOTHETICAL_SCENARIO")


class AdvisorStructuredReport(BaseModel):
    executive_summary: str
    direct_answer: str
    observed_facts: List[str]
    model_predictions: List[str]
    hypothetical_scenarios: List[str]
    recommendations: List[AdvisorRecommendationItem]
    limitations_and_caveats: List[str]


class AdvisorState(TypedDict, total=False):
    question: str
    bi_data: Dict[str, Any]
    models: Dict[str, Any]
    analyst_notes: Dict[str, Any]
    forecast_notes: Dict[str, Any]
    risk_notes: Dict[str, Any]
    scenario_notes: Dict[str, Any]
    recommendations: List[Dict[str, Any]]
    final_report: Dict[str, Any]
    agent_trace: List[Dict[str, Any]]
    llm_mode: str


def run_advisor_workflow(
    db: Session,
    dataset: Dataset,
    owner_id: int,
    question: str,
) -> Dict[str, Any]:
    """Execute the 6-agent LangGraph StateGraph over actual dataset analytics."""
    custom_kpis = db.query(CustomKPI).filter(CustomKPI.dataset_id == dataset.id).all()
    bi_data = compute_bi_overview(dataset, custom_kpis=custom_kpis)
    models = get_active_models_map(db, dataset.id)

    # Ensure core models exist so advisor never fabricates missing predictions
    for task in ("revenue_forecast", "churn_prediction", "demand_forecast", "anomaly_detection"):
        if task not in models:
            try:
                models[task] = train_and_register_model(db, dataset, owner_id, task)
            except Exception as exc:
                logger.info(f"Advisor skipped auto-training {task}: {exc}")

    # Node A: Business Analyst Agent
    def business_analyst_node(state: AdvisorState) -> AdvisorState:
        bi = state["bi_data"]
        s = bi["summary"]
        products = bi.get("product_performance", [])
        regions = bi.get("regional_performance", [])
        low_margin_prods = [p for p in products if p["margin_pct"] < 12.0 or p["margin_trend_pts"] < -3.0]
        top_prods = products[:3]
        top_reg = regions[0] if regions else None

        notes = {
            "total_revenue": s["total_revenue"],
            "total_profit": s["total_profit"],
            "profit_margin_pct": s["profit_margin_pct"],
            "revenue_growth_mom_pct": s["revenue_growth_mom_pct"],
            "loss_making_transactions": s["loss_making_transactions"],
            "top_products": [f"{p['product']} (${p['revenue']:,.0f}, {p['margin_pct']}% margin)" for p in top_prods],
            "margin_eroding_products": [
                {
                    "product": p["product"],
                    "margin_pct": p["margin_pct"],
                    "recent_margin_pct": p["recent_margin_pct"],
                    "margin_trend_pts": p["margin_trend_pts"],
                }
                for p in low_margin_prods
            ],
            "top_region": f"{top_reg['region']} (${top_reg['revenue']:,.0f}, {top_reg['revenue_share_pct']}% share)" if top_reg else "N/A",
        }
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Business Analyst Agent",
            "status": "completed",
            "summary": (
                f"Analyzed ${s['total_revenue']:,.2f} observed revenue, ${s['total_profit']:,.2f} profit "
                f"({s['profit_margin_pct']}% margin), and flagged {len(low_margin_prods)} margin-pressured products."
            ),
            "outputs": notes,
        })
        return {"analyst_notes": notes, "agent_trace": trace}

    # Node B: Forecasting Agent
    def forecasting_agent_node(state: AdvisorState) -> AdvisorState:
        m = state["models"]
        rev_m = m.get("revenue_forecast")
        dem_m = m.get("demand_forecast")

        rev_summary = {}
        if rev_m and rev_m.get("predictions"):
            preds = rev_m["predictions"]
            ev = rev_m.get("evaluation") or {}
            rev_summary = {
                "algorithm": rev_m["algorithm"],
                "projected_total_next_horizon": preds.get("projected_total_next_horizon"),
                "horizon_periods": len(preds.get("forecast", [])),
                "frequency": preds.get("frequency"),
                "rmse": ev.get("rmse"),
                "mape": ev.get("mape"),
                "next_period": preds["forecast"][0] if preds.get("forecast") else None,
            }

        dem_summary = {}
        if dem_m and dem_m.get("predictions"):
            dp = dem_m["predictions"]
            ev = dem_m.get("evaluation") or {}
            dem_summary = {
                "algorithm": dem_m["algorithm"],
                "rmse": ev.get("rmse"),
                "at_risk_unprofitable": dp.get("at_risk_unprofitable_products", []),
                "top_demand_products": dp.get("product_forecasts", [])[:3],
            }

        notes = {"revenue_forecast": rev_summary, "demand_forecast": dem_summary}
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Forecasting Agent",
            "status": "completed",
            "summary": (
                f"Reviewed {rev_summary.get('algorithm', 'N/A')} revenue forecast "
                f"(next-horizon total: ${rev_summary.get('projected_total_next_horizon', 0):,.2f}) "
                f"and identified {len(dem_summary.get('at_risk_unprofitable', []))} products at unprofitability risk next quarter."
            ),
            "outputs": notes,
        })
        return {"forecast_notes": notes, "agent_trace": trace}

    # Node C: Risk Detection Agent
    def risk_detection_node(state: AdvisorState) -> AdvisorState:
        m = state["models"]
        churn_m = m.get("churn_prediction")
        anom_m = m.get("anomaly_detection")

        churn_notes = {}
        if churn_m and churn_m.get("predictions"):
            cp = churn_m["predictions"]
            ev = churn_m.get("evaluation") or {}
            churn_notes = {
                "algorithm": churn_m["algorithm"],
                "roc_auc": ev.get("roc_auc"),
                "high_risk_count": cp.get("high_risk_count"),
                "expected_revenue_at_risk": cp.get("expected_revenue_at_risk"),
                "top_risk_customers": cp.get("top_risk_customers", [])[:5],
                "top_drivers": cp.get("feature_importance", [])[:3],
            }

        anom_notes = {}
        if anom_m and anom_m.get("predictions"):
            ap = anom_m["predictions"]
            anom_notes = {
                "flagged_transaction_count": ap.get("flagged_transaction_count"),
                "daily_anomaly_count": ap.get("daily_anomaly_count"),
                "top_tx_anomalies": ap.get("transaction_anomalies", [])[:3],
                "top_daily_anomalies": ap.get("daily_anomalies", [])[:3],
            }

        notes = {"churn_risk": churn_notes, "anomalies": anom_notes}
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Risk Detection Agent",
            "status": "completed",
            "summary": (
                f"Flagged {churn_notes.get('high_risk_count', 0)} high-churn customers "
                f"(${churn_notes.get('expected_revenue_at_risk', 0):,.2f} expected revenue at risk) "
                f"and {anom_notes.get('flagged_transaction_count', 0)} anomalous transactions."
            ),
            "outputs": notes,
        })
        return {"risk_notes": notes, "agent_trace": trace}

    # Node D: Scenario Simulation Agent
    def scenario_simulation_node(state: AdvisorState) -> AdvisorState:
        q_lower = state["question"].lower()
        # Choose targeted stress/opportunity scenario relevant to question
        if "price" in q_lower:
            sim = run_what_if_simulation(dataset, "Advisor Price Sensitivity (+5%)", price_change_pct=5.0, churn_change_pts=0.0, monte_carlo_runs=500)
        elif "deliver" in q_lower or "cost" in q_lower or "shipping" in q_lower:
            sim = run_what_if_simulation(dataset, "Advisor Cost Stress (+15% Delivery)", delivery_cost_change_pct=15.0, monte_carlo_runs=500)
        else:
            # Retention + modest pricing optimization
            sim = run_what_if_simulation(
                dataset,
                "Advisor Mitigation (-5pt Churn, +3% Price)",
                price_change_pct=3.0,
                churn_change_pts=-5.0,
                monte_carlo_runs=500,
            )

        notes = {
            "scenario_name": sim["name"],
            "baseline_profit": sim["baseline"]["profit"],
            "hypothetical_profit": sim["scenario"]["profit"],
            "profit_delta": sim["scenario"]["profit_delta"],
            "prob_profit_improves_pct": sim["monte_carlo"]["prob_profit_improves_pct"],
            "top_sensitivity_lever": sim["sensitivity"][0]["lever"] if sim["sensitivity"] else "N/A",
        }
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Scenario Simulation Agent",
            "status": "completed",
            "summary": (
                f"Ran hypothetical simulation '{sim['name']}': projected profit delta "
                f"${sim['scenario']['profit_delta']:+,.2f} "
                f"({sim['monte_carlo']['prob_profit_improves_pct']}% Monte Carlo probability of improvement)."
            ),
            "outputs": notes,
        })
        return {"scenario_notes": notes, "agent_trace": trace}

    # Node E: Recommendation Agent
    def recommendation_agent_node(state: AdvisorState) -> AdvisorState:
        an = state["analyst_notes"]
        fn = state["forecast_notes"]
        rn = state["risk_notes"]
        sn = state["scenario_notes"]

        recs: List[Dict[str, Any]] = []

        at_risk_prods = fn.get("demand_forecast", {}).get("at_risk_unprofitable", [])
        if at_risk_prods:
            prod_names = ", ".join(
                f"{p['product']} (proj. margin {p['projected_margin_pct']}%, recent {p['recent_margin_pct']}%)"
                for p in at_risk_prods[:3]
            )
            recs.append({
                "priority": "P1",
                "title": "Re-price or Renegotiate Costs on Margin-Eroding Products",
                "action": f"Audit unit costs, discounting, and shipping fees for: {prod_names}.",
                "evidence": f"Demand & margin forecast flags {len(at_risk_prods)} product(s) trending unprofitable next quarter.",
                "expected_impact": "Protects gross margin by halting negative-margin unit expansion.",
                "epistemic_basis": "MODEL_PREDICTION",
            })

        churn_info = rn.get("churn_risk", {})
        if churn_info.get("high_risk_count", 0) > 0:
            top_c = churn_info.get("top_risk_customers", [])[:3]
            top_c_str = ", ".join(f"{c['customer_id']} ({round(c['churn_probability']*100, 1)}%)" for c in top_c)
            recs.append({
                "priority": "P1",
                "title": "Launch Targeted Retention Playbook for High-Churn Accounts",
                "action": f"Prioritize executive outreach and support ticket resolution for {top_c_str}.",
                "evidence": (
                    f"{churn_info['high_risk_count']} customers exceed 65% predicted churn risk "
                    f"(${churn_info.get('expected_revenue_at_risk', 0):,.2f} revenue at risk; ROC-AUC {churn_info.get('roc_auc', 'N/A')})."
                ),
                "expected_impact": (
                    f"Hypothetical 5-pt churn reduction + 3% pricing adjustment models "
                    f"${sn.get('profit_delta', 0):+,.2f} profit shift (not guaranteed)."
                ),
                "epistemic_basis": "HYPOTHETICAL_SCENARIO",
            })

        anom_info = rn.get("anomalies", {})
        if anom_info.get("flagged_transaction_count", 0) > 0:
            recs.append({
                "priority": "P2",
                "title": "Audit Statistical Revenue & Logistics Cost Outliers",
                "action": "Investigate flagged outlier transactions and abnormal daily revenue spikes/drops in the Risk Monitoring tab.",
                "evidence": (
                    f"Isolation Forest flagged {anom_info['flagged_transaction_count']} transactions and "
                    f"{anom_info.get('daily_anomaly_count', 0)} anomalous daily series points."
                ),
                "expected_impact": "Prevents billing leakage, freight overcharges, and distorted forecast baselines.",
                "epistemic_basis": "OBSERVED",
            })

        if not recs:
            recs.append({
                "priority": "P2",
                "title": "Optimize Top Revenue Driver & Monitor Margin Stability",
                "action": f"Double down on {an.get('top_region', 'core market')} and monitor {sn.get('top_sensitivity_lever', 'pricing')}.",
                "evidence": f"Observed profit margin is {an['profit_margin_pct']}% across ${an['total_revenue']:,.2f} revenue.",
                "expected_impact": "Sustains profitable growth trajectory.",
                "epistemic_basis": "OBSERVED",
            })

        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Recommendation Agent",
            "status": "completed",
            "summary": f"Synthesized {len(recs)} prioritized recommendations directly citing BI, ML, and Simulation metrics.",
            "outputs": {"count": len(recs)},
        })
        return {"recommendations": recs, "agent_trace": trace}

    # Node F: Reporting Agent (Structured Output via LLM if configured, else grounded local synthesis)
    def reporting_agent_node(state: AdvisorState) -> AdvisorState:
        an = state["analyst_notes"]
        fn = state["forecast_notes"]
        rn = state["risk_notes"]
        sn = state["scenario_notes"]
        recs = state["recommendations"]
        q = state["question"]

        observed_facts = [
            f"Total observed revenue: ${an['total_revenue']:,.2f}; total profit: ${an['total_profit']:,.2f} ({an['profit_margin_pct']}% margin).",
            f"MoM revenue growth: {an['revenue_growth_mom_pct']:+.2f}%; loss-making transactions: {an['loss_making_transactions']}.",
            f"Top region: {an['top_region']}.",
        ]
        if an.get("margin_eroding_products"):
            observed_facts.append(
                "Margin-pressured products (observed): "
                + ", ".join(f"{p['product']} ({p['recent_margin_pct']}% recent margin, {p['margin_trend_pts']:+.1f} pts)" for p in an["margin_eroding_products"][:4])
            )

        model_predictions = []
        rf = fn.get("revenue_forecast", {})
        if rf:
            model_predictions.append(
                f"Revenue Forecast ({rf.get('algorithm')}): projected ${rf.get('projected_total_next_horizon', 0):,.2f} over next {rf.get('horizon_periods')} {rf.get('frequency')} periods (test MAPE: {rf.get('mape')}%)."
            )
        df_info = fn.get("demand_forecast", {})
        at_risk = df_info.get("at_risk_unprofitable", [])
        if at_risk:
            model_predictions.append(
                "Products predicted at unprofitability risk next quarter: "
                + ", ".join(f"{p['product']} (proj. margin {p['projected_margin_pct']}%, proj. profit ${p['projected_profit']:,.2f})" for p in at_risk[:4])
            )
        cr = rn.get("churn_risk", {})
        if cr:
            top_c = cr.get("top_risk_customers", [])[:4]
            model_predictions.append(
                f"Churn Classifier ({cr.get('algorithm')}, ROC-AUC {cr.get('roc_auc')}): {cr.get('high_risk_count')} high-risk customers (${cr.get('expected_revenue_at_risk', 0):,.2f} at risk). Highest risk: "
                + (", ".join(f"{c['customer_id']} ({round(c['churn_probability']*100,1)}%)" for c in top_c) if top_c else "None")
            )

        hypothetical_scenarios = [
            f"Scenario '{sn.get('scenario_name')}': hypothetical profit ${sn.get('hypothetical_profit', 0):,.2f} vs baseline ${sn.get('baseline_profit', 0):,.2f} (delta ${sn.get('profit_delta', 0):+,.2f}; Monte Carlo improvement probability {sn.get('prob_profit_improves_pct', 0)}%).",
            f"Highest profit sensitivity lever: {sn.get('top_sensitivity_lever')}.",
        ]

        # Build question-specific direct answer strictly from real metrics
        ql = q.lower()
        if "unprofitable" in ql or "product" in ql:
            if at_risk:
                direct_answer = (
                    "Based on the Product Demand & Margin Forecast model, the products most likely to become or remain unprofitable next quarter are: "
                    + "; ".join(f"{p['product']} (projected margin {p['projected_margin_pct']}%, projected profit ${p['projected_profit']:,.2f}, recent trend {p['margin_trend_pts']:+.1f} pts)" for p in at_risk[:5])
                    + "."
                )
            else:
                direct_answer = "No products are currently projected below the 5% margin risk threshold next quarter, though management should still monitor the lowest-margin SKUs."
        elif "churn" in ql or "customer" in ql:
            top_c = cr.get("top_risk_customers", [])[:5]
            if top_c:
                direct_answer = (
                    f"The {cr.get('algorithm')} model (test ROC-AUC {cr.get('roc_auc')}) identifies {cr.get('high_risk_count')} high-risk customers representing ${cr.get('expected_revenue_at_risk', 0):,.2f} in expected revenue at risk. Highest probability accounts: "
                    + "; ".join(f"{c['customer_id']} ({round(c['churn_probability']*100, 1)}% prob, ${c['total_spend']:,.0f} spend, {c['support_tickets']} tickets)" for c in top_c)
                    + "."
                )
            else:
                direct_answer = "Customer churn model outputs are not available for this dataset."
        else:
            direct_answer = (
                f"Management should investigate in priority order: (1) {recs[0]['title']} — {recs[0]['evidence']} "
                f"(2) Address {cr.get('high_risk_count', 0)} high-churn customers (${cr.get('expected_revenue_at_risk', 0):,.2f} at risk) and "
                f"{rn.get('anomalies', {}).get('flagged_transaction_count', 0)} flagged anomalous transactions."
            )

        llm_mode = "local_analytical"
        structured_report = AdvisorStructuredReport(
            executive_summary=(
                f"Across ${an['total_revenue']:,.2f} in observed historical revenue ({an['profit_margin_pct']}% margin), "
                f"SENTINEL's predictive models project ${rf.get('projected_total_next_horizon', 0):,.2f} over the next {rf.get('horizon_periods', 0)} periods "
                f"while flagging {len(at_risk)} margin-risk products and {cr.get('high_risk_count', 0)} high-churn customers."
            ),
            direct_answer=direct_answer,
            observed_facts=observed_facts,
            model_predictions=model_predictions,
            hypothetical_scenarios=hypothetical_scenarios,
            recommendations=[AdvisorRecommendationItem(**r) for r in recs],
            limitations_and_caveats=[
                "Observed figures reflect uploaded historical data; model predictions carry statistical uncertainty.",
                "What-if simulation impacts depend on assumed price and marketing elasticities and are not guaranteed outcomes.",
            ],
        )

        # Optional External LLM enhancement when API key is explicitly configured
        if settings.LLM_PROVIDER.lower() == "openai" and settings.OPENAI_API_KEY.strip():
            try:
                from langchain_openai import ChatOpenAI

                llm_kwargs: Dict[str, Any] = {
                    "model": settings.OPENAI_MODEL,
                    "api_key": settings.OPENAI_API_KEY,
                    "temperature": 0.1,
                }
                if settings.OPENAI_BASE_URL.strip():
                    llm_kwargs["base_url"] = settings.OPENAI_BASE_URL.strip()

                llm = ChatOpenAI(**llm_kwargs).with_structured_output(AdvisorStructuredReport)
                prompt = (
                    "You are the Reporting Agent of SENTINEL Enterprise Decision Intelligence.\n"
                    "Answer the user's question strictly using the verified analytical JSON below. "
                    "Never invent numbers or present hypothetical scenarios as guaranteed.\n\n"
                    f"USER QUESTION: {q}\n\n"
                    f"OBSERVED BI NOTES: {an}\n"
                    f"FORECAST NOTES: {fn}\n"
                    f"RISK NOTES: {rn}\n"
                    f"SCENARIO NOTES: {sn}\n"
                    f"RECOMMENDATIONS: {recs}\n"
                )
                llm_out = llm.invoke(prompt)
                if isinstance(llm_out, AdvisorStructuredReport):
                    structured_report = llm_out
                    llm_mode = f"openai:{settings.OPENAI_MODEL}"
            except Exception as exc:
                logger.warning(f"External LLM call failed; falling back to local analytical synthesis: {exc}")

        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "Reporting Agent",
            "status": "completed",
            "summary": f"Compiled structured executive report ({llm_mode}).",
            "outputs": {"llm_mode": llm_mode},
        })
        return {
            "final_report": structured_report.model_dump(),
            "agent_trace": trace,
            "llm_mode": llm_mode,
        }

    # Build and compile LangGraph StateGraph
    graph_builder = StateGraph(AdvisorState)
    graph_builder.add_node("business_analyst", business_analyst_node)
    graph_builder.add_node("forecasting", forecasting_agent_node)
    graph_builder.add_node("risk_detection", risk_detection_node)
    graph_builder.add_node("scenario_simulation", scenario_simulation_node)
    graph_builder.add_node("recommendation", recommendation_agent_node)
    graph_builder.add_node("reporting", reporting_agent_node)

    graph_builder.add_edge(START, "business_analyst")
    graph_builder.add_edge("business_analyst", "forecasting")
    graph_builder.add_edge("forecasting", "risk_detection")
    graph_builder.add_edge("risk_detection", "scenario_simulation")
    graph_builder.add_edge("scenario_simulation", "recommendation")
    graph_builder.add_edge("recommendation", "reporting")
    graph_builder.add_edge("reporting", END)

    compiled_graph = graph_builder.compile()
    final_state = compiled_graph.invoke(
        {
            "question": question,
            "bi_data": bi_data,
            "models": models,
            "agent_trace": [],
        }
    )

    return {
        "question": question,
        "llm_mode": final_state.get("llm_mode", "local_analytical"),
        "agent_trace": final_state.get("agent_trace", []),
        "report": final_state.get("final_report", {}),
    }
