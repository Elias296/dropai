"use client";

import Link from "next/link";
import { Play } from "lucide-react";

import { BudgetMeter, RevenueChart } from "@/components/charts";
import { ActionQueue, Empty, Kpi, Loading, LoadError, Notice, PageHeader, Panel, RunList, useRunner } from "@/components/dropai";
import { Button } from "@/components/ui/button";
import { api, eur, num, pct, useApi } from "@/lib/api";
import type { Overview } from "@/lib/types";

function DemoStart() {
  const { busy, run } = useRunner();
  return (
    <Button
      disabled={busy !== null}
      onClick={() => run("demo", () => api("/simulation/demo", "POST"), "Demo-Daten angelegt: Shop, Produkte und 30 Tage Testbetrieb", ["/"])}
    >
      <Play /> {busy ? "Legt Testbetrieb an …" : "Simulation mit Beispieldaten starten"}
    </Button>
  );
}

export default function OverviewPage() {
  const { data, error, isLoading } = useApi<Overview>("/overview", { refreshInterval: 15000 });
  if (isLoading) return <Loading />;
  if (error || !data) return <LoadError error={error} />;

  const p = data.pnl;
  const sim = data.simulation_mode && p.includes_simulated;
  const briefing = data.briefing;
  const todo = (briefing?.output?.todo as string[] | undefined) ?? [];
  const isEmpty = !data.stores && !data.products.candidates && !data.products.listed && !p.orders;
  const expenses = p.total_costs;

  return (
    <>
      <PageHeader
        title="Übersicht"
        description={`Letzte ${p.period.days} Tage. ${sim ? "Enthält simulierte Testdaten – sie sind schraffiert und zählen im Live-Betrieb nicht." : "Nur echte Daten."}`}
      />

      {isEmpty && (
        <div className="mb-6">
          <Panel title="Noch nichts da">
            <div className="flex flex-wrap items-center gap-4">
              <p className="max-w-prose text-sm text-muted-foreground">
                Probier das System gefahrlos aus: Die Simulation legt Testprodukte, einen Vorschau-Shop, Kampagnen und 30 Tage Bestellungen an.
                Es wird nichts bestellt, bezahlt oder veröffentlicht. Oder starte direkt mit der <Link className="underline underline-offset-2" href="/products">Produktrecherche</Link>.
              </p>
              {data.simulation_mode && <DemoStart />}
            </div>
          </Panel>
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Panel
          title={data.pending_count ? `Deine Entscheidung: ${data.pending_count} ${data.pending_count === 1 ? "Freigabe" : "Freigaben"}` : "Freigaben"}
          description="Bestellungen, Zahlungen, Veröffentlichungen und Lieferantenwechsel passieren erst nach deinem Klick."
          actions={<Link href="/automations" className="text-xs text-muted-foreground underline-offset-2 hover:underline">Alle Aktionen</Link>}
          className={data.pending_count ? "border-signal/50" : undefined}
        >
          <ActionQueue actions={data.pending_actions} />
        </Panel>
        <Panel title="Briefing des Manager-Agenten" description={briefing ? `Stand ${new Date(briefing.started_at).toLocaleString("de-DE")}` : undefined}>
          {todo.length ? (
            <ol className="list-decimal space-y-1.5 pl-5 text-sm">
              {todo.map((t, i) => <li key={i}>{t}</li>)}
            </ol>
          ) : (
            <Empty title="Noch kein Briefing">Der Manager-Agent erstellt täglich eine To-do-Liste. Du kannst ihn unter KI-Agenten sofort starten.</Empty>
          )}
        </Panel>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-5">
        <Kpi label="Umsatz brutto" value={eur(p.revenue_gross)} hint={`netto ${eur(p.revenue_net)}`} sim={sim} />
        <Kpi label="Echter Gewinn" value={eur(p.profit)} hint={p.margin_pct != null ? `Marge ${pct(p.margin_pct)} vom Nettoumsatz` : "noch keine Umsätze"} sim={sim} tone={p.profit < 0 ? "danger" : p.profit > 0 ? "live" : undefined} />
        <Kpi label="Kosten gesamt" value={eur(expenses)} hint="Einkauf, Versand, Gebühren, Erstattungen, Ausgaben" sim={sim} />
        <Kpi label="Bestellungen" value={num(p.orders)} hint={p.avg_order_value != null ? `Ø ${eur(p.avg_order_value)}` : undefined} sim={sim} />
        <Kpi label="Besucher (eigener Shop)" value={num(data.visitors)} hint="cookieless gezählt" sim={sim} />
        <Kpi label="Conversion" value={data.conversion_rate != null ? pct(data.conversion_rate) : "–"} hint="Käufe je Besuch" sim={sim} />
        <Kpi label="Produktbewertung" value={data.rating.avg != null ? `${num(data.rating.avg, 1)} / 5` : "–"} hint={`${data.rating.count} verifizierte Bewertungen`} sim={sim} />
        <Kpi label="Produkte" value={num(data.products.listed ?? 0)} hint={`im Shop, ${data.products.candidates ?? 0} Kandidaten`} />
        <Kpi label="Aktive Automationen" value={num(data.active_automations)} hint={data.automations_running ? `laufen (${data.mode === "manual" ? "nur manuell" : data.mode})` : "pausiert"} tone={data.kill_switch ? "danger" : undefined} />
        <Kpi label="Offen" value={`${data.open_tickets} / ${data.open_issues}`} hint="Kundenanfragen / Probleme" tone={data.open_issues ? "signal" : undefined} />
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Panel title="Umsatz und Gewinn" sim={sim}>
          {p.orders ? <RevenueChart data={data.series} /> : <Empty title="Noch keine Bestellungen">Sobald Bestellungen eingehen, siehst du hier Umsatz und echten Gewinn je Tag.</Empty>}
        </Panel>
        <div className="flex flex-col gap-4">
          <Panel title="Monatsbudget" description="Werbung, Muster, Tools und KI – ohne Wareneinsatz">
            <BudgetMeter {...data.budget} />
          </Panel>
          {!data.llm.available && (
            <Notice title="Lokale KI nicht aktiv">
              {data.llm.message}. Texte entstehen bis dahin aus geprüften Vorlagen (als „Vorlage“ gekennzeichnet). <Link href="/settings#ki" className="underline underline-offset-2">KI einrichten</Link>
            </Notice>
          )}
        </div>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Panel title="KI-Aktivität" actions={<Link href="/agents" className="text-xs text-muted-foreground underline-offset-2 hover:underline">Alle Agenten</Link>}>
          <RunList runs={data.agent_runs} limit={8} />
        </Panel>
        <Panel title="Benachrichtigungen">
          {data.notifications.length ? (
            <ul className="divide-y">
              {data.notifications.map((n) => (
                <li key={n.id} className="py-2.5 text-sm">
                  <Link href={n.link || "/"} className="font-medium hover:underline">{n.title}</Link>
                  {n.message && <p className="text-muted-foreground">{n.message}</p>}
                </li>
              ))}
            </ul>
          ) : (
            <Empty title="Keine Benachrichtigungen" />
          )}
        </Panel>
      </div>
    </>
  );
}
