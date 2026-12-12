"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authErrorText, supabase } from "@/lib/auth";

/** Asks for the code from the confirmation email and signs the user in once it is correct. */
export function VerifyCodeForm({ email }: { email: string }) {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  const client = supabase;
  if (!client) return null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { error } = await client.auth.verifyOtp({ email, token: code.trim(), type: "email" });
    setBusy(false);
    if (error) return setError(authErrorText(error.message));
    router.replace("/");
  };

  const resend = async () => {
    setError("");
    setInfo("");
    const { error } = await client.auth.resend({ type: "signup", email });
    if (error) return setError(authErrorText(error.message));
    setInfo("Neuer Code ist unterwegs.");
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Wir haben einen Bestätigungscode an <span className="text-foreground">{email}</span> geschickt.
      </p>
      <div className="grid gap-1.5">
        <Label htmlFor="code">Code aus der E-Mail</Label>
        <Input
          id="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          required
          pattern="[0-9]{6,10}"
          maxLength={10}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          className="text-center text-lg tracking-[0.4em] tabular-nums"
        />
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {info && <p role="status" className="text-sm text-success">{info}</p>}
      <Button type="submit" disabled={busy}>{busy ? "Wird geprüft …" : "Bestätigen"}</Button>
      <Button type="button" variant="ghost" onClick={() => void resend()}>Code erneut senden</Button>
    </form>
  );
}
