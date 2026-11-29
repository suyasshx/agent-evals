import React, { useEffect, useRef, useState } from "react";
import { LogIn, LogOut, UserCircle2 } from "lucide-react";
import { auth, AuthSession } from "../api/client";

// Sign-in button for the navbar. Reading the dashboard needs no account;
// starting runs, labelling trials and promoting versions do.
export const AuthControl: React.FC = () => {
  const [session, setSession] = useState<AuthSession | null>(auth.get());
  const [open, setOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const unsubscribe = auth.subscribe(setSession);
    return () => {
      unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await auth.login(username.trim(), password);
      setPassword("");
      setOpen(false);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (session) {
    return (
      <div className="flex items-center space-x-2">
        <span className="flex items-center space-x-1 text-gray-300">
          <UserCircle2 className="w-3.5 h-3.5 text-gray-400" />
          <strong className="text-gray-200">{session.username}</strong>
          <span className="text-gray-500">({session.role})</span>
        </span>
        <button
          onClick={auth.logout}
          className="flex items-center space-x-1 bg-gray-800 hover:bg-gray-700 text-gray-200 px-2.5 py-1 rounded transition border border-gray-700 font-medium"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>Sign out</span>
        </button>
      </div>
    );
  }

  return (
    <div className="relative" ref={boxRef}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center space-x-1.5 bg-blue-600 hover:bg-blue-500 text-white px-2.5 py-1 rounded transition font-medium"
      >
        <LogIn className="w-3.5 h-3.5" />
        <span>Sign in</span>
      </button>
      {open && (
        <form
          onSubmit={submit}
          className="absolute right-0 mt-2 w-64 bg-[#111722] border border-gray-700 rounded-lg shadow-xl p-3 space-y-2 z-50"
        >
          <p className="text-gray-400 text-[11px]">Needed to start runs, label trials and promote versions.</p>
          <input
            autoFocus
            autoComplete="username"
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full bg-gray-900 border border-gray-700 rounded px-2 py-1.5 text-gray-100 text-xs focus:outline-none focus:border-blue-500"
          />
          <input
            type="password"
            autoComplete="current-password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full bg-gray-900 border border-gray-700 rounded px-2 py-1.5 text-gray-100 text-xs focus:outline-none focus:border-blue-500"
          />
          {error && <p className="text-red-400 text-[11px]">{error}</p>}
          <button
            type="submit"
            disabled={busy || !username || !password}
            className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded py-1.5 text-xs font-medium"
          >
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      )}
    </div>
  );
};
