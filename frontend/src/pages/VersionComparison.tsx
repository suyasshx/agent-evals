import React, { useEffect, useState } from "react";
import {
  GitCompare,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  HelpCircle,
  ArrowRight,
  ShieldCheck
} from "lucide-react";
import { api } from "../api/client";
import { VersionComparisonReport, AgentInfo, DatasetInfo, BUILTIN_DATASET_ID } from "../types";

export const VersionComparison: React.FC = () => {
  const [data, setData] = useState<VersionComparisonReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [v1, setV1] = useState("v1.0.0-baseline");
  const [v2, setV2] = useState("v1.1.0-candidate");
  const [split, setSplit] = useState("dev");
  const [datasetId, setDatasetId] = useState(BUILTIN_DATASET_ID);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);

  useEffect(() => {
    Promise.all([api.listAgents(), api.listDatasets()])
      .then(([a, d]) => {
        setAgents(a);
        setDatasets(d);
      })
      .catch((err) => console.error(err));
  }, []);

  const agentOptions = (current: string) => (
    <>
      {!agents.some((a) => a.id === current) && <option value={current}>{current}</option>}
      {agents.map((a) => (
        <option key={a.id} value={a.id}>
          {a.id}
        </option>
      ))}
    </>
  );

  const loadComparison = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.compareVersions(v1, v2, split, datasetId);
      setData(res);
    } catch (err: any) {
      setError(err.message || "Failed to compare versions.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadComparison();
  }, [v1, v2, split, datasetId]);

  const devComp = data?.dev_comparison;

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Paired Version Comparison & Gating</h2>
          <p className="text-xs text-gray-400">
            Rigorous statistical comparison using McNemar's test and paired bootstrap CI to prevent deploying regressions.
          </p>
        </div>

        {/* Version Pickers */}
        <div className="flex items-center space-x-3 bg-gray-900 border border-gray-800 p-2 rounded-xl text-xs">
          <div>
            <span className="text-gray-500 block text-[10px]">Baseline</span>
            <select
              value={v1}
              onChange={(e) => setV1(e.target.value)}
              className="bg-gray-950 border border-gray-700 rounded px-2 py-1 text-gray-200"
            >
              {agentOptions(v1)}
            </select>
          </div>

          <ArrowRight className="w-4 h-4 text-gray-500 mt-3" />

          <div>
            <span className="text-gray-500 block text-[10px]">Candidate</span>
            <select
              value={v2}
              onChange={(e) => setV2(e.target.value)}
              className="bg-gray-950 border border-gray-700 rounded px-2 py-1 text-gray-200"
            >
              {agentOptions(v2)}
            </select>
          </div>

          <div>
            <span className="text-gray-500 block text-[10px]">Dataset</span>
            <select
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              className="bg-gray-950 border border-gray-700 rounded px-2 py-1 text-gray-200"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {loading && <div className="p-12 text-center text-xs text-gray-400">Computing paired statistics...</div>}

      {error && (
        <div className="p-6 bg-gray-900 border border-rose-900/50 rounded-xl text-xs text-rose-300">
          {error}
        </div>
      )}

      {data && !loading && (
        <>
          {/* Gate Decision Banner */}
          <div
            className={`border rounded-2xl p-6 shadow-xl ${
              data.can_promote
                ? "bg-emerald-950/20 border-emerald-800/60"
                : "bg-rose-950/20 border-rose-800/60"
            }`}
          >
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs uppercase font-bold tracking-wider text-gray-400 block mb-1">
                  Deployment Gate Decision
                </span>
                <div className="text-2xl font-black flex items-center space-x-3">
                  {data.can_promote ? (
                    <span className="text-emerald-400 flex items-center space-x-2">
                      <CheckCircle2 className="w-6 h-6" />
                      <span>{data.decision}: PROMOTION APPROVED</span>
                    </span>
                  ) : (
                    <span className="text-rose-400 flex items-center space-x-2">
                      <XCircle className="w-6 h-6" />
                      <span>{data.decision}: PROMOTION REJECTED</span>
                    </span>
                  )}
                </div>
              </div>

              <div className="text-right">
                <span className="text-xs text-gray-400 block">Performance Delta</span>
                <div
                  className={`text-2xl font-black ${
                    devComp && devComp.difference >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {devComp && devComp.difference >= 0 ? "+" : ""}
                  {devComp ? (devComp.difference * 100).toFixed(1) : 0}%
                </div>
              </div>
            </div>

            {/* Decision Rationale */}
            <div className="mt-4 pt-3 border-t border-gray-800 text-xs space-y-1">
              <span className="text-gray-400 font-semibold block mb-1">Gating Audit Checks:</span>
              {data.reasons.map((r, i) => (
                <div key={i} className="flex items-center space-x-2 text-gray-300">
                  <span className="text-blue-400">•</span>
                  <span>{r}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Paired Statistical Analysis Cards */}
          {devComp && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {/* Baseline vs Candidate Success Rates */}
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
                <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider">
                  Success Rate Comparison
                </h3>
                <div className="space-y-3 pt-2">
                  <div>
                    <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                      <span>Baseline ({data.baseline_version})</span>
                      <strong className="text-gray-200">{(devComp.v1_success_rate * 100).toFixed(1)}%</strong>
                    </div>
                    <div className="w-full bg-gray-950 rounded-full h-2">
                      <div
                        className="bg-blue-600 h-2 rounded-full"
                        style={{ width: `${devComp.v1_success_rate * 100}%` }}
                      ></div>
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                      <span>Candidate ({data.candidate_version})</span>
                      <strong className="text-emerald-400 font-bold">{(devComp.v2_success_rate * 100).toFixed(1)}%</strong>
                    </div>
                    <div className="w-full bg-gray-950 rounded-full h-2">
                      <div
                        className="bg-emerald-500 h-2 rounded-full"
                        style={{ width: `${devComp.v2_success_rate * 100}%` }}
                      ></div>
                    </div>
                  </div>
                </div>
              </div>

              {/* McNemar Test */}
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-2">
                <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider">
                  McNemar's Paired Significance Test
                </h3>
                <div className="pt-2">
                  <div className="text-xs text-gray-400">p-value:</div>
                  <div className="text-2xl font-black text-white font-mono">{devComp.p_value.toFixed(4)}</div>
                  <div className="text-xs text-gray-400 mt-1">
                    Chi-Square Statistic: <strong className="text-gray-200 font-mono">{devComp.statistic.toFixed(2)}</strong>
                  </div>
                  <div className="mt-3">
                    {devComp.is_statistically_significant ? (
                      <span className="bg-emerald-950/60 border border-emerald-800/40 text-emerald-400 px-2 py-0.5 rounded text-[10px] font-bold">
                        STATISTICALLY SIGNIFICANT (p &lt; 0.05)
                      </span>
                    ) : (
                      <span className="bg-gray-800 text-gray-400 px-2 py-0.5 rounded text-[10px] font-bold">
                        NON-SIGNIFICANT (p ≥ 0.05)
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Discordant Task Contingency Table */}
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-2">
                <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider">
                  Paired Task Transitions
                </h3>
                <div className="grid grid-cols-2 gap-2 text-center text-xs pt-1 font-mono">
                  <div className="bg-gray-950 p-2.5 rounded border border-gray-800">
                    <span className="text-lg font-bold text-emerald-400 block">{devComp.contingency_table.v2_only}</span>
                    <span className="text-[10px] text-gray-400 font-sans">Fixes (V2 Won)</span>
                  </div>
                  <div className="bg-gray-950 p-2.5 rounded border border-gray-800">
                    <span className="text-lg font-bold text-rose-400 block">{devComp.contingency_table.v1_only}</span>
                    <span className="text-[10px] text-gray-400 font-sans">Regressions (V1 Won)</span>
                  </div>
                  <div className="bg-gray-950 p-2.5 rounded border border-gray-800 col-span-2">
                    <span className="text-xs text-gray-400 font-sans">Both Passed: </span>
                    <strong className="text-gray-200 font-bold">{devComp.contingency_table.both_passed}</strong>
                    <span className="text-gray-400 font-sans"> | Both Failed: </span>
                    <strong className="text-gray-200 font-bold">{devComp.contingency_table.both_failed}</strong>
                  </div>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
