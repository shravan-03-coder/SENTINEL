"""Executive PDF and Multi-Sheet Excel Report Generators for SENTINEL."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import openpyxl
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from backend.app.bi.service import compute_bi_overview
from backend.app.core.config import settings
from backend.app.db.models import CustomKPI, Dataset, ReportRecord, ScenarioRun
from backend.app.ml.registry import get_active_models_map

VALID_REPORT_TYPES = {"executive", "forecast", "customer_risk", "scenario"}
VALID_FORMATS = {"pdf", "xlsx"}


def _styled_table(data: List[List[Any]], col_widths: Optional[List[int]] = None) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def _style_sheet_header(ws) -> None:
    fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(42, max(12, max_len + 4))


def generate_report_file(
    db: Session,
    dataset: Dataset,
    owner_id: int,
    report_type: str,
    fmt: str,
    scenario_id: Optional[int] = None,
) -> ReportRecord:
    """Generate a PDF or Excel report grounded in live dataset BI/ML/Scenario records."""
    rt = report_type.lower().strip()
    rf = fmt.lower().strip()
    if rt not in VALID_REPORT_TYPES:
        raise ValueError(f"Unsupported report_type '{report_type}'.")
    if rf not in VALID_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}'.")

    custom_kpis = db.query(CustomKPI).filter(CustomKPI.dataset_id == dataset.id).all()
    bi = compute_bi_overview(dataset, custom_kpis=custom_kpis)
    models = get_active_models_map(db, dataset.id)

    scenario_obj = None
    if scenario_id is not None:
        scenario_obj = (
            db.query(ScenarioRun)
            .filter(ScenarioRun.id == scenario_id, ScenarioRun.dataset_id == dataset.id)
            .first()
        )
    if scenario_obj is None:
        scenario_obj = (
            db.query(ScenarioRun)
            .filter(ScenarioRun.dataset_id == dataset.id)
            .order_by(ScenarioRun.id.desc())
            .first()
        )

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = settings.storage_path / "reports"
    file_path = out_dir / f"sentinel_{rt}_ds{dataset.id}_{ts}.{rf}"

    if rf == "pdf":
        _write_pdf_report(file_path, dataset, rt, bi, models, scenario_obj)
    else:
        _write_excel_report(file_path, dataset, rt, bi, models, scenario_obj)

    rec = ReportRecord(
        dataset_id=dataset.id,
        owner_id=owner_id,
        report_type=rt,
        format=rf,
        file_path=str(file_path),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def _write_pdf_report(
    file_path: Path,
    dataset: Dataset,
    report_type: str,
    bi: Dict[str, Any],
    models: Dict[str, Any],
    scenario_obj: Optional[ScenarioRun],
) -> None:
    doc = SimpleDocTemplate(str(file_path), pagesize=letter, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("SentinelTitle", parent=styles["Title"], textColor=colors.HexColor("#0f172a"), fontSize=18)
    h2_style = ParagraphStyle("SentinelH2", parent=styles["Heading2"], textColor=colors.HexColor("#1e293b"), spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("SentinelBody", parent=styles["Normal"], fontSize=9.5, leading=13)

    elements: List[Any] = []
    titles = {
        "executive": "SENTINEL Executive Decision Intelligence Report",
        "forecast": "SENTINEL Revenue & Product Demand Forecast Report",
        "customer_risk": "SENTINEL Customer Churn & Risk Intelligence Report",
        "scenario": "SENTINEL What-If Scenario Comparison Report",
    }

    elements.append(Paragraph(titles[report_type], title_style))
    elements.append(
        Paragraph(
            f"Dataset: <b>{dataset.name}</b> (v{dataset.version}) | Rows: {dataset.row_count:,} | "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            body_style,
        )
    )
    elements.append(Spacer(1, 12))

    s = bi["summary"]
    if report_type in {"executive", "forecast"}:
        elements.append(Paragraph("1. Observed Business Performance Summary", h2_style))
        summary_rows = [
            ["Metric", "Value", "Epistemic Basis"],
            ["Total Revenue", f"${s['total_revenue']:,.2f}", "OBSERVED"],
            ["Total Cost", f"${s['total_cost']:,.2f}", "OBSERVED"],
            ["Total Profit", f"${s['total_profit']:,.2f}", "OBSERVED"],
            ["Profit Margin", f"{s['profit_margin_pct']}%", "OBSERVED"],
            ["MoM Revenue Growth", f"{s['revenue_growth_mom_pct']:+.2f}%", "OBSERVED"],
            ["Average Order Value", f"${s['avg_order_value']:,.2f}", "OBSERVED"],
            ["Unique Customers", f"{s['total_customers']:,}", "OBSERVED"],
        ]
        elements.append(_styled_table(summary_rows, col_widths=[200, 160, 150]))
        elements.append(Spacer(1, 10))

    if report_type == "executive":
        prods = bi.get("product_performance", [])[:10]
        if prods:
            elements.append(Paragraph("2. Top & At-Risk Product Performance (Observed)", h2_style))
            p_rows = [["Product", "Category", "Revenue", "Profit", "Margin %", "Risk"]]
            for p in prods:
                p_rows.append([
                    p["product"][:24],
                    p["category"][:12],
                    f"${p['revenue']:,.0f}",
                    f"${p['profit']:,.0f}",
                    f"{p['margin_pct']}%",
                    "AT RISK" if p["unprofitability_risk"] else "OK",
                ])
            elements.append(_styled_table(p_rows, col_widths=[140, 75, 85, 85, 65, 60]))
            elements.append(Spacer(1, 10))

        regs = bi.get("regional_performance", [])
        if regs:
            elements.append(Paragraph("3. Regional Breakdown (Observed)", h2_style))
            r_rows = [["Region", "Revenue", "Profit", "Margin %", "Share %"]]
            for r in regs:
                r_rows.append([r["region"], f"${r['revenue']:,.0f}", f"${r['profit']:,.0f}", f"{r['margin_pct']}%", f"{r['revenue_share_pct']}%"])
            elements.append(_styled_table(r_rows, col_widths=[140, 100, 100, 85, 85]))

    if report_type in {"forecast", "executive"} and "revenue_forecast" in models:
        rf = models["revenue_forecast"]
        f_pts = rf.get("predictions", {}).get("forecast", [])
        ev = rf.get("evaluation") or {}
        elements.append(Paragraph("Revenue Forecast (Model Predictions - Not Guaranteed)", h2_style))
        elements.append(
            Paragraph(
                f"Algorithm: <b>{rf['algorithm']}</b> | Test RMSE: {ev.get('rmse')} | MAPE: {ev.get('mape')}%",
                body_style,
            )
        )
        elements.append(Spacer(1, 6))
        if f_pts:
            f_rows = [["Period", "Predicted Revenue", "95% CI Lower", "95% CI Upper", "Label"]]
            for fp in f_pts:
                f_rows.append([
                    fp["period"],
                    f"${fp['predicted_revenue']:,.2f}",
                    f"${fp['ci_lower_95']:,.2f}",
                    f"${fp['ci_upper_95']:,.2f}",
                    "PREDICTION",
                ])
            elements.append(_styled_table(f_rows, col_widths=[80, 120, 105, 105, 100]))
            elements.append(Spacer(1, 10))

    if report_type == "forecast" and "demand_forecast" in models:
        df_m = models["demand_forecast"]
        p_fc = df_m.get("predictions", {}).get("product_forecasts", [])[:12]
        if p_fc:
            elements.append(Paragraph("Product Demand & Margin Projections", h2_style))
            d_rows = [["Product", "Hist Avg/Mo", "Proj. Units", "Proj. Profit", "Proj. Margin", "Risk"]]
            for pf in p_fc:
                d_rows.append([
                    pf["product"][:22],
                    str(pf["historical_avg_monthly_units"]),
                    str(pf["predicted_next_horizon_units"]),
                    f"${pf['projected_profit']:,.0f}",
                    f"{pf['projected_margin_pct']}%",
                    "AT RISK" if pf["unprofitability_risk"] else "OK",
                ])
            elements.append(_styled_table(d_rows, col_widths=[140, 75, 75, 90, 75, 55]))

    if report_type in {"customer_risk", "executive"} and "churn_prediction" in models:
        cm = models["churn_prediction"]
        cp = cm.get("predictions", {})
        ev = cm.get("evaluation") or {}
        elements.append(Paragraph("Customer Churn Risk Assessment (Model Predictions)", h2_style))
        elements.append(
            Paragraph(
                f"Model: <b>{cm['algorithm']}</b> | ROC-AUC: {ev.get('roc_auc')} | "
                f"High-Risk Customers: {cp.get('high_risk_count')} | Revenue at Risk: ${cp.get('expected_revenue_at_risk', 0):,.2f}",
                body_style,
            )
        )
        elements.append(Spacer(1, 6))
        top_c = cp.get("top_risk_customers", [])[:15]
        if top_c:
            c_rows = [["Customer ID", "Churn Prob", "Risk Tier", "Spend", "Orders", "Tickets"]]
            for c in top_c:
                c_rows.append([
                    c["customer_id"],
                    f"{round(c['churn_probability'] * 100, 1)}%",
                    c["risk_tier"],
                    f"${c['total_spend']:,.0f}",
                    str(c["total_orders"]),
                    str(c["support_tickets"]),
                ])
            elements.append(_styled_table(c_rows, col_widths=[110, 80, 75, 95, 75, 75]))
            elements.append(Spacer(1, 10))

    if report_type == "customer_risk" and "anomaly_detection" in models:
        am = models["anomaly_detection"]
        txs = am.get("predictions", {}).get("transaction_anomalies", [])[:10]
        if txs:
            elements.append(Paragraph("Flagged Transaction Anomalies", h2_style))
            a_rows = [["Tx ID", "Date", "Product", "Revenue", "Score", "Reason"]]
            for t in txs:
                a_rows.append([
                    str(t.get("transaction_id", ""))[:12],
                    str(t.get("date", "")),
                    str(t.get("product", ""))[:18],
                    f"${t['revenue']:,.0f}",
                    str(t["anomaly_score"]),
                    "; ".join(t.get("reasons", []))[:45],
                ])
            elements.append(_styled_table(a_rows, col_widths=[70, 65, 90, 65, 50, 170]))

    if report_type == "scenario":
        elements.append(Paragraph("Hypothetical Scenario Comparison (Not Guaranteed)", h2_style))
        if scenario_obj:
            b = scenario_obj.baseline_json
            sc = scenario_obj.scenario_json
            mc = scenario_obj.monte_carlo_json
            elements.append(Paragraph(f"Scenario: <b>{scenario_obj.name}</b> | Parameters: {scenario_obj.parameters_json}", body_style))
            elements.append(Spacer(1, 6))
            sc_rows = [
                ["Metric", "Observed Baseline", "Hypothetical Scenario", "Delta"],
                ["Revenue", f"${b['revenue']:,.2f}", f"${sc['revenue']:,.2f}", f"${sc['revenue_delta']:+,.2f}"],
                ["Total Cost", f"${b['cost']:,.2f}", f"${sc['cost']:,.2f}", f"${sc['cost'] - b['cost']:+,.2f}"],
                ["Profit", f"${b['profit']:,.2f}", f"${sc['profit']:,.2f}", f"${sc['profit_delta']:+,.2f}"],
                ["Margin %", f"{b['margin_pct']}%", f"{sc['margin_pct']}%", f"{sc['margin_pct'] - b['margin_pct']:+.2f} pts"],
            ]
            elements.append(_styled_table(sc_rows, col_widths=[120, 130, 140, 120]))
            elements.append(Spacer(1, 10))
            elements.append(
                Paragraph(
                    f"Monte Carlo ({mc.get('iterations')} runs): P10 Profit=${mc.get('profit_p10', 0):,.2f}, "
                    f"Median P50=${mc.get('profit_p50', 0):,.2f}, P90=${mc.get('profit_p90', 0):,.2f}. "
                    f"Probability of Profit Improvement: {mc.get('prob_profit_improves_pct')}%.",
                    body_style,
                )
            )
        else:
            elements.append(Paragraph("No scenario runs have been saved for this dataset yet.", body_style))

    elements.append(Spacer(1, 16))
    elements.append(
        Paragraph(
            "<i>Disclaimer: SENTINEL distinguishes observed historical figures from statistical ML predictions and "
            "hypothetical scenario projections. Predictions and simulations carry uncertainty and are not guaranteed outcomes.</i>",
            body_style,
        )
    )
    doc.build(elements)


def _write_excel_report(
    file_path: Path,
    dataset: Dataset,
    report_type: str,
    bi: Dict[str, Any],
    models: Dict[str, Any],
    scenario_obj: Optional[ScenarioRun],
) -> None:
    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "Summary"
    ws0.append(["SENTINEL Report Type", report_type.upper()])
    ws0.append(["Dataset", dataset.name])
    ws0.append(["Version", dataset.version])
    ws0.append(["Generated UTC", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")])
    ws0.append([])
    ws0.append(["Metric", "Value", "Epistemic Basis"])
    for k, v in bi["summary"].items():
        ws0.append([k, v, "OBSERVED"])
    _style_sheet_header(ws0)

    if report_type in {"executive", "forecast"} and bi.get("monthly_trends"):
        ws_tr = wb.create_sheet("Monthly_Trends")
        ws_tr.append(["Period", "Revenue", "Cost", "Profit", "Margin %", "Units", "Orders"])
        for row in bi["monthly_trends"]:
            ws_tr.append([row["period"], row["revenue"], row["cost"], row["profit"], row["margin_pct"], row["units"], row["orders"]])
        _style_sheet_header(ws_tr)

    if report_type == "executive" and bi.get("product_performance"):
        ws_p = wb.create_sheet("Products")
        ws_p.append(["Product", "Category", "Revenue", "Cost", "Profit", "Margin %", "Recent Margin %", "Margin Trend Pts", "At Risk"])
        for p in bi["product_performance"]:
            ws_p.append([
                p["product"], p["category"], p["revenue"], p["cost"], p["profit"],
                p["margin_pct"], p["recent_margin_pct"], p["margin_trend_pts"], p["unprofitability_risk"],
            ])
        _style_sheet_header(ws_p)

    if report_type in {"forecast", "executive"} and "revenue_forecast" in models:
        ws_f = wb.create_sheet("Revenue_Forecast")
        ws_f.append(["Period", "Predicted Revenue", "CI 95% Lower", "CI 95% Upper", "Basis"])
        for fp in models["revenue_forecast"].get("predictions", {}).get("forecast", []):
            ws_f.append([fp["period"], fp["predicted_revenue"], fp["ci_lower_95"], fp["ci_upper_95"], "MODEL_PREDICTION"])
        _style_sheet_header(ws_f)

    if report_type == "forecast" and "demand_forecast" in models:
        ws_d = wb.create_sheet("Product_Demand_Forecast")
        ws_d.append(["Product", "Hist Avg Monthly Units", "Projected Units", "Projected Revenue", "Projected Profit", "Projected Margin %", "Unprofitability Risk"])
        for pf in models["demand_forecast"].get("predictions", {}).get("product_forecasts", []):
            ws_d.append([
                pf["product"], pf["historical_avg_monthly_units"], pf["predicted_next_horizon_units"],
                pf["projected_revenue"], pf["projected_profit"], pf["projected_margin_pct"], pf["unprofitability_risk"],
            ])
        _style_sheet_header(ws_d)

    if report_type in {"customer_risk", "executive"} and "churn_prediction" in models:
        ws_c = wb.create_sheet("Churn_Risk_Customers")
        ws_c.append(["Customer ID", "Churn Probability", "Risk Tier", "Total Spend", "Total Orders", "Support Tickets"])
        for c in models["churn_prediction"].get("predictions", {}).get("top_risk_customers", []):
            ws_c.append([c["customer_id"], c["churn_probability"], c["risk_tier"], c["total_spend"], c["total_orders"], c["support_tickets"]])
        _style_sheet_header(ws_c)

    if report_type == "customer_risk" and "anomaly_detection" in models:
        ws_a = wb.create_sheet("Anomalies")
        ws_a.append(["Transaction ID", "Date", "Product", "Customer", "Revenue", "Score", "Severity", "Reasons"])
        for t in models["anomaly_detection"].get("predictions", {}).get("transaction_anomalies", []):
            ws_a.append([
                t.get("transaction_id"), t.get("date"), t.get("product"), t.get("customer_id"),
                t.get("revenue"), t.get("anomaly_score"), t.get("severity"), "; ".join(t.get("reasons", [])),
            ])
        _style_sheet_header(ws_a)

    if report_type == "scenario" and scenario_obj:
        ws_s = wb.create_sheet("Scenario_Comparison")
        ws_s.append(["Metric", "Observed Baseline", "Hypothetical Scenario", "Delta", "Note"])
        b = scenario_obj.baseline_json
        sc = scenario_obj.scenario_json
        ws_s.append(["Revenue", b["revenue"], sc["revenue"], sc["revenue_delta"], "HYPOTHETICAL"])
        ws_s.append(["Cost", b["cost"], sc["cost"], sc["cost"] - b["cost"], "HYPOTHETICAL"])
        ws_s.append(["Profit", b["profit"], sc["profit"], sc["profit_delta"], "HYPOTHETICAL"])
        ws_s.append(["Margin %", b["margin_pct"], sc["margin_pct"], sc["margin_pct"] - b["margin_pct"], "HYPOTHETICAL"])
        _style_sheet_header(ws_s)

        ws_t = wb.create_sheet("Sensitivity_Tornado")
        ws_t.append(["Lever", "Downside Profit Delta", "Upside Profit Delta", "Spread"])
        for item in scenario_obj.sensitivity_json:
            ws_t.append([item["lever"], item["downside_profit_delta"], item["upside_profit_delta"], item["spread"]])
        _style_sheet_header(ws_t)

    wb.save(file_path)
