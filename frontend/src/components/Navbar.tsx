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
  Bot
} from "lucide-react";
import { AuthControl } from "./AuthControl";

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
  | "agents"
  | "settings";

type NavItem = { key: TabKey; label: string; icon: React.ComponentType<{ className?: string }> };

export const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Monitor",
    items: [{ key: "overview", label: "Overview", icon: BarChart3 }]
  },
  {
    label: "Evaluate",
    items: [
      { key: "agents", label: "Agents & Datasets", icon: Bot },
      { key: "runs", label: "Run Evals", icon: PlayCircle },
      { key: "tasks", label: "Task Explorer", icon: Database },
      { key: "trajectory", label: "Trajectory", icon: Route }
    ]
  },
  {
    label: "Analyze",
    items: [
      { key: "failures", label: "Failure Analysis", icon: AlertTriangle },
      { key: "judge", label: "Judge Validation", icon: Scale },
      { key: "compare", label: "Version Comparison", icon: GitCompare }
    ]
  },
  {
    label: "Improve",
    items: [
      { key: "improvement", label: "Improvement Loop", icon: TrendingUp },
      { key: "simulation", label: "Online Simulation", icon: Activity },
      { key: "chat", label: "Live Agent", icon: MessageSquare }
    ]
  },
  {
    label: "System",
    items: [{ key: "settings", label: "Settings", icon: Settings }]
  }
];

const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items.map((i) => ({ ...i, group: g.label })));

export const Logo: React.FC<{ className?: string }> = ({ className = "w-7 h-7" }) => (
  // A flat mark: two trial ticks, the app's signature
  <svg viewBox="0 0 28 28" className={className} aria-hidden="true">
    <rect x="0.5" y="0.5" width="27" height="27" rx="7.5" fill="#232325" stroke="rgb(237 237 237 / 0.1)" />
    <rect x="6" y="11" width="6" height="6" rx="1.5" fill="#ededed" />
    <rect x="16" y="11" width="6" height="6" rx="1.5" fill="#33b6b0" />
  </svg>
);

interface NavProps {
  activeTab: TabKey;
  onTabChange: (tab: TabKey) => void;
}

/** Desktop sidebar (lg and up) */
export const Sidebar: React.FC<NavProps> = ({ activeTab, onTabChange }) => (
  <aside className="hidden lg:flex flex-col w-60 shrink-0 h-screen sticky top-0 border-r border-white/[0.06] bg-gray-950">
    <div className="flex items-center gap-2.5 px-5 h-14 border-b border-white/[0.06]">
      <Logo />
      <span className="text-[15px] font-medium text-gray-100">Agent Evals</span>
    </div>

    <nav className="flex-1 overflow-y-auto px-3 pb-4">
      {NAV_GROUPS.map((group) => (
        <div key={group.label} className="pt-6">
          <div className="eyebrow px-2.5 mb-2">{group.label}</div>
          <div className="space-y-0.5">
            {group.items.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => onTabChange(item.key)}
                  aria-current={active ? "page" : undefined}
                  className={`group w-full h-8 flex items-center gap-2.5 px-2.5 rounded-lg text-[13px] transition-colors ${
                    active
                      ? "bg-gray-800 text-gray-100 shadow-[inset_0_1px_0_rgb(255_255_255/0.06)]"
                      : "text-gray-400 hover:text-gray-100 hover:bg-white/[0.03]"
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${active ? "text-blue-400" : "text-gray-500 group-hover:text-gray-400"}`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  </aside>
);

/** Top bar: page title, export, sign-in. On small screens it also carries the nav. */
export const Topbar: React.FC<NavProps> = ({ activeTab, onTabChange }) => {
  const current = ALL_ITEMS.find((i) => i.key === activeTab);
  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-[#141415]">
      <div className="flex items-center justify-between gap-4 px-4 sm:px-6 h-14">
        <div className="flex items-center gap-3 min-w-0">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div className="min-w-0 flex items-baseline gap-2 text-[13px]">
            <span className="text-gray-500 hidden sm:inline">{current?.group ?? "Agent Evals"}</span>
            <span className="text-gray-600 hidden sm:inline">/</span>
            <span className="text-gray-100 font-medium truncate">{current?.label}</span>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <a
            href="/api/reports/export-jsonl"
            download="agent_trajectories.jsonl"
            className="hidden sm:flex items-center gap-1.5 h-8 px-3 rounded-lg border border-white/[0.08] bg-gray-900 text-gray-300 hover:text-gray-100 hover:bg-gray-800 transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export JSONL</span>
          </a>
          <AuthControl />
        </div>
      </div>

      {/* Mobile / tablet nav */}
      <nav className="lg:hidden flex gap-1 overflow-x-auto px-3 pb-2 -mt-1">
        {ALL_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.key;
          return (
            <button
              key={item.key}
              onClick={() => onTabChange(item.key)}
              className={`flex items-center gap-1.5 h-8 px-2.5 rounded-lg text-xs whitespace-nowrap transition-colors ${
                active ? "bg-gray-800 text-gray-100" : "text-gray-400 hover:text-gray-100 hover:bg-white/[0.03]"
              }`}
            >
              <Icon className={`w-3.5 h-3.5 ${active ? "text-blue-400" : ""}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </header>
  );
};
