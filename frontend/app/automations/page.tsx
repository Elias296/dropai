"use client";

import { useState } from "react";
import { Play } from "lucide-react";

import { ActionQueue, Empty, Loading, LoadError, Notice, PageHeader, Panel, RiskPill, StatusPill, useRunner } from "@/components/dropai";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api, useApi, when } from "@/lib/api";
import { ACTION_STATUS, type Action, type AgentRun, type Automation, type Mode, type SettingsResponse } from "@/lib/types";
import { cn } from "@/lib/utils";

const MODES: { key: Mode; title: string; text: string }[] = [
  { key: "manual", title: "Manuell", text: "Agenten laufen nur, wenn du sie startest. Jede Aktion nach außen wartet auf deine Freigabe." },
  { key: "copilot", title: "Copilot", text: "Geplante Automatisierungen laufen und bereiten alles vor. Jede Aktion nach außen wartet auf deine Freigabe." },
  { key: "autopilot", title: "Autopilot", text: "Wie Copilot, aber Aktionen mit geringem oder mittlerem Risiko auf deiner Erlaubnisliste laufen ohne Rückfrage. Zahlungen, Bestellungen, Lieferantenwechsel, Preisänderungen und Veröffentlichungen brauchen immer deine Freigabe." },
];

function AutomationRow({ a, stopped }: { a: Automation; stopped: boolean }) {
  const [interval, setIntervalV] = useState(String(a.interval_minutes));
  const { busy, run } = useRunner();
  const save = (body: Partial<Automation>, msg: string) => run("p", () => api(`/automations/${a.id}`, "PATCH", body), msg, ["/automations", "/overview"]);
  return (
    <tr className="border-t align-top">
      <td className="py-2.5 pr-3">
        <div className="font-medium">{a.name}</div>
        <div className="text-xs text-muted-foreground">{a.description}</div>
      </td>
      <td className="py-2.5 pr-3">
        <div className="flex items-center gap-1">
          <Input type="number" min={5} value={interval} onChange={(e) => setIntervalV(e.target.value)} onBlur={() => Number(interval) !== a.interval_minutes && save({ interval_minutes: Number(interval) }, "Intervall gespeichert")} className="h-8 w-20" aria-label={`Intervall ${a.name} in Minuten`} />
          <span className="text-xs text-muted-foreground">Min.</span>
        </div>
      </td>
      <td className="py-2.5 pr-3 text-xs text-muted-foreground">
        {a.last_run_at ? <>{when(a.last_run_at)} <StatusPill status={a.last_status} labels={{ success: "ok", error: "Fehler", blocked: "blockiert" }} /></> : "noch nie"}
      </td>
      <td className="py-2.5 pr-3"><Switch checked={a.enabled} onCheckedChange={(v) => save({ enabled: v }, v ? "Aktiviert" : "Pausiert")} aria-label={`${a.name} aktiv`} /></td>
      <td className="py-2.5 text-right">
        <Button size="xs" variant="ghost" disabled={busy !== null || stopped} title={stopped ? "Not-Aus ist aktiv" : undefined} onClick={() => run("r", () => api<AgentRun>(`/automations/${a.id}/run`, "POST"), (r) => r.summary || "Ausgeführt", ["/"])}><Play /> Jetzt</Button>
      </td>
    </tr>
  );
}

function Allowlist({ s }: { s: SettingsResponse }) {
  const { busy, run } = useRunner();
  const allowed = new Set(s.settings.autopilot_allowlist);
  const types = s.action_types ?? [];
  return (
    <Panel title="Autopilot-Erlaubnisliste" description="Nur diese Aktionen dürfen im Autopilot ohne Rückfrage laufen. Aktionen mit hohem Risiko lassen sich nicht freischalten.">
      <ul className="grid gap-2 md:grid-cols-2">
        {types.map((t) => {
          const high = t.risk === "high";
          return (
            <li key={t.type} className={cn("flex items-center gap-3 rounded-lg border px-3 py-2", high && "opacity-70")}>
              <Switch
                checked={allowed.has(t.type)}
                disabled={high || busy !== null}
                aria-label={t.label}
                onCheckedChange={(v) => {
                  const next = v ? [...allowed, t.type] : [...allowed].filter((x) => x !== t.type);
                  run("al", () => api("/settings", "PATCH", { autopilot_allowlist: next }), v ? `„${t.label}“ darf automatisch laufen` : `„${t.label}“ braucht wieder Freigabe`, ["/settings"]);
                }}
              />
              <div className="min-w-0 flex-1">
                <div className="text-sm">{t.label}</div>
                <div className="text-xs text-muted-foreground">{high ? "immer mit Freigabe" : t.type}</div>
              </div>
              <RiskPill risk={t.risk} />
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}

export default function AutomationsPage() {
  const settings = useApi<SettingsResponse>("/settings");
  const autos = useApi<Automation[]>("/automations");
  const actions = useApi<Action[]>("/actions", { refreshInterval: 10000 });
  const { busy, run } = useRunner();
  const s = settings.data?.settings;

  const pending = (actions.data ?? []).filter((a) => a.status === "pending");
  const history = (actions.data ?? []).filter((a) => a.status !== "pending").slice(0, 40);

  return (
    <>
      <PageHeader title="Automatisierungen" description="Wie selbstständig DropAI arbeitet, was regelmäßig läuft und was auf deine Freigabe wartet." />
      {settings.isLoading && <Loading />}
      {settings.error && <LoadError error={settings.error} />}
      {s && (
        <div className="space-y-4">
          {s.kill_switch && <Notice tone="danger" title="Not-Aus ist aktiv">Keine Automatisierung läuft und keine Aktion wird ausgeführt. Aufheben über den Schalter oben rechts.</Notice>}

          <div className="grid gap-3 md:grid-cols-3" role="radiogroup" aria-label="Betriebsmodus">
            {MODES.map((m) => (
              <button
                key={m.key}
                role="radio"
                aria-checked={s.mode === m.key}
                disabled={busy !== null}
                onClick={() => s.mode !== m.key && run("m", () => api("/settings", "PATCH", { mode: m.key }), `Modus: ${m.title}`, ["/settings", "/overview"])}
                className={cn("rounded-xl border bg-card p-4 text-left transition-colors hover:border-foreground/30", s.mode === m.key && "border-live ring-1 ring-live")}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{m.title}</span>
                  {s.mode === m.key && <span className="text-xs text-live">aktiv</span>}
                </div>
                <p className="mt-1 text-sm text-muted-foreground">{m.text}</p>
              </button>
            ))}
          </div>

          <Panel title={`Wartet auf Freigabe (${pending.length})`} className={pending.length ? "border-signal/50" : undefined}>
            <ActionQueue actions={pending} />
          </Panel>

          <Panel title="Geplante Abläufe" description="Laufen nur im Copilot- oder Autopilot-Modus und nie bei aktivem Not-Aus.">
            {autos.isLoading ? <Loading /> : !autos.data?.length ? <Empty title="Keine Automatisierungen" /> : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead className="text-left text-xs text-muted-foreground"><tr><th className="pb-1 font-medium">Ablauf</th><th className="font-medium">Intervall</th><th className="font-medium">Zuletzt</th><th className="font-medium">Aktiv</th><th /></tr></thead>
                  <tbody>{autos.data.map((a) => <AutomationRow key={a.id} a={a} stopped={s.kill_switch} />)}</tbody>
                </table>
              </div>
            )}
          </Panel>

          {settings.data && <Allowlist s={settings.data} />}

          <Panel title="Verlauf der Aktionen" description="Jede Aktion nach außen mit Entscheidung, Zeitpunkt und Ergebnis.">
            {!history.length ? <Empty title="Noch keine entschiedenen Aktionen" /> : (
              <ul className="divide-y">
                {history.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                    <StatusPill status={a.status} labels={ACTION_STATUS} />
                    <span className="min-w-0 flex-1">{a.title}</span>
                    {a.simulated && <span className="text-xs text-sim">simuliert</span>}
                    <span className="text-xs text-muted-foreground">{a.decided_by ? `${a.decided_by.replace("agent:", "Agent ").replace("autopilot", "Autopilot")}, ` : ""}{when(a.executed_at ?? a.decided_at ?? a.created_at)}</span>
                    {a.status === "failed" && <div className="w-full text-xs text-danger">{String(a.result?.error ?? "")}</div>}
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      )}
    </>
  );
}
