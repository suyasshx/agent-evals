import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  XCircle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  User,
  Bot,
  Wrench,
  Brain,
  Copy,
  Check,
  Database,
  Target,
  Route as RouteIcon,
  ScanSearch,
  Scale,
  Clock,
  Coins,
  Hash,
  Activity
} from "lucide-react";
import { api } from "../api/client";
import { explainFailure, humanize } from "../lib/format";
import { ToolCall, TrialDetail, TrialListItem } from "../types";

interface TrajectoryViewerProps {
  trialId: string | null;
  onBack?: () => void;
}

// ---------------- helpers ----------------

const Pill: React.FC<{ ok: boolean; okText?: string; badText?: string; warn?: boolean }> = ({
  ok,
  okText = "pass",
  badText = "fail",
  warn
}) => (
  <span
    className={`inline-flex items-center gap-1.5 text-xs font-mono ${
      ok ? "text-emerald-400" : warn ? "text-amber-400" : "text-rose-400"
    }`}
  >
    <span className={`w-1.5 h-1.5 rounded-full ${ok ? "bg-emerald-400" : warn ? "bg-amber-400" : "bg-rose-400"}`} />
    {ok ? okText : badText}
  </span>
);

const CopyButton: React.FC<{ text: string }> = ({ text }) => {
  const [done, setDone] = useState(false);
  return (
    <button
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1200);
        });
      }}
      className="text-gray-500 hover:text-gray-100 p-1 rounded transition-colors"
      title="Copy"
      aria-label="Copy JSON"
    >
      {done ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
    </button>
  );
};

const JsonBlock: React.FC<{ label: string; value: unknown; tone?: "neutral" | "good" | "bad" }> = ({ label, value, tone = "neutral" }) => {
  const text = JSON.stringify(value ?? null, null, 2);
  const color = tone === "good" ? "text-emerald-200/90" : tone === "bad" ? "text-rose-200/90" : "text-gray-300";
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <span className="eyebrow">{label}</span>
        <CopyButton text={text} />
      </div>
      <pre className={`text-[11px] leading-relaxed ${color} bg-gray-950 border border-white/[0.05] rounded-lg p-3 overflow-x-auto max-h-72`}>
        {text}
      </pre>
    </div>
  );
};

function toolStatus(tc: ToolCall): "ok" | "error" | "neutral" {
  if (tc.error) return "error";
  const s = (tc.result as any)?.status;
  if (s === "success") return "ok";
  if (s === "error" || s === "failed") return "error";
  return "neutral";
}

function argsPreview(args: Record<string, any> | undefined): string {
  if (!args) return "";
  return Object.entries(args)
    .map(([k, v]) => `${k}=${typeof v === "string" ? JSON.stringify(v) : JSON.stringify(v)}`)
    .join(", ")
    .slice(0, 120);
}

const ToolCallCard: React.FC<{ tc: ToolCall; defaultOpen: boolean }> = ({ tc, defaultOpen }) => {
  const [open, setOpen] = useState(defaultOpen);
  const status = toolStatus(tc);
  return (
    <div
      className={`rounded-xl border transition-colors ${
        status === "error" ? "border-rose-500/30 bg-rose-500/[0.04]" : "border-white/[0.06] bg-gray-950/60"
      }`}
    >
      <button onClick={() => setOpen((v) => !v)} className="w-full flex items-center gap-3 px-3.5 py-2.5 text-left">
        <Wrench className={`w-4 h-4 shrink-0 ${status === "error" ? "text-rose-400" : "text-gray-500"}`} />
        <span className="font-mono text-[13px] text-gray-100 shrink-0">{tc.tool_name}</span>
        <span className="font-mono text-[11px] text-gray-500 truncate flex-1">({argsPreview(tc.arguments)})</span>
        {status === "ok" && <Pill ok okText="ok" />}
        {status === "error" && <Pill ok={false} badText="error" />}
        <ChevronDown className={`w-4 h-4 text-gray-500 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="px-3.5 pb-3.5 grid grid-cols-1 md:grid-cols-2 gap-3">
          <JsonBlock label="Arguments" value={tc.arguments} />
          <JsonBlock
            label={tc.error ? "Error" : "Result"}
            value={tc.error ? tc.error : tc.result}
            tone={status === "error" ? "bad" : status === "ok" ? "good" : "neutral"}
          />
        </div>
      )}
    </div>
  );
};

const Bubble: React.FC<{ who: "user" | "agent"; label: string; children: React.ReactNode; highlight?: "pass" | "fail" }> = ({
  who,
  label,
  children,
  highlight
}) => (
  <div className="flex gap-3">
    <div
      className={`w-8 h-8 shrink-0 rounded-full grid place-items-center ${
        who === "user" ? "bg-gray-800 text-gray-400" : "bg-gray-800 text-gray-100"
      }`}
    >
      {who === "user" ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
    </div>
    <div className="flex-1 min-w-0">
      <div className="eyebrow mb-1">{label}</div>
      <div
        className={`rounded-2xl rounded-tl-sm px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap break-words ${
          who === "user"
            ? "bg-white/[0.04] border border-white/[0.06] text-gray-100"
            : highlight === "fail"
            ? "bg-rose-500/[0.07] border border-rose-500/25 text-gray-50"
            : highlight === "pass"
            ? "bg-emerald-400/[0.06] border border-emerald-400/25 text-gray-50"
            : "bg-gray-800 border border-white/[0.06] text-gray-50"
        }`}
      >
        {children}
      </div>
    </div>
  </div>
);

const CheckSection: React.FC<{
  icon: React.ReactNode;
  title: string;
  ok: boolean;
  warn?: boolean;
  okText?: string;
  badText?: string;
  children?: React.ReactNode;
  defaultOpen?: boolean;
}> = ({ icon, title, ok, warn, okText, badText, children, defaultOpen }) => {
  const [open, setOpen] = useState(defaultOpen ?? !ok);
  return (
    <div className="border-b border-white/[0.05] last:border-0">
      <button onClick={() => setOpen((v) => !v)} className="w-full flex items-center gap-2.5 py-3 text-left">
        <span className="text-gray-500">{icon}</span>
        <span className="text-[13px] font-medium text-gray-100 flex-1">{title}</span>
        <Pill ok={ok} warn={warn} okText={okText} badText={badText} />
        <ChevronDown className={`w-3.5 h-3.5 text-gray-500 transition-colors ${open ? "rotate-180" : ""}`} />
      </button>
      {open && children && <div className="pb-3 pl-7 text-xs text-gray-400 space-y-1.5">{children}</div>}
    </div>
  );
};

function renderExpectedValue(v: unknown): React.ReactNode {
  if (Array.isArray(v)) {
    if (v.length === 0) return <span className="text-gray-500">none</span>;
    if (v.every((x) => typeof x === "string")) {
      return (
        <span className="flex flex-wrap gap-1">
          {(v as string[]).map((x) => (
            <span key={x} className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-white/[0.05] text-gray-200">
              {x}
            </span>
          ))}
        </span>
      );
    }
    return <code className="text-[11px] text-gray-300 break-all">{JSON.stringify(v)}</code>;
  }
  if (v && typeof v === "object") return <code className="text-[11px] text-gray-300 break-all">{JSON.stringify(v)}</code>;
  if (typeof v === "boolean") return <span className="font-mono text-gray-200">{v ? "yes" : "no"}</span>;
  return <span className="font-mono text-gray-200">{String(v).replace(/_/g, " ")}</span>;
}

// ---------------- page ----------------

export const TrajectoryViewer: React.FC<TrajectoryViewerProps> = ({ trialId, onBack }) => {
  const [currentId, setCurrentId] = useState<string | null>(trialId);
  const [trial, setTrial] = useState<TrialDetail | null>(null);
  const [siblings, setSiblings] = useState<TrialListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setCurrentId(trialId), [trialId]);

  useEffect(() => {
    if (!currentId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getTrialDetails(currentId)
      .then((data) => {
        if (!cancelled) setTrial(data);
      })
      .catch((err) => !cancelled && setError(err.message || "Failed to load trial."))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [currentId]);

  // Load the run's other trials once per run, for previous / next
  const runId = trial?.run_id;
  useEffect(() => {
    if (!runId) return;
    api
      .listRunTrials(runId, 1, 200)
      .then((res) =>
        setSiblings(
          [...res.trials].sort((a, b) => a.task_id.localeCompare(b.task_id) || a.trial_index - b.trial_index)
        )
      )
      .catch(() => setSiblings([]));
  }, [runId]);

  const index = siblings.findIndex((t) => t.id === currentId);
  const go = useCallback(
    (delta: number) => {
      const next = siblings[index + delta];
      if (next) {
        setCurrentId(next.id);
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    },
    [siblings, index]
  );
  const nextFailure = useMemo(() => {
    for (let i = 1; i <= siblings.length; i++) {
      const t = siblings[(index + i) % siblings.length];
      if (t && !t.success && t.id !== currentId) return t;
    }
    return null;
  }, [siblings, index, currentId]);

  // ← / → step through trials (ignored while typing)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)) return;
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  if (!trialId && !currentId) {
    return (
      <div className="max-w-xl mx-auto my-16 px-4">
        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-10 text-center">
          <div className="flex justify-center gap-1.5 mb-5" aria-hidden="true">
            <span className="tick tick-pass" />
            <span className="tick tick-pass" />
            <span className="tick tick-fail" />
            <span className="tick tick-pass" />
          </div>
          <h2 className="text-lg font-medium text-gray-100 mb-1">Pick a trial to inspect</h2>
          <p className="text-sm text-gray-400 mb-6">
            Open any task from a run's results (or from Failure Analysis) to see exactly what the agent did and why it was graded that way.
          </p>
          {onBack && (
            <button onClick={onBack} className="bg-blue-600 h-10 px-5 rounded-lg text-sm font-medium transition-colors">
              Go to Run Evals
            </button>
          )}
        </div>
      </div>
    );
  }

  if (loading && !trial) {
    return <div className="p-16 text-center text-sm text-gray-400">Loading trace</div>;
  }

  if (error || !trial) {
    return (
      <div className="max-w-xl mx-auto my-16 p-6 bg-gray-900 border border-rose-500/30 rounded-xl text-sm text-rose-300">
        Couldn't load this trial: {error || "not found"}
      </div>
    );
  }

  const g = trial.grader_results || ({} as TrialDetail["grader_results"]);
  const outcome = g?.outcome_grader;
  const traj = g?.trajectory_grader;
  const hall = g?.hallucination_analysis;
  const judge = g?.llm_judge;
  const steps = trial.trajectory || [];
  const toolCount = steps.reduce((n, s) => n + (s.tool_calls?.length || 0), 0);
  const finalStep = [...steps].reverse().find((s) => s.assistant_message);
  const finalAnswer = trial.final_answer || finalStep?.assistant_message || "";
  const expected = trial.task_expected || {};
  const claims: any[] = hall?.claims || [];

  return (
    <div className={`p-4 sm:p-8 max-w-7xl mx-auto space-y-5 transition-opacity ${loading ? "opacity-60" : ""}`}>
      {/* ---------- nav bar ---------- */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {onBack ? (
          <button onClick={onBack} className="inline-flex items-center gap-1.5 text-[13px] text-gray-400 hover:text-gray-100 transition-colors">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to results
          </button>
        ) : (
          <span />
        )}
        {siblings.length > 1 && index >= 0 && (
          <div className="flex items-center gap-2">
            {nextFailure && (
              <button
                onClick={() => setCurrentId(nextFailure.id)}
                className="h-8 text-xs px-3 rounded-lg border border-white/[0.08] bg-gray-900 text-gray-100 hover:bg-gray-800 transition-colors inline-flex items-center gap-2"
              >
                <span className="tick tick-fail !w-2 !h-2" aria-hidden="true" />
                Next failure
              </button>
            )}
            <div className="flex items-center rounded-lg border border-white/[0.08] overflow-hidden">
              <button
                onClick={() => go(-1)}
                disabled={index <= 0}
                className="h-8 w-8 grid place-items-center text-gray-400 hover:text-gray-100 hover:bg-white/[0.04] disabled:opacity-30 transition-colors"
                aria-label="Previous trial"
                title="Previous (←)"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="px-2 text-xs font-mono text-gray-400 tabular-nums">
                {index + 1} / {siblings.length}
              </span>
              <button
                onClick={() => go(1)}
                disabled={index >= siblings.length - 1}
                className="h-8 w-8 grid place-items-center text-gray-400 hover:text-gray-100 hover:bg-white/[0.04] disabled:opacity-30 transition-colors"
                aria-label="Next trial"
                title="Next (→)"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* ---------- verdict ---------- */}
      <section
        className={`relative overflow-hidden rounded-2xl border bg-gray-900 p-6 border-gray-800 border-l-2 ${
          trial.success ? "border-l-emerald-500" : "border-l-rose-500"
        }`}
      >
        <div className="relative flex flex-col md:flex-row md:items-center gap-6">
          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-gray-500">
              <span className="font-mono text-gray-300">{trial.task_id}</span>
              <span>try {trial.trial_index}</span>
              {trial.run_name && <span className="truncate">{trial.run_name}</span>}
            </div>
            <h1 className={`text-2xl font-medium mt-2 flex items-center gap-2.5 text-gray-100`}>
              {trial.success ? (
                <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
              ) : (
                <XCircle className="w-6 h-6 text-rose-400 shrink-0" />
              )}
              {trial.success
                ? "Passed every check"
                : (() => {
                    const t = humanize(trial.failure_category || "failed");
                    return t.charAt(0).toUpperCase() + t.slice(1);
                  })()}
            </h1>
            <p className="text-sm text-gray-400 mt-2 max-w-2xl">
              {trial.success
                ? "The answer, the tools it used and the facts it stated all checked out."
                : explainFailure(trial.failure_category) || "One or more checks failed. See below for details."}
            </p>
            {(() => {
              const tries = siblings.filter((t) => t.task_id === trial.task_id);
              if (tries.length < 2) return null;
              return (
                <div className="mt-4 flex items-center gap-2 text-xs text-gray-500">
                  <span>All tries of this task</span>
                  <div className="flex items-center gap-1.5">
                    {tries.map((t) => (
                      <button
                        key={t.id}
                        onClick={() => setCurrentId(t.id)}
                        title={`Try ${t.trial_index}: ${t.success ? "passed" : "failed"}`}
                        aria-label={`Open try ${t.trial_index}`}
                        className={`tick ${t.success ? "tick-pass" : "tick-fail"} ${
                          t.id === currentId ? "outline outline-2 outline-offset-2 outline-gray-300" : "opacity-70 hover:opacity-100"
                        } transition-opacity`}
                      />
                    ))}
                  </div>
                </div>
              );
            })()}
          </div>
          <div className="grid grid-cols-4 md:grid-cols-2 gap-2 shrink-0">
            {[
              { icon: Clock, label: "latency", value: `${trial.latency_ms.toFixed(0)} ms` },
              { icon: Wrench, label: "tool calls", value: String(toolCount) },
              { icon: Hash, label: "tokens", value: String(trial.total_tokens) },
              { icon: Coins, label: "cost", value: `$${trial.estimated_cost.toFixed(4)}` }
            ].map(({ icon: Icon, label, value }) => (
              <div key={label} className="px-3 py-2 rounded-lg bg-gray-950 border border-white/[0.06] min-w-[96px]">
                <div className="flex items-center gap-1.5 text-xs text-gray-500">
                  <Icon className="w-3.5 h-3.5" />
                  {label}
                </div>
                <div className="font-mono text-sm text-gray-100 mt-1 tabular-nums">{value}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* ---------- conversation ---------- */}
        <section className="lg:col-span-7 xl:col-span-8 bg-gray-900 border border-gray-800 rounded-2xl p-5 sm:p-6 space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-[15px] font-medium text-gray-100">What happened</h2>
              <div className="text-[13px] text-gray-500 mt-0.5">Every message and tool call, in order</div>
            </div>
            <span className="text-[11px] text-gray-500 font-mono">
              {trial.agent_version} {trial.dataset_id ? `· ${trial.dataset_id}` : ""}
            </span>
          </div>

          <Bubble who="user" label="Task">
            {trial.task_input || <span className="text-gray-500">The task text isn't available for this trial</span>}
          </Bubble>

          {steps.map((step, i) => {
            const isFinal = step === finalStep && !step.tool_calls?.length;
            if (isFinal) return null; // rendered below as the final answer
            return (
              <div key={i} className="relative pl-11">
                <div className="absolute left-4 top-0 bottom-0 w-px bg-white/[0.08]" />
                <div className="eyebrow mb-2 flex items-center gap-2">
                  <span className="font-mono">step {step.step_index}</span>
                </div>
                <div className="space-y-2">
                  {step.thought && (
                    <div className="flex gap-2 text-[13px] text-gray-400">
                      <Brain className="w-4 h-4 text-gray-500 shrink-0 mt-0.5" />
                      <span>{step.thought}</span>
                    </div>
                  )}
                  {step.tool_calls?.map((tc, j) => (
                    <ToolCallCard key={j} tc={tc} defaultOpen={toolStatus(tc) === "error"} />
                  ))}
                  {step.assistant_message && (
                    <div className="text-[13px] text-gray-300 bg-white/[0.03] rounded-lg px-3 py-2">{step.assistant_message}</div>
                  )}
                </div>
              </div>
            );
          })}

          {steps.length === 0 && <p className="text-xs text-gray-500 pl-11">No steps were recorded.</p>}

          <Bubble who="agent" label="Final answer" highlight={trial.success ? "pass" : "fail"}>
            {finalAnswer || <span className="text-gray-500">(no answer)</span>}
          </Bubble>
        </section>

        {/* ---------- why ---------- */}
        <aside className="lg:col-span-5 xl:col-span-4 space-y-5 lg:sticky lg:top-24">
          <section className="bg-gray-900 border border-gray-800 rounded-2xl p-5">
            <div className="eyebrow">Why it {trial.success ? "passed" : "failed"}</div>
            <h2 className="text-base font-semibold text-gray-100 mb-2">Checks</h2>

            <CheckSection icon={<Target className="w-4 h-4" />} title="Answer & outcome" ok={!!outcome?.passed}>
              {(outcome?.reasons || []).map((r: string, i: number) => (
                <p key={i}>• {r}</p>
              ))}
            </CheckSection>

            <CheckSection icon={<RouteIcon className="w-4 h-4" />} title="Tool use" ok={!!traj?.passed}>
              <p>
                Precision <span className="font-mono text-gray-200">{Math.round((traj?.tool_precision ?? 0) * 100)}%</span> · Recall{" "}
                <span className="font-mono text-gray-200">{Math.round((traj?.tool_recall ?? 0) * 100)}%</span>
                {traj?.has_loop ? <span className="text-rose-300"> · loop detected</span> : null}
              </p>
              {(traj?.reasons || []).map((r: string, i: number) => (
                <p key={i}>• {r}</p>
              ))}
            </CheckSection>

            <CheckSection
              icon={<ScanSearch className="w-4 h-4" />}
              title="Grounding"
              ok={!hall?.has_hallucination}
              okText="clean"
              badText={`${hall?.unsupported_claims_count ?? 0} unsupported`}
              defaultOpen={!!hall?.has_hallucination}
            >
              {claims.length === 0 ? (
                <p>No specific facts to verify.</p>
              ) : (
                claims.map((c, i) => (
                  <div key={i} className="flex items-start gap-2">
                    {c.status === "supported" ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 mt-0.5 shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400 mt-0.5 shrink-0" />
                    )}
                    <span>
                      <span className="text-gray-200">{c.claim_text}</span>
                      <span className="block text-[11px] text-gray-500">{c.evidence}</span>
                    </span>
                  </div>
                ))
              )}
            </CheckSection>

            {judge && (
              <CheckSection
                icon={<Scale className="w-4 h-4" />}
                title="LLM judge"
                ok={!!judge.overall_pass}
                warn
                defaultOpen={false}
              >
                {(["helpfulness", "policy_clarity", "factual_consistency"] as const).map((k) => (
                  <div key={k}>
                    <span className={judge[k]?.passed ? "text-emerald-300" : "text-amber-300"}>
                      {judge[k]?.passed ? "✓" : "✗"} {humanize(k)}
                    </span>
                    <span className="block text-[11px] text-gray-500">{judge[k]?.explanation}</span>
                  </div>
                ))}
                <p className="text-[11px] text-gray-600 font-mono">judge: {judge.judge_model} · advisory, not part of pass/fail</p>
              </CheckSection>
            )}
          </section>

          {Object.keys(expected).length > 0 && (
            <section className="bg-gray-900 border border-gray-800 rounded-2xl p-5">
              <div className="eyebrow">The task asked for</div>
              <h2 className="text-base font-semibold text-gray-100 mb-3">Expectations</h2>
              <dl className="space-y-2.5">
                {Object.entries(expected).map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[110px_1fr] gap-2 text-xs items-start">
                    <dt className="text-gray-500 capitalize">{humanize(k)}</dt>
                    <dd>{renderExpectedValue(v)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {trial.actual_db_state && Object.keys(trial.actual_db_state).length > 0 && (
            <details className="bg-gray-900 border border-gray-800 rounded-2xl p-5 group">
              <summary className="cursor-pointer list-none flex items-center gap-2 text-sm font-semibold text-gray-100">
                <Database className="w-4 h-4 text-gray-500" />
                Database afterwards
                <ChevronDown className="w-3.5 h-3.5 text-gray-500 ml-auto group-open:rotate-180 transition-colors" />
              </summary>
              <div className="mt-3">
                <JsonBlock label="State" value={trial.actual_db_state} />
              </div>
            </details>
          )}
        </aside>
      </div>
    </div>
  );
};
