import React, { useState } from "react";
import { PeoplePanel } from "../components/PeoplePanel";
import { Settings as SettingsIcon, ShieldCheck, Key, Cpu, Sliders, DollarSign, Save } from "lucide-react";

export const Settings: React.FC = () => {
  const [modelProvider, setModelProvider] = useState("deterministic-mock");
  const [modelName, setModelName] = useState("gpt-4o-mini");
  const [temperature, setTemperature] = useState(0.0);
  const [maxSteps, setMaxSteps] = useState(6);
  const [trialsPerTask, setTrialsPerTask] = useState(2);
  const [minImprovement, setMinImprovement] = useState(5.0);
  const [maxRegression, setMaxRegression] = useState(2.0);
  const [savedMessage, setSavedMessage] = useState(false);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMessage(true);
    setTimeout(() => setSavedMessage(false), 2500);
  };

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-gray-100">Platform Configuration & Model Providers</h2>
        <p className="text-xs text-gray-400">
          Configure agent execution limits, provider credentials, cost assumptions, and deployment gating thresholds.
        </p>
      </div>

      <PeoplePanel />

      {savedMessage && (
        <div className="bg-emerald-950/60 border border-emerald-800 text-emerald-400 p-3.5 rounded-xl text-xs font-semibold">
          Settings successfully saved.
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-6">
        {/* Model Provider Card */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
          <h3 className="text-sm font-bold text-gray-200 flex items-center space-x-2">
            <Cpu className="w-4 h-4 text-blue-400" />
            <span>AI Model & Provider Configuration</span>
          </h3>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="text-xs text-gray-400 block mb-1">Execution Mode</label>
              <select
                value={modelProvider}
                onChange={(e) => setModelProvider(e.target.value)}
                className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2.5 text-xs text-gray-200"
              >
                <option value="deterministic-mock">Deterministic Mock Agent (Zero API Key Required)</option>
                <option value="openai">OpenAI API (LiteLLM / Direct)</option>
                <option value="openai-compatible">Local / Custom OpenAI-Compatible (Ollama, vLLM, Groq)</option>
              </select>
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Model Name</label>
              <input
                type="text"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2 text-xs text-gray-200"
              />
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Temperature ({temperature})</label>
              <input
                type="range"
                min="0.0"
                max="1.0"
                step="0.05"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                className="w-full"
              />
            </div>

            <div>
              <label className="text-xs text-gray-400 block mb-1">Max Execution Steps per Task</label>
              <input
                type="number"
                min="3"
                max="10"
                value={maxSteps}
                onChange={(e) => setMaxSteps(parseInt(e.target.value))}
                className="w-full bg-gray-950 border border-gray-700 rounded-lg p-2 text-xs text-gray-200"
              />
            </div>
          </div>

          {/* Masked Secret Status */}
          <div className="bg-gray-950 border border-gray-800 rounded-lg p-3.5 flex items-center justify-between text-xs">
            <div className="flex items-center space-x-2">
              <Key className="w-4 h-4 text-gray-500" />
              <span className="text-gray-400">API Key Status:</span>
              <span className="font-mono text-emerald-400 font-bold">
                {modelProvider === "deterministic-mock" ? "Not Required (Mock Mode Active)" : "Configured via OPENAI_API_KEY environment variable"}
              </span>
            </div>
            <span className="text-[10px] text-gray-500 uppercase tracking-wider">Masked for Security</span>
          </div>
        </div>

        {/* Cost & Gating Thresholds Card */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
          <h3 className="text-sm font-bold text-gray-200 flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-purple-400" />
            <span>Promotion Gating Thresholds & Economics</span>
          </h3>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div>
              <label className="text-gray-400 block mb-1">Minimum Overall Improvement to Promote</label>
              <div className="flex items-center space-x-2">
                <input
                  type="number"
                  step="0.5"
                  value={minImprovement}
                  onChange={(e) => setMinImprovement(parseFloat(e.target.value))}
                  className="bg-gray-950 border border-gray-700 rounded-lg p-2 text-gray-200 w-24"
                />
                <span className="text-gray-400">% success rate delta</span>
              </div>
            </div>

            <div>
              <label className="text-gray-400 block mb-1">Maximum Allowed Holdout Regression Ceiling</label>
              <div className="flex items-center space-x-2">
                <input
                  type="number"
                  step="0.5"
                  value={maxRegression}
                  onChange={(e) => setMaxRegression(parseFloat(e.target.value))}
                  className="bg-gray-950 border border-gray-700 rounded-lg p-2 text-gray-200 w-24"
                />
                <span className="text-gray-400">% maximum drop on holdout</span>
              </div>
            </div>

            <div>
              <label className="text-gray-400 block mb-1">Input Token Pricing Assumption</label>
              <span className="font-mono text-gray-300">$0.15 per 1,000,000 tokens (gpt-4o-mini)</span>
            </div>

            <div>
              <label className="text-gray-400 block mb-1">Output Token Pricing Assumption</label>
              <span className="font-mono text-gray-300">$0.60 per 1,000,000 tokens (gpt-4o-mini)</span>
            </div>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs px-5 py-2.5 rounded-lg transition flex items-center space-x-1.5 shadow-lg shadow-blue-600/30"
          >
            <Save className="w-3.5 h-3.5" />
            <span>Save Configuration</span>
          </button>
        </div>
      </form>
    </div>
  );
};
