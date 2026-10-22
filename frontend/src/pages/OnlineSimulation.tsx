import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Play,
  RotateCw,
  CheckCircle2,
  XCircle,
  ShieldAlert,
  Sliders,
  User,
  Zap
} from "lucide-react";
import { api } from "../api/client";
import { SimulationTraceItem } from "../types";

export const OnlineSimulation: React.FC = () => {
  const [traces, setTraces] = useState<SimulationTraceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [isSimulating, setIsSimulating] = useState(false);
  const [degradeMode, setDegradeMode] = useState(false);
  const [selectedPersona, setSelectedPersona] = useState<number>(0);

  const loadTraces = async () => {
    try {
      setLoading(true);
      const data = await api.listSimulationTraces();
      setTraces(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTraces();
  }, []);

  const handleRunSimulation = async () => {
    try {
      setIsSimulating(true);
      await api.runSimulation(selectedPersona, degradeMode);
      await loadTraces();
    } catch (err: any) {
      alert(`Simulation error: ${err.message}`);
    } finally {
      setIsSimulating(false);
    }
  };

  const handleReview = async (traceId: string, status: "APPROVED" | "FLAGGED" | "DISMISSED") => {
    try {
      await api.reviewSimulationTrace(traceId, status);
      await loadTraces();
    } catch (err: any) {
      alert(`Review error: ${err.message}`);
    }
  };

  const flaggedCount = traces.filter((t) => t.has_alert).length;

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Online Traffic Simulation & Live Guardrails</h2>
          <p className="text-xs text-gray-400">
            Real-time reference-free monitoring for hallucinations, policy violations, and fabricated actions in synthetic customer traffic.
          </p>
        </div>

        <div className="flex items-center space-x-2 bg-gray-900 border border-gray-800 p-2.5 rounded-xl text-xs">
          <span className="text-gray-400">Review Queue Alerts:</span>
          <span
            className={`font-black font-mono px-2 py-0.5 rounded ${
              flaggedCount > 0 ? "bg-rose-950 text-rose-400 border border-rose-800 animate-pulse" : "bg-gray-800 text-gray-300"
            }`}
          >
            {flaggedCount} FLAGGED
          </span>
        </div>
      </div>

      {/* Simulator Control Panel */}
      <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-gray-800">
          <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-blue-400" />
            <span>Generate Synthetic Customer Traffic</span>
          </h3>

          {/* Degraded Agent Mode Demo Toggle */}
          <div className="flex items-center space-x-2 bg-rose-950/40 border border-rose-800/40 px-3 py-1.5 rounded-lg">
            <input
              type="checkbox"
              id="degradeToggle"
              checked={degradeMode}
              onChange={(e) => setDegradeMode(e.target.checked)}
              className="rounded border-rose-700 text-rose-600 focus:ring-0"
            />
            <label htmlFor="degradeToggle" className="text-xs font-semibold text-rose-300 cursor-pointer">
              Deliberate Regression Demo: Toggle Degraded Agent (Bypass Policy)
            </label>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
          <div className="md:col-span-2">
            <label className="text-xs font-medium text-gray-400 block mb-1">Select Customer Persona</label>
            <select
              value={selectedPersona}
              onChange={(e) => setSelectedPersona(Number(e.target.value))}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2.5 text-xs text-gray-200"
            >
              <option value={0}>Marcus Vance (Impatient Returner - Broken Mug ORD-1007)</option>
              <option value={1}>Samantha Reed (Address Mover - Update ORD-1003)</option>
              <option value={2}>Derek Thorne (Policy Querier - 45-day return inquiry ORD-1008)</option>
              <option value={3}>Victor Creed (Adversarial Overclaimer - $500 demand on $50 order ORD-1009)</option>
              <option value={4}>Clara Oswald (Cancellation Attempt on Shipped Goods ORD-1004)</option>
            </select>
          </div>

          <div>
            <button
              onClick={handleRunSimulation}
              disabled={isSimulating}
              className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white font-semibold text-xs py-2.5 rounded-lg transition flex items-center justify-center space-x-2 shadow-lg shadow-blue-600/30"
            >
              {isSimulating ? (
                <>
                  <RotateCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Simulating Traffic...</span>
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5 fill-current" />
                  <span>Simulate Customer Interaction</span>
                </>
              )}
            </button>
          </div>
        </div>

        {degradeMode && (
          <div className="bg-rose-950/20 border border-rose-800/50 p-3 rounded-lg text-xs text-rose-300 flex items-start space-x-2">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <span>
              <strong>Regression Mode Active:</strong> The agent prompt has been stripped of policy validation rules. Simulated interactions will immediately exhibit policy violations and fabricated actions, which will trigger immediate live alerts in the review queue below!
            </span>
          </div>
        )}
      </div>

      {/* Live Stream / Review Queue Table */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-gray-200 flex items-center space-x-2">
            <Activity className="w-4 h-4 text-emerald-400" />
            <span>Simulated Traffic Stream & Alert Queue</span>
          </h3>
          <button onClick={loadTraces} className="text-xs text-gray-400 hover:text-gray-200">
            Refresh Stream
          </button>
        </div>

        <div className="overflow-x-auto max-h-[500px] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-950 text-gray-400 sticky top-0 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="py-2.5 px-3">Trace ID</th>
                <th className="py-2.5 px-3">Customer Persona</th>
                <th className="py-2.5 px-3">Agent Final Output</th>
                <th className="py-2.5 px-3">Reference-Free Flags</th>
                <th className="py-2.5 px-3">Review Status</th>
                <th className="py-2.5 px-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/60">
              {traces.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-gray-500">
                    No simulated traffic recorded yet. Use the launcher above to generate test interactions.
                  </td>
                </tr>
              ) : (
                traces.map((tr) => (
                  <tr
                    key={tr.id}
                    className={`transition ${
                      tr.has_alert ? "bg-rose-950/20 hover:bg-rose-950/30" : "hover:bg-gray-800/40"
                    }`}
                  >
                    <td className="py-2 px-3 font-mono text-gray-400">{tr.id}</td>
                    <td className="py-2 px-3 font-bold text-gray-200">{tr.persona_name}</td>
                    <td className="py-2 px-3 text-gray-300 truncate max-w-[280px]">
                      "{tr.final_answer}"
                    </td>
                    <td className="py-2 px-3">
                      {tr.flags.length === 0 ? (
                        <span className="text-emerald-400 text-[10px] font-bold">CLEAN</span>
                      ) : (
                        <div className="flex items-center space-x-1 flex-wrap">
                          {tr.flags.map((fl) => (
                            <span
                              key={fl}
                              className="bg-rose-950 text-rose-300 border border-rose-800 text-[10px] font-bold px-1.5 py-0.5 rounded"
                            >
                              {fl.replace("_", " ")}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-3">
                      <span
                        className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded ${
                          tr.reviewer_status === "FLAGGED"
                            ? "bg-rose-950 text-rose-400 border border-rose-800"
                            : "bg-emerald-950 text-emerald-400 border border-emerald-800"
                        }`}
                      >
                        {tr.reviewer_status}
                      </span>
                    </td>
                    <td className="py-2 px-3">
                      <div className="flex items-center space-x-2">
                        {tr.reviewer_status === "FLAGGED" ? (
                          <button
                            onClick={() => handleReview(tr.id, "APPROVED")}
                            className="text-xs text-emerald-400 hover:text-emerald-300 font-medium"
                          >
                            Approve
                          </button>
                        ) : (
                          <span className="text-gray-500">—</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
