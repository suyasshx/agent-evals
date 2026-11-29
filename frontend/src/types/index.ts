export interface EvaluationRunSummary {
  id: string;
  name: string;
  agent_version: string;
  dataset_id?: string;
  split: string;
  status: string;
  total_tasks: number;
  completed_tasks: number;
  trials_per_task: number;
  success_rate: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface DashboardOverview {
  status: string;
  latest_run?: {
    id: string;
    name: string;
    agent_version: string;
    dataset_id?: string;
    created_at: string;
    split: string;
    total_tasks: number;
    trials_per_task: number;
  };
  kpis: {
    success_rate: number;
    confidence_interval: { mean: number; lower: number; upper: number };
    pass_at_1: number;
    pass_at_4: number;
    pass_all_4: number;
    hallucination_rate: number;
    policy_violation_rate: number;
    tool_precision: number;
    tool_recall: number;
    latency_p50_ms: number;
    latency_p90_ms: number;
    cost_per_task: number;
    cost_per_success: number;
    total_cost: number;
  };
  breakdowns: {
    by_difficulty: Record<string, number>;
    by_category: Record<string, number>;
    failure_taxonomy: Record<string, number>;
  };
  platform_summary: {
    total_runs: number;
    total_trials: number;
    active_version: string;
    pending_simulation_alerts: number;
  };
}

export interface TrialListItem {
  id: string;
  task_id: string;
  trial_index: number;
  success: boolean;
  failure_category: string | null;
  latency_ms: number;
  total_tokens: number;
  final_answer: string;
  is_reviewed: boolean;
  has_hallucination: boolean;
}

export interface ToolCall {
  tool_name: string;
  arguments: Record<string, any>;
  result?: Record<string, any>;
  error?: string;
}

export interface TrajectoryStep {
  step_index: number;
  thought?: string;
  assistant_message?: string;
  tool_calls: ToolCall[];
  timestamp: string;
}

export interface ClaimAnalysis {
  claim_text: string;
  status: "supported" | "contradicted" | "unsupported";
  category: string;
  evidence: string;
}

export interface TrialDetail {
  id: string;
  run_id: string;
  run_name?: string | null;
  agent_version?: string | null;
  dataset_id?: string;
  task_input?: string | null;
  task_expected?: Record<string, any> | null;
  task_id: string;
  task_split: string;
  trial_index: number;
  success: boolean;
  latency_ms: number;
  total_tokens: number;
  estimated_cost: number;
  trajectory: TrajectoryStep[];
  final_answer: string;
  actual_db_state: Record<string, any>;
  grader_results: {
    is_success: boolean;
    failure_category: string | null;
    outcome_grader: {
      passed: boolean;
      score: number;
      reasons: string[];
      details: Record<string, any>;
    };
    trajectory_grader: {
      passed: boolean;
      tool_precision: number;
      tool_recall: number;
      policy_compliant: boolean;
      has_loop: boolean;
      reasons: string[];
    };
    hallucination_analysis: {
      has_hallucination: boolean;
      unsupported_claims_count: number;
      claims: ClaimAnalysis[];
    };
    llm_judge?: {
      overall_pass: boolean;
      helpfulness: { passed: boolean; explanation: string };
      policy_clarity: { passed: boolean; explanation: string };
      factual_consistency: { passed: boolean; explanation: string };
      judge_model: string;
    };
  };
  claims_analysis: Record<string, any>;
  failure_category: string | null;
  reviewer_notes: string | null;
  is_reviewed: boolean;
  created_at: string;
}

export interface BenchmarkTask {
  id: string;
  split: "dev" | "holdout";
  difficulty: string;
  tags: string[];
  input: string;
  context?: unknown;
  expected: {
    // built-in support dataset
    outcome?: string;
    expected_db_state?: Record<string, any>;
    // shared
    expected_tools?: string[];
    prohibited_tools?: string[];
    contains_facts?: string[];
    // custom datasets
    contains_any?: string[];
    must_not_contain?: string[];
    answer_equals?: string;
    refusal_expected?: boolean;
    tool_order?: string[];
    expected_tool_args?: { tool: string; args: Record<string, unknown> }[];
    max_steps?: number;
    require_grounding?: boolean;
  };
}

export interface AgentInfo {
  id: string;
  version_tag: string;
  agent_type: "llm" | "http";
  model_name: string | null;
  temperature: number | null;
  notes: string | null;
  is_active: boolean;
  is_promoted: boolean;
  supports_builtin_dataset: boolean;
  created_at: string | null;
  // only present for signed-in reviewers/admins
  api_base?: string | null;
  endpoint_url?: string | null;
  api_key_env?: string | null;
  key_is_set?: boolean;
  timeout_seconds?: number;
  max_steps?: number;
  system_prompt?: string | null;
}

export interface DatasetInfo {
  id: string;
  name: string;
  description: string | null;
  task_count: number;
  dev_count: number;
  holdout_count: number;
  builtin: boolean;
  created_at: string | null;
}

export interface CreateAgentParams {
  id: string;
  agent_type: "llm" | "http";
  notes?: string;
  api_key_env?: string;
  model_name?: string;
  api_base?: string;
  temperature?: number;
  system_prompt?: string;
  max_steps?: number;
  endpoint_url?: string;
  timeout_seconds?: number;
}

export interface AgentTestResult {
  ok: boolean;
  error: string | null;
  final_answer: string;
  tool_calls: { tool_name: string; arguments: Record<string, unknown>; result: unknown; error: string | null }[];
  latency_ms: number;
  total_tokens: number;
}

export const BUILTIN_DATASET_ID = "support-v1";

export interface JudgeValidationReport {
  status: string;
  sample_size: number;
  accuracy: number;
  true_positive_rate: number;
  true_negative_rate: number;
  cohens_kappa: number;
  interpretation: string;
  confusion_matrix: {
    true_positive: number;
    false_positive: number;
    true_negative: number;
    false_negative: number;
  };
  bias_analysis?: {
    verbosity_bias: {
      long_response_pass_rate: number;
      short_response_pass_rate: number;
      delta: number;
    };
  };
}

export interface VersionComparisonReport {
  decision: string;
  can_promote: boolean;
  reasons: string[];
  baseline_version: string;
  candidate_version: string;
  dev_comparison: {
    v1_success_rate: number;
    v2_success_rate: number;
    difference: number;
    statistic: number;
    p_value: number;
    is_statistically_significant: boolean;
    contingency_table: {
      both_passed: number;
      v1_only: number;
      v2_only: number;
      both_failed: number;
    };
  };
  holdout_comparison?: {
    v1_success_rate: number;
    v2_success_rate: number;
    difference: number;
    p_value: number;
  };
}

export interface SimulationTraceItem {
  id: string;
  persona_name: string;
  goal: string;
  final_answer: string;
  flags: string[];
  has_alert: boolean;
  reviewer_status: string;
  created_at: string;
}
