import { useEffect, useState } from "react";
import { auth, AuthSession } from "../api/client";

/** The signed-in session (or null), kept in sync with sign-in / sign-out / expiry. */
export function useSession(): AuthSession | null {
  const [session, setSession] = useState<AuthSession | null>(auth.get());
  useEffect(() => {
    const unsubscribe = auth.subscribe(setSession);
    return () => {
      unsubscribe();
    };
  }, []);
  return session;
}
