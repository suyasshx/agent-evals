import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  RotateCw,
  PlusCircle,
  Eye,
  CheckCircle2,
  FileText,
  Tag,
  ArrowRight
} from "lucide-react";
import { api } from "../api/client";
import { TrialListItem, EvaluationRunSummary } from "../types";

const FAILURE_TAXONOMY_CATEGORIES = [
  { key: "wrong_tool_selection", label: "Wrong Tool Selection" },
  { key: "incorrect_tool_arguments", label: "Incorrect Tool Arguments" },
  { key: "skipped_verification", label: "Skipped Verification" },
  { key: "policy_violation", label: "Policy Violation" },
  { key: "unsupported_or_fabricated_claim", label: "Unsupported or Fabricated Claim" },
  { key: "fabricated_action", label: "Fabricated Action" },
  { key: "incorrect_final_db_state", label: "Incorrect Final DB State" },
  { key: "premature_refusal", label: "Premature Refusal" },
  { key: "failure_to_ask_clarification", label: "Failure to Ask Clarification" },
  { key: "infinite_or_repetitive_loop", label: "Infinite or Repetitive Loop" },
];

interface FailureAnalysisProps {
  onSelectTrial: (trialId: string) => void;
}

export const FailureAnalysis: React.FC<FailureAnalysisProps> = ({ onSelectTrial }) => {
  const [runs, setRuns] = useState<EvaluationRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [failedTrials, setFailedTrials] = useState<TrialListItem[]>([]);
  const [loading, setLoading] = useState(false);

  // Review & Annotate Modal State
  const [annotatingTrial, setAnnotatingTrial] = useState<TrialListItem | null>(null);
  const [assignedCategory, setAssignedCategory] = useState<string>("");
  const [reviewerNotes, setReviewerNotes] = useState<string>("");
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const allRuns = await api.listRuns();
      setRuns(allRuns);
      if (allRuns.length > 0 && !selectedRunId) {
        setSelectedRunId(allRuns[0].id);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadFailedTrials = async (runId: string) => {
    try {
      setLoading(true);
      const res = await api.listRunTrials(runId, 1, 100, "failure");
      setFailedTrials(res.trials);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (selectedRunId) {
      loadFailedTrials(selectedRunId);
    }
  }, [selectedRunId]);

  const handleOpenAnnotate = (t: TrialListItem) => {
    setAnnotatingTrial(t);
    setAssignedCategory(t.failure_category || "policy_violation");
    setReviewerNotes("");
    setActionMessage(null);
  };

  const handleSaveAnnotation = async () => {
    if (!annotatingTrial) return;
    try {
      await api.annotateTrial(annotatingTrial.id, assignedCategory, reviewerNotes);
      setActionMessage("Annotation successfully recorded.");
      await loadFailedTrials(selectedRunId);
      setTimeout(() => setAnnotatingTrial(null), 1200);
    } catch (err: any) {
      alert(`Error saving annotation: ${err.message}`);
    }
  };

  const handleConvertToRegression = async (trialId: string) => {
    try {
      const res = await api.createRegressionTask(trialId, "v1.1");
      alert(res.message);
    } catch (err: any) {
      alert(`Error creating regression task: ${err.message}`);
    }
  };

  // Group counts by category
  const categoryCounts: Record<string, number> = {};
  for (const t of failedTrials) {
    const cat = t.failure_category || "uncategorized";
    categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;
  }

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Failure Review & Root-Cause Taxonomy</h2>
          <p className="text-xs text-gray-400">
            Systematic inspection of failed trials, categorization according to standard taxonomy, and regression suite expansion.
          </p>
        </div>

        {/* Run Selector */}
        <div className="flex items-center space-x-2">
          <span className="text-xs text-gray-400">Select Run:</span>
          <select
            value={selectedRunId}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="bg-gray-900 border border-gray-800 rounded-lg px-3 py-1.5 text-xs text-gray-200"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.agent_version})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Failure Category Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {FAILURE_TAXONOMY_CATEGORIES.map((cat) => {
          const count = categoryCounts[cat.key] || 0;
          return (
            <div
              key={cat.key}
              className={`p-3.5 rounded-xl border transition ${
                count > 0
                  ? "bg-gray-900 border-amber-900/40 hover:border-amber-700/60"
                  : "bg-gray-950/60 border-gray-800/80 text-gray-500"
              }`}
            >
              <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400 truncate mb-1">
                {cat.label}
              </div>
              <div className={`text-2xl font-black ${count > 0 ? "text-amber-400" : "text-gray-600"}`}>
                {count}
              </div>
              <div className="text-[10px] text-gray-500 mt-1">
                {count > 0 ? "Flagged by graders" : "No occurrences"}
              </div>
            </div>
          );
        })}
      </div>

      {/* Failed Trials Table */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-gray-200 flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-rose-400" />
            <span>Failed Trajectories Requiring Review ({failedTrials.length})</span>
          </h3>
          <span className="text-xs text-gray-500">
            Standard: Review traces and prioritize top categories for prompt guardrails.
          </span>
        </div>

        <div className="overflow-x-auto max-h-[550px] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-950 text-gray-400 sticky top-0 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="py-2.5 px-3">Trial ID</th>
                <th className="py-2.5 px-3">Task ID</th>
                <th className="py-2.5 px-3">Identified Root Cause</th>
                <th className="py-2.5 px-3">Agent Final Output</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/60">
              {failedTrials.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-gray-500">
                    Zero failures in this run! All tasks succeeded.
                  </td>
                </tr>
              ) : (
                failedTrials.map((t) => (
                  <tr key={t.id} className="hover:bg-gray-800/40 transition">
                    <td className="py-2 px-3 font-mono text-gray-400 truncate max-w-[110px]">{t.id}</td>
                    <td className="py-2 px-3 font-mono font-bold text-blue-400">{t.task_id}</td>
                    <td className="py-2 px-3">
                      <span className="bg-amber-950/60 text-amber-300 border border-amber-800/40 px-2 py-0.5 rounded text-[11px] font-medium">
                        {(t.failure_category || "Uncategorized").replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-gray-300 truncate max-w-[240px]">
                      "{t.final_answer}"
                    </td>
                    <td className="py-2 px-3">
                      {t.is_reviewed ? (
                        <span className="text-emerald-400 text-[10px] uppercase font-bold flex items-center space-x-1">
                          <CheckCircle2 className="w-3 h-3" />
                          <span>Reviewed</span>
                        </span>
                      ) : (
                        <span className="text-amber-400 text-[10px] uppercase font-bold">Pending Review</span>
                      )}
                    </td>
                    <td className="py-2 px-3">
                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => onSelectTrial(t.id)}
                          className="text-blue-400 hover:text-blue-300 font-medium"
                          title="View Trace"
                        >
                          Trace
                        </button>
                        <span className="text-gray-700">|</span>
                        <button
                          onClick={() => handleOpenAnnotate(t)}
                          className="text-purple-400 hover:text-purple-300 font-medium"
                          title="Annotate & Review"
                        >
                          Review
                        </button>
                        <span className="text-gray-700">|</span>
                        <button
                          onClick={() => handleConvertToRegression(t.id)}
                          className="text-emerald-400 hover:text-emerald-300 font-medium"
                          title="Add to Regression Suite"
                        >
                          +Regression
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Review & Annotate Modal */}
      {annotatingTrial && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6 max-w-lg w-full space-y-4 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-gray-800">
              <h3 className="text-base font-bold text-gray-100">Review & Annotate Trial</h3>
              <button
                onClick={() => setAnnotatingTrial(null)}
                className="text-gray-500 hover:text-gray-300 text-sm"
              >
                ✕
              </button>
            </div>

            <div>
              <span className="text-xs text-gray-400 block mb-1">Trial / Task:</span>
              <div className="font-mono text-xs text-blue-400 bg-gray-950 p-2 rounded border border-gray-800">
                {annotatingTrial.id} ({annotatingTrial.task_id})
              </div>
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Standard Failure Category</label>
              <select
                value={assignedCategory}
                onChange={(e) => setAssignedCategory(e.target.value)}
                className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2 text-xs text-gray-200"
              >
                {FAILURE_TAXONOMY_CATEGORIES.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Reviewer Notes & Actionable Remedy</label>
              <textarea
                rows={3}
                value={reviewerNotes}
                onChange={(e) => setReviewerNotes(e.target.value)}
                placeholder="e.g. Agent attempted cancellation without checking get_order status first. Add step constraint."
                className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2.5 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </div>

            {actionMessage && (
              <div className="text-xs text-emerald-400 bg-emerald-950/60 p-2 rounded border border-emerald-800/40">
                {actionMessage}
              </div>
            )}

            <div className="flex items-center justify-end space-x-3 pt-2">
              <button
                onClick={() => setAnnotatingTrial(null)}
                className="text-xs text-gray-400 hover:text-gray-200 px-3 py-1.5"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveAnnotation}
                className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-4 py-2 rounded-lg transition"
              >
                Save Review
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
