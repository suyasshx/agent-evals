import React from "react";
import {
  BarChart3,
  PlayCircle,
  Database,
  Route,
  AlertTriangle,
  Scale,
  GitCompare,
  TrendingUp,
  Activity,
  MessageSquare,
  Settings,
  Download,
  ShieldCheck
} from "lucide-react";

export type TabKey =
  | "overview"
  | "runs"
  | "tasks"
  | "trajectory"
  | "failures"
  | "judge"
  | "compare"
  | "improvement"
  | "simulation"
  | "chat"
  | "settings";

interface NavbarProps {
  activeTab: TabKey;
  onTabChange: (tab: TabKey) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ activeTab, onTabChange }) => {
  const tabs = [
    { key: "overview", label: "Overview", icon: BarChart3 },
    { key: "runs", label: "Run Evals", icon: PlayCircle },
    { key: "tasks", label: "Task Explorer", icon: Database },
    { key: "trajectory", label: "Trajectory", icon: Route },
    { key: "failures", label: "Failure Analysis", icon: AlertTriangle },
    { key: "judge", label: "Judge Validation", icon: Scale },
    { key: "compare", label: "Version Comparison", icon: GitCompare },
    { key: "improvement", label: "Improvement Loop", icon: TrendingUp },
    { key: "simulation", label: "Online Simulation", icon: Activity },
    { key: "chat", label: "Live Agent", icon: MessageSquare },
    { key: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <header className="border-b border-gray-800 bg-[#0B0F17]/95 backdrop-blur sticky top-0 z-50">
      {/* Top Banner */}
      <div className="flex items-center justify-between px-6 py-3 border-b border-gray-800/60 text-xs">
        <div className="flex items-center space-x-3">
          <div className="flex items-center space-x-2">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse"></span>
            <span className="font-semibold text-gray-200 uppercase tracking-wider text-[11px]">System Status: Operational</span>
          </div>
          <span className="text-gray-600">|</span>
          <div className="flex items-center space-x-1.5 text-blue-400 bg-blue-950/40 border border-blue-800/40 px-2 py-0.5 rounded">
            <ShieldCheck className="w-3.5 h-3.5 text-blue-400" />
            <span className="font-medium">Deterministic Mock Agent Enabled (Zero API Key Required)</span>
          </div>
        </div>
        <div className="flex items-center space-x-4">
          <span className="text-gray-400">Dataset: <strong className="text-gray-200">v1.0 (55 Tasks)</strong></span>
          <span className="text-gray-600">|</span>
          <span className="text-gray-400">Holdout Isolation: <strong className="text-emerald-400">Enforced (32.7%)</strong></span>
          <a
            href="/api/reports/export-jsonl"
            download="agent_trajectories.jsonl"
            className="flex items-center space-x-1.5 bg-gray-800 hover:bg-gray-700 text-gray-200 px-2.5 py-1 rounded transition border border-gray-700 font-medium"
          >
            <Download className="w-3.5 h-3.5 text-gray-300" />
            <span>Export JSONL</span>
          </a>
        </div>
      </div>

      {/* Main Navbar */}
      <div className="flex items-center justify-between px-6 py-2">
        <div className="flex items-center space-x-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center shadow-lg shadow-blue-500/20 font-black text-white text-base">
            AE
          </div>
          <div>
            <h1 className="text-base font-bold text-gray-100 tracking-tight">Agent Evals</h1>
            <p className="text-[11px] text-gray-400 leading-tight">Measuring & Improving AI Reliability</p>
          </div>
        </div>

        {/* Tab Links */}
        <nav className="flex space-x-1 overflow-x-auto py-1">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => onTabChange(tab.key as TabKey)}
                className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition whitespace-nowrap ${
                  isActive
                    ? "bg-blue-600 text-white shadow-sm shadow-blue-600/40"
                    : "text-gray-400 hover:text-gray-200 hover:bg-gray-800/60"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? "text-white" : "text-gray-400"}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
};
