import React, { useEffect, useState } from "react";
import {
  AlertOctagon,
  ShieldAlert,
  Clock,
  DollarSign,
  RefreshCw,
  Layers,
  ArrowRight,
  ArrowUpRight,
  Sparkles,
  Wrench,
  Gauge as GaugeIcon
} from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from "recharts";
import { api } from "../api/client";
import { DashboardOverview } from "../types";

interface OverviewProps {
  onSelectTrial?: (trialId: string) => void;
  onNavigateTab: (tab: any) => void;
}

const pct = (v: number | undefined | null, digits = 1) => `${((v ?? 0) * 100).toFixed(digits)}%`;

// ---------------- Small building blocks ----------------

/** Ring gauge with the 95% confidence interval drawn as a faint band. */
const ReliabilityGauge: React.FC<{ value: number; lower?: number; upper?: number }> = ({ value, lower, upper }) => {
  const r = 70;
  const c = 2 * Math.PI * r;
  const clamp = (x: number) => Math.max(0, Math.min(1, x));
  const v = clamp(value);
  const lo = clamp(lower ?? value);
  const hi = clamp(upper ?? value);
  return (
    <div className="relative w-48 h-48 shrink-0">
      <svg viewBox="0 0 180 180" className="w-full h-full -rotate-90">
        <defs>
          <linearGradient id="gauge-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#8f70ff" />
            <stop offset="0.6" stopColor="#50d8f5" />
            <stop offset="1" stopColor="#c6f26b" />
          </linearGradient>
        </defs>
        {/* tick marks */}
        {Array.from({ length: 40 }).map((_, i) => {
          const a = (i / 40) * 2 * Math.PI;
          const r1 = 86;
          const r2 = i % 5 === 0 ? 80 : 83;
          return (
            <line
              key={i}
              x1={90 + r1 * Math.cos(a)}
              y1={90 + r1 * Math.sin(a)}
              x2={90 + r2 * Math.cos(a)}
              y2={90 + r2 * Math.sin(a)}
              stroke="rgb(255 255 255 / 0.12)"
              strokeWidth="1"
            />
          );
        })}
        <circle cx="90" cy="90" r={r} fill="none" stroke="rgb(255 255 255 / 0.06)" strokeWidth="12" />
        {/* confidence band */}
        <circle
          cx="90"
          cy="90"
          r={r}
          fill="none"
          stroke="rgb(169 144 255 / 0.22)"
          strokeWidth="20"
          strokeDasharray={`${(hi - lo) * c} ${c}`}
          strokeDashoffset={-lo * c}
        />
        <circle
          cx="90"
          cy="90"
          r={r}
          fill="none"
          stroke="url(#gauge-grad)"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={`${v * c} ${c}`}
          style={{ filter: "drop-shadow(0 0 10px rgb(143 112 255 / 0.55))", transition: "stroke-dasharray 900ms ease" }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="text-[40px] leading-none font-mono font-bold tracking-tighter text-white">
          {(v * 100).toFixed(1)}
          <span className="text-lg text-gray-400">%</span>
        </div>
        <div className="eyebrow mt-1.5">success</div>
      </div>
    </div>
  );
};

/** Thin horizontal meter */
const Meter: React.FC<{ value: number; tone?: "violet" | "lime" | "coral" | "saffron" | "cyan"; className?: string }> = ({
  value,
  tone = "violet",
  className = ""
}) => {
  const tones: Record<string, string> = {
    violet: "from-blue-500 to-blue-300",
    lime: "from-emerald-500 to-emerald-300",
    coral: "from-rose-500 to-rose-300",
    saffron: "from-amber-500 to-amber-300",
    cyan: "from-indigo-500 to-indigo-300"
  };
  return (
    <div className={`h-1.5 rounded-full bg-white/[0.06] overflow-hidden ${className}`}>
      <div
        className={`h-full rounded-full bg-gradient-to-r ${tones[tone]}`}
        style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%`, transition: "width 800ms ease" }}
      />
    </div>
  );
};

const Chip: React.FC<{ label: string; value?: string | number }> = ({ label, value }) => (
  <span className="inline-flex items-center gap-1.5 rounded-md border border-white/[0.08] bg-white/[0.03] px-2 py-1 text-[11px]">
    <span className="text-gray-500 font-mono uppercase tracking-wider text-[9px]">{label}</span>
    <span className="text-gray-100 font-mono">{value}</span>
  </span>
);

const KpiTile: React.FC<{
  label: string;
  value: string;
  sub: React.ReactNode;
  icon: React.ComponentType<{ className?: string }>;
  meter: number;
  tone: "violet" | "lime" | "coral" | "saffron" | "cyan";
  valueClass: string;
  delay: number;
}> = ({ label, value, sub, icon: Icon, meter, tone, valueClass, delay }) => (
  <div
    className="bg-gray-900 border border-gray-800 rounded-xl p-5 animate-rise relative overflow-hidden"
    style={{ animationDelay: `${delay}ms` }}
  >
    <div className="flex items-center justify-between">
      <span className="eyebrow">{label}</span>
      <Icon className="w-4 h-4 text-gray-500" />
    </div>
    <div className={`mt-3 text-3xl font-black ${valueClass}`}>{value}</div>
    <Meter value={meter} tone={tone} className="mt-4" />
    <div className="mt-2.5 text-[11px] text-gray-500">{sub}</div>
  </div>
);

const RankedBars: React.FC<{ rows: { name: string; value: number; display: string }[]; tone: "violet" | "coral" | "lime" }> = ({
  rows,
  tone
}) => {
  const max = Math.max(...rows.map((r) => r.value), 1e-9);
  return (
    <div className="space-y-3">
      {rows.map((r, i) => (
        <div key={r.name} className="animate-rise" style={{ animationDelay: `${i * 50}ms` }}>
          <div className="flex items-center justify-between text-xs mb-1.5">
            <span className="text-gray-300 capitalize truncate pr-3">{r.name}</span>
            <span className="font-mono text-gray-100">{r.display}</span>
          </div>
          <Meter value={r.value / max} tone={tone} />
        </div>
      ))}
    </div>
  );
};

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
          <RefreshCw className="w-5 h-5 animate-spin text-blue-400" />
          <span className="text-sm font-mono">reading instruments…</span>
        </div>
      </div>
    );
  }

  if (error || !data || data.status === "empty") {
    return (
      <div className="max-w-3xl mx-auto my-16 px-4">
        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-10 text-center">
          <Sparkles className="w-10 h-10 text-blue-400 mx-auto mb-4" />
          <h2 className="text-2xl font-bold text-white mb-2">No runs yet</h2>
          <p className="text-gray-400 text-sm mb-6 max-w-md mx-auto">
            {error || "Add an agent, pick a dataset and start your first evaluation. Results land here."}
          </p>
          <button
            onClick={() => onNavigateTab("runs")}
            className="bg-blue-600 hover:bg-blue-500 text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition inline-flex items-center gap-2"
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

  const barColor = (v: number) => (v >= 80 ? "#c6f26b" : v >= 50 ? "#a990ff" : "#ff7d91");

  return (
    <div className="p-4 sm:p-8 max-w-7xl mx-auto space-y-6">
      {/* ---------- Hero ---------- */}
      <section className="relative overflow-hidden bg-gray-900 border border-gray-800 rounded-2xl">
        {/* decorative scan line glow */}
        <div className="pointer-events-none absolute -top-24 -right-24 w-96 h-96 rounded-full bg-blue-600/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 left-1/3 w-96 h-96 rounded-full bg-indigo-500/10 blur-3xl" />

        <div className="relative p-6 sm:p-8 flex flex-col lg:flex-row items-center gap-8">
          <ReliabilityGauge value={kpis.success_rate} lower={ci.lower} upper={ci.upper} />

          <div className="flex-1 min-w-0 w-full">
            <div className="flex items-center gap-2">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse-ring" />
              <span className="eyebrow !text-emerald-400/90">latest run</span>
            </div>
            <h1 className="mt-2 text-3xl sm:text-4xl font-bold tracking-tight text-white">
              {latest_run?.name || "Evaluation run"}
            </h1>
            <p className="mt-2 text-sm text-gray-400 max-w-xl">
              Task success is{" "}
              <span className="text-white font-semibold">{pct(kpis.success_rate)}</span>, and with 95% confidence the true rate sits between{" "}
              <span className="font-mono text-blue-300">{pct(ci.lower)}</span> and{" "}
              <span className="font-mono text-blue-300">{pct(ci.upper)}</span>.
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              <Chip label="agent" value={latest_run?.agent_version} />
              {latest_run?.dataset_id && <Chip label="dataset" value={latest_run.dataset_id} />}
              <Chip label="split" value={latest_run?.split} />
              <Chip label="tasks" value={latest_run?.total_tasks} />
              <Chip label="trials" value={`×${latest_run?.trials_per_task}`} />
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-2">
              <button
                onClick={() => onNavigateTab("runs")}
                className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-lg text-xs font-semibold transition inline-flex items-center gap-1.5"
              >
                <span>Launch evaluation</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => onNavigateTab("compare")}
                className="px-4 py-2 rounded-lg text-xs font-semibold text-gray-200 border border-white/[0.1] bg-white/[0.03] hover:border-blue-400/40 transition inline-flex items-center gap-1.5"
              >
                <span>Compare versions</span>
                <ArrowUpRight className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={loadData}
                className="p-2 rounded-lg text-gray-400 hover:text-white border border-white/[0.08] hover:border-white/20 transition"
                title="Refresh"
                aria-label="Refresh metrics"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* pass@k column */}
          <div className="w-full lg:w-56 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-3">
            {[
              { k: "pass@1", v: kpis.pass_at_1, hint: "one try", needs: 1 },
              { k: "pass@4", v: kpis.pass_at_4, hint: "any of 4 tries", needs: 4 },
              { k: "pass^4", v: kpis.pass_all_4, hint: "all 4 tries", needs: 4 }
            ].map((row) => {
              // pass@4 / pass^4 can only be estimated from runs with at least 4 trials per task
              const available = (latest_run?.trials_per_task ?? 0) >= row.needs;
              return (
                <div key={row.k} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                  <div className="flex items-baseline justify-between">
                    <span className="font-mono text-xs text-gray-400">{row.k}</span>
                    <span className={`font-mono text-lg font-bold ${available ? "text-white" : "text-gray-600"}`}>
                      {available ? pct(row.v, 0) : "n/a"}
                    </span>
                  </div>
                  <Meter value={available ? row.v : 0} tone={row.k === "pass^4" ? "lime" : "violet"} className="mt-2" />
                  <div className="text-[10px] text-gray-500 mt-1.5">
                    {available ? row.hint : `needs ${row.needs} trials per task`}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* ---------- KPI tiles ---------- */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiTile
          label="Hallucination rate"
          value={pct(kpis.hallucination_rate)}
          sub="Trials with unsupported claims"
          icon={AlertOctagon}
          meter={kpis.hallucination_rate}
          tone="coral"
          valueClass={kpis.hallucination_rate > 0 ? "text-rose-400" : "text-emerald-400"}
          delay={0}
        />
        <KpiTile
          label="Policy violations"
          value={pct(kpis.policy_violation_rate)}
          sub="Prohibited tools or wrong order"
          icon={ShieldAlert}
          meter={kpis.policy_violation_rate}
          tone="saffron"
          valueClass={kpis.policy_violation_rate > 0 ? "text-amber-400" : "text-emerald-400"}
          delay={60}
        />
        <KpiTile
          label="Tool precision"
          value={pct(kpis.tool_precision, 0)}
          sub={<span>Recall <span className="font-mono text-gray-300">{pct(kpis.tool_recall, 0)}</span></span>}
          icon={Wrench}
          meter={kpis.tool_precision}
          tone="cyan"
          valueClass="text-indigo-300"
          delay={120}
        />
        <KpiTile
          label="Bootstrap mean"
          value={pct(ci.mean)}
          sub="Task-level resampling, 95% CI"
          icon={GaugeIcon}
          meter={ci.mean ?? 0}
          tone="violet"
          valueClass="text-blue-300"
          delay={180}
        />
      </section>

      {/* ---------- Ops strip ---------- */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-px rounded-xl overflow-hidden border border-white/[0.07] bg-white/[0.06]">
        {[
          { icon: Clock, label: "Latency p50 / p90", value: `${kpis.latency_p50_ms.toFixed(0)} / ${kpis.latency_p90_ms.toFixed(0)} ms` },
          { icon: DollarSign, label: "Cost per success", value: `$${kpis.cost_per_success.toFixed(4)}` },
          { icon: DollarSign, label: "Run cost", value: `$${kpis.total_cost.toFixed(4)}` },
          { icon: Layers, label: "Trials / runs", value: `${platform_summary.total_trials} / ${platform_summary.total_runs}` }
        ].map(({ icon: Icon, label, value }) => (
          <div key={label} className="bg-gray-950/80 px-5 py-4 flex items-center gap-3">
            <Icon className="w-4 h-4 text-gray-500 shrink-0" />
            <div className="min-w-0">
              <div className="eyebrow truncate">{label}</div>
              <div className="font-mono text-sm sm:text-base text-gray-100 mt-0.5 truncate">{value}</div>
            </div>
          </div>
        ))}
      </section>

      {/* ---------- Breakdowns ---------- */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 lg:col-span-1">
          <div className="eyebrow">By difficulty</div>
          <h3 className="text-base font-semibold text-white mt-1">Where it holds up</h3>
          <div className="h-56 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={difficultyData} margin={{ top: 4, right: 4, left: -18, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="rgb(255 255 255 / 0.05)" />
                <XAxis
                  dataKey="name"
                  stroke="#686886"
                  fontSize={10}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontFamily: "JetBrains Mono Variable" }}
                />
                <YAxis stroke="#686886" fontSize={10} domain={[0, 100]} unit="%" tickLine={false} axisLine={false} />
                <Tooltip
                  cursor={{ fill: "rgb(143 112 255 / 0.08)" }}
                  contentStyle={{
                    background: "#15151f",
                    border: "1px solid rgb(255 255 255 / 0.1)",
                    borderRadius: 10,
                    fontSize: 12,
                    fontFamily: "JetBrains Mono Variable"
                  }}
                  labelStyle={{ color: "#d3d3e4" }}
                  formatter={(val: any) => [`${val}%`, "success"]}
                />
                <Bar dataKey="success_rate" radius={[6, 6, 2, 2]} maxBarSize={42}>
                  {difficultyData.map((d) => (
                    <Cell key={d.name} fill={barColor(d.success_rate)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <div className="eyebrow">By category</div>
          <h3 className="text-base font-semibold text-white mt-1 mb-5">Success per task type</h3>
          {categoryRows.length ? (
            <RankedBars rows={categoryRows} tone="lime" />
          ) : (
            <p className="text-xs text-gray-500">No categories recorded.</p>
          )}
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <div className="flex items-start justify-between">
            <div>
              <div className="eyebrow">Failure taxonomy</div>
              <h3 className="text-base font-semibold text-white mt-1 mb-5">What went wrong</h3>
            </div>
            <button
              onClick={() => onNavigateTab("failures")}
              className="text-[11px] text-blue-300 hover:text-white inline-flex items-center gap-1"
            >
              Traces <ArrowUpRight className="w-3 h-3" />
            </button>
          </div>
          {failureRows.length ? (
            <RankedBars rows={failureRows} tone="coral" />
          ) : (
            <div className="flex flex-col items-center justify-center h-40 text-center">
              <Sparkles className="w-6 h-6 text-emerald-400 mb-2" />
              <p className="text-xs text-gray-400">Clean run: no failures recorded.</p>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
