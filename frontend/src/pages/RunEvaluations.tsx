import React, { useEffect, useState } from "react";
import {
  Play,
  RotateCw,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  ChevronRight,
  Filter,
  Eye,
  Sliders
} from "lucide-react";
import { api } from "../api/client";
import { EvaluationRunSummary, TrialListItem, AgentInfo, DatasetInfo, BUILTIN_DATASET_ID } from "../types";

interface RunEvaluationsProps {
  onSelectTrial: (trialId: string) => void;
}

export const RunEvaluations: React.FC<RunEvaluationsProps> = ({ onSelectTrial }) => {
  const [runs, setRuns] = useState<EvaluationRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [trials, setTrials] = useState<TrialListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [isExecuting, setIsExecuting] = useState(false);

  // Filter state
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [failureFilter, setFailureFilter] = useState<string>("");

  // New Run Form State
  const [runName, setRunName] = useState(`Evaluation Run ${new Date().toLocaleTimeString()}`);
  const [agentVersion, setAgentVersion] = useState("v1.0.0-baseline");
  const [datasetId, setDatasetId] = useState(BUILTIN_DATASET_ID);
  const [split, setSplit] = useState("dev");
  const [trialsPerTask, setTrialsPerTask] = useState(2);
  const [useMock, setUseMock] = useState(true);
  const [taskLimit, setTaskLimit] = useState<string>("25");
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);

  const selectedAgent = agents.find((a) => a.id === agentVersion);
  const selectedDataset = datasets.find((d) => d.id === datasetId);
  const isHttpAgent = selectedAgent?.agent_type === "http";
  // HTTP agents can't run the built-in dataset (it needs this app's own tools)
  const availableDatasets = datasets.filter((d) => !(isHttpAgent && d.builtin));
  const mockAllowed = !isHttpAgent && datasetId === BUILTIN_DATASET_ID;
  const splitCount = (d?: DatasetInfo) =>
    !d ? undefined : split === "dev" ? d.dev_count : split === "holdout" ? d.holdout_count : d.task_count;

  useEffect(() => {
    Promise.all([api.listAgents(), api.listDatasets()])
      .then(([a, d]) => {
        setAgents(a);
        setDatasets(d);
      })
      .catch((err) => console.error(err));
  }, []);

  // Keep the dataset choice valid for the chosen agent
  useEffect(() => {
    if (datasets.length && !availableDatasets.some((d) => d.id === datasetId)) {
      setDatasetId(availableDatasets[0]?.id ?? "");
    }
  }, [agentVersion, datasets]);

  const loadRuns = async () => {
    try {
      setLoading(true);
      const data = await api.listRuns();
      setRuns(data);
      if (data.length > 0 && !selectedRunId) {
        setSelectedRunId(data[0].id);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadTrials = async (runId: string) => {
    try {
      const res = await api.listRunTrials(
        runId,
        1,
        100,
        statusFilter === "all" ? undefined : statusFilter,
        failureFilter || undefined
      );
      setTrials(res.trials);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  useEffect(() => {
    if (selectedRunId) {
      loadTrials(selectedRunId);
    }
  }, [selectedRunId, statusFilter, failureFilter]);

  const handleStartRun = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setIsExecuting(true);
      const res = await api.createRun({
        run_name: runName,
        agent_version_id: agentVersion,
        dataset_id: datasetId,
        split: split,
        trials_per_task: trialsPerTask,
        use_mock: mockAllowed && useMock,
        task_limit: taskLimit ? Math.max(1, Math.min(500, Number(taskLimit))) : undefined
      });
      await loadRuns();
      setSelectedRunId(res.run_id);
    } catch (err: any) {
      alert(`Error starting evaluation: ${err.message}`);
    } finally {
      setIsExecuting(false);
    }
  };

  const selectedRun = runs.find((r) => r.id === selectedRunId);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Page Title */}
      <div>
        <h2 className="text-xl font-bold text-gray-100">Evaluation Runner & Trial Inspector</h2>
        <p className="text-xs text-gray-400">
          Execute repeated trials with isolated SQLite transactions to quantify agent reliability and failure modes.
        </p>
      </div>

      {/* New Run Launcher Card */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 shadow-lg">
        <div className="flex items-center space-x-2 text-sm font-semibold text-gray-200 mb-4">
          <Sliders className="w-4 h-4 text-blue-400" />
          <span>Configure & Launch Evaluation Experiment</span>
        </div>

        <form onSubmit={handleStartRun} className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-gray-400 mb-1">Run Name</label>
            <input
              type="text"
              value={runName}
              onChange={(e) => setRunName(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Agent Version</label>
            <select
              value={agentVersion}
              onChange={(e) => setAgentVersion(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
            >
              {agents.length === 0 && <option value={agentVersion}>{agentVersion}</option>}
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.id} ({a.agent_type === "http" ? "HTTP" : a.model_name})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Dataset</label>
            <select
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
            >
              {availableDatasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Dataset Split</label>
            <select
              value={split}
              onChange={(e) => setSplit(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
            >
              <option value="dev">Dev split{selectedDataset ? ` (${selectedDataset.dev_count} tasks)` : ""}</option>
              <option value="holdout">Frozen holdout{selectedDataset ? ` (${selectedDataset.holdout_count} tasks)` : ""}</option>
              <option value="all">All tasks{selectedDataset ? ` (${selectedDataset.task_count})` : ""}</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Trials / Task</label>
            <select
              value={trialsPerTask}
              onChange={(e) => setTrialsPerTask(Number(e.target.value))}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
            >
              <option value={1}>1 Trial</option>
              <option value={2}>2 Trials</option>
              <option value={4}>4 Trials (pass@4 / pass^4)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Max tasks</label>
            <input
              type="number"
              min={1}
              max={500}
              value={taskLimit}
              onChange={(e) => setTaskLimit(e.target.value)}
              placeholder={`all (${splitCount(selectedDataset) ?? "?"})`}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="md:col-span-4 flex items-center justify-between gap-4 pt-2 border-t border-gray-800">
            {mockAllowed ? (
              <div className="flex items-center space-x-2 text-xs text-gray-400">
                <input
                  type="checkbox"
                  id="useMock"
                  checked={useMock}
                  onChange={(e) => setUseMock(e.target.checked)}
                  className="rounded border-gray-700 text-blue-600 focus:ring-0"
                />
                <label htmlFor="useMock">Use Deterministic Mock Agent (no API key, reproducible). Untick to call the real model (admin only).</label>
              </div>
            ) : (
              <p className="text-xs text-gray-400">
                {isHttpAgent ? "Calls your agent's endpoint for every task (admin only)." : "Calls the real model for every task (admin only)."}
              </p>
            )}

            <button
              type="submit"
              disabled={isExecuting || !datasetId}
              className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white px-5 py-2 rounded-lg text-xs font-semibold transition flex items-center space-x-2 shadow-md shadow-blue-600/30"
            >
              {isExecuting ? (
                <>
                  <RotateCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Running trials… this can take a while</span>
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5 fill-current" />
                  <span>Start Evaluation Run</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {/* Runs List & Selected Trials Table Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Runs List */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider">Evaluation History</h3>
            <button onClick={loadRuns} className="text-gray-400 hover:text-gray-200 text-xs flex items-center space-x-1">
              <RotateCw className="w-3 h-3" />
              <span>Refresh</span>
            </button>
          </div>

          <div className="space-y-2 max-h-[600px] overflow-y-auto">
            {runs.map((r) => {
              const isSelected = r.id === selectedRunId;
              const rate = r.success_rate !== null ? `${(r.success_rate * 100).toFixed(1)}%` : "N/A";
              return (
                <div
                  key={r.id}
                  onClick={() => setSelectedRunId(r.id)}
                  className={`p-3.5 rounded-lg border cursor-pointer transition ${
                    isSelected
                      ? "bg-blue-950/40 border-blue-600/80 shadow-md"
                      : "bg-gray-950/60 border-gray-800 hover:border-gray-700"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-xs text-gray-200 truncate">{r.name}</span>
                    <span className="text-[11px] font-bold text-emerald-400">{rate}</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-gray-400">
                    <span>{r.agent_version}</span>
                    <span className="uppercase text-gray-500">
                      {r.dataset_id && r.dataset_id !== BUILTIN_DATASET_ID ? `${r.dataset_id} · ` : ""}
                      {r.split} split
                    </span>
                  </div>
                  <div className="text-[10px] text-gray-500 mt-1">
                    {r.completed_tasks} / {r.total_tasks} tasks • {r.trials_per_task} trials/task
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Trials Table */}
        <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pb-3 border-b border-gray-800">
            <div>
              <h3 className="text-sm font-bold text-gray-200">
                Trials for: {selectedRun?.name || "Select Run"}
              </h3>
              <p className="text-xs text-gray-500">
                Click any trial to inspect complete trajectory timeline and tool logs.
              </p>
            </div>

            {/* Filter controls */}
            <div className="flex items-center space-x-2">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="bg-gray-950 border border-gray-700 rounded px-2.5 py-1 text-xs text-gray-300"
              >
                <option value="all">All Outcomes</option>
                <option value="success">Passed Only</option>
                <option value="failure">Failed Only</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto max-h-[550px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-gray-950 text-gray-400 sticky top-0 uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-2.5 px-3">Trial ID</th>
                  <th className="py-2.5 px-3">Task ID</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Failure Category</th>
                  <th className="py-2.5 px-3">Latency</th>
                  <th className="py-2.5 px-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60 font-mono">
                {trials.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-gray-500 font-sans">
                      No matching trials found.
                    </td>
                  </tr>
                ) : (
                  trials.map((t) => (
                    <tr key={t.id} className="hover:bg-gray-800/40 transition">
                      <td className="py-2 px-3 text-gray-400 truncate max-w-[120px]">{t.id}</td>
                      <td className="py-2 px-3 text-blue-400 font-semibold">{t.task_id}</td>
                      <td className="py-2 px-3">
                        {t.success ? (
                          <span className="inline-flex items-center space-x-1 text-emerald-400 bg-emerald-950/60 px-2 py-0.5 rounded text-[11px] font-sans font-medium">
                            <CheckCircle2 className="w-3 h-3" />
                            <span>PASS</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center space-x-1 text-rose-400 bg-rose-950/60 px-2 py-0.5 rounded text-[11px] font-sans font-medium">
                            <XCircle className="w-3 h-3" />
                            <span>FAIL</span>
                          </span>
                        )}
                      </td>
                      <td className="py-2 px-3 text-gray-300 font-sans truncate max-w-[180px]">
                        {t.failure_category ? (
                          <span className="text-amber-400 font-medium">
                            {t.failure_category.replace(/_/g, " ")}
                          </span>
                        ) : (
                          <span className="text-gray-500">—</span>
                        )}
                      </td>
                      <td className="py-2 px-3 text-gray-400">{t.latency_ms.toFixed(0)}ms</td>
                      <td className="py-2 px-3 font-sans">
                        <button
                          onClick={() => onSelectTrial(t.id)}
                          className="text-blue-400 hover:text-blue-300 flex items-center space-x-1 text-xs font-medium"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          <span>View Trace</span>
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
