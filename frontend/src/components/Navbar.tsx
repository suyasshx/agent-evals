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

export const Logo: React.FC<{ className?: string }> = ({ className = "w-9 h-9" }) => {
  // Each logo needs its own gradient id: if two share one and the defining copy is hidden
  // (the sidebar on small screens), the other renders without its fill.
  const gradientId = `ae-logo-bg-${React.useId().replace(/:/g, "")}`;
  return (
  <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
    <defs>
      <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stopColor="#8f70ff" />
        <stop offset="1" stopColor="#1ebfe0" />
      </linearGradient>
    </defs>
    <rect x="1" y="1" width="38" height="38" rx="11" fill={`url(#${gradientId})`} />
    <rect x="1.5" y="1.5" width="37" height="37" rx="10.5" fill="none" stroke="rgb(255 255 255 / 0.35)" />
    {/* an instrument trace that settles into a check: "measured, then verified" */}
    <path
      d="M7 22 h5 l3 -8 l4 14 l3 -9 l2.5 4 h2.5 l3.5 -6"
      fill="none"
      stroke="#07070c"
      strokeWidth="2.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <circle cx="33" cy="13" r="2.4" fill="#c6f26b" stroke="#07070c" strokeWidth="1.4" />
  </svg>
  );
};

interface NavProps {
  activeTab: TabKey;
  onTabChange: (tab: TabKey) => void;
}

/** Desktop sidebar (lg and up) */
export const Sidebar: React.FC<NavProps> = ({ activeTab, onTabChange }) => (
  <aside className="hidden lg:flex flex-col w-60 shrink-0 h-screen sticky top-0 border-r border-white/[0.06] bg-gray-950/60 backdrop-blur-xl">
    <div className="flex items-center gap-3 px-5 h-16 border-b border-white/[0.06]">
      <Logo />
      <div className="leading-tight">
        <div className="text-[15px] font-bold tracking-tight text-white">Agent Evals</div>
        <div className="eyebrow !text-[9px]">reliability lab</div>
      </div>
    </div>

    <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
      {NAV_GROUPS.map((group) => (
        <div key={group.label}>
          <div className="eyebrow px-2 mb-1.5">{group.label}</div>
          <div className="space-y-0.5">
            {group.items.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => onTabChange(item.key)}
                  aria-current={active ? "page" : undefined}
                  className={`group relative w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] font-medium transition ${
                    active
                      ? "bg-gradient-to-r from-blue-600/25 to-blue-600/5 text-white"
                      : "text-gray-400 hover:text-gray-100 hover:bg-white/[0.04]"
                  }`}
                >
                  {active && (
                    <span className="absolute left-0 top-1/2 -translate-y-1/2 h-5 w-[3px] rounded-r-full bg-gradient-to-b from-blue-400 to-indigo-400 shadow-[0_0_12px_rgb(169_144_255/0.9)]" />
                  )}
                  <Icon className={`w-4 h-4 ${active ? "text-blue-300" : "text-gray-500 group-hover:text-gray-300"}`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </nav>

    <div className="p-4 border-t border-white/[0.06]">
      <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
        <div className="flex items-center gap-2 text-[11px] text-gray-300">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse-ring" />
          <span className="font-medium">All systems nominal</span>
        </div>
        <p className="text-[10px] text-gray-500 mt-1 leading-snug">
          Test any agent: a model, or your own over HTTP.
        </p>
      </div>
    </div>
  </aside>
);

/** Top bar: page title, export, sign-in. On small screens it also carries the nav. */
export const Topbar: React.FC<NavProps> = ({ activeTab, onTabChange }) => {
  const current = ALL_ITEMS.find((i) => i.key === activeTab);
  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-gray-950/70 backdrop-blur-xl">
      <div className="flex items-center justify-between gap-4 px-4 sm:px-6 h-16">
        <div className="flex items-center gap-3 min-w-0">
          <div className="lg:hidden">
            <Logo className="w-8 h-8" />
          </div>
          <div className="min-w-0">
            <div className="eyebrow">{current?.group ?? "Agent Evals"}</div>
            <div className="text-[15px] font-semibold text-white truncate">{current?.label}</div>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <a
            href="/api/reports/export-jsonl"
            download="agent_trajectories.jsonl"
            className="hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-gray-300 hover:text-white hover:border-blue-400/40 transition"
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
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs whitespace-nowrap transition ${
                active ? "bg-blue-600/25 text-white" : "text-gray-400 hover:text-gray-100 hover:bg-white/[0.04]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </header>
  );
};
