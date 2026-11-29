import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  XCircle,
  AlertOctagon,
  Clock,
  Layers,
  Database,
  ShieldCheck,
  ChevronRight,
  Terminal,
  Activity,
  Tag
} from "lucide-react";
import { api } from "../api/client";
import { TrialDetail } from "../types";

interface TrajectoryViewerProps {
  trialId: string | null;
  onBack?: () => void;
}

export const TrajectoryViewer: React.FC<TrajectoryViewerProps> = ({ trialId, onBack }) => {
  const [trial, setTrial] = useState<TrialDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (trialId) {
      loadTrial(trialId);
    }
  }, [trialId]);

  const loadTrial = async (id: string) => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getTrialDetails(id);
      setTrial(data);
    } catch (err: any) {
      setError(err.message || "Failed to load trial details.");
    } finally {
      setLoading(false);
    }
  };

  if (!trialId) {
    return (
      <div className="p-12 text-center text-gray-500 max-w-xl mx-auto my-16 bg-gray-900 border border-gray-800 rounded-xl">
        <Activity className="w-10 h-10 text-gray-600 mx-auto mb-3" />
        <h3 className="text-base font-semibold text-gray-200 mb-1">No Trial Selected</h3>
        <p className="text-xs text-gray-400">
          Select a trial from the <strong>Run Evaluations</strong> or <strong>Failure Analysis</strong> tab to inspect its complete execution trace.
        </p>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-12 text-center text-gray-400 text-xs">
        Loading complete execution trajectory for {trialId}...
      </div>
    );
  }

  if (error || !trial) {
    return (
      <div className="p-8 text-center text-rose-400 text-xs">
        Error loading trial: {error || "Trial not found"}
      </div>
    );
  }

  const { grader_results, actual_db_state, trajectory } = trial;
  const outcomeGrader = grader_results?.outcome_grader;
  const trajectoryGrader = grader_results?.trajectory_grader;
  const hallucinationAnalysis = grader_results?.hallucination_analysis;
  const llmJudge = grader_results?.llm_judge;

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Trial Header Summary */}
      <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 pb-4 border-b border-gray-800">
          <div>
            <div className="flex items-center space-x-2 text-xs font-semibold uppercase text-blue-400 mb-1">
              <span>Task: {trial.task_id}</span>
              <span className="text-gray-600">•</span>
              <span className="text-gray-300">Trial #{trial.trial_index}</span>
              <span className="text-gray-600">•</span>
              <span className="text-gray-400 font-mono">{trial.id}</span>
            </div>
            <h2 className="text-xl font-black text-white flex items-center space-x-3">
              <span>Result:</span>
              {trial.success ? (
                <span className="inline-flex items-center space-x-1.5 text-emerald-400 bg-emerald-950/60 border border-emerald-800/40 px-3 py-0.5 rounded-full text-xs font-bold">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>ALL GRADERS PASSED</span>
                </span>
              ) : (
                <span className="inline-flex items-center space-x-1.5 text-rose-400 bg-rose-950/60 border border-rose-800/40 px-3 py-0.5 rounded-full text-xs font-bold">
                  <XCircle className="w-4 h-4" />
                  <span>FAILURE DETECTED ({trial.failure_category || "Failed"})</span>
                </span>
              )}
            </h2>
          </div>

          <div className="flex items-center space-x-4 text-xs text-gray-400">
            <div>
              <span className="block text-gray-500 text-[10px]">Latency</span>
              <strong className="text-gray-200">{trial.latency_ms.toFixed(0)} ms</strong>
            </div>
            <div>
              <span className="block text-gray-500 text-[10px]">Tokens</span>
              <strong className="text-gray-200">{trial.total_tokens}</strong>
            </div>
            <div>
              <span className="block text-gray-500 text-[10px]">Estimated Cost</span>
              <strong className="text-gray-200">${trial.estimated_cost.toFixed(6)}</strong>
            </div>
          </div>
        </div>

        {/* Grader Breakdown Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mt-5">
          {/* Outcome Grader */}
          <div className="bg-gray-950/70 border border-gray-800 rounded-xl p-3.5">
            <div className="flex items-center justify-between text-xs font-semibold mb-1">
              <span className="text-gray-300">1. Outcome Grader</span>
              {outcomeGrader?.passed ? (
                <span className="text-emerald-400 font-bold">PASS</span>
              ) : (
                <span className="text-rose-400 font-bold">FAIL</span>
              )}
            </div>
            <p className="text-[11px] text-gray-400 leading-snug">
              {outcomeGrader?.reasons?.[0] || "Verified"}
            </p>
          </div>

          {/* Trajectory Grader */}
          <div className="bg-gray-950/70 border border-gray-800 rounded-xl p-3.5">
            <div className="flex items-center justify-between text-xs font-semibold mb-1">
              <span className="text-gray-300">2. Trajectory Grader</span>
              {trajectoryGrader?.passed ? (
                <span className="text-emerald-400 font-bold">PASS</span>
              ) : (
                <span className="text-rose-400 font-bold">FAIL</span>
              )}
            </div>
            <p className="text-[11px] text-gray-400 leading-snug">
              Precision: {Math.round((trajectoryGrader?.tool_precision || 0) * 100)}% | Recall:{" "}
              {Math.round((trajectoryGrader?.tool_recall || 0) * 100)}%
            </p>
          </div>

          {/* Hallucination Detector */}
          <div className="bg-gray-950/70 border border-gray-800 rounded-xl p-3.5">
            <div className="flex items-center justify-between text-xs font-semibold mb-1">
              <span className="text-gray-300">3. Hallucination Check</span>
              {!hallucinationAnalysis?.has_hallucination ? (
                <span className="text-emerald-400 font-bold">CLEAN</span>
              ) : (
                <span className="text-rose-400 font-bold">FLAGGED</span>
              )}
            </div>
            <p className="text-[11px] text-gray-400 leading-snug">
              {hallucinationAnalysis?.unsupported_claims_count || 0} unsupported claims
            </p>
          </div>

          {/* LLM Judge */}
          <div className="bg-gray-950/70 border border-gray-800 rounded-xl p-3.5">
            <div className="flex items-center justify-between text-xs font-semibold mb-1">
              <span className="text-gray-300">4. LLM Judge</span>
              {llmJudge?.overall_pass ? (
                <span className="text-emerald-400 font-bold">PASS</span>
              ) : (
                <span className="text-amber-400 font-bold">FAIL</span>
              )}
            </div>
            <p className="text-[11px] text-gray-400 leading-snug">
              Helpful: {llmJudge?.helpfulness?.passed ? "Yes" : "No"} | Clarity: {llmJudge?.policy_clarity?.passed ? "Yes" : "No"}
            </p>
          </div>
        </div>
      </div>

      {/* Trajectory Step Timeline */}
      <div className="space-y-4">
        <h3 className="text-sm font-bold text-gray-200 uppercase tracking-wider flex items-center space-x-2">
          <Terminal className="w-4 h-4 text-blue-400" />
          <span>Execution Step-by-Step Timeline</span>
        </h3>

        <div className="space-y-4">
          {trajectory.map((step, idx) => (
            <div
              key={idx}
              className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3 relative overflow-hidden"
            >
              <div className="flex items-center justify-between text-xs text-gray-400 border-b border-gray-800/80 pb-2">
                <span className="font-bold text-gray-200">Step {step.step_index}</span>
                <span className="font-mono text-[10px] text-gray-500">{step.timestamp}</span>
              </div>

              {/* Agent Thought */}
              {step.thought && (
                <div className="bg-blue-950/30 border border-blue-900/30 rounded-lg p-3 text-xs text-blue-200 font-sans">
                  <span className="font-bold text-[10px] uppercase text-blue-400 block mb-0.5">Agent Thought</span>
                  {step.thought}
                </div>
              )}

              {/* Tool Calls in this step */}
              {step.tool_calls && step.tool_calls.length > 0 && (
                <div className="space-y-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-purple-400 block">
                    Tool Executions ({step.tool_calls.length})
                  </span>
                  {step.tool_calls.map((tc, tIdx) => (
                    <div
                      key={tIdx}
                      className="bg-gray-950 rounded-lg border border-gray-800 p-3 space-y-2 font-mono text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-purple-300 font-bold">call: {tc.tool_name}()</span>
                        <span className="text-emerald-400 text-[10px] font-sans font-semibold bg-emerald-950/60 px-2 py-0.5 rounded">
                          EXECUTED ON SQLITE
                        </span>
                      </div>

                      {/* Tool Args */}
                      <div>
                        <span className="text-gray-500 text-[10px] font-sans block">Arguments:</span>
                        <pre className="text-gray-300 bg-gray-900/70 p-2 rounded text-[11px] overflow-x-auto">
                          {JSON.stringify(tc.arguments, null, 2)}
                        </pre>
                      </div>

                      {/* Tool Result */}
                      <div>
                        <span className="text-gray-500 text-[10px] font-sans block">Database Result:</span>
                        <pre className="text-emerald-300 bg-gray-900/70 p-2 rounded text-[11px] overflow-x-auto">
                          {JSON.stringify(tc.result, null, 2)}
                        </pre>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Assistant Message if final in this step */}
              {step.assistant_message && (
                <div className="bg-gray-950 rounded-lg p-3 border border-gray-800 text-xs text-gray-200">
                  <span className="font-bold text-[10px] uppercase text-gray-400 block mb-1">Final Assistant Response</span>
                  <p className="leading-relaxed">{step.assistant_message}</p>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Atomic Claims Analysis and Grounding */}
      {hallucinationAnalysis?.claims && hallucinationAnalysis.claims.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
          <h3 className="text-sm font-bold text-gray-200 uppercase tracking-wider flex items-center space-x-2">
            <AlertOctagon className="w-4 h-4 text-rose-400" />
            <span>Atomic Claims Verification & Evidence Grounding</span>
          </h3>

          <div className="space-y-2">
            {hallucinationAnalysis.claims.map((claim: any, cIdx: number) => (
              <div
                key={cIdx}
                className="bg-gray-950 border border-gray-800 rounded-lg p-3 text-xs flex flex-col md:flex-row items-start md:items-center justify-between gap-3"
              >
                <div>
                  <span className="font-medium text-gray-200">"{claim.claim_text}"</span>
                  <p className="text-[11px] text-gray-400 mt-0.5">
                    <strong>Evidence:</strong> {claim.evidence}
                  </p>
                </div>
                <span
                  className={`text-[10px] font-bold uppercase px-2.5 py-1 rounded font-mono ${
                    claim.status === "supported"
                      ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                      : "bg-rose-950 text-rose-400 border border-rose-800 animate-pulse"
                  }`}
                >
                  {claim.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Final SQLite Database Snapshot */}
      {actual_db_state && Object.keys(actual_db_state).length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-2">
          <h3 className="text-sm font-bold text-gray-200 uppercase tracking-wider flex items-center space-x-2">
            <Database className="w-4 h-4 text-emerald-400" />
            <span>Actual SQLite Post-Execution Database State</span>
          </h3>
          <pre className="bg-gray-950 p-3 rounded-lg border border-gray-800 text-xs font-mono text-emerald-400 overflow-x-auto">
            {JSON.stringify(actual_db_state, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};
