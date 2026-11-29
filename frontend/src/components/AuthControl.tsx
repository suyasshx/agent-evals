import React, { useEffect, useRef, useState } from "react";
import { LogIn, LogOut, UserCircle2, UserPlus, Eye, EyeOff } from "lucide-react";
import { auth } from "../api/client";
import { useSession } from "../hooks/useSession";

type Mode = "signin" | "signup";

const ROLE_HINT: Record<string, string> = {
  viewer: "Can view everything. Ask an admin for reviewer or admin access to start runs.",
  reviewer: "Can start mock runs, label trials and upload datasets.",
  admin: "Full access, including live runs, agents and people."
};

const inputCls =
  "w-full bg-gray-950 border border-white/10 rounded-lg px-3 py-2 text-gray-100 text-xs focus:outline-none focus:border-blue-400";

// Sign-in / sign-up popover for the top bar. Reading the dashboard needs no account.
export const AuthControl: React.FC = () => {
  const session = useSession();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<Mode>("signin");
  const [allowSignup, setAllowSignup] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [welcome, setWelcome] = useState<string | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    auth.config().then((c) => setAllowSignup(c.allow_signup)).catch(() => setAllowSignup(false));
  }, []);

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  // Short-lived welcome note after creating an account
  useEffect(() => {
    if (!welcome) return;
    const t = window.setTimeout(() => setWelcome(null), 7000);
    return () => window.clearTimeout(t);
  }, [welcome]);

  const switchMode = (m: Mode) => {
    setMode(m);
    setError(null);
    setPassword("");
    setConfirm("");
  };

  const signupProblem =
    mode !== "signup"
      ? null
      : username && !/^[A-Za-z0-9_.-]{3,32}$/.test(username.trim())
      ? "Username: 3–32 letters, digits, dots, dashes or underscores."
      : password && password.length < 12
      ? `Password needs at least 12 characters (${password.length} so far).`
      : confirm && confirm !== password
      ? "Passwords don't match."
      : null;

  const canSubmit =
    !busy && username.trim() && password && (mode === "signin" || (confirm && !signupProblem));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    try {
      if (mode === "signin") {
        await auth.login(username.trim(), password);
      } else {
        await auth.signup(username.trim(), password);
        setWelcome(`Welcome, ${username.trim()}! Your account is ready.`);
      }
      setPassword("");
      setConfirm("");
      setOpen(false);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (session) {
    return (
      <div className="relative flex items-center gap-2">
        <span className="hidden sm:flex items-center gap-1.5 text-gray-300" title={ROLE_HINT[session.role]}>
          <UserCircle2 className="w-4 h-4 text-gray-400" />
          <strong className="text-gray-100 font-medium">{session.username}</strong>
          <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-white/[0.06] text-gray-400">{session.role}</span>
        </span>
        <button
          onClick={auth.logout}
          className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-gray-300 hover:text-white transition"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>Sign out</span>
        </button>
        {welcome && (
          <div className="absolute right-0 top-full mt-2 w-72 rounded-xl border border-emerald-400/25 bg-gray-900 shadow-2xl p-3 text-[11px] z-50 animate-rise">
            <p className="text-emerald-300 font-medium">{welcome}</p>
            <p className="text-gray-400 mt-1">{ROLE_HINT[session.role]}</p>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="relative" ref={boxRef}>
      <button
        onClick={() => {
          if (!open) switchMode("signin"); // always open on "Sign in"
          setOpen((v) => !v);
        }}
        className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white px-3 py-1.5 rounded-lg font-medium"
      >
        <LogIn className="w-3.5 h-3.5" />
        <span>Sign in</span>
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-72 rounded-2xl border border-white/10 bg-gray-900 shadow-2xl z-50 overflow-hidden animate-rise">
          {allowSignup && (
            <div className="grid grid-cols-2 p-1 m-3 mb-0 rounded-lg bg-gray-950 border border-white/[0.06]">
              {(["signin", "signup"] as Mode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => switchMode(m)}
                  className={`py-1.5 rounded-md text-xs font-medium transition ${
                    mode === m ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white"
                  }`}
                >
                  {m === "signin" ? "Sign in" : "Create account"}
                </button>
              ))}
            </div>
          )}

          <form onSubmit={submit} className="p-3 space-y-2.5">
            <p className="text-gray-400 text-[11px] leading-snug">
              {mode === "signin"
                ? "Sign in to start runs, label trials and manage agents. Browsing needs no account."
                : "New accounts can view everything. An admin can then give you reviewer or admin access."}
            </p>
            <input
              autoFocus
              autoComplete="username"
              placeholder="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              maxLength={64}
              className={inputCls}
            />
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                autoComplete={mode === "signin" ? "current-password" : "new-password"}
                placeholder={mode === "signin" ? "Password" : "Password (12+ characters)"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                maxLength={128}
                className={`${inputCls} pr-9`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-200 p-1"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
            {mode === "signup" && (
              <input
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                placeholder="Repeat password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                maxLength={128}
                className={inputCls}
              />
            )}
            {(signupProblem || error) && <p className="text-rose-300 text-[11px]">{signupProblem || error}</p>}
            <button
              type="submit"
              disabled={!canSubmit}
              className="w-full flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white rounded-lg py-2 text-xs font-semibold"
            >
              {mode === "signin" ? <LogIn className="w-3.5 h-3.5" /> : <UserPlus className="w-3.5 h-3.5" />}
              {busy ? (mode === "signin" ? "Signing in…" : "Creating…") : mode === "signin" ? "Sign in" : "Create account"}
            </button>
            {!allowSignup && (
              <p className="text-[10px] text-gray-500 text-center">Need an account? Ask an admin.</p>
            )}
          </form>
        </div>
      )}
    </div>
  );
};
