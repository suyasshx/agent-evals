import React, { useEffect, useState } from "react";
import { Bot, Database, Plus, Trash2, Plug, Upload, CheckCircle2, XCircle, KeyRound, Globe, Cpu } from "lucide-react";
import { api, auth, AuthSession } from "../api/client";
import { AgentInfo, AgentTestResult, CreateAgentParams, DatasetInfo } from "../types";

const inputCls =
  "w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-blue-500";
const labelCls = "block text-xs font-medium text-gray-400 mb-1";

const EXAMPLE_TASK = `{"id": "q-001", "input": "What is 12% of 250?", "split": "dev", "tags": ["math"],
 "expected": {"contains_facts": ["30"], "expected_tools": ["calculator"], "require_grounding": true}}`;

const EXAMPLE_RESPONSE = `{"final_answer": "12% of 250 is 30.",
 "tool_calls": [{"tool_name": "calculator", "arguments": {"expression": "250*0.12"}, "result": {"value": 30}}]}`;

function useSession() {
  const [session, setSession] = useState<AuthSession | null>(auth.get());
  useEffect(() => {
    const unsubscribe = auth.subscribe(setSession);
    return () => {
      unsubscribe();
    };
  }, []);
  return session;
}

export const AgentsDatasets: React.FC = () => {
  const session = useSession();
  const isAdmin = session?.role === "admin";
  const canUpload = session?.role === "admin" || session?.role === "reviewer";

  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const [a, d] = await Promise.all([api.listAgents(), api.listDatasets()]);
      setAgents(a);
      setDatasets(d);
    } catch (err: any) {
      setError(err.message);
    }
  };

  // Reload when the user signs in or out: connection details depend on the role
  useEffect(() => {
    load();
  }, [session?.token]);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      <div>
        <h2 className="text-xl font-bold text-gray-100">Agents & Datasets</h2>
        <p className="text-xs text-gray-400">
          Register the agents you want to test and the task sets to test them on. Then start a run from the Run Evals tab.
        </p>
      </div>

      {error && <div className="p-4 bg-gray-900 border border-rose-900/50 rounded-xl text-xs text-rose-300">{error}</div>}

      <AgentsSection agents={agents} isAdmin={isAdmin} signedIn={!!session} onChange={load} />
      <DatasetsSection datasets={datasets} isAdmin={isAdmin} canUpload={canUpload} onChange={load} />
    </div>
  );
};

// ---------------- Agents ----------------

const AgentsSection: React.FC<{ agents: AgentInfo[]; isAdmin: boolean; signedIn: boolean; onChange: () => void }> = ({
  agents,
  isAdmin,
  signedIn,
  onChange
}) => {
  const [showForm, setShowForm] = useState(false);
  const [testing, setTesting] = useState<string | null>(null);
  const [testInput, setTestInput] = useState("Hello! What can you do?");
  const [testResult, setTestResult] = useState<{ id: string; result?: AgentTestResult; error?: string } | null>(null);

  const runTest = async (id: string) => {
    setTesting(id);
    setTestResult(null);
    try {
      setTestResult({ id, result: await api.testAgent(id, testInput) });
    } catch (err: any) {
      setTestResult({ id, error: err.message });
    } finally {
      setTesting(null);
    }
  };

  const remove = async (id: string) => {
    if (!window.confirm(`Delete agent "${id}"? This can't be undone.`)) return;
    try {
      await api.deleteAgent(id);
      onChange();
    } catch (err: any) {
      alert(err.message);
    }
  };

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2 text-sm font-semibold text-gray-200">
          <Bot className="w-4 h-4 text-blue-400" />
          <span>Agents</span>
        </div>
        {isAdmin ? (
          <button
            onClick={() => setShowForm((v) => !v)}
            className="flex items-center space-x-1.5 bg-blue-600 hover:bg-blue-500 text-white px-3 py-1.5 rounded-lg text-xs font-medium"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{showForm ? "Close" : "Add agent"}</span>
          </button>
        ) : (
          <span className="text-[11px] text-gray-500">Sign in as admin to add or test agents.</span>
        )}
      </div>

      {showForm && isAdmin && (
        <AgentForm
          onCreated={() => {
            setShowForm(false);
            onChange();
          }}
        />
      )}

      {isAdmin && agents.length > 0 && (
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-gray-500 whitespace-nowrap">Test message:</span>
          <input value={testInput} onChange={(e) => setTestInput(e.target.value)} maxLength={5000} className={inputCls} />
        </div>
      )}

      <div className="space-y-2">
        {agents.map((a) => (
          <div key={a.id} className="bg-gray-950 border border-gray-800 rounded-lg p-3 space-y-2">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-mono font-bold text-xs text-gray-100">{a.id}</span>
                <span
                  className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded ${
                    a.agent_type === "http" ? "bg-purple-950/60 text-purple-300" : "bg-blue-950/60 text-blue-300"
                  }`}
                >
                  {a.agent_type === "http" ? "HTTP agent" : "LLM"}
                </span>
                {a.agent_type === "llm" && a.model_name && (
                  <span className="flex items-center gap-1 text-[11px] text-gray-400">
                    <Cpu className="w-3 h-3" />
                    {a.model_name}
                  </span>
                )}
                {a.endpoint_url && (
                  <span className="flex items-center gap-1 text-[11px] text-gray-400 font-mono">
                    <Globe className="w-3 h-3" />
                    {a.endpoint_url}
                  </span>
                )}
                {a.api_base && <span className="text-[11px] text-gray-500 font-mono">{a.api_base}</span>}
                {signedIn && a.key_is_set !== undefined && (a.api_key_env || a.agent_type === "llm") && (
                  <span
                    className={`flex items-center gap-1 text-[11px] ${a.key_is_set ? "text-emerald-400" : "text-amber-400"}`}
                    title="Whether the key's environment variable is set on the server"
                  >
                    <KeyRound className="w-3 h-3" />
                    {a.api_key_env || "OPENAI_API_KEY"} {a.key_is_set ? "set" : "not set"}
                  </span>
                )}
              </div>
              {isAdmin && (
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => runTest(a.id)}
                    disabled={testing !== null}
                    className="flex items-center gap-1 bg-gray-800 hover:bg-gray-700 disabled:opacity-50 text-gray-200 px-2.5 py-1 rounded text-[11px]"
                  >
                    <Plug className="w-3 h-3" />
                    <span>{testing === a.id ? "Testing…" : "Test connection"}</span>
                  </button>
                  <button
                    onClick={() => remove(a.id)}
                    className="flex items-center gap-1 bg-gray-800 hover:bg-rose-900/60 text-gray-300 px-2.5 py-1 rounded text-[11px]"
                    title="Only agents without runs can be deleted"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              )}
            </div>
            {a.notes && <p className="text-[11px] text-gray-500">{a.notes}</p>}
            {testResult?.id === a.id && (
              <div className="text-[11px] bg-gray-900 border border-gray-800 rounded p-2 space-y-1">
                {testResult.error ? (
                  <p className="text-rose-300">{testResult.error}</p>
                ) : testResult.result?.ok ? (
                  <>
                    <p className="flex items-center gap-1 text-emerald-400">
                      <CheckCircle2 className="w-3 h-3" /> Connected ({Math.round(testResult.result.latency_ms)} ms)
                    </p>
                    <p className="text-gray-200 whitespace-pre-wrap">{testResult.result.final_answer}</p>
                    {testResult.result.tool_calls.length > 0 && (
                      <p className="text-gray-400 font-mono">
                        Tools: {testResult.result.tool_calls.map((t) => t.tool_name).join(", ")}
                      </p>
                    )}
                  </>
                ) : (
                  <p className="flex items-center gap-1 text-rose-300">
                    <XCircle className="w-3 h-3" /> {testResult.result?.error}
                  </p>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

const AgentForm: React.FC<{ onCreated: () => void }> = ({ onCreated }) => {
  const [type, setType] = useState<"http" | "llm">("http");
  const [form, setForm] = useState({
    id: "",
    notes: "",
    api_key_env: "",
    endpoint_url: "http://127.0.0.1:9000/agent",
    timeout_seconds: 60,
    model_name: "gpt-4o-mini",
    api_base: "",
    temperature: 0,
    system_prompt: "",
    max_steps: 6
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form, v: string | number) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const params: CreateAgentParams = {
      id: form.id.trim(),
      agent_type: type,
      notes: form.notes.trim() || undefined,
      api_key_env: form.api_key_env.trim() || undefined
    };
    if (type === "http") {
      params.endpoint_url = form.endpoint_url.trim();
      params.timeout_seconds = Number(form.timeout_seconds);
    } else {
      params.model_name = form.model_name.trim();
      params.api_base = form.api_base.trim() || undefined;
      params.temperature = Number(form.temperature);
      params.system_prompt = form.system_prompt.trim() || undefined;
      params.max_steps = Number(form.max_steps);
    }
    try {
      await api.createAgent(params);
      onCreated();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="bg-gray-950 border border-gray-800 rounded-lg p-4 space-y-4">
      <div className="flex gap-2">
        {(["http", "llm"] as const).map((t) => (
          <button
            type="button"
            key={t}
            onClick={() => setType(t)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              type === t ? "bg-blue-600 border-blue-500 text-white" : "bg-gray-900 border-gray-700 text-gray-300"
            }`}
          >
            {t === "http" ? "My own agent (HTTP endpoint)" : "A model (OpenAI-compatible API)"}
          </button>
        ))}
      </div>

      <p className="text-[11px] text-gray-500">
        {type === "http"
          ? "The app POSTs each task to your endpoint and grades the JSON reply. Works with any language or framework."
          : "Any OpenAI-compatible chat API: OpenAI, Groq, Together, Ollama, vLLM, LM Studio… On the built-in support dataset it uses the app's 8 support tools; on your own datasets it just answers."}
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div>
          <label className={labelCls}>Name (unique)</label>
          <input required value={form.id} onChange={(e) => set("id", e.target.value)} placeholder="my-agent-v1" maxLength={64} className={inputCls} />
        </div>
        <div>
          <label className={labelCls}>Key variable (optional)</label>
          <input
            value={form.api_key_env}
            onChange={(e) => set("api_key_env", e.target.value.toUpperCase())}
            placeholder={type === "llm" ? "OPENAI_API_KEY (default)" : "MY_AGENT_API_KEY"}
            maxLength={64}
            className={inputCls}
          />
          <p className="text-[10px] text-gray-500 mt-1">
            Name of a server environment variable ending in _API_KEY or _TOKEN. The key itself never goes in this form.
          </p>
        </div>
        <div>
          <label className={labelCls}>Notes</label>
          <input value={form.notes} onChange={(e) => set("notes", e.target.value)} maxLength={2000} className={inputCls} />
        </div>

        {type === "http" ? (
          <>
            <div className="md:col-span-2">
              <label className={labelCls}>Endpoint URL</label>
              <input required value={form.endpoint_url} onChange={(e) => set("endpoint_url", e.target.value)} className={inputCls} />
            </div>
            <div>
              <label className={labelCls}>Timeout (seconds)</label>
              <input type="number" min={1} max={300} value={form.timeout_seconds} onChange={(e) => set("timeout_seconds", e.target.value)} className={inputCls} />
            </div>
          </>
        ) : (
          <>
            <div>
              <label className={labelCls}>Model</label>
              <input required value={form.model_name} onChange={(e) => set("model_name", e.target.value)} className={inputCls} />
            </div>
            <div>
              <label className={labelCls}>API base URL (optional)</label>
              <input value={form.api_base} onChange={(e) => set("api_base", e.target.value)} placeholder="https://api.openai.com/v1" className={inputCls} />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className={labelCls}>Temperature</label>
                <input type="number" step="0.1" min={0} max={2} value={form.temperature} onChange={(e) => set("temperature", e.target.value)} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Max steps</label>
                <input type="number" min={1} max={20} value={form.max_steps} onChange={(e) => set("max_steps", e.target.value)} className={inputCls} />
              </div>
            </div>
            <div className="md:col-span-3">
              <label className={labelCls}>System prompt (optional)</label>
              <textarea
                value={form.system_prompt}
                onChange={(e) => set("system_prompt", e.target.value)}
                rows={4}
                maxLength={20000}
                className={inputCls}
              />
            </div>
          </>
        )}
      </div>

      {type === "http" && (
        <details className="text-[11px] text-gray-400">
          <summary className="cursor-pointer text-gray-300">What your endpoint receives and must return</summary>
          <p className="mt-2">Request body:</p>
          <pre className="bg-gray-900 rounded p-2 overflow-x-auto text-gray-300">{`{"task_id": "q-001", "input": "...", "context": null, "metadata": {"dataset_id": "...", "trial": 1}}`}</pre>
          <p className="mt-2">Reply (tool_calls optional, but needed for tool checks):</p>
          <pre className="bg-gray-900 rounded p-2 overflow-x-auto text-gray-300">{EXAMPLE_RESPONSE}</pre>
          <p className="mt-2">Full guide: docs/bring-your-own-agent.md. A runnable example is in examples/http_agent/.</p>
        </details>
      )}

      {error && <p className="text-xs text-rose-300">{error}</p>}
      <button type="submit" disabled={busy} className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-xs font-semibold">
        {busy ? "Saving…" : "Save agent"}
      </button>
    </form>
  );
};

// ---------------- Datasets ----------------

const DatasetsSection: React.FC<{ datasets: DatasetInfo[]; isAdmin: boolean; canUpload: boolean; onChange: () => void }> = ({
  datasets,
  isAdmin,
  canUpload,
  onChange
}) => {
  const [showForm, setShowForm] = useState(false);

  const remove = async (id: string) => {
    if (!window.confirm(`Delete dataset "${id}"? This can't be undone.`)) return;
    try {
      await api.deleteDataset(id);
      onChange();
    } catch (err: any) {
      alert(err.message);
    }
  };

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2 text-sm font-semibold text-gray-200">
          <Database className="w-4 h-4 text-emerald-400" />
          <span>Datasets</span>
        </div>
        {canUpload ? (
          <button
            onClick={() => setShowForm((v) => !v)}
            className="flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 rounded-lg text-xs font-medium"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>{showForm ? "Close" : "Upload dataset"}</span>
          </button>
        ) : (
          <span className="text-[11px] text-gray-500">Sign in as reviewer or admin to upload datasets.</span>
        )}
      </div>

      {showForm && canUpload && (
        <DatasetForm
          onCreated={() => {
            setShowForm(false);
            onChange();
          }}
        />
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {datasets.map((d) => (
          <div key={d.id} className="bg-gray-950 border border-gray-800 rounded-lg p-3 space-y-1">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-xs text-gray-100">{d.name}</span>
                {d.builtin && <span className="text-[10px] uppercase bg-gray-800 text-gray-400 px-1.5 py-0.5 rounded">built-in</span>}
              </div>
              {isAdmin && !d.builtin && (
                <button onClick={() => remove(d.id)} className="text-gray-500 hover:text-rose-400" title="Only datasets without runs can be deleted">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
            <p className="text-[11px] text-gray-500 font-mono">{d.id}</p>
            <p className="text-[11px] text-gray-400">
              {d.task_count} tasks · {d.dev_count} dev · {d.holdout_count} holdout
            </p>
            {d.description && <p className="text-[11px] text-gray-500">{d.description}</p>}
          </div>
        ))}
      </div>
    </div>
  );
};

const DatasetForm: React.FC<{ onCreated: () => void }> = ({ onCreated }) => {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [jsonl, setJsonl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2_000_000) {
      setError("File is larger than 2 MB.");
      return;
    }
    setJsonl(await file.text());
    if (!name) setName(file.name.replace(/\.(jsonl|json|txt)$/i, ""));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createDataset({ name: name.trim(), description: description.trim() || undefined, jsonl });
      onCreated();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="bg-gray-950 border border-gray-800 rounded-lg p-4 space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div>
          <label className={labelCls}>Name</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} maxLength={120} className={inputCls} />
        </div>
        <div>
          <label className={labelCls}>Description (optional)</label>
          <input value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} className={inputCls} />
        </div>
      </div>
      <div>
        <label className={labelCls}>JSONL file (one task per line, up to 2 MB)</label>
        <input type="file" accept=".jsonl,.json,.txt" onChange={onFile} className="text-xs text-gray-300" />
      </div>
      <div>
        <label className={labelCls}>…or paste it here</label>
        <textarea required value={jsonl} onChange={(e) => setJsonl(e.target.value)} rows={6} placeholder={EXAMPLE_TASK} className={`${inputCls} font-mono`} />
      </div>
      <details className="text-[11px] text-gray-400">
        <summary className="cursor-pointer text-gray-300">Task format</summary>
        <p className="mt-2">
          Only <code>id</code> and <code>input</code> are required. Checks you can put in <code>expected</code>:{" "}
          <code>contains_facts</code>, <code>contains_any</code>, <code>must_not_contain</code>, <code>answer_equals</code>,{" "}
          <code>refusal_expected</code>, <code>expected_tools</code>, <code>prohibited_tools</code>, <code>tool_order</code>,{" "}
          <code>expected_tool_args</code>, <code>max_steps</code>, <code>require_grounding</code>. Use <code>"split": "holdout"</code> for
          tasks you keep aside for the final check.
        </p>
        <pre className="bg-gray-900 rounded p-2 overflow-x-auto text-gray-300 mt-2">{EXAMPLE_TASK}</pre>
      </details>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      <button type="submit" disabled={busy} className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-xs font-semibold">
        {busy ? "Uploading…" : "Upload dataset"}
      </button>
    </form>
  );
};
