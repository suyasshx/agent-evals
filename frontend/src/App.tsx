import React, { useState } from "react";
import { Sidebar, Topbar, TabKey } from "./components/Navbar";
import { Overview } from "./pages/Overview";
import { RunEvaluations } from "./pages/RunEvaluations";
import { TaskExplorer } from "./pages/TaskExplorer";
import { TrajectoryViewer } from "./pages/TrajectoryViewer";
import { FailureAnalysis } from "./pages/FailureAnalysis";
import { JudgeValidation } from "./pages/JudgeValidation";
import { VersionComparison } from "./pages/VersionComparison";
import { ImprovementWorkflow } from "./pages/ImprovementWorkflow";
import { OnlineSimulation } from "./pages/OnlineSimulation";
import { LiveChat } from "./pages/LiveChat";
import { Settings } from "./pages/Settings";
import { AgentsDatasets } from "./pages/AgentsDatasets";

export function App() {
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [selectedTrialId, setSelectedTrialId] = useState<string | null>(null);

  const changeTab = (tab: TabKey) => {
    setActiveTab(tab);
    window.scrollTo({ top: 0 });
  };

  const handleSelectTrial = (trialId: string) => {
    setSelectedTrialId(trialId);
    changeTab("trajectory");
  };

  return (
    <div className="min-h-screen flex text-gray-100 font-sans">
      <Sidebar activeTab={activeTab} onTabChange={changeTab} />

      <div className="flex-1 min-w-0 flex flex-col">
        <Topbar activeTab={activeTab} onTabChange={changeTab} />

        {/* key forces the entrance animation on every page change */}
        <main key={activeTab} className="flex-1 animate-rise">
          {activeTab === "overview" && <Overview onSelectTrial={handleSelectTrial} onNavigateTab={changeTab} />}
          {activeTab === "runs" && <RunEvaluations onSelectTrial={handleSelectTrial} />}
          {activeTab === "tasks" && <TaskExplorer />}
          {activeTab === "trajectory" && (
            <TrajectoryViewer trialId={selectedTrialId} onBack={() => changeTab("runs")} />
          )}
          {activeTab === "failures" && <FailureAnalysis onSelectTrial={handleSelectTrial} />}
          {activeTab === "judge" && <JudgeValidation />}
          {activeTab === "compare" && <VersionComparison />}
          {activeTab === "improvement" && <ImprovementWorkflow />}
          {activeTab === "simulation" && <OnlineSimulation />}
          {activeTab === "chat" && <LiveChat />}
          {activeTab === "agents" && <AgentsDatasets />}
          {activeTab === "settings" && <Settings />}
        </main>

        <footer className="px-6 py-5 text-[11px] text-gray-600 flex items-center justify-between border-t border-white/[0.04]">
          <span className="font-mono">agent-evals · measure → explain → improve</span>
          <span className="hidden sm:inline">Graders · hallucination audits · gated promotion</span>
        </footer>
      </div>
    </div>
  );
}

export default App;
