"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, RefreshCw, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { supabase, useAuth, type Profile } from "@/lib/auth";

const STATUS_LABEL: Record<Profile["status"], string> = { pending: "Wartet", approved: "Angenommen", rejected: "Abgelehnt" };
const STATUS_TONE: Record<Profile["status"], string> = {
  pending: "border-warning/40 bg-warning/10 text-warning",
  approved: "border-success/40 bg-success/10 text-success",
  rejected: "border-danger/40 bg-danger/10 text-danger",
};

const fmt = (iso: string) => new Date(iso).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" });

async function fetchProfiles(): Promise<Profile[]> {
  if (!supabase) return [];
  const { data, error } = await supabase.from("profiles").select("*").order("created_at", { ascending: false });
  if (error) toast.error(`Registrierungen konnten nicht geladen werden: ${error.message}`);
  return (data as Profile[]) ?? [];
}

export default function AdminPage() {
  const { profile: me } = useAuth();
  const [rows, setRows] = useState<Profile[] | null>(null);
  const [filter, setFilter] = useState<Profile["status"] | "all">("pending");
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const rows = await fetchProfiles();
    setRows(rows);
  }, []);

  useEffect(() => {
    let active = true;
    fetchProfiles().then((r) => active && setRows(r));
    return () => {
      active = false;
    };
  }, []);

  async function decide(p: Profile, status: "approved" | "rejected") {
    if (!supabase) return;
    setBusyId(p.id);
    const { error } = await supabase.from("profiles").update({ status, decided_at: new Date().toISOString() }).eq("id", p.id);
    setBusyId(null);
    if (error) return toast.error(`Speichern fehlgeschlagen: ${error.message}`);
    toast.success(status === "approved" ? `${p.email} ist angenommen` : `${p.email} ist abgelehnt`);
    void load();
  }

  if (!supabase) {
    return <p className="py-16 text-center text-sm text-muted-foreground">Das Admin-Dashboard braucht Supabase. In der lokalen Version ohne Login gibt es keine Registrierungen.</p>;
  }

  const counts = { pending: 0, approved: 0, rejected: 0 };
  rows?.forEach((r) => counts[r.status]++);
  const shown = (rows ?? []).filter((r) => filter === "all" || r.status === filter);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-bold tracking-tight">Admin</h1>
          <p className="text-sm text-muted-foreground">Registrierungen prüfen und Zugänge annehmen oder ablehnen.</p>
        </div>
        <Button variant="outline" onClick={() => void load()}><RefreshCw /> Aktualisieren</Button>
      </div>

      <div role="tablist" aria-label="Filter" className="glass-thick flex w-fit gap-1 rounded-full border p-1">
        {(["pending", "approved", "rejected", "all"] as const).map((f) => (
          <button
            key={f}
            role="tab"
            aria-selected={filter === f}
            onClick={() => setFilter(f)}
            className={`rounded-full px-3 py-1 text-sm transition-colors ${filter === f ? "bg-white/[0.14] font-medium text-white" : "text-muted-foreground hover:text-foreground"}`}
          >
            {f === "all" ? `Alle (${rows?.length ?? 0})` : `${STATUS_LABEL[f]} (${counts[f]})`}
          </button>
        ))}
      </div>

      <div className="glass overflow-x-auto rounded-2xl border">
        {rows === null ? (
          <p className="p-6 text-sm text-muted-foreground">Lädt …</p>
        ) : shown.length === 0 ? (
          <p className="p-6 text-sm text-muted-foreground">{filter === "pending" ? "Keine offenen Registrierungen." : "Keine Einträge."}</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground">
                <th className="px-4 py-2.5 font-medium">Person</th>
                <th className="px-4 py-2.5 font-medium">Nachricht</th>
                <th className="px-4 py-2.5 font-medium whitespace-nowrap">Registriert</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 text-right font-medium">Aktion</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id} className="border-b border-white/[0.06] last:border-0">
                  <td className="px-4 py-3">
                    <div className="font-medium">{p.full_name || "Ohne Namen"}{p.role === "admin" && <span className="ml-2 text-xs text-primary">Betreiber</span>}</div>
                    <div className="text-muted-foreground">{p.email}</div>
                  </td>
                  <td className="max-w-xs px-4 py-3 text-muted-foreground">{p.message || "–"}</td>
                  <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">{fmt(p.created_at)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${STATUS_TONE[p.status]}`}>{STATUS_LABEL[p.status]}</span>
                  </td>
                  <td className="px-4 py-3">
                    {p.id !== me?.id && (
                      <div className="flex justify-end gap-1.5">
                        {p.status !== "approved" && (
                          <Button size="sm" disabled={busyId === p.id} onClick={() => void decide(p, "approved")}><Check /> Annehmen</Button>
                        )}
                        {p.status !== "rejected" && (
                          <Button size="sm" variant="outline" disabled={busyId === p.id} onClick={() => void decide(p, "rejected")}><X /> Ablehnen</Button>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
