"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthCard } from "@/components/auth-gate";
import { VerifyCodeForm } from "@/components/verify-code";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authErrorText, supabase } from "@/lib/auth";

export default function RegisterPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<"confirm" | "pending" | null>(null);

  const client = supabase;
  if (!client) {
    return <AuthCard title="Registrieren" description="Registrierung ist in dieser lokalen Version nicht eingerichtet." />;
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password.length < 8) return setError("Das Passwort braucht mindestens 8 Zeichen.");
    setBusy(true);
    setError("");
    const { data, error } = await client.auth.signUp({
      email,
      password,
      options: {
        data: { full_name: name.trim(), message: message.trim() },
        emailRedirectTo: window.location.origin + (process.env.NEXT_PUBLIC_BASE_PATH ?? "") + "/login",
      },
    });
    setBusy(false);
    if (error) return setError(authErrorText(error.message));
    setDone(data.session ? "pending" : "confirm");
  };

  if (done === "confirm") {
    return (
      <AuthCard title="E-Mail bestätigen" description="Gib den Code ein. Danach prüft der Betreiber deinen Zugang.">
        <VerifyCodeForm email={email} />
      </AuthCard>
    );
  }

  if (done === "pending") {
    return (
      <AuthCard title="Registrierung eingegangen" description="Der Betreiber prüft jetzt deinen Zugang. Du kannst dich anmelden und den Status sehen.">
        <Button asChild className="w-full"><Link href="/login">Zur Anmeldung</Link></Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Registrieren" description="Nach der Registrierung muss der Betreiber deinen Zugang bestätigen.">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-1.5">
          <Label htmlFor="name">Name</Label>
          <Input id="name" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="email">E-Mail</Label>
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="password">Passwort</Label>
          <Input id="password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          <span className="text-xs text-muted-foreground">Mindestens 8 Zeichen.</span>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="message">Warum möchtest du Zugang? (optional)</Label>
          <textarea
            id="message"
            rows={3}
            maxLength={500}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            className="rounded-lg border border-input bg-white/[0.04] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button type="submit" disabled={busy}>{busy ? "Wird gesendet …" : "Registrieren"}</Button>
        <p className="text-center text-sm text-muted-foreground">
          Schon ein Konto? <Link href="/login" className="text-primary hover:underline">Anmelden</Link>
        </p>
      </form>
    </AuthCard>
  );
}
