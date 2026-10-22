import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  AlertOctagon,
  ShieldAlert,
  Zap,
  Clock,
  DollarSign,
  TrendingUp,
  RefreshCw,
  Layers,
  ArrowRight
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend
} from "recharts";
import { api } from "../api/client";
import { DashboardOverview } from "../types";

const COLORS = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899", "#6366F1"];

interface OverviewProps {
  onSelectTrial?: (trialId: string) => void;
  onNavigateTab: (tab: any) => void;
}

export const Overview: React.FC<OverviewProps> = ({ onNavigateTab }) => {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.getDashboardOverview();
      setData(res);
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
        <div className="flex items-center space-x-3 text-gray-400">
          <RefreshCw className="w-5 h-5 animate-spin text-blue-500" />
          <span className="text-sm">Loading platform metrics from SQLite...</span>
        </div>
      </div>
    );
  }

  if (error || !data || data.status === "empty") {
    return (
      <div className="max-w-4xl mx-auto my-12 p-8 bg-gray-900 border border-gray-800 rounded-xl text-center">
        <AlertOctagon className="w-12 h-12 text-amber-500 mx-auto mb-4" />
        <h2 className="text-xl font-bold text-gray-100 mb-2">No Completed Evaluation Runs Yet</h2>
        <p className="text-gray-400 text-sm mb-6 max-w-md mx-auto">
          Start a new evaluation run to execute the agent against test tasks and populate genuine metrics.
        </p>
        <button
          onClick={() => onNavigateTab("runs")}
          className="bg-blue-600 hover:bg-blue-500 text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition inline-flex items-center space-x-2"
        >
          <span>Go to Run Evaluations</span>
          <ArrowRight className="w-4 h-4" />
        </button>
      </div>
    );
  }

  const { kpis, breakdowns, latest_run, platform_summary } = data;

  // Chart data formatting
  const difficultyData = Object.entries(breakdowns.by_difficulty || {}).map(([key, val]) => ({
    name: key.toUpperCase(),
    success_rate: Math.round(val * 100)
  }));

  const categoryData = Object.entries(breakdowns.by_category || {}).map(([key, val]) => ({
    name: key.replace("_", " "),
    success_rate: Math.round(val * 100)
  }));

  const failureData = Object.entries(breakdowns.failure_taxonomy || {}).map(([key, count]) => ({
    name: key.replace(/_/g, " "),
    count: count
  }));

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Run Header Banner */}
      <div className="bg-gradient-to-r from-gray-900 via-gray-900/90 to-blue-950/30 border border-gray-800 rounded-2xl p-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-4 shadow-xl">
        <div>
          <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-blue-400 mb-1">
            <span>Active Evaluation Run</span>
            <span className="text-gray-600">•</span>
            <span className="text-gray-300">{latest_run?.name}</span>
          </div>
          <h2 className="text-2xl font-extrabold text-white tracking-tight flex items-center space-x-3">
            <span>Agent Reliability Score: {(kpis.success_rate * 100).toFixed(1)}%</span>
            <span className="text-xs bg-emerald-950/80 text-emerald-400 border border-emerald-800/60 px-2.5 py-0.5 rounded-full font-semibold">
              95% CI: [{(kpis.confidence_interval?.lower * 100).toFixed(1)}% – {(kpis.confidence_interval?.upper * 100).toFixed(1)}%]
            </span>
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Agent: <strong className="text-gray-200">{latest_run?.agent_version}</strong> | Split:{" "}
            <strong className="text-gray-200 uppercase">{latest_run?.split}</strong> | Tasks Evaluated:{" "}
            <strong className="text-gray-200">{latest_run?.total_tasks}</strong> ({latest_run?.trials_per_task} trials/task)
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={() => onNavigateTab("runs")}
            className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-lg text-xs font-semibold transition flex items-center space-x-1.5 shadow-lg shadow-blue-600/20"
          >
            <span>Launch Evaluation</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={loadData}
            className="p-2 bg-gray-800 hover:bg-gray-700 text-gray-300 rounded-lg border border-gray-700 transition"
            title="Refresh metrics"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Success Rate */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Overall Task Success</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-3xl font-black text-white">{(kpis.success_rate * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2 flex items-center justify-between">
            <span>Bootstrap Mean: {(kpis.confidence_interval?.mean * 100).toFixed(1)}%</span>
            <span className="text-emerald-400 font-medium">Verified by DB</span>
          </div>
        </div>

        {/* Hallucination Rate */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Hallucination Rate</span>
            <AlertOctagon className="w-4 h-4 text-rose-400" />
          </div>
          <div className="text-3xl font-black text-rose-400">{(kpis.hallucination_rate * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2 flex items-center justify-between">
            <span>Fabricated Claims & Entities</span>
            <span className="text-gray-400 font-mono">0 tolerance</span>
          </div>
        </div>

        {/* Policy Violations */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Policy Violation Rate</span>
            <ShieldAlert className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-3xl font-black text-amber-400">{(kpis.policy_violation_rate * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2 flex items-center justify-between">
            <span>Refund/Cancel Constraints</span>
            <span className="text-amber-400 font-mono">Deterministic</span>
          </div>
        </div>

        {/* Reliability pass@k vs pass^k */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Reliability (pass@4 vs pass^4)</span>
            <Zap className="w-4 h-4 text-blue-400" />
          </div>
          <div className="flex items-baseline space-x-2">
            <span className="text-3xl font-black text-blue-400">{(kpis.pass_at_4 * 100).toFixed(0)}%</span>
            <span className="text-xs text-gray-400">/ all: {(kpis.pass_all_4 * 100).toFixed(0)}%</span>
          </div>
          <div className="text-[11px] text-gray-500 mt-2 flex items-center justify-between">
            <span>pass@1: {(kpis.pass_at_1 * 100).toFixed(1)}%</span>
            <span className="text-blue-400">Unbiased Estimator</span>
          </div>
        </div>
      </div>

      {/* Latency, Cost, and Tool Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-gray-900/60 border border-gray-800/80 rounded-xl p-4 flex items-center space-x-3.5">
          <div className="p-2.5 rounded-lg bg-blue-950/60 text-blue-400 border border-blue-900/40">
            <Clock className="w-5 h-5" />
          </div>
          <div>
            <div className="text-[11px] font-medium text-gray-400 uppercase">Latency (p50 / p90)</div>
            <div className="text-lg font-bold text-gray-100">{kpis.latency_p50_ms.toFixed(0)} ms / {kpis.latency_p90_ms.toFixed(0)} ms</div>
          </div>
        </div>

        <div className="bg-gray-900/60 border border-gray-800/80 rounded-xl p-4 flex items-center space-x-3.5">
          <div className="p-2.5 rounded-lg bg-emerald-950/60 text-emerald-400 border border-emerald-900/40">
            <DollarSign className="w-5 h-5" />
          </div>
          <div>
            <div className="text-[11px] font-medium text-gray-400 uppercase">Cost per Successful Task</div>
            <div className="text-lg font-bold text-gray-100">${kpis.cost_per_success.toFixed(4)}</div>
          </div>
        </div>

        <div className="bg-gray-900/60 border border-gray-800/80 rounded-xl p-4 flex items-center space-x-3.5">
          <div className="p-2.5 rounded-lg bg-purple-950/60 text-purple-400 border border-purple-900/40">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <div className="text-[11px] font-medium text-gray-400 uppercase">Tool Precision / Recall</div>
            <div className="text-lg font-bold text-gray-100">{(kpis.tool_precision * 100).toFixed(0)}% / {(kpis.tool_recall * 100).toFixed(0)}%</div>
          </div>
        </div>

        <div className="bg-gray-900/60 border border-gray-800/80 rounded-xl p-4 flex items-center space-x-3.5">
          <div className="p-2.5 rounded-lg bg-indigo-950/60 text-indigo-400 border border-indigo-900/40">
            <TrendingUp className="w-5 h-5" />
          </div>
          <div>
            <div className="text-[11px] font-medium text-gray-400 uppercase">Total Completed Trials</div>
            <div className="text-lg font-bold text-gray-100">{platform_summary.total_trials} across {platform_summary.total_runs} runs</div>
          </div>
        </div>
      </div>

      {/* Interactive Charts Section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Difficulty Breakdown Bar Chart */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h3 className="text-sm font-bold text-gray-200 mb-1">Success Rate by Task Difficulty</h3>
          <p className="text-xs text-gray-500 mb-4">Measures resilience against complex and adversarial scenarios.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={difficultyData}>
                <XAxis dataKey="name" stroke="#6B7280" fontSize={11} />
                <YAxis stroke="#6B7280" fontSize={11} domain={[0, 100]} unit="%" />
                <Tooltip
                  contentStyle={{ backgroundColor: "#1F2937", borderColor: "#374151", borderRadius: "8px", fontSize: "12px" }}
                  formatter={(val: any) => [`${val}%`, "Success Rate"]}
                />
                <Bar dataKey="success_rate" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Failure Taxonomy Breakdown */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <div className="flex items-center justify-between mb-1">
            <h3 className="text-sm font-bold text-gray-200">Failure Taxonomy Distribution</h3>
            <button
              onClick={() => onNavigateTab("failures")}
              className="text-xs text-blue-400 hover:text-blue-300 font-medium"
            >
              Analyze Traces →
            </button>
          </div>
          <p className="text-xs text-gray-500 mb-4">Root causes identified by deterministic and trajectory graders.</p>
          <div className="h-64 flex items-center justify-center">
            {failureData.length === 0 ? (
              <div className="text-gray-500 text-xs">No failures recorded in this run.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={failureData}
                    dataKey="count"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label={(entry: any) => `${entry.name} (${entry.value ?? entry.count})`}
                    labelLine={false}
                  >
                    {failureData.map((_, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ backgroundColor: "#1F2937", borderColor: "#374151", borderRadius: "8px", fontSize: "12px" }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", color: "#9CA3AF" }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
