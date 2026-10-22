import React, { useEffect, useState } from "react";
import {
  TrendingUp,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  Play,
  RotateCw,
  GitBranch,
  Layers,
  ArrowRight
} from "lucide-react";
import { api } from "../api/client";

export const ImprovementWorkflow: React.FC = () => {
  const [candidates, setCandidates] = useState<any[]>([]);
  const [regressionTasks, setRegressionTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionStatus, setActionStatus] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const res = await api.listCandidates();
      setCandidates(res.versions);
      setRegressionTasks(res.regression_tasks);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handlePromote = async (versionId: string) => {
    try {
      const res = await api.promoteCandidate(versionId);
      setActionStatus(res.message);
      await loadData();
    } catch (err: any) {
      alert(`Promotion error: ${err.message}`);
    }
  };

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Title */}
      <div>
        <h2 className="text-xl font-bold text-gray-100">Controlled Continuous Improvement Pipeline</h2>
        <p className="text-xs text-gray-400">
          A disciplined regression-prevention loop that converts failures into tests and evaluates candidates against frozen holdouts.
        </p>
      </div>

      {actionStatus && (
        <div className="bg-emerald-950/60 border border-emerald-800 text-emerald-400 p-4 rounded-xl text-xs font-semibold flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4" />
          <span>{actionStatus}</span>
        </div>
      )}

      {/* 12-Step Lifecycle Diagram Banner */}
      <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6 space-y-4">
        <h3 className="text-xs font-bold text-blue-400 uppercase tracking-wider flex items-center space-x-2">
          <Layers className="w-4 h-4" />
          <span>Continuous Improvement Protocol Lifecycle</span>
        </h3>

        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-2 text-center text-[11px]">
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">01</span>
            <span className="text-gray-200">Run Baseline on Dev</span>
          </div>
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">02</span>
            <span className="text-gray-200">Collect & Review Failures</span>
          </div>
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">03</span>
            <span className="text-gray-200">Add Regression Tasks</span>
          </div>
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">04</span>
            <span className="text-gray-200">Propose Candidate Fix</span>
          </div>
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">05</span>
            <span className="text-emerald-400 font-semibold">Gated Holdout Eval</span>
          </div>
          <div className="bg-gray-950 p-3 rounded-lg border border-gray-800">
            <span className="text-gray-500 font-bold block mb-1">06</span>
            <span className="text-blue-400 font-semibold">Promote / Reject</span>
          </div>
        </div>
      </div>

      {/* Agent Versions Management Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Versions Table */}
        <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-gray-200 flex items-center space-x-2">
              <GitBranch className="w-4 h-4 text-purple-400" />
              <span>Registered Agent Versions</span>
            </h3>
            <button onClick={loadData} className="text-xs text-gray-400 hover:text-gray-200">
              Refresh
            </button>
          </div>

          <div className="space-y-3">
            {candidates.map((v) => (
              <div
                key={v.id}
                className="bg-gray-950 p-4 rounded-xl border border-gray-800 flex flex-col md:flex-row items-start md:items-center justify-between gap-4"
              >
                <div>
                  <div className="flex items-center space-x-2">
                    <span className="font-mono font-bold text-xs text-gray-100">{v.version_tag}</span>
                    {v.is_active && (
                      <span className="bg-emerald-950 text-emerald-400 border border-emerald-800 text-[10px] uppercase font-bold px-2 py-0.5 rounded">
                        Active Production
                      </span>
                    )}
                    {v.is_promoted && !v.is_active && (
                      <span className="bg-blue-950 text-blue-400 border border-blue-800 text-[10px] uppercase font-bold px-2 py-0.5 rounded">
                        Promoted
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-gray-400 mt-1 max-w-md">{v.notes}</p>
                </div>

                <div className="flex items-center space-x-3">
                  {!v.is_active && (
                    <button
                      onClick={() => handlePromote(v.id)}
                      className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-3 py-1.5 rounded-lg transition"
                    >
                      Promote to Active
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Regression Tasks Backlog */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider">
              Regression Backlog ({regressionTasks.length})
            </h3>
            <span className="text-[10px] text-gray-500">Auto-Deduplicated</span>
          </div>

          <div className="space-y-2 max-h-[450px] overflow-y-auto">
            {regressionTasks.length === 0 ? (
              <div className="text-xs text-gray-500 p-4 text-center">
                No regression tasks yet. Review failed trials to generate targeted tests.
              </div>
            ) : (
              regressionTasks.map((rt) => (
                <div key={rt.id} className="bg-gray-950 p-3 rounded-lg border border-gray-800 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-blue-400 font-semibold">{rt.id}</span>
                    <span className="text-[10px] text-gray-500">{rt.dataset_version}</span>
                  </div>
                  <p className="text-gray-300 text-[11px] truncate">{rt.input}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
