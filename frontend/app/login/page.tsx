"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard } from "@/components/auth-gate";
import { VerifyCodeForm } from "@/components/verify-code";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authErrorText, supabase } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [needsCode, setNeedsCode] = useState(false);

  const client = supabase;
  if (!client) {
    return <AuthCard title="Anmelden" description="Login ist in dieser lokalen Version nicht eingerichtet. Das Dashboard ist ohne Anmeldung nutzbar." />;
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { error } = await client.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error?.message.toLowerCase().includes("email not confirmed")) {
      await client.auth.resend({ type: "signup", email });
      return setNeedsCode(true);
    }
    if (error) return setError(authErrorText(error.message));
    router.replace("/");
  };

  if (needsCode) {
    return (
      <AuthCard title="E-Mail bestätigen" description="Deine Adresse ist noch nicht bestätigt.">
        <VerifyCodeForm email={email} />
      </AuthCard>
    );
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
