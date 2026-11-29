import {
  DashboardOverview,
  EvaluationRunSummary,
  TrialListItem,
  TrialDetail,
  BenchmarkTask,
  JudgeValidationReport,
  VersionComparisonReport,
  SimulationTraceItem,
  AgentInfo,
  DatasetInfo,
  CreateAgentParams,
  AgentTestResult
} from "../types";

const BASE_URL = "/api";
const SESSION_KEY = "agent-evals-session";

export interface AuthSession {
  token: string;
  username: string;
  role: "admin" | "reviewer" | "viewer";
}

// The signed-in session lives in sessionStorage (cleared when the tab closes).
// Listeners let the navbar re-render when it changes or expires.
let session: AuthSession | null = (() => {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as AuthSession) : null;
  } catch {
    return null;
  }
})();
const listeners = new Set<(s: AuthSession | null) => void>();

function setSession(next: AuthSession | null) {
  session = next;
  try {
    if (next) sessionStorage.setItem(SESSION_KEY, JSON.stringify(next));
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable: keep the session in memory only */
  }
  listeners.forEach((fn) => fn(next));
}

export const auth = {
  get: () => session,
  subscribe: (fn: (s: AuthSession | null) => void) => {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
  login: async (username: string, password: string) => {
    const resp = await fetch(`${BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    if (!resp.ok) {
      throw new Error(resp.status === 429 ? "Too many attempts. Wait a minute and try again." : "Incorrect username or password.");
    }
    const data = await resp.json();
    setSession({ token: data.access_token, username: data.username, role: data.role });
  },
  logout: () => setSession(null),
  config: async (): Promise<{ allow_signup: boolean; signup_role: string }> => {
    const resp = await fetch(`${BASE_URL}/auth/config`);
    if (!resp.ok) return { allow_signup: false, signup_role: "viewer" };
    return resp.json();
  },
  signup: async (username: string, password: string) => {
    const resp = await fetch(`${BASE_URL}/auth/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    if (!resp.ok) {
      if (resp.status === 429) throw new Error("Too many attempts. Wait a minute and try again.");
      let detail = "Couldn't create the account.";
      try {
        const body = await resp.json();
        if (typeof body.detail === "string") detail = body.detail;
        else if (Array.isArray(body.detail)) {
          const field = body.detail[0]?.loc?.slice(-1)[0];
          detail =
            field === "username"
              ? "Username: 3–32 letters, digits, dots, dashes or underscores."
              : field === "password"
              ? "Password must be 12–128 characters."
              : body.detail[0]?.msg || detail;
        }
      } catch {
        /* keep default message */
      }
      throw new Error(detail);
    }
    const data = await resp.json();
    setSession({ token: data.access_token, username: data.username, role: data.role });
  }
};

export interface ManagedUser {
  id: number;
  username: string;
  role: "admin" | "reviewer" | "viewer";
  is_active: boolean;
  created_at: string | null;
}

async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const headers = new Headers(options?.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  const resp = await fetch(url, { ...options, headers });
  if (resp.status === 401) {
    if (session) setSession(null); // token expired or server restarted
    throw new Error("Please sign in (top right) to do this.");
  }
  if (resp.status === 403) {
    throw new Error("Your account's role isn't allowed to do this.");
  }
  if (!resp.ok) {
    const errorText = await resp.text();
    let detail = errorText;
    try {
      const parsed = JSON.parse(errorText);
      if (typeof parsed.detail === "string") detail = parsed.detail;
      else if (Array.isArray(parsed.detail)) detail = parsed.detail.map((d: any) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new Error(detail || `Request failed (${resp.status})`);
  }
  return resp.json();
}

export const api = {
  // Dashboard Overview
  getDashboardOverview: () => fetchJson<DashboardOverview>(`${BASE_URL}/dashboard/overview`),

  // Runs
  listRuns: () => fetchJson<EvaluationRunSummary[]>(`${BASE_URL}/runs`),
  getRunDetails: (runId: string) => fetchJson<any>(`${BASE_URL}/runs/${runId}`),
  createRun: (params: { run_name: string; agent_version_id: string; dataset_id: string; split: string; trials_per_task: number; task_limit?: number; use_mock: boolean }) =>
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
  getTasks: (split?: string, difficulty?: string, search?: string, datasetId?: string) => {
    const params = new URLSearchParams();
    if (datasetId) params.append("dataset_id", datasetId);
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
  compareVersions: (v1: string, v2: string, split = "dev", datasetId = "support-v1") =>
    fetchJson<VersionComparisonReport>(
      `${BASE_URL}/versions/compare?${new URLSearchParams({ v1, v2, split, dataset_id: datasetId }).toString()}`
    ),

  // Users (admins only)
  listUsers: () => fetchJson<ManagedUser[]>(`${BASE_URL}/auth/users`),
  updateUser: (userId: number, changes: { role?: ManagedUser["role"]; is_active?: boolean }) =>
    fetchJson<ManagedUser>(`${BASE_URL}/auth/users/${userId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes)
    }),

  // Agents & Datasets
  listAgents: () => fetchJson<AgentInfo[]>(`${BASE_URL}/agents`),
  createAgent: (params: CreateAgentParams) =>
    fetchJson<AgentInfo>(`${BASE_URL}/agents`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params)
    }),
  deleteAgent: (agentId: string) =>
    fetchJson<{ status: string }>(`${BASE_URL}/agents/${encodeURIComponent(agentId)}`, { method: "DELETE" }),
  testAgent: (agentId: string, input: string) =>
    fetchJson<AgentTestResult>(`${BASE_URL}/agents/${encodeURIComponent(agentId)}/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ input })
    }),
  listDatasets: () => fetchJson<DatasetInfo[]>(`${BASE_URL}/datasets`),
  createDataset: (params: { id?: string; name: string; description?: string; jsonl: string }) =>
    fetchJson<DatasetInfo>(`${BASE_URL}/datasets`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params)
    }),
  deleteDataset: (datasetId: string) =>
    fetchJson<{ status: string }>(`${BASE_URL}/datasets/${encodeURIComponent(datasetId)}`, { method: "DELETE" }),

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
