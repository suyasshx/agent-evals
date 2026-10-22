import {
  DashboardOverview,
  EvaluationRunSummary,
  TrialListItem,
  TrialDetail,
  BenchmarkTask,
  JudgeValidationReport,
  VersionComparisonReport,
  SimulationTraceItem
} from "../types";

const BASE_URL = "/api";

async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    const errorText = await resp.text();
    throw new Error(`API error (${resp.status}): ${errorText}`);
  }
  return resp.json();
}

export const api = {
  // Dashboard Overview
  getDashboardOverview: () => fetchJson<DashboardOverview>(`${BASE_URL}/dashboard/overview`),

  // Runs
  listRuns: () => fetchJson<EvaluationRunSummary[]>(`${BASE_URL}/runs`),
  getRunDetails: (runId: string) => fetchJson<any>(`${BASE_URL}/runs/${runId}`),
  createRun: (params: { run_name: string; agent_version_id: string; split: string; trials_per_task: number; task_limit?: number; use_mock: boolean }) =>
    fetchJson<{ status: string; run_id: string; summary_stats: any }>(`${BASE_URL}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params)
    }),
  listRunTrials: (runId: string, page = 1, limit = 50, statusFilter?: string, failureFilter?: string) => {
    const params = new URLSearchParams({ page: String(page), limit: String(limit) });
    if (statusFilter) params.append("status_filter", statusFilter);
    if (failureFilter) params.append("failure_filter", failureFilter);
    return fetchJson<{ total: number; page: number; limit: number; trials: TrialListItem[] }>(`${BASE_URL}/runs/${runId}/trials?${params.toString()}`);
  },

  // Trial Trajectory
  getTrialDetails: (trialId: string) => fetchJson<TrialDetail>(`${BASE_URL}/trials/${trialId}`),
  annotateTrial: (trialId: string, failureCategory?: string, reviewerNotes?: string) =>
    fetchJson<{ status: string; trial_id: string }>(`${BASE_URL}/trials/${trialId}/annotate`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ failure_category: failureCategory, reviewer_notes: reviewerNotes, is_reviewed: true })
    }),

  // Tasks
  getTasks: (split?: string, difficulty?: string, search?: string) => {
    const params = new URLSearchParams();
    if (split) params.append("split", split);
    if (difficulty) params.append("difficulty", difficulty);
    if (search) params.append("search", search);
    return fetchJson<{ total_tasks: number; split_distribution: { dev: number; holdout: number; holdout_percentage: number }; tasks: BenchmarkTask[] }>(
      `${BASE_URL}/tasks?${params.toString()}`
    );
  },

  // Judge Validation
  getJudgeValidation: () => fetchJson<JudgeValidationReport>(`${BASE_URL}/judge-validation`),

  // Version Comparison
  compareVersions: (v1: string, v2: string, split = "dev") =>
    fetchJson<VersionComparisonReport>(`${BASE_URL}/versions/compare?v1=${v1}&v2=${v2}&split=${split}`),

  // Improvement Workflow
  listCandidates: () => fetchJson<{ versions: any[]; regression_tasks_count: number; regression_tasks: any[] }>(`${BASE_URL}/candidates`),
  createRegressionTask: (trialId: string, targetVersion = "v1.1") =>
    fetchJson<{ status: string; task_id: string; message: string }>(`${BASE_URL}/candidates/create-regression`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trial_id: trialId, target_dataset_version: targetVersion })
    }),
  promoteCandidate: (candidateVersionId: string) =>
    fetchJson<{ status: string; version_tag: string; message: string }>(`${BASE_URL}/candidates/promote`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ candidate_version_id: candidateVersionId })
    }),

  // Simulation
  listSimulationTraces: (filterStatus?: string) => {
    const q = filterStatus ? `?filter_status=${filterStatus}` : "";
    return fetchJson<SimulationTraceItem[]>(`${BASE_URL}/simulation/traces${q}`);
  },
  runSimulation: (personaIndex?: number, degradeMode = false) =>
    fetchJson<any>(`${BASE_URL}/simulation/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ persona_index: personaIndex, degrade_mode: degradeMode })
    }),
  reviewSimulationTrace: (traceId: string, reviewerStatus: "APPROVED" | "FLAGGED" | "DISMISSED") =>
    fetchJson<any>(`${BASE_URL}/simulation/traces/${traceId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reviewer_status: reviewerStatus })
    }),

  // Interactive Live Chat
  chatWithAgent: (message: string, orderId?: string, agentVersion = "v1.0.0-baseline") =>
    fetchJson<{ final_answer: string; tools_executed: string[]; latency_ms: number; total_tokens: number; steps: any[] }>(
      `${BASE_URL}/agent/chat`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, order_id: orderId, agent_version: agentVersion })
      }
    )
};
