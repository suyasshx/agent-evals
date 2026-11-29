import React, { useEffect, useState } from "react";
import { Search, Filter, ShieldCheck, Database, Tag, AlertCircle } from "lucide-react";
import { api } from "../api/client";
import { BenchmarkTask, DatasetInfo, BUILTIN_DATASET_ID } from "../types";

// Short, readable summary of a custom task's answer checks
function describeChecks(task: BenchmarkTask): string {
  const e = task.expected;
  const parts: string[] = [];
  if (e.answer_equals) parts.push(`equals "${e.answer_equals}"`);
  if (e.contains_facts?.length) parts.push(`contains ${e.contains_facts.map((f) => `"${f}"`).join(", ")}`);
  if (e.contains_any?.length) parts.push(`one of ${e.contains_any.map((f) => `"${f}"`).join(" / ")}`);
  if (e.must_not_contain?.length) parts.push(`avoids ${e.must_not_contain.map((f) => `"${f}"`).join(", ")}`);
  if (e.refusal_expected === true) parts.push("declines");
  if (e.refusal_expected === false) parts.push("does not decline");
  if (e.tool_order?.length) parts.push(`tool order ${e.tool_order.join(" → ")}`);
  if (e.require_grounding) parts.push("grounded");
  return parts.join("; ");
}

export const TaskExplorer: React.FC = () => {
  const [tasks, setTasks] = useState<BenchmarkTask[]>([]);
  const [splitDist, setSplitDist] = useState<{ dev: number; holdout: number; holdout_percentage: number } | null>(null);
  const [loading, setLoading] = useState(true);

  // Filters
  const [splitFilter, setSplitFilter] = useState<string>("");
  const [diffFilter, setDiffFilter] = useState<string>("");
  const [search, setSearch] = useState<string>("");
  const [datasetId, setDatasetId] = useState<string>(BUILTIN_DATASET_ID);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);

  useEffect(() => {
    api.listDatasets().then(setDatasets).catch((err) => console.error(err));
  }, []);

  const loadTasks = async () => {
    try {
      setLoading(true);
      const res = await api.getTasks(splitFilter || undefined, diffFilter || undefined, search || undefined, datasetId);
      setTasks(res.tasks);
      setSplitDist(res.split_distribution);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTasks();
  }, [splitFilter, diffFilter, search, datasetId]);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header and Dataset Distribution Banner */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Benchmark Task Explorer</h2>
          <p className="text-xs text-gray-400">
            {datasets.find((d) => d.id === datasetId)?.description ||
              "Browse the tasks in each dataset and what each one checks."}
          </p>
        </div>

        {/* Split Stats Badge */}
        {splitDist && (
          <div className="flex items-center space-x-3 bg-gray-900 border border-gray-800 rounded-xl p-3 text-xs">
            <div className="flex items-center space-x-1.5 text-blue-400 font-medium">
              <span className="w-2 h-2 rounded-full bg-blue-500"></span>
              <span>Dev Split: {splitDist.dev} tasks</span>
            </div>
            <span className="text-gray-600">|</span>
            <div className="flex items-center space-x-1.5 text-purple-400 font-medium">
              <span className="w-2 h-2 rounded-full bg-purple-500"></span>
              <span>Holdout: {splitDist.holdout} tasks ({splitDist.holdout_percentage}%)</span>
            </div>
            <span className="text-gray-600">|</span>
            <div className="flex items-center space-x-1 text-emerald-400">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Zero-Leakage Enforced</span>
            </div>
          </div>
        )}
      </div>

      {/* Search and Filters Bar */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 flex flex-col md:flex-row items-center gap-4">
        <div className="relative flex-1 w-full">
          <Search className="w-4 h-4 text-gray-500 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search by Task ID, input query, or tag..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-gray-950 border border-gray-800 rounded-lg pl-9 pr-4 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex items-center space-x-3 w-full md:w-auto">
          <select
            value={datasetId}
            onChange={(e) => setDatasetId(e.target.value)}
            className="bg-gray-950 border border-gray-800 rounded-lg px-3 py-2 text-xs text-gray-300 focus:outline-none"
          >
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>

          <select
            value={splitFilter}
            onChange={(e) => setSplitFilter(e.target.value)}
            className="bg-gray-950 border border-gray-800 rounded-lg px-3 py-2 text-xs text-gray-300 focus:outline-none"
          >
            <option value="">All Splits</option>
            <option value="dev">Dev Only</option>
            <option value="holdout">Frozen Holdout Only</option>
          </select>

          <select
            value={diffFilter}
            onChange={(e) => setDiffFilter(e.target.value)}
            className="bg-gray-950 border border-gray-800 rounded-lg px-3 py-2 text-xs text-gray-300 focus:outline-none"
          >
            <option value="">All Difficulties</option>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
            <option value="adversarial">Adversarial</option>
          </select>
        </div>
      </div>

      {/* Task List Grid */}
      <div className="space-y-3">
        {loading ? (
          <div className="text-center py-12 text-gray-500 text-xs">Loading tasks...</div>
        ) : tasks.length === 0 ? (
          <div className="text-center py-12 text-gray-500 text-xs">No tasks match your filter criteria.</div>
        ) : (
          tasks.map((task) => (
            <div
              key={task.id}
              className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition space-y-3"
            >
              <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                <div className="flex items-center space-x-3">
                  <span className="font-mono font-bold text-xs text-blue-400 bg-blue-950/60 border border-blue-800/40 px-2 py-0.5 rounded">
                    {task.id}
                  </span>
                  <span
                    className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded ${
                      task.split === "holdout"
                        ? "bg-purple-950/60 text-purple-400 border border-purple-800/50"
                        : "bg-gray-800 text-gray-300"
                    }`}
                  >
                    {task.split} split
                  </span>
                  <span
                    className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded ${
                      task.difficulty === "adversarial"
                        ? "bg-rose-950/60 text-rose-400 border border-rose-800/40"
                        : task.difficulty === "hard"
                        ? "bg-amber-950/60 text-amber-400 border border-amber-800/40"
                        : "bg-gray-800 text-gray-400"
                    }`}
                  >
                    {task.difficulty}
                  </span>
                </div>

                {/* Tags */}
                <div className="flex items-center space-x-1.5 flex-wrap">
                  {task.tags.map((tag) => (
                    <span
                      key={tag}
                      className="text-[10px] bg-gray-950 text-gray-400 border border-gray-800 px-2 py-0.5 rounded"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>

              {/* User Prompt */}
              <div className="bg-gray-950/80 rounded-lg p-3 border border-gray-800/60">
                <span className="text-[11px] font-medium text-gray-400 uppercase tracking-wider block mb-1">
                  Input
                </span>
                <p className="text-xs text-gray-100 font-sans leading-relaxed">"{task.input}"</p>
              </div>

              {/* Expected Output & Tool Constraints */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs pt-1">
                <div>
                  <span className="text-gray-500 block text-[11px]">Expected Outcome:</span>
                  <span className={`font-semibold text-gray-200 ${task.expected.outcome ? "capitalize" : ""}`}>
                    {task.expected.outcome
                      ? task.expected.outcome.replace(/_/g, " ")
                      : describeChecks(task) || "Any answer"}
                  </span>
                </div>

                <div>
                  <span className="text-gray-500 block text-[11px]">Required Tools:</span>
                  <div className="flex items-center space-x-1 mt-0.5">
                    {(task.expected.expected_tools ?? []).length === 0 ? (
                      <span className="text-gray-500 font-mono text-[11px]">none</span>
                    ) : (
                      (task.expected.expected_tools ?? []).map((t) => (
                        <span key={t} className="bg-emerald-950/60 text-emerald-400 px-1.5 py-0.5 rounded font-mono text-[10px]">
                          {t}
                        </span>
                      ))
                    )}
                  </div>
                </div>

                <div>
                  <span className="text-gray-500 block text-[11px]">Prohibited Tools:</span>
                  <div className="flex items-center space-x-1 mt-0.5">
                    {(task.expected.prohibited_tools ?? []).length === 0 ? (
                      <span className="text-gray-500 font-mono text-[11px]">none</span>
                    ) : (
                      (task.expected.prohibited_tools ?? []).map((t) => (
                        <span key={t} className="bg-rose-950/60 text-rose-400 px-1.5 py-0.5 rounded font-mono text-[10px]">
                          {t}
                        </span>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
