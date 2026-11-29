import React, { useState } from "react";
import { Navbar, TabKey } from "./components/Navbar";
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

  const handleSelectTrial = (trialId: string) => {
    setSelectedTrialId(trialId);
    setActiveTab("trajectory");
  };

  return (
    <div className="min-h-screen bg-[#0B0F17] text-gray-100 flex flex-col font-sans">
      <Navbar activeTab={activeTab} onTabChange={setActiveTab} />

      <main className="flex-1">
        {activeTab === "overview" && (
          <Overview onSelectTrial={handleSelectTrial} onNavigateTab={setActiveTab} />
        )}
        {activeTab === "runs" && <RunEvaluations onSelectTrial={handleSelectTrial} />}
        {activeTab === "tasks" && <TaskExplorer />}
        {activeTab === "trajectory" && (
          <TrajectoryViewer trialId={selectedTrialId} onBack={() => setActiveTab("runs")} />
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

      <footer className="border-t border-gray-900 bg-[#070A0F] py-4 px-6 text-center text-xs text-gray-500">
        <p>Agent Evals — Production AI Reliability, Graders, Hallucination Auditing & Continuous Improvement Platform</p>
      </footer>
    </div>
  );
}

export default App;
