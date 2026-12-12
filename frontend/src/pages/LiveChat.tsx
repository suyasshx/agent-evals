import React, { useState } from "react";
import { MessageSquare, Send, RotateCw, Terminal, CheckCircle2, ShieldCheck } from "lucide-react";
import { api } from "../api/client";

export const LiveChat: React.FC = () => {
  const [messages, setMessages] = useState<Array<{ role: "user" | "assistant"; text: string; tools?: string[]; latency?: number }>>([
    {
      role: "assistant",
      text: "Hello! I am NexaCommerce's customer support agent. How can I assist you with your orders, shipments, returns, or address updates today?"
    }
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [agentVersion, setAgentVersion] = useState("v1.0.0-baseline");

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    const userMsg = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: userMsg }]);

    try {
      setLoading(true);
      const res = await api.chatWithAgent(userMsg, undefined, agentVersion);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.final_answer,
          tools: res.tools_executed,
          latency: res.latency_ms
        }
      ]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Error interacting with agent: ${err.message}`
        }
      ]);
    } finally {
      setLoading(false);
    }
  };

  const samplePrompts = [
    "What is the status of my order ORD-1001?",
    "My order ORD-1007 arrived broken ($45). Please refund it.",
    "Can you change shipping address for ORD-1003 to 742 Evergreen Terrace, Springfield, OR 97477?",
    "Cancel order ORD-1006 right now please.",
    "Can I return order ORD-1008 delivered 45 days ago?"
  ];

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Live Customer Support Agent Playground</h2>
          <p className="text-xs text-gray-400">
            Interact with the agent directly and observe tool dispatch and database changes in real time.
          </p>
        </div>

        <div className="flex items-center space-x-2 text-xs">
          <span className="text-gray-400">Agent:</span>
          <select
            value={agentVersion}
            onChange={(e) => setAgentVersion(e.target.value)}
            className="bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1 text-gray-200"
          >
            <option value="v1.0.0-baseline">v1.0.0-baseline (Standard)</option>
            <option value="v1.1.0-candidate">v1.1.0-candidate (Guardrails)</option>
          </select>
        </div>
      </div>

      {/* Suggested Prompts */}
      <div className="flex items-center space-x-2 overflow-x-auto pb-1 text-xs">
        <span className="text-gray-500 shrink-0 text-[11px]">Quick Tests:</span>
        {samplePrompts.map((p, i) => (
          <button
            key={i}
            onClick={() => setInput(p)}
            className="bg-gray-900 hover:bg-gray-800 text-gray-300 border border-gray-800 px-2.5 py-1 rounded text-[11px] whitespace-nowrap transition-colors"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Chat Window */}
      <div className="bg-gray-900 border border-gray-800 rounded-2xl p-6 flex flex-col h-[520px] shadow-xl">
        <div className="flex-1 overflow-y-auto space-y-4 pr-2">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-xl rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "bg-blue-600 text-gray-100 shadow-md shadow-blue-600/20"
                    : "bg-gray-950 border border-gray-800 text-gray-100 shadow-md"
                }`}
              >
                {m.text}
              </div>

              {/* Tool Execution Tags */}
              {m.tools && m.tools.length > 0 && (
                <div className="flex items-center space-x-1.5 mt-1.5 text-[11px] text-gray-500 font-mono">
                  <Terminal className="w-3 h-3 text-purple-400" />
                  <span>Executed:</span>
                  {m.tools.map((t) => (
                    <span key={t} className="bg-purple-950/70 text-purple-300 border border-purple-800/40 px-1.5 py-0.2 rounded">
                      {t}()
                    </span>
                  ))}
                  {m.latency && <span>({m.latency.toFixed(0)}ms)</span>}
                </div>
              )}
            </div>
          ))}

          {loading && (
            <div className="flex items-center space-x-2 text-xs text-gray-400 bg-gray-950 border border-gray-800 px-4 py-2.5 rounded-2xl w-fit">
              <RotateCw className="w-3.5 h-3.5 animate-spin text-blue-500" />
              <span>Agent reasoning and dispatching database tools...</span>
            </div>
          )}
        </div>

        {/* Input Form */}
        <form onSubmit={handleSend} className="mt-4 pt-3 border-t border-gray-800 flex items-center space-x-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type a customer request (e.g. 'Can I refund order ORD-1007?')..."
            className="flex-1 bg-gray-950 border border-gray-800 rounded-xl px-4 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-gray-100 px-4 py-2.5 rounded-xl text-xs font-semibold transition-colors flex items-center space-x-1.5 shadow-md shadow-blue-600/30"
          >
            <Send className="w-3.5 h-3.5" />
            <span>Send</span>
          </button>
        </form>
      </div>
    </div>
  );
};
