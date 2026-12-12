"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";

import { BarList, BudgetMeter, RevenueChart } from "@/components/charts";
import { Empty, Kpi, Loading, LoadError, Notice, PageHeader, Panel, SimTag, useRunner } from "@/components/dropai";
import { AgentTaskButton } from "@/components/task-runner";
import { UnitCalc } from "@/components/unit-calc";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, day, eur, pct, useApi } from "@/lib/api";
import { COST_LABELS, type Budget, type Pnl, type SeriesPoint } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ProductProfit { product_id: number; title: string; units: number; revenue_net: number; costs: number; refunds: number; profit: number; margin_pct: number | null; unprofitable: boolean }
interface FinanceData { pnl: Pnl; budget: Budget; products: ProductProfit[]; series: SeriesPoint[]; refund_rate: number | null }
interface Expense { id: number; date: string; category: string; amount: number; description: string; is_simulated: boolean }

const CATEGORIES: [string, string][] = [
  ["ads", "Werbung"], ["hosting", "Hosting/Domain"], ["ai", "KI/APIs"], ["tools", "Tools/Apps"],
  ["samples", "Muster/Testkäufe"], ["fees", "Gebühren"], ["tax", "Steuern/Abgaben"], ["other", "Sonstiges"],
];

function Expenses() {
  const { data } = useApi<Expense[]>("/expenses");
  const { busy, run } = useRunner();
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), category: "ads", amount: "", description: "" });
  return (
    <Panel title="Ausgaben" description="Alles, was nicht pro Bestellung anfällt: Werbung, Domain, Tools, Testbestellungen. Hier eingetragene Beträge zählen immer als echt.">
      <form className="flex flex-wrap items-end gap-2" onSubmit={async (e) => {
        e.preventDefault();
        const ok = await run("add", () => api("/expenses", "POST", { ...f, amount: Number(f.amount), date: `${f.date}T12:00:00Z` }), "Ausgabe gebucht", ["/expenses", "/finance", "/overview"]);
        if (ok) setF((s) => ({ ...s, amount: "", description: "" }));
      }}>
        <div className="grid gap-1"><Label htmlFor="x-d">Datum</Label><Input id="x-d" type="date" value={f.date} onChange={(e) => setF((s) => ({ ...s, date: e.target.value }))} className="w-40" /></div>
        <div className="grid gap-1">
          <Label htmlFor="x-c">Kategorie</Label>
          <select id="x-c" value={f.category} onChange={(e) => setF((s) => ({ ...s, category: e.target.value }))} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
            {CATEGORIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        <div className="grid gap-1"><Label htmlFor="x-a">Betrag €</Label><Input id="x-a" type="number" step="0.01" min="0" value={f.amount} onChange={(e) => setF((s) => ({ ...s, amount: e.target.value }))} className="w-28" /></div>
        <div className="grid min-w-48 flex-1 gap-1"><Label htmlFor="x-t">Beschreibung</Label><Input id="x-t" value={f.description} onChange={(e) => setF((s) => ({ ...s, description: e.target.value }))} /></div>
        <Button type="submit" disabled={!f.amount || busy !== null}><Plus /> Buchen</Button>
      </form>
      <div className="mt-4">
        {!data?.length ? <Empty title="Noch keine Ausgaben" /> : (
          <table className="w-full text-sm tabular-nums">
            <tbody>
              {data.slice(0, 40).map((x) => (
                <tr key={x.id} className={cn("border-t", x.is_simulated && "sim-hatch")}>
                  <td className="py-1.5 text-muted-foreground">{day(x.date)}</td>
                  <td>{Object.fromEntries(CATEGORIES)[x.category] ?? x.category}</td>
                  <td className="text-muted-foreground">{x.description} {x.is_simulated && <SimTag />}</td>
                  <td className="text-right">{eur(x.amount)}</td>
                  <td className="w-10 text-right">
                    <Button size="icon-sm" variant="ghost" aria-label="Ausgabe löschen" disabled={busy !== null}
                      onClick={() => confirm("Ausgabe löschen?") && run("d", () => api(`/expenses/${x.id}`, "DELETE"), "Gelöscht", ["/expenses", "/finance", "/overview"])}><Trash2 /></Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Panel>
  );
}

export default function FinancePage() {
  const [days, setDays] = useState(30);
  const { data, error, isLoading } = useApi<FinanceData>(`/finance?days=${days}`);
  const sim = data?.pnl.includes_simulated ?? false;
  const costs = data ? Object.entries(data.pnl.costs).filter(([, v]) => v > 0).map(([k, v]) => ({ label: COST_LABELS[k] ?? k, value: v })) : [];
  const losers = data?.products.filter((p) => p.unprofitable) ?? [];

  return (
    <>
      <PageHeader title="Finanzen" description="Echter Gewinn: Umsatz ohne Umsatzsteuer minus Einkauf, Versand, Gebühren, Erstattungen, Werbung und anteilige Fixkosten.">
        <div className="flex gap-1">
          {[7, 30, 90, 365].map((d) => (
            <button key={d} onClick={() => setDays(d)} aria-pressed={days === d} className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", days === d && "bg-accent text-foreground")}>
              {d === 365 ? "1 Jahr" : `${d} Tage`}
            </button>
          ))}
        </div>
        <AgentTaskButton agent="finance" task="margin_check" />
      </PageHeader>

      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && (
        <div className="space-y-4">
          {sim && <Notice tone="sim" title="Enthält simulierte Bestellungen">Schraffierte Werte stammen aus Testdaten. Im Live-Modus werden sie automatisch ausgeblendet.</Notice>}
          {data.budget.level !== "ok" && (
            <Notice tone={data.budget.level === "exceeded" ? "danger" : "signal"} title={data.budget.level === "exceeded" ? "Monatsbudget überschritten" : "Monatsbudget fast erreicht"}>
              {eur(data.budget.spent)} von {eur(data.budget.budget)} ausgegeben, Hochrechnung bis Monatsende {eur(data.budget.projected)}.
            </Notice>
          )}
          {losers.length > 0 && (
            <Notice tone="danger" title={`${losers.length} Produkt${losers.length > 1 ? "e" : ""} mit Verlust oder zu geringer Marge`}>
              {losers.map((p) => p.title).join(", ")}. Preis prüfen, Lieferanten vergleichen oder Produkt aus dem Shop nehmen.
            </Notice>
          )}

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Kpi label="Umsatz brutto" value={eur(data.pnl.revenue_gross)} hint={`${data.pnl.orders} Bestellungen`} sim={sim} />
            <Kpi label="Umsatz netto" value={eur(data.pnl.revenue_net)} hint={`ohne USt (${eur(data.pnl.vat)})`} sim={sim} />
            <Kpi label="Kosten gesamt" value={eur(data.pnl.total_costs)} sim={sim} />
            <Kpi label="Echter Gewinn" value={eur(data.pnl.profit)} tone={data.pnl.profit < 0 ? "danger" : "live"} hint={`Marge ${pct(data.pnl.margin_pct)}`} sim={sim} />
            <Kpi label="Erstattungsquote" value={pct(data.refund_rate)} hint={`erstattet ${eur(data.pnl.refunds_gross)}, Ø Bestellung ${eur(data.pnl.avg_order_value)}`} sim={sim} />
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Panel title="Umsatz und Gewinn pro Tag" sim={sim}><RevenueChart data={data.series} /></Panel>
            <div className="space-y-4">
              <Panel title="Monatsbudget"><BudgetMeter {...data.budget} /></Panel>
              <Panel title="Kostenaufstellung" description={`Zeitraum ${day(data.pnl.period.start)} bis ${day(data.pnl.period.end)}`} sim={sim}>
                {costs.length ? <BarList items={costs} /> : <Empty title="Keine Kosten im Zeitraum" />}
              </Panel>
            </div>
          </div>

          <Panel title="Gewinn- und Verlustrechnung" sim={sim}>
            <table className="w-full max-w-xl text-sm tabular-nums">
              <tbody>
                <tr><td className="py-1">Umsatz brutto</td><td className="text-right">{eur(data.pnl.revenue_gross)}</td></tr>
                <tr><td className="py-1 text-muted-foreground">− Umsatzsteuer</td><td className="text-right text-muted-foreground">{eur(-data.pnl.vat)}</td></tr>
                <tr className="border-t font-medium"><td className="py-1">Umsatz netto</td><td className="text-right">{eur(data.pnl.revenue_net)}</td></tr>
                {Object.entries(data.pnl.costs).filter(([, v]) => v !== 0).map(([k, v]) => (
                  <tr key={k}><td className="py-0.5 text-muted-foreground">− {COST_LABELS[k] ?? k}</td><td className="text-right text-muted-foreground">{eur(-v)}</td></tr>
                ))}
                <tr className="border-t font-semibold"><td className="py-1">Gewinn vor Ertragsteuern</td><td className={cn("text-right", data.pnl.profit < 0 ? "text-danger" : "text-live")}>{eur(data.pnl.profit)}</td></tr>
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted-foreground">Einkommen- und Gewerbesteuer sind nicht abgezogen. Für die Steuererklärung brauchst du eine Buchhaltung (z. B. EÜR); diese Übersicht ersetzt sie nicht.</p>
          </Panel>

          <Panel title="Rentabilität pro Produkt" description="Alle Kosten je Produkt, ohne Fixkosten und nicht zuordenbare Werbung.">
            {!data.products.length ? <Empty title="Noch keine Verkäufe" /> : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm tabular-nums">
                  <thead className="text-left text-xs text-muted-foreground"><tr><th className="pb-1 font-medium">Produkt</th><th className="font-medium">Stück</th><th className="font-medium">Umsatz netto</th><th className="font-medium">Kosten</th><th className="font-medium">Erstattungen</th><th className="font-medium">Gewinn</th><th className="font-medium">Marge</th></tr></thead>
                  <tbody>
                    {data.products.map((p) => (
                      <tr key={p.product_id} className={cn("border-t", p.unprofitable && "bg-danger/5")}>
                        <td className="py-2">{p.title} {p.unprofitable && <span className="text-xs text-danger">unrentabel</span>}</td>
                        <td>{p.units}</td>
                        <td>{eur(p.revenue_net)}</td>
                        <td>{eur(p.costs)}</td>
                        <td>{eur(p.refunds)}</td>
                        <td className={p.profit < 0 ? "text-danger" : undefined}>{eur(p.profit)}</td>
                        <td>{pct(p.margin_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Expenses />
          <Panel title="Preisrechner" description="Was bleibt pro Verkauf übrig? Nutzt deine Gebühren-, Steuer- und Retouren-Einstellungen."><UnitCalc /></Panel>
        </div>
      )}
    </>
  );
}
