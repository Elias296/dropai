"use client";

import { useState } from "react";
import {
  Bot,
  Clapperboard,
  Crown,
  Headphones,
  Megaphone,
  Palette,
  Search,
  Store,
  TrendingUp,
  Truck,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import { Empty, Loading, LoadError, PageHeader, Panel, StatusPill } from "@/components/dropai";
import { TaskDialog } from "@/components/task-runner";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useApi, when } from "@/lib/api";
import type { Agent, AgentRun } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICONS: Record<string, LucideIcon> = {
  search: Search,
  "trending-up": TrendingUp,
  truck: Truck,
  store: Store,
  palette: Palette,
  megaphone: Megaphone,
  clapperboard: Clapperboard,
  headphones: Headphones,
  wallet: Wallet,
  crown: Crown,
};

// Order follows the work flow: find, source, build, sell, serve, control.
const ORDER = ["research", "trend", "supplier", "shop", "design", "marketing", "video", "support", "finance", "manager"];
const RUN_STATUS = { success: "ok", error: "Fehler", blocked: "blockiert", running: "läuft" };

function RunDetail({ run, onClose }: { run: AgentRun | null; onClose: () => void }) {
  return (
    <Sheet open={!!run} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
        {run && (
          <>
            <SheetHeader>
              <SheetTitle className="capitalize">{run.agent}: {run.task}</SheetTitle>
              <SheetDescription>
                {new Date(run.started_at).toLocaleString("de-DE")} · {run.trigger === "schedule" ? "automatisch" : "manuell"} · KI: {run.llm_used || "keine"}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-4 px-4 pb-6 text-sm">
              <div className="flex items-center gap-2"><StatusPill status={run.status} labels={RUN_STATUS} /> {run.summary}</div>
              {Object.keys(run.params).length > 0 && (
                <div>
                  <h3 className="mb-1 font-medium">Parameter</h3>
                  <pre className="overflow-x-auto rounded-md bg-panel p-3 text-xs">{JSON.stringify(run.params, null, 2)}</pre>
                </div>
              )}
              <div>
                <h3 className="mb-1 font-medium">Protokoll</h3>
                {run.log.length ? (
                  <ol className="space-y-1 rounded-md bg-panel p-3 text-xs">
                    {run.log.map((l, i) => <li key={i}>{l}</li>)}
                  </ol>
                ) : (
                  <p className="text-muted-foreground">Keine Einträge.</p>
                )}
              </div>
              <div>
                <h3 className="mb-1 font-medium">Ergebnis</h3>
                <pre className="max-h-96 overflow-auto rounded-md bg-panel p-3 text-xs">{JSON.stringify(run.output, null, 2)}</pre>
              </div>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

export default function AgentsPage() {
  const agents = useApi<Agent[]>("/agents");
  const runs = useApi<AgentRun[]>("/agent-runs?limit=60", { refreshInterval: 10000 });
  const [filter, setFilter] = useState<string>("");
  const [detail, setDetail] = useState<AgentRun | null>(null);

  if (agents.isLoading) return <Loading />;
  if (agents.error || !agents.data) return <LoadError error={agents.error} />;
  const list = [...agents.data].sort((a, b) => ORDER.indexOf(a.key) - ORDER.indexOf(b.key));
  const shownRuns = (runs.data ?? []).filter((r) => !filter || r.agent === filter);

  return (
    <>
      <PageHeader
        title="KI-Agenten"
        description="Zehn spezialisierte Agenten. Sie analysieren und bereiten vor; alles Verbindliche landet als Freigabe bei dir."
      />
      <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
        {list.map((a) => {
          const Icon = ICONS[a.icon] ?? Bot;
          return (
            <section key={a.key} className="flex flex-col rounded-xl border bg-card p-4">
              <div className="flex items-start gap-3">
                <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent text-live"><Icon className="size-4.5" /></span>
                <div className="min-w-0 flex-1">
                  <h2 className="font-semibold">{a.name}</h2>
                  <p className="text-sm text-muted-foreground">{a.role}</p>
                </div>
              </div>
              <p className="mt-3 text-xs text-muted-foreground">Datenzugriff: {a.data_access.join(", ")}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {a.tasks.map((t) => <TaskDialog key={t.key} agent={a.key} task={t} onDone={(r) => setDetail(r)} />)}
              </div>
              <button
                className="mt-4 border-t pt-3 text-left text-xs text-muted-foreground hover:text-foreground"
                onClick={() => setFilter(filter === a.key ? "" : a.key)}
              >
                {a.last_run ? (
                  <span className="flex flex-wrap items-center gap-2">
                    Zuletzt {when(a.last_run.started_at)} <StatusPill status={a.last_run.status} labels={RUN_STATUS} />
                    <span className="w-full truncate">{a.last_run.summary}</span>
                  </span>
                ) : (
                  "Noch nie gelaufen"
                )}
                <span className="mt-1 block">{a.runs_total} Läufe {filter === a.key ? "· Filter aktiv" : "· im Protokoll filtern"}</span>
              </button>
            </section>
          );
        })}
      </div>

      <Panel
        className="mt-6"
        title="Protokoll"
        description="Jeder Lauf mit Parametern, Schritten und Ergebnis. Klick öffnet die Details."
        actions={filter && <button className="text-xs underline" onClick={() => setFilter("")}>Filter „{filter}“ entfernen</button>}
      >
        {!shownRuns.length ? (
          <Empty title="Keine Läufe" />
        ) : (
          <ul className="divide-y">
            {shownRuns.map((r) => (
              <li key={r.id}>
                <button onClick={() => setDetail(r)} className={cn("flex w-full flex-wrap items-center gap-2 py-2.5 text-left text-sm hover:bg-accent/40")}>
                  <span className="w-24 font-medium capitalize">{r.agent}</span>
                  <span className="w-32 text-muted-foreground">{r.task}</span>
                  <StatusPill status={r.status} labels={RUN_STATUS} />
                  <span className="min-w-0 flex-1 truncate text-muted-foreground">{r.summary}</span>
                  <span className="text-xs text-muted-foreground">{when(r.started_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <RunDetail run={detail} onClose={() => setDetail(null)} />
    </>
  );
}
