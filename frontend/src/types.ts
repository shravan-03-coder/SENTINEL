export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "analyst" | "viewer";
}

export interface Dataset {
  id: number;
  owner_id: number;
  name: string;
  description: string;
  source_type: string;
  row_count: number;
  col_count: number;
  columns: string[];
  column_mapping: Record<string, string | null>;
  profile: {
    row_count: number;
    col_count: number;
    duplicate_rows: number;
    total_missing: number;
    missing_pct: number;
    quality_score: number;
    columns: Array<{
      name: string;
      dtype: string;
      inferred_role: string | null;
      missing_count: number;
      missing_pct: number;
      unique_count: number;
      stats?: Record<string, number>;
      date_range?: { min: string; max: string; span_days: number };
      top_values?: Array<{ value: string; count: number }>;
    }>;
  };
  cleaning_recommendations: Array<{
    id: string;
    severity: "high" | "medium" | "low";
    column: string;
    issue: string;
    recommendation: string;
    auto_fixable: boolean;
  }>;
  validation_status: string;
  version: number;
  parent_dataset_id: number | null;
  is_shared_org: boolean;
  created_at: string;
}

export interface BIOverview {
  dataset_id: number;
  dataset_name: string;
  fact_label: string;
  summary: {
    total_revenue: number;
    total_cost: number;
    total_profit: number;
    profit_margin_pct: number;
    total_orders: number;
    total_units: number;
    avg_order_value: number;
    revenue_growth_mom_pct: number;
    total_customers: number;
    revenue_per_customer: number;
    loss_making_transactions: number;
    marketing_spend_total: number;
    delivery_cost_total: number;
  };
  kpis: Array<{
    id: string;
    db_id?: number;
    name: string;
    description?: string;
    formula?: string;
    value: number;
    unit: string;
    target_value?: number | null;
    status: string;
    is_custom: boolean;
  }>;
  monthly_trends: Array<{
    period: string;
    revenue: number;
    cost: number;
    profit: number;
    margin_pct: number;
    units: number;
    orders: number;
  }>;
  product_performance: Array<{
    product: string;
    category: string;
    revenue: number;
    cost: number;
    profit: number;
    margin_pct: number;
    recent_margin_pct: number;
    margin_trend_pts: number;
    units: number;
    orders: number;
    unprofitability_risk: boolean;
  }>;
  regional_performance: Array<{
    region: string;
    revenue: number;
    profit: number;
    margin_pct: number;
    revenue_share_pct: number;
    orders: number;
    customers: number;
  }>;
  customer_analysis: {
    total_customers: number;
    repeat_customer_rate_pct: number;
    churn_rate_pct: number | null;
    retention_rate_pct: number | null;
    top_20_pct_revenue_share: number;
    top_customers: Array<{
      customer_id: string;
      revenue: number;
      profit: number;
      orders: number;
    }>;
    cohorts: Array<{
      cohort: string;
      customers: number;
      retention: Record<string, number>;
    }>;
  };
}

export interface MLModelVersion {
  id: number;
  dataset_id: number;
  task_type: string;
  model_name: string;
  algorithm: string;
  version: number;
  is_active: boolean;
  training_rows: number;
  test_rows: number;
  feature_columns: string[];
  hyperparams: Record<string, unknown>;
  leakage_checks: Array<{ check: string; passed: boolean; detail: string }>;
  limitations: string[];
  predictions: Record<string, any>;
  created_at: string;
  evaluation: {
    split_strategy: string;
    mae: number | null;
    rmse: number | null;
    mape: number | null;
    r2_score: number | null;
    precision: number | null;
    recall: number | null;
    f1_score: number | null;
    roc_auc: number | null;
    silhouette_score: number | null;
    cv_scores: Record<string, any>;
    model_comparison: Array<{ algorithm: string; metrics: Record<string, number> }>;
  } | null;
}

export interface ScenarioResult {
  id?: number;
  name: string;
  parameters: Record<string, number>;
  model_equations: Record<string, string>;
  baseline: {
    epistemic_label: string;
    revenue: number;
    cost: number;
    cogs: number;
    delivery_cost: number;
    marketing_spend: number;
    profit: number;
    margin_pct: number;
    churn_pct: number;
  };
  scenario: {
    epistemic_label: string;
    revenue: number;
    cost: number;
    cogs: number;
    delivery_cost: number;
    marketing_spend: number;
    profit: number;
    margin_pct: number;
    volume_change_pct: number;
    projected_churn_pct: number;
    revenue_delta: number;
    revenue_delta_pct: number;
    profit_delta: number;
    profit_delta_pct: number;
  };
  monte_carlo: {
    epistemic_label: string;
    iterations: number;
    calibrated_demand_sigma: number;
    profit_p10: number;
    profit_p50: number;
    profit_p90: number;
    profit_mean: number;
    revenue_p10: number;
    revenue_p50: number;
    revenue_p90: number;
    prob_profit_improves_pct: number;
    histogram: Array<{ bin_label: string; bin_mid: number; count: number }>;
  };
  sensitivity: Array<{
    lever: string;
    downside_profit_delta: number;
    upside_profit_delta: number;
    spread: number;
  }>;
  created_at?: string;
}

export interface AdvisorResult {
  id?: number;
  question: string;
  llm_mode: string;
  agent_trace: Array<{
    agent: string;
    status: string;
    summary: string;
    outputs: Record<string, unknown>;
  }>;
  report: {
    executive_summary: string;
    direct_answer: string;
    observed_facts: string[];
    model_predictions: string[];
    hypothetical_scenarios: string[];
    recommendations: Array<{
      priority: string;
      title: string;
      action: string;
      evidence: string;
      expected_impact: string;
      epistemic_basis: string;
    }>;
    limitations_and_caveats: string[];
  };
  created_at?: string;
}
