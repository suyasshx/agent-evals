import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Play,
  RotateCw,
  Bot,
  Cpu,
  Database,
  Check,
  Lock,
  Search,
  ChevronRight,
  FlaskConical,
  Sparkles,
  AlertTriangle,
  Info
} from "lucide-react";
import { api } from "../api/client";
import { useSession } from "../hooks/useSession";
import { explainFailure, humanize, pct, timeAgo } from "../lib/format";
import { EvaluationRunSummary, TrialListItem, AgentInfo, DatasetInfo, BUILTIN_DATASET_ID } from "../types";

interface RunEvaluationsProps {
  onSelectTrial: (trialId: string) => void;
}

type Split = "dev" | "holdout" | "all";

// ---------------- Small UI pieces ----------------

const StepLabel: React.FC<{ n: number; title: string; hint?: string }> = ({ n, title, hint }) => (
  <div className="flex items-center gap-2.5 mb-3">
    <span className="w-6 h-6 rounded-full grid place-items-center text-[11px] font-mono font-bold bg-blue-600/25 text-blue-200 border border-blue-400/30">
      {n}
    </span>
    <div className="leading-tight">
      <div className="text-sm font-semibold text-white">{title}</div>
      {hint && <div className="text-[11px] text-gray-500">{hint}</div>}
    </div>
  </div>
);

const Segmented = <T extends string | number>({
  value,
  options,
  onChange
}: {
  value: T;
  options: { value: T; label: React.ReactNode; disabled?: boolean }[];
  onChange: (v: T) => void;
}) => (
  <div className="grid gap-1 p-1 rounded-lg bg-gray-950/80 border border-white/[0.06]" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
    {options.map((o) => (
      <button
        type="button"
        key={String(o.value)}
        disabled={o.disabled}
        onClick={() => onChange(o.value)}
        className={`px-2 py-1.5 rounded-md text-xs font-medium transition disabled:opacity-35 disabled:cursor-not-allowed ${
          value === o.value ? "bg-blue-600 text-white shadow" : "text-gray-400 hover:text-white hover:bg-white/[0.04]"
        }`}
      >
        {o.label}
      </button>
    ))}
  </div>
);

const ChoiceCard: React.FC<{
  selected: boolean;
  disabled?: boolean;
  disabledReason?: string;
  onClick: () => void;
  icon: React.ReactNode;
  title: string;
  subtitle: React.ReactNode;
  badge?: React.ReactNode;
}> = ({ selected, disabled, disabledReason, onClick, icon, title, subtitle, badge }) => (
  <button
    type="button"
    onClick={onClick}
    disabled={disabled}
    title={disabled ? disabledReason : undefined}
    className={`w-full text-left flex items-center gap-3 p-3 rounded-xl border transition disabled:opacity-40 disabled:cursor-not-allowed ${
      selected
        ? "border-blue-400/60 bg-blue-600/15 shadow-[0_0_0_1px_rgb(169_144_255/0.25),0_8px_24px_-12px_rgb(117_82_245/0.6)]"
        : "border-white/[0.07] bg-white/[0.02] hover:border-white/20"
    }`}
  >
    <span className={`w-9 h-9 shrink-0 rounded-lg grid place-items-center ${selected ? "bg-blue-500/25 text-blue-200" : "bg-white/[0.04] text-gray-400"}`}>
      {icon}
    </span>
    <span className="min-w-0 flex-1">
      <span className="flex items-center gap-2">
        <span className="text-[13px] font-semibold text-gray-100 truncate">{title}</span>
        {badge}
      </span>
      <span className="block text-[11px] text-gray-500 truncate">{disabled && disabledReason ? disabledReason : subtitle}</span>
    </span>
    <span
      className={`w-5 h-5 shrink-0 rounded-full border grid place-items-center ${
        selected ? "border-blue-300 bg-blue-500 text-white" : "border-white/15"
      }`}
    >
      {selected && <Check className="w-3 h-3" />}
    </span>
  </button>
);

const TrialDot: React.FC<{ trial: TrialListItem; onClick: () => void }> = ({ trial, onClick }) => (
  <button
    onClick={(e) => {
      e.stopPropagation();
      onClick();
    }}
    title={`Trial ${trial.trial_index}: ${trial.success ? "passed" : `failed (${humanize(trial.failure_category || "failed")})`}. Click to open.`}
    aria-label={`Open trial ${trial.trial_index}`}
    className={`w-3.5 h-3.5 rounded-[4px] transition hover:scale-125 ${
      trial.success ? "bg-emerald-400 shadow-[0_0_8px_rgb(198_242_107/0.5)]" : "bg-rose-500 shadow-[0_0_8px_rgb(255_79_110/0.5)]"
    }`}
  />
);

// ---------------- Page ----------------

export const RunEvaluations: React.FC<RunEvaluationsProps> = ({ onSelectTrial }) => {
  const session = useSession();
  const role = session?.role;

  // Data
  const [runs, setRuns] = useState<EvaluationRunSummary[]>([]);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [trials, setTrials] = useState<TrialListItem[]>([]);
  const [trialsTotal, setTrialsTotal] = useState(0);
  const [loadingTrials, setLoadingTrials] = useState(false);

  // Launcher
  const [agentId, setAgentId] = useState("v1.0.0-baseline");
  const [datasetId, setDatasetId] = useState(BUILTIN_DATASET_ID);
  const [split, setSplit] = useState<Split>("dev");
  const [trialsPerTask, setTrialsPerTask] = useState(2);
  const [limitTasks, setLimitTasks] = useState(true);
  const [taskLimit, setTaskLimit] = useState(25);
  const [useMock, setUseMock] = useState(true);
  const [runName, setRunName] = useState("");
  const [isExecuting, setIsExecuting] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [launchError, setLaunchError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  // Results filters
  const [outcome, setOutcome] = useState<"all" | "passed" | "failed">("all");
  const [search, setSearch] = useState("");

  const selectedAgent = agents.find((a) => a.id === agentId);
  const isHttpAgent = selectedAgent?.agent_type === "http";
  const selectedDataset = datasets.find((d) => d.id === datasetId);
  const mockAllowed = !isHttpAgent && datasetId === BUILTIN_DATASET_ID;
  const isLive = !(mockAllowed && useMock);

  const splitCount = (d: DatasetInfo | undefined, s: Split) =>
    !d ? 0 : s === "dev" ? d.dev_count : s === "holdout" ? d.holdout_count : d.task_count;
  const tasksInSplit = splitCount(selectedDataset, split);
  const tasksToRun = limitTasks ? Math.min(taskLimit, tasksInSplit) : tasksInSplit;
  const totalCalls = tasksToRun * trialsPerTask;

  // What stops the user from launching, in plain words
  const blocker = !session
    ? "Sign in (top right) as a reviewer or admin to start runs."
    : role === "viewer"
    ? "Your account can view results but not start runs."
    : isLive && role !== "admin"
    ? "Live runs call a real model or endpoint, so they need an admin account. Use mock mode instead."
    : tasksToRun === 0
    ? "This split has no tasks. Pick another split."
    : null;

  // ---------- loading ----------
  const loadRuns = async (selectId?: string) => {
    try {
      const data = await api.listRuns();
      setRuns(data);
      if (selectId) setSelectedRunId(selectId);
      else if (data.length > 0 && !selectedRunId) setSelectedRunId(data[0].id);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadRuns();
    Promise.all([api.listAgents(), api.listDatasets()])
      .then(([a, d]) => {
        setAgents(a);
        setDatasets(d);
      })
      .catch((err) => console.error(err));
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, []);

  useEffect(() => {
    if (!selectedRunId) return;
    setLoadingTrials(true);
    api
      .listRunTrials(selectedRunId, 1, 200)
      .then((res) => {
        setTrials(res.trials);
        setTrialsTotal(res.total);
      })
      .catch((err) => console.error(err))
      .finally(() => setLoadingTrials(false));
  }, [selectedRunId]);

  // Keep the dataset valid for the chosen agent (HTTP agents can't run the built-in set)
  useEffect(() => {
    if (!datasets.length) return;
    const ok = datasets.some((d) => d.id === datasetId && !(isHttpAgent && d.builtin));
    if (!ok) {
      const first = datasets.find((d) => !(isHttpAgent && d.builtin));
      if (first) setDatasetId(first.id);
    }
  }, [agentId, datasets]);

  // ---------- launching ----------
  const handleStartRun = async () => {
    if (blocker) return;
    setLaunchError(null);
    setIsExecuting(true);
    setElapsed(0);
    const started = Date.now();
    timer.current = window.setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    try {
      const name =
        runName.trim() ||
        `${agentId} · ${selectedDataset?.name ?? datasetId} · ${split} · ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
      const res = await api.createRun({
        run_name: name.slice(0, 120),
        agent_version_id: agentId,
        dataset_id: datasetId,
        split,
        trials_per_task: trialsPerTask,
        use_mock: mockAllowed && useMock,
        task_limit: limitTasks ? taskLimit : undefined
      });
      setRunName("");
      setOutcome("all");
      setSearch("");
      await loadRuns(res.run_id);
    } catch (err: any) {
      setLaunchError(err.message);
    } finally {
      if (timer.current) window.clearInterval(timer.current);
      setIsExecuting(false);
    }
  };

  // ---------- results ----------
  const selectedRun = runs.find((r) => r.id === selectedRunId);
  const passed = trials.filter((t) => t.success).length;
  const failed = trials.length - passed;

  // Group trials by task so each task is one row with a dot per trial
  const taskRows = useMemo(() => {
    const byTask = new Map<string, TrialListItem[]>();
    for (const t of trials) {
      if (!byTask.has(t.task_id)) byTask.set(t.task_id, []);
      byTask.get(t.task_id)!.push(t);
    }
    const q = search.trim().toLowerCase();
    return [...byTask.entries()]
      .map(([taskId, ts]) => ({
        taskId,
        trials: ts.sort((a, b) => a.trial_index - b.trial_index),
        passed: ts.filter((t) => t.success).length,
        categories: [...new Set(ts.map((t) => t.failure_category).filter(Boolean))] as string[],
        latency: ts.reduce((s, t) => s + t.latency_ms, 0) / ts.length,
        answer: ts.find((t) => !t.success)?.final_answer ?? ts[0]?.final_answer ?? ""
      }))
      .filter((r) =>
        outcome === "passed" ? r.passed === r.trials.length : outcome === "failed" ? r.passed < r.trials.length : true
      )
      .filter((r) => !q || r.taskId.toLowerCase().includes(q) || r.answer.toLowerCase().includes(q))
      .sort((a, b) => a.passed / a.trials.length - b.passed / b.trials.length || a.taskId.localeCompare(b.taskId));
  }, [trials, outcome, search]);

  const openTask = (row: { trials: TrialListItem[] }) => {
    const target = row.trials.find((t) => !t.success) ?? row.trials[0];
    if (target) onSelectTrial(target.id);
  };

  // ---------------- render ----------------
  return (
    <div className="p-4 sm:p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Run an evaluation</h1>
          <p className="text-sm text-gray-400 mt-1">Pick an agent and a dataset, choose how thoroughly to test, and start.</p>
        </div>
      </div>

      {/* ================= Launcher ================= */}
      <section className="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
        <div className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-white/[0.06]">
          {/* 1. Agent */}
          <div className="p-5">
            <StepLabel n={1} title="Agent" hint="What you're testing" />
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {agents.length === 0 && <div className="text-xs text-gray-500">Loading agents…</div>}
              {agents.map((a) => (
                <ChoiceCard
                  key={a.id}
                  selected={a.id === agentId}
                  onClick={() => setAgentId(a.id)}
                  icon={a.agent_type === "http" ? <Bot className="w-4 h-4" /> : <Cpu className="w-4 h-4" />}
                  title={a.id}
                  subtitle={a.agent_type === "http" ? "Your agent over HTTP" : `Model · ${a.model_name}`}
                  badge={
                    a.is_active ? (
                      <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-emerald-400/15 text-emerald-300">active</span>
                    ) : undefined
                  }
                />
              ))}
            </div>
          </div>

          {/* 2. Dataset */}
          <div className="p-5">
            <StepLabel n={2} title="Dataset" hint="The tasks it will be tested on" />
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {datasets.map((d) => {
                const blocked = isHttpAgent && d.builtin;
                return (
                  <ChoiceCard
                    key={d.id}
                    selected={d.id === datasetId}
                    disabled={blocked}
                    disabledReason="Needs this app's built-in tools: use an LLM agent"
                    onClick={() => setDatasetId(d.id)}
                    icon={<Database className="w-4 h-4" />}
                    title={d.name}
                    subtitle={`${d.task_count} tasks · ${d.dev_count} dev · ${d.holdout_count} holdout`}
                    badge={
                      d.builtin ? (
                        <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-white/[0.06] text-gray-400">built-in</span>
                      ) : undefined
                    }
                  />
                );
              })}
            </div>
          </div>

          {/* 3. Settings */}
          <div className="p-5 space-y-4">
            <StepLabel n={3} title="Settings" hint="How thoroughly to test" />

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs text-gray-300">Tasks</span>
                <span className="text-[10px] text-gray-500">tune on dev, confirm on holdout</span>
              </div>
              <Segmented<Split>
                value={split}
                onChange={setSplit}
                options={[
                  { value: "dev", label: <>Dev <span className="font-mono opacity-60">{splitCount(selectedDataset, "dev")}</span></> },
                  { value: "holdout", label: <>Holdout <span className="font-mono opacity-60">{splitCount(selectedDataset, "holdout")}</span></> },
                  { value: "all", label: <>All <span className="font-mono opacity-60">{splitCount(selectedDataset, "all")}</span></> }
                ]}
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs text-gray-300">Tries per task</span>
                <span className="text-[10px] text-gray-500">
                  {trialsPerTask === 1 ? "fastest" : trialsPerTask === 2 ? "catches flaky answers" : "enables pass@4 / pass^4"}
                </span>
              </div>
              <Segmented<number>
                value={trialsPerTask}
                onChange={setTrialsPerTask}
                options={[
                  { value: 1, label: "1" },
                  { value: 2, label: "2" },
                  { value: 4, label: "4" }
                ]}
              />
            </div>

            <div>
              <label className="flex items-center justify-between gap-3 text-xs text-gray-300">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={limitTasks}
                    onChange={(e) => setLimitTasks(e.target.checked)}
                    className="accent-[#8f70ff]"
                  />
                  Only the first
                </span>
                <span className="flex items-center gap-1.5">
                  <input
                    type="number"
                    min={1}
                    max={500}
                    disabled={!limitTasks}
                    value={taskLimit}
                    onChange={(e) => setTaskLimit(Math.max(1, Math.min(500, Number(e.target.value) || 1)))}
                    className="w-16 bg-gray-950 border border-white/10 rounded-md px-2 py-1 text-xs text-right font-mono disabled:opacity-40"
                  />
                  <span className="text-gray-500">tasks</span>
                </span>
              </label>
            </div>

            {mockAllowed ? (
              <label className="flex items-start gap-2.5 p-2.5 rounded-lg border border-white/[0.06] bg-white/[0.02] cursor-pointer">
                <input type="checkbox" checked={useMock} onChange={(e) => setUseMock(e.target.checked)} className="mt-0.5 accent-[#8f70ff]" />
                <span className="text-xs leading-snug">
                  <span className="text-gray-100 font-medium">Mock mode</span>
                  <span className="block text-[11px] text-gray-500">
                    A scripted agent: free, instant, no API key. Untick to call the real model.
                  </span>
                </span>
              </label>
            ) : (
              <div className="flex items-start gap-2 p-2.5 rounded-lg border border-amber-400/20 bg-amber-400/[0.05] text-[11px] text-amber-200/90">
                <Info className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                <span>
                  Live run: {isHttpAgent ? "calls your agent's endpoint" : "calls the real model"} for every task.
                </span>
              </div>
            )}

            <details className="text-xs">
              <summary className="cursor-pointer text-gray-400 hover:text-gray-200">Name this run (optional)</summary>
              <input
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
                maxLength={120}
                placeholder="e.g. new prompt v2"
                className="mt-2 w-full bg-gray-950 border border-white/10 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-400"
              />
            </details>
          </div>
        </div>

        {/* Summary + launch */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 px-5 py-4 border-t border-white/[0.06] bg-black/20">
          <div className="text-sm">
            {isExecuting ? (
              <span className="flex items-center gap-2 text-gray-200">
                <RotateCw className="w-4 h-4 animate-spin text-blue-300" />
                Running {tasksToRun} tasks × {trialsPerTask}…
                <span className="font-mono text-gray-400">{elapsed}s</span>
                <span className="text-gray-500 text-xs">(keep this tab open)</span>
              </span>
            ) : blocker ? (
              <span className="flex items-center gap-2 text-gray-400">
                <Lock className="w-4 h-4 text-gray-500" />
                {blocker}
              </span>
            ) : (
              <span className="text-gray-300">
                <span className="font-mono text-white">{tasksToRun}</span> tasks ×{" "}
                <span className="font-mono text-white">{trialsPerTask}</span> {trialsPerTask === 1 ? "try" : "tries"} ={" "}
                <span className="font-mono text-blue-300">{totalCalls}</span> agent calls
                <span className="text-gray-500"> · {isLive ? "live" : "mock, free"}</span>
              </span>
            )}
            {launchError && (
              <div className="mt-2 flex items-start gap-2 text-xs text-rose-300">
                <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                {launchError}
              </div>
            )}
          </div>
          <button
            onClick={handleStartRun}
            disabled={isExecuting || !!blocker}
            className="bg-blue-600 hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed text-white px-6 py-2.5 rounded-xl text-sm font-semibold transition inline-flex items-center justify-center gap-2 shrink-0"
          >
            {isExecuting ? <RotateCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4 fill-current" />}
            {isExecuting ? "Running…" : "Start run"}
          </button>
        </div>
      </section>

      {/* ================= Results ================= */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* History */}
        <div className="lg:col-span-4 bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between px-1 mb-3">
            <div className="eyebrow">Run history</div>
            <button onClick={() => loadRuns()} className="text-gray-500 hover:text-white p-1" title="Refresh" aria-label="Refresh runs">
              <RotateCw className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="space-y-1.5 max-h-[640px] overflow-y-auto pr-1">
            {runs.length === 0 && (
              <div className="text-center py-10 text-xs text-gray-500">
                <FlaskConical className="w-6 h-6 mx-auto mb-2 text-gray-600" />
                No runs yet. Start one above.
              </div>
            )}
            {runs.map((r) => {
              const active = r.id === selectedRunId;
              const rate = r.success_rate;
              return (
                <button
                  key={r.id}
                  onClick={() => {
                    setSelectedRunId(r.id);
                    setOutcome("all");
                    setSearch("");
                  }}
                  className={`w-full text-left p-3 rounded-lg border transition ${
                    active ? "border-blue-400/50 bg-blue-600/10" : "border-transparent hover:bg-white/[0.03]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-medium text-gray-100 truncate">{r.name}</span>
                    <span
                      className={`font-mono text-xs font-semibold ${
                        r.status === "FAILED" ? "text-rose-400" : rate === null ? "text-gray-500" : rate >= 0.8 ? "text-emerald-400" : rate >= 0.5 ? "text-amber-400" : "text-rose-400"
                      }`}
                    >
                      {r.status === "FAILED" ? "failed" : pct(rate)}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1 rounded-full bg-white/[0.06] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-blue-500 to-emerald-400"
                      style={{ width: `${(rate ?? 0) * 100}%` }}
                    />
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[10px] text-gray-500 font-mono">
                    <span className="truncate">
                      {r.agent_version} · {r.dataset_id && r.dataset_id !== BUILTIN_DATASET_ID ? r.dataset_id : "support"} · {r.split}
                    </span>
                    <span className="shrink-0 pl-2">{timeAgo(r.created_at)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Selected run */}
        <div className="lg:col-span-8 bg-gray-900 border border-gray-800 rounded-xl p-5">
          {!selectedRun ? (
            <div className="text-center py-16 text-sm text-gray-500">Select a run to see its results.</div>
          ) : (
            <>
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="eyebrow">Results</div>
                  <h2 className="text-lg font-semibold text-white truncate">{selectedRun.name}</h2>
                  <div className="text-[11px] text-gray-500 font-mono mt-0.5">
                    {selectedRun.agent_version} · {selectedRun.split} · {selectedRun.trials_per_task} tries/task · {timeAgo(selectedRun.created_at)}
                  </div>
                </div>
                <div className="flex gap-2 shrink-0">
                  {[
                    { label: "success", value: pct(selectedRun.success_rate, 1), cls: "text-white" },
                    { label: "passed", value: String(passed), cls: "text-emerald-400" },
                    { label: "failed", value: String(failed), cls: failed ? "text-rose-400" : "text-gray-500" }
                  ].map((s) => (
                    <div key={s.label} className="px-3 py-2 rounded-lg bg-white/[0.03] border border-white/[0.06] text-center min-w-[70px]">
                      <div className={`font-mono text-lg font-bold ${s.cls}`}>{s.value}</div>
                      <div className="eyebrow !text-[9px]">{s.label}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="mt-5 flex flex-col sm:flex-row gap-2">
                <div className="sm:w-64">
                  <Segmented
                    value={outcome}
                    onChange={setOutcome}
                    options={[
                      { value: "all", label: "All" },
                      { value: "failed", label: <>Failed <span className="font-mono opacity-60">{new Set(trials.filter((t) => !t.success).map((t) => t.task_id)).size}</span></> },
                      { value: "passed", label: "Passed" }
                    ]}
                  />
                </div>
                <div className="relative flex-1">
                  <Search className="w-3.5 h-3.5 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search task ID or answer…"
                    className="w-full bg-gray-950/80 border border-white/[0.06] rounded-lg pl-9 pr-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-400/60"
                  />
                </div>
              </div>

              {trialsTotal > trials.length && (
                <p className="mt-2 text-[11px] text-amber-300/80">Showing the first {trials.length} of {trialsTotal} trials.</p>
              )}

              <div className="mt-4 space-y-1.5 max-h-[520px] overflow-y-auto pr-1">
                {loadingTrials ? (
                  <div className="text-center py-10 text-xs text-gray-500">Loading trials…</div>
                ) : taskRows.length === 0 ? (
                  <div className="text-center py-10 text-xs text-gray-500">
                    {outcome === "failed" && !search ? (
                      <span className="inline-flex items-center gap-2">
                        <Sparkles className="w-4 h-4 text-emerald-400" /> No failures in this run.
                      </span>
                    ) : (
                      "No tasks match."
                    )}
                  </div>
                ) : (
                  taskRows.map((row) => {
                    const allPassed = row.passed === row.trials.length;
                    return (
                      <div
                        key={row.taskId}
                        role="button"
                        tabIndex={0}
                        onClick={() => openTask(row)}
                        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && openTask(row)}
                        className="group flex items-center gap-4 p-3 rounded-lg border border-white/[0.05] bg-white/[0.015] hover:border-blue-400/40 hover:bg-blue-600/[0.06] cursor-pointer transition"
                      >
                        <div className="w-28 shrink-0">
                          <div className="font-mono text-[13px] font-semibold text-gray-100 truncate">{row.taskId}</div>
                          <div className={`text-[10px] font-mono ${allPassed ? "text-emerald-400/80" : "text-rose-400/80"}`}>
                            {row.passed}/{row.trials.length} passed
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          {row.trials.map((t) => (
                            <TrialDot key={t.id} trial={t} onClick={() => onSelectTrial(t.id)} />
                          ))}
                        </div>
                        <div className="flex-1 min-w-0">
                          {row.categories.length ? (
                            <div className="flex flex-wrap gap-1">
                              {row.categories.map((c) => (
                                <span
                                  key={c}
                                  title={explainFailure(c)}
                                  className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/10 text-rose-300 border border-rose-500/20"
                                >
                                  {humanize(c)}
                                </span>
                              ))}
                            </div>
                          ) : null}
                          <div className="text-[11px] text-gray-500 truncate mt-0.5">"{row.answer}"</div>
                        </div>
                        <div className="hidden sm:block text-[10px] font-mono text-gray-500 shrink-0 w-14 text-right">
                          {row.latency.toFixed(0)}ms
                        </div>
                        <ChevronRight className="w-4 h-4 text-gray-600 group-hover:text-blue-300 shrink-0" />
                      </div>
                    );
                  })
                )}
              </div>
              <p className="mt-3 text-[10px] text-gray-600">
                Each square is one try: green passed, red failed. Click a task to open its first failure, or a square for that exact try.
              </p>
            </>
          )}
        </div>
      </section>
    </div>
  );
};
