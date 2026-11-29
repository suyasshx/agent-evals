import React, { useEffect, useState } from "react";
import { Users, ShieldCheck, Lock } from "lucide-react";
import { api, ManagedUser } from "../api/client";
import { useSession } from "../hooks/useSession";
import { timeAgo } from "../lib/format";

const ROLES: { value: ManagedUser["role"]; label: string; hint: string }[] = [
  { value: "viewer", label: "Viewer", hint: "sees everything, changes nothing" },
  { value: "reviewer", label: "Reviewer", hint: "mock runs, labels, datasets" },
  { value: "admin", label: "Admin", hint: "everything, incl. live runs & people" }
];

/** Admin-only list of accounts with role and on/off controls. */
export const PeoplePanel: React.FC = () => {
  const session = useSession();
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<number | null>(null);

  const isAdmin = session?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    api.listUsers().then(setUsers).catch((e) => setError(e.message));
  }, [isAdmin, session?.token]);

  const update = async (u: ManagedUser, changes: { role?: ManagedUser["role"]; is_active?: boolean }) => {
    setSavingId(u.id);
    setError(null);
    try {
      const updated = await api.updateUser(u.id, changes);
      setUsers((list) => list.map((x) => (x.id === updated.id ? updated : x)));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSavingId(null);
    }
  };

  return (
    <section className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-sm font-bold text-gray-100 flex items-center gap-2">
            <Users className="w-4 h-4 text-blue-400" />
            People & access
          </h3>
          <p className="text-xs text-gray-400 mt-1">
            New sign-ups start as viewers. Give people reviewer or admin access here.
          </p>
        </div>
      </div>

      {!isAdmin ? (
        <div className="flex items-center gap-2 text-xs text-gray-500 p-3 rounded-lg border border-white/[0.06] bg-white/[0.02]">
          <Lock className="w-3.5 h-3.5" /> Sign in as an admin to manage people.
        </div>
      ) : (
        <>
          {error && <p className="text-xs text-rose-300">{error}</p>}
          <div className="divide-y divide-white/[0.05] rounded-lg border border-white/[0.06] overflow-hidden">
            {users.map((u) => {
              const isMe = u.username === session?.username;
              return (
                <div key={u.id} className={`flex flex-col sm:flex-row sm:items-center gap-3 px-4 py-3 ${u.is_active ? "" : "opacity-50"}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[13px] text-gray-100 truncate">{u.username}</span>
                      {isMe && <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-200">you</span>}
                      {!u.is_active && <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300">off</span>}
                    </div>
                    <div className="text-[10px] text-gray-500">joined {timeAgo(u.created_at) || "—"}</div>
                  </div>
                  <div className="flex items-center gap-1 p-1 rounded-lg bg-gray-950 border border-white/[0.06]">
                    {ROLES.map((r) => (
                      <button
                        key={r.value}
                        title={r.hint}
                        disabled={savingId === u.id || (isMe && r.value !== "admin")}
                        onClick={() => u.role !== r.value && update(u, { role: r.value })}
                        className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition disabled:cursor-not-allowed ${
                          u.role === r.value ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white disabled:opacity-30"
                        }`}
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                  <button
                    disabled={isMe || savingId === u.id}
                    onClick={() => update(u, { is_active: !u.is_active })}
                    className="text-[11px] px-2.5 py-1 rounded-md border border-white/[0.08] text-gray-300 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed"
                    title={isMe ? "You can't turn off your own account" : u.is_active ? "Block this account from signing in" : "Allow this account again"}
                  >
                    {u.is_active ? "Turn off" : "Turn on"}
                  </button>
                </div>
              );
            })}
          </div>
          <p className="text-[10px] text-gray-600 flex items-center gap-1">
            <ShieldCheck className="w-3 h-3" /> Changes apply immediately. Turning an account off signs it out everywhere.
          </p>
        </>
      )}
    </section>
  );
};
