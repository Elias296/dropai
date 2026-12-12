"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard } from "@/components/auth-gate";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authErrorText, supabase, useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { reload } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!supabase) {
    return <AuthCard title="Anmelden" description="Login ist in dieser lokalen Version nicht eingerichtet. Das Dashboard ist ohne Anmeldung nutzbar." />;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { error } = await supabase!.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error) return setError(authErrorText(error.message));
    await reload();
    router.replace("/");
  }

  return (
    <AuthCard title="Anmelden" description="Melde dich mit deinem freigegebenen Konto an.">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-1.5">
          <Label htmlFor="email">E-Mail</Label>
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="password">Passwort</Label>
          <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button type="submit" disabled={busy}>{busy ? "Anmelden …" : "Anmelden"}</Button>
        <p className="text-center text-sm text-muted-foreground">
          Noch kein Konto? <Link href="/registrieren" className="text-primary hover:underline">Registrieren</Link>
        </p>
      </form>
    </AuthCard>
  );
}
