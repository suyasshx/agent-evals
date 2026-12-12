import React, { useEffect, useState } from "react";
import { RefreshCw, ArrowRight, ArrowUpRight } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell, LabelList } from "recharts";
import { api } from "../api/client";
import { DashboardOverview } from "../types";

interface OverviewProps {
  onSelectTrial?: (trialId: string) => void;
  onNavigateTab: (tab: any) => void;
}

const pct = (v: number | undefined | null, digits = 1) => `${((v ?? 0) * 100).toFixed(digits)}%`;
const clamp01 = (x: number) => Math.max(0, Math.min(1, x));

// ---------------- Small building blocks ----------------

/**
 * The main reading: task success on a 0–100 scale, with the 95% confidence interval
 * drawn as a band around the marker, like a measurement with its error bar.
 */
const ReliabilityScale: React.FC<{ value: number; lower?: number; upper?: number }> = ({ value, lower, upper }) => {
  const v = clamp01(value);
  const lo = clamp01(lower ?? value);
  const hi = clamp01(upper ?? value);
  return (
    <div className="w-full">
      <div className="relative h-12">
        {/* ticks every 5%, labels every 25% */}
        {Array.from({ length: 21 }).map((_, i) => (
          <span
            key={i}
            className={`absolute bottom-0 w-px ${i % 5 === 0 ? "h-4 bg-white/25" : "h-2 bg-white/10"}`}
            style={{ left: `${i * 5}%` }}
          />
        ))}
        {/* confidence band */}
        <span
          className="absolute bottom-0 h-8 rounded-sm bg-blue-500/15 border-x border-blue-400/50"
          style={{ left: `${lo * 100}%`, width: `${Math.max(0.4, (hi - lo) * 100)}%` }}
        />
        {/* the reading */}
        <span className="absolute bottom-0 w-0.5 h-12 bg-blue-400 rounded-full -translate-x-1/2" style={{ left: `${v * 100}%` }} />
      </div>
      <div className="relative h-5 mt-2 font-mono text-xs text-gray-500">
        {[0, 25, 50, 75, 100].map((n) => (
          <span key={n} className="absolute -translate-x-1/2 first:translate-x-0 last:-translate-x-full" style={{ left: `${n}%` }}>
            {n}
          </span>
        ))}
      </div>
    </div>
  );
};

/** A ranked list with thin bars: for secondary breakdowns next to the main chart */
const RankedList: React.FC<{ rows: { name: string; value: number; display: string }[]; barClass: string }> = ({ rows, barClass }) => {
  const max = Math.max(...rows.map((r) => r.value), 1e-9);
  return (
    <div className="space-y-3">
      {rows.map((r) => (
        <div key={r.name}>
          <div className="flex items-center justify-between text-[13px] mb-1.5">
            <span className="text-gray-300 truncate pr-3 first-letter:uppercase">{r.name}</span>
            <span className="font-mono text-gray-100 tabular-nums">{r.display}</span>
          </div>
          <div className="h-1 rounded-full bg-white/[0.06] overflow-hidden">
            <div className={`h-full rounded-full ${barClass}`} style={{ width: `${clamp01(r.value / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
};

const Stat: React.FC<{ label: string; value: string; sub: React.ReactNode; valueClass?: string }> = ({
  label,
  value,
  sub,
  valueClass = "text-gray-100"
}) => (
  <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
    <div className="text-[13px] text-gray-400">{label}</div>
    <div className={`mt-2 font-mono text-[28px] leading-none font-medium tabular-nums ${valueClass}`}>{value}</div>
    <div className="mt-3 text-xs text-gray-500">{sub}</div>
  </div>
);

// ---------------- Page ----------------

export const Overview: React.FC<OverviewProps> = ({ onNavigateTab }) => {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      setError(null);
      setData(await api.getDashboardOverview());
    } catch (err: any) {
      setError(err.message || "Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="flex items-center gap-3 text-gray-400">
          <RefreshCw className="w-4 h-4 animate-spin text-gray-500" />
          <span className="text-sm">Loading</span>
        </div>
      </div>
    );
  }

  if (error || !data || data.status === "empty") {
    return (
      <div className="max-w-3xl mx-auto my-16 px-4">
        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-10 text-center">
          <h2 className="text-2xl font-medium text-gray-100 mb-2">No runs yet</h2>
          <p className="text-gray-400 text-sm mb-6 max-w-md mx-auto">
            {error || "Add an agent, pick a dataset and start your first evaluation. Results land here."}
          </p>
          <button
            onClick={() => onNavigateTab("runs")}
            className="bg-blue-600 h-10 px-5 rounded-lg text-sm font-medium transition-colors inline-flex items-center gap-2"
          >
            <span>Start an evaluation</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    );
  }

  const { kpis, breakdowns, latest_run, platform_summary } = data;
  const ci = kpis.confidence_interval || ({} as any);
  const trials = latest_run?.trials_per_task ?? 0;

  const difficultyData = Object.entries(breakdowns.by_difficulty || {}).map(([key, val]) => ({
    name: key,
    success_rate: Math.round(val * 100)
  }));

  const categoryRows = Object.entries(breakdowns.by_category || {})
    .map(([key, val]) => ({ name: key.replace(/_/g, " "), value: val, display: pct(val, 0) }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 8);

  const failureRows = Object.entries(breakdowns.failure_taxonomy || {})
    .map(([key, count]) => ({ name: key.replace(/_/g, " "), value: count as number, display: String(count) }))
    .sort((a, b) => b.value - a.value);

  const meta = [
    latest_run?.agent_version,
    latest_run?.dataset_id,
    latest_run?.split,
    latest_run?.total_tasks != null ? `${latest_run.total_tasks} tasks` : null,
    trials ? `${trials} trials per task` : null
  ].filter(Boolean);

  const passRows = [
    { k: "pass@1", v: kpis.pass_at_1, hint: "solved on one try", needs: 1 },
    { k: "pass@4", v: kpis.pass_at_4, hint: "solved in any of 4 tries", needs: 4 },
    { k: "pass^4", v: kpis.pass_all_4, hint: "solved in all 4 tries", needs: 4 }
  ];

  return (
    <div className="px-4 sm:px-8 py-8 space-y-6">
      {/* ---------- Header ---------- */}
      <header className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="text-[13px] text-gray-500">Latest run</div>
          <h1 className="mt-1 text-[28px] leading-tight font-medium text-gray-100 truncate">
            {latest_run?.name || "Evaluation run"}
          </h1>
          <div className="mt-2 font-mono text-xs text-gray-500 flex flex-wrap gap-x-2">
            {meta.map((m, i) => (
              <span key={i}>
                {i > 0 && <span className="text-gray-700 mr-2">·</span>}
                {m}
              </span>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={loadData}
            className="h-9 w-9 grid place-items-center rounded-lg text-gray-400 hover:text-gray-100 border border-white/[0.08] bg-gray-900 hover:bg-gray-800 transition-colors"
            title="Refresh"
            aria-label="Refresh metrics"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          <button
            onClick={() => onNavigateTab("compare")}
            className="h-9 px-4 rounded-lg text-[13px] font-medium text-gray-100 border border-white/[0.08] bg-gray-900 hover:bg-gray-800 transition-colors inline-flex items-center gap-1.5"
          >
            Compare versions
          </button>
          <button
            onClick={() => onNavigateTab("runs")}
            className="bg-blue-600 h-9 px-4 rounded-lg text-[13px] font-medium transition-colors inline-flex items-center gap-1.5"
          >
            New evaluation
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* ---------- The reading ---------- */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-2xl p-6 sm:p-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="text-[13px] text-gray-400">Task success</div>
              <div className="mt-2 font-mono text-[56px] leading-none font-medium text-gray-100 tabular-nums">
                {(clamp01(kpis.success_rate) * 100).toFixed(1)}
                <span className="text-2xl text-gray-500">%</span>
              </div>
            </div>
            <div className="text-right text-[13px] text-gray-400 leading-relaxed">
              <div>
                95% confidence{" "}
                <span className="font-mono text-gray-100 tabular-nums">
                  {pct(ci.lower)} – {pct(ci.upper)}
                </span>
              </div>
              <div>
                Bootstrap mean <span className="font-mono text-gray-100 tabular-nums">{pct(ci.mean)}</span>
              </div>
            </div>
          </div>
          <div className="mt-8">
            <ReliabilityScale value={kpis.success_rate} lower={ci.lower} upper={ci.upper} />
          </div>
          <p className="mt-4 text-[13px] text-gray-500 max-w-xl">
            The band is the range the true success rate falls in with 95% confidence. More tasks narrow it.
          </p>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6">
          <div className="text-[13px] text-gray-400">Consistency</div>
          <div className="mt-4 divide-y divide-white/[0.06]">
            {passRows.map((row) => {
              // pass@4 / pass^4 can only be estimated from runs with at least 4 trials per task
              const available = trials >= row.needs;
              return (
                <div key={row.k} className="flex items-baseline justify-between py-3 first:pt-0">
                  <div>
                    <div className="font-mono text-[13px] text-gray-100">{row.k}</div>
                    <div className="text-xs text-gray-500 mt-0.5">
                      {available ? row.hint : `needs ${row.needs} trials per task`}
                    </div>
                  </div>
                  <span className={`font-mono text-xl tabular-nums ${available ? "text-gray-100" : "text-gray-600"}`}>
                    {available ? pct(row.v, 0) : "n/a"}
                  </span>
                </div>
              );
            })}
          </div>
          <p className="mt-2 text-xs text-gray-500 leading-relaxed">
            The gap between pass@4 and pass^4 shows how often the agent gets a task right only some of the time.
          </p>
        </div>
      </section>

      {/* ---------- Stats ---------- */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat
          label="Hallucination rate"
          value={pct(kpis.hallucination_rate)}
          sub="Trials with claims no tool supports"
          valueClass={kpis.hallucination_rate > 0 ? "text-rose-400" : "text-gray-100"}
        />
        <Stat
          label="Policy violations"
          value={pct(kpis.policy_violation_rate)}
          sub="Prohibited tools or wrong order"
          valueClass={kpis.policy_violation_rate > 0 ? "text-amber-400" : "text-gray-100"}
        />
        <Stat
          label="Tool precision"
          value={pct(kpis.tool_precision, 0)}
          sub={
            <span>
              Recall <span className="font-mono text-gray-300">{pct(kpis.tool_recall, 0)}</span>
            </span>
          }
        />
        <Stat
          label="Cost per success"
          value={`$${kpis.cost_per_success.toFixed(4)}`}
          sub={
            <span>
              Run total <span className="font-mono text-gray-300">${kpis.total_cost.toFixed(4)}</span>
            </span>
          }
        />
      </section>

      <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-gray-500">
        <span>
          Latency p50 / p90{" "}
          <span className="font-mono text-gray-300">
            {kpis.latency_p50_ms.toFixed(0)} / {kpis.latency_p90_ms.toFixed(0)} ms
          </span>
        </span>
        <span>
          All time <span className="font-mono text-gray-300">{platform_summary.total_trials}</span> trials in{" "}
          <span className="font-mono text-gray-300">{platform_summary.total_runs}</span> runs
        </span>
      </div>

      {/* ---------- Breakdowns ---------- */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h3 className="text-[15px] font-medium text-gray-100">Success by difficulty</h3>
          <p className="text-[13px] text-gray-500 mt-1">Red where fewer than half the tasks pass</p>
          <div className="h-72 mt-6">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={difficultyData} margin={{ top: 20, right: 4, left: -16, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="rgb(237 237 237 / 0.06)" />
                <XAxis
                  dataKey="name"
                  stroke="#85858b"
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontFamily: "JetBrains Mono Variable" }}
                />
                <YAxis
                  stroke="#85858b"
                  fontSize={12}
                  domain={[0, 100]}
                  unit="%"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontFamily: "JetBrains Mono Variable" }}
                />
                <Tooltip
                  cursor={{ fill: "rgb(237 237 237 / 0.04)" }}
                  contentStyle={{
                    background: "#232325",
                    border: "1px solid rgb(237 237 237 / 0.1)",
                    borderRadius: 8,
                    fontSize: 12,
                    fontFamily: "JetBrains Mono Variable"
                  }}
                  labelStyle={{ color: "#ededed" }}
                  formatter={(val: any) => [`${val}%`, "success"]}
                />
                <Bar dataKey="success_rate" radius={[4, 4, 0, 0]} maxBarSize={56}>
                  {difficultyData.map((d) => (
                    <Cell key={d.name} fill={d.success_rate < 50 ? "#e5484d" : "#5c5c62"} />
                  ))}
                  <LabelList
                    dataKey="success_rate"
                    position="top"
                    formatter={(v: any) => `${v}%`}
                    style={{ fill: "#a1a1a6", fontSize: 12, fontFamily: "JetBrains Mono Variable" }}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <div className="flex items-start justify-between mb-6">
            <div>
              <h3 className="text-[15px] font-medium text-gray-100">What went wrong</h3>
              <p className="text-[13px] text-gray-500 mt-1">Failed trials by cause</p>
            </div>
            <button
              onClick={() => onNavigateTab("failures")}
              className="text-[13px] text-gray-400 hover:text-gray-100 inline-flex items-center gap-1 transition-colors"
            >
              Traces <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
          {failureRows.length ? (
            <RankedList rows={failureRows} barClass="bg-rose-500/80" />
          ) : (
            <p className="text-[13px] text-gray-400 py-8 text-center">No failures recorded in this run</p>
          )}
        </div>
      </section>

      <section className="bg-gray-900 border border-gray-800 rounded-xl p-6">
        <h3 className="text-[15px] font-medium text-gray-100">Success by task type</h3>
        <div className="mt-6">
          {categoryRows.length ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-12">
              <RankedList rows={categoryRows.slice(0, Math.ceil(categoryRows.length / 2))} barClass="bg-gray-400" />
              <div className="mt-3 md:mt-0">
                <RankedList rows={categoryRows.slice(Math.ceil(categoryRows.length / 2))} barClass="bg-gray-400" />
              </div>
            </div>
          ) : (
            <p className="text-[13px] text-gray-500">No task types recorded</p>
          )}
        </div>
      </section>
    </div>
  );
};
