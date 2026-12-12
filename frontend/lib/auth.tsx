"use client";

import { createClient, type Session, type SupabaseClient } from "@supabase/supabase-js";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

/** Account record in the Supabase `profiles` table (see supabase/schema.sql). */
export type Profile = {
  id: string;
  email: string;
  full_name: string | null;
  message: string | null;
  status: "pending" | "approved" | "rejected";
  role: "user" | "admin";
  created_at: string;
  decided_at: string | null;
};

const URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
const KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "";

/**
 * "supabase": login is enforced. "missing": login is required (GitHub Pages build) but Supabase is not set up yet.
 * "off": local use without Supabase, the dashboard works as before.
 */
export const AUTH_MODE: "supabase" | "missing" | "off" =
  URL && KEY ? "supabase" : process.env.NEXT_PUBLIC_REQUIRE_AUTH === "1" ? "missing" : "off";

export const supabase: SupabaseClient | null = AUTH_MODE === "supabase" ? createClient(URL, KEY) : null;

type AuthState = {
  loading: boolean;
  session: Session | null;
  profile: Profile | null;
  reload: () => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState>({
  loading: false,
  session: null,
  profile: null,
  reload: async () => {},
  signOut: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(AUTH_MODE === "supabase");
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);

  const loadProfile = useCallback(async (s: Session | null) => {
    if (!supabase || !s) {
      setProfile(null);
      return;
    }
    const { data } = await supabase.from("profiles").select("*").eq("id", s.user.id).maybeSingle();
    setProfile((data as Profile | null) ?? null);
  }, []);

  useEffect(() => {
    if (!supabase) return;
    let active = true;
    supabase.auth.getSession().then(async ({ data }) => {
      if (!active) return;
      setSession(data.session);
      await loadProfile(data.session);
      setLoading(false);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_event, s) => {
      setSession(s);
      // Supabase advises against awaiting other calls inside this callback.
      setTimeout(() => void loadProfile(s), 0);
    });
    return () => {
      active = false;
      sub.subscription.unsubscribe();
    };
  }, [loadProfile]);

  const reload = useCallback(() => loadProfile(session), [loadProfile, session]);
  const signOut = useCallback(async () => {
    await supabase?.auth.signOut();
    setSession(null);
    setProfile(null);
  }, []);

  return <AuthContext.Provider value={{ loading, session, profile, reload, signOut }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);

/** German text for common Supabase auth errors. */
export function authErrorText(message: string): string {
  const m = message.toLowerCase();
  if (m.includes("invalid login credentials")) return "E-Mail oder Passwort ist falsch.";
  if (m.includes("email not confirmed")) return "Bitte bestätige zuerst deine E-Mail-Adresse über den Link in der Mail.";
  if (m.includes("already registered")) return "Für diese E-Mail gibt es schon ein Konto. Melde dich an.";
  if (m.includes("password should be")) return "Das Passwort ist zu kurz. Nimm mindestens 8 Zeichen.";
  if (m.includes("rate limit")) return "Zu viele Versuche. Warte kurz und versuch es dann noch einmal.";
  return message;
}
