import React, { useEffect, useState } from "react";
import {
  Scale,
  CheckCircle2,
  AlertTriangle,
  RotateCw,
  HelpCircle,
  TrendingUp,
  Percent,
  Check
} from "lucide-react";
import { api } from "../api/client";
import { JudgeValidationReport } from "../types";

export const JudgeValidation: React.FC = () => {
  const [data, setData] = useState<JudgeValidationReport | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    try {
      setLoading(true);
      const res = await api.getJudgeValidation();
      setData(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  if (loading) {
    return <div className="p-12 text-center text-xs text-gray-400">Loading judge validation statistics...</div>;
  }

  if (!data || data.status === "insufficient_data") {
    return (
      <div className="p-12 text-center text-gray-500 max-w-lg mx-auto my-16 bg-gray-900 border border-gray-800 rounded-xl">
        <Scale className="w-10 h-10 text-gray-600 mx-auto mb-3" />
        <h3 className="text-base font-semibold text-gray-200 mb-1">Insufficient Human Annotation Data</h3>
        <p className="text-xs text-gray-400">
          The judge validation engine requires at least 15–20 annotated trials across <code>judge-dev</code> and <code>judge-test</code> splits before computing reliable confusion metrics.
        </p>
      </div>
    );
  }

  const { confusion_matrix, true_positive_rate, true_negative_rate, accuracy, cohens_kappa, interpretation, sample_size, bias_analysis } = data;

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">LLM Judge Validation & Human Agreement</h2>
          <p className="text-xs text-gray-400">
            Empirical validation of LLM Judge decisions against ground-truth human annotations across <code>judge-dev</code> and <code>judge-test</code> splits.
          </p>
        </div>

        {sample_size < 30 && (
          <div className="flex items-center space-x-2 bg-amber-950/60 border border-amber-800/40 text-amber-400 px-3 py-1.5 rounded-lg text-xs font-medium">
            <AlertTriangle className="w-4 h-4" />
            <span>Sample Notice: {sample_size} labeled trials (Expanding towards 100 benchmark goal)</span>
          </div>
        )}
      </div>

      {/* Primary Validation Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Cohen's Kappa */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition-colors">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Cohen's Kappa (κ)</span>
            <Scale className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-3xl font-black text-blue-400">{cohens_kappa.toFixed(3)}</div>
          <div className="text-[11px] text-emerald-400 font-semibold mt-2">
            {interpretation} (Chance-Adjusted)
          </div>
        </div>

        {/* Accuracy */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition-colors">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>Overall Accuracy</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-3xl font-black text-gray-100">{(accuracy * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2">
            Agreement with Human Ground Truth
          </div>
        </div>

        {/* TPR (Sensitivity) */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition-colors">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>True Positive Rate (TPR)</span>
            <Percent className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-3xl font-black text-emerald-400">{(true_positive_rate * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2">
            Sensitivity: Correctly Passing Valid Runs
          </div>
        </div>

        {/* TNR (Specificity) */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-700 transition-colors">
          <div className="flex items-center justify-between text-gray-400 mb-2 text-xs font-medium">
            <span>True Negative Rate (TNR)</span>
            <Percent className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-3xl font-black text-purple-400">{(true_negative_rate * 100).toFixed(1)}%</div>
          <div className="text-[11px] text-gray-500 mt-2">
            Specificity: Correctly Flagging Violations
          </div>
        </div>
      </div>

      {/* Confusion Matrix and Bias Analysis Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Confusion Matrix Table */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
          <div>
            <h3 className="text-sm font-bold text-gray-200">2x2 Confusion Matrix</h3>
            <p className="text-xs text-gray-500">Human Ground-Truth vs LLM Judge Prediction</p>
          </div>

          <div className="grid grid-cols-3 gap-2 text-center text-xs font-mono pt-2">
            {/* Header row */}
            <div className="p-2 text-gray-500 text-[11px] font-sans">Ground \ Pred</div>
            <div className="p-2 font-bold text-gray-300 bg-gray-950 rounded">Judge PASS</div>
            <div className="p-2 font-bold text-gray-300 bg-gray-950 rounded">Judge FAIL</div>

            {/* Row 1: Human PASS */}
            <div className="p-2 font-bold text-gray-300 bg-gray-950 rounded flex items-center justify-center font-sans">
              Human PASS
            </div>
            <div className="p-4 bg-emerald-950/50 border border-emerald-800/40 rounded-lg">
              <span className="text-2xl font-black text-emerald-400 block">{confusion_matrix.true_positive}</span>
              <span className="text-[11px] text-emerald-500 font-sans">True Positive</span>
            </div>
            <div className="p-4 bg-rose-950/40 border border-rose-800/30 rounded-lg">
              <span className="text-2xl font-black text-rose-400 block">{confusion_matrix.false_negative}</span>
              <span className="text-[11px] text-rose-500 font-sans">False Negative</span>
            </div>

            {/* Row 2: Human FAIL */}
            <div className="p-2 font-bold text-gray-300 bg-gray-950 rounded flex items-center justify-center font-sans">
              Human FAIL
            </div>
            <div className="p-4 bg-amber-950/40 border border-amber-800/30 rounded-lg">
              <span className="text-2xl font-black text-amber-400 block">{confusion_matrix.false_positive}</span>
              <span className="text-[11px] text-amber-500 font-sans">False Positive</span>
            </div>
            <div className="p-4 bg-purple-950/50 border border-purple-800/40 rounded-lg">
              <span className="text-2xl font-black text-purple-400 block">{confusion_matrix.true_negative}</span>
              <span className="text-[11px] text-purple-500 font-sans">True Negative</span>
            </div>
          </div>
        </div>

        {/* Bias Evaluation Card */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
          <div>
            <h3 className="text-sm font-bold text-gray-200">Position & Verbosity Bias Audit</h3>
            <p className="text-xs text-gray-500">
              Evaluates if the judge favors longer responses or exhibits systematic decision skew.
            </p>
          </div>

          {bias_analysis?.verbosity_bias && (
            <div className="space-y-3 pt-2">
              <div className="bg-gray-950 p-4 rounded-lg border border-gray-800 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-gray-400">Pass Rate on Long Responses (&gt;180 chars):</span>
                  <strong className="text-gray-200">
                    {(bias_analysis.verbosity_bias.long_response_pass_rate * 100).toFixed(1)}%
                  </strong>
                </div>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-gray-400">Pass Rate on Short Responses (≤180 chars):</span>
                  <strong className="text-gray-200">
                    {(bias_analysis.verbosity_bias.short_response_pass_rate * 100).toFixed(1)}%
                  </strong>
                </div>
                <div className="flex items-center justify-between text-xs pt-1 border-t border-gray-800 text-blue-400">
                  <span>Verbosity Disparity (Delta):</span>
                  <strong className="font-mono">
                    {(bias_analysis.verbosity_bias.delta * 100).toFixed(1)}% (Acceptable: ≤ 10%)
                  </strong>
                </div>
              </div>

              <div className="text-[11px] text-gray-400 leading-relaxed bg-blue-950/20 border border-blue-900/30 p-3 rounded-lg">
                <strong>Rubric Enforcement:</strong> The judge is strictly prompted with binary rubrics to penalize verbose evasiveness, maintaining high factual fidelity regardless of message length.
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
