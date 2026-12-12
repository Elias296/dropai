"use client";

import { useState } from "react";
import { Check, Loader2, Plus, RefreshCw, Search, Trash2, X } from "lucide-react";

import { Empty, Loading, LoadError, NeedsIntegration, Notice, PageHeader, Panel, Pill, ScoreBar, SimTag, StatusPill, useRunner } from "@/components/dropai";
import { runTask } from "@/components/task-runner";
import { UnitCalc } from "@/components/unit-calc";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { api, eur, useApi, when } from "@/lib/api";
import { PRODUCT_STATUS, type Integration, type Offer, type Product, type UnitEconomics } from "@/lib/types";
import { cn } from "@/lib/utils";

const CONFIDENCE: Record<string, string> = { high: "hoch", medium: "mittel", low: "niedrig", none: "keine" };
const COMPLIANCE_LABEL = { ok: "Unbedenklich", warning: "Pflichten beachten", blocked: "Ausgeschlossen" };
const FILTERS = [
  ["", "Alle"],
  ["candidate", "Kandidaten"],
  ["approved", "Freigegeben"],
  ["listed", "Im Shop"],
  ["blocked", "Gesperrt"],
  ["rejected", "Abgelehnt"],
] as const;

function SearchBar({ integrations }: { integrations?: Integration[] }) {
  const [keyword, setKeyword] = useState("");
  const [limit, setLimit] = useState("5");
  const [busy, setBusy] = useState(false);
  const supplierReady = integrations?.some((i) => ["cj", "aliexpress"].includes(i.key) && i.status === "configured");
  return (
    <Panel title="Produkte suchen" description="Sucht bei verbundenen Lieferanten, sammelt messbare Signale und bewertet jedes Produkt transparent.">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!keyword.trim()) return;
          setBusy(true);
          await runTask("research", "search", { keyword: keyword.trim(), limit: Number(limit) });
          setBusy(false);
        }}
      >
        <div className="grid min-w-60 flex-1 gap-1">
          <Label htmlFor="kw">Keyword</Label>
          <Input id="kw" placeholder="z. B. kabelorganizer, hundebürste, yogamatte" value={keyword} onChange={(e) => setKeyword(e.target.value)} />
        </div>
        <div className="grid w-24 gap-1">
          <Label htmlFor="lim">Anzahl</Label>
          <Input id="lim" type="number" min={1} max={20} value={limit} onChange={(e) => setLimit(e.target.value)} />
        </div>
        <Button type="submit" disabled={busy || !keyword.trim()}>
          {busy ? <Loader2 className="animate-spin" /> : <Search />} Suchen und bewerten
        </Button>
        <ManualProduct />
      </form>
      {integrations && !supplierReady && (
        <div className="mt-3">
          <NeedsIntegration name="Kein Lieferanten-Katalog (CJdropshipping oder AliExpress)">
            Ohne Zugang liefert die Suche im Simulationsmodus Testartikel. Echte Produkte kannst du auch manuell anlegen.
          </NeedsIntegration>
        </div>
      )}
    </Panel>
  );
}

function ManualProduct() {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Record<string, string>>({ title: "", keyword: "", category: "", source_url: "", image_url: "", purchase_price: "", shipping_cost: "", shipping_days_min: "", shipping_days_max: "", market_price: "", market_price_source: "", supplier_name: "", description: "" });
  const { busy, run } = useRunner();
  const fields: [string, string, string?][] = [
    ["title", "Produkttitel"], ["keyword", "Keyword"], ["category", "Kategorie"], ["supplier_name", "Lieferant"],
    ["source_url", "Link zum Angebot"], ["image_url", "Bild-URL"], ["purchase_price", "Einkaufspreis €", "number"],
    ["shipping_cost", "Versandkosten €", "number"], ["shipping_days_min", "Lieferzeit min. (Tage)", "number"],
    ["shipping_days_max", "Lieferzeit max. (Tage)", "number"], ["market_price", "Marktpreis €", "number"], ["market_price_source", "Quelle des Marktpreises"],
  ];
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button type="button" variant="outline"><Plus /> Manuell anlegen</Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Produkt manuell anlegen</DialogTitle>
          <DialogDescription>Für Lieferanten ohne API. Nur Zahlen eintragen, die du belegen kannst – leere Felder bleiben „keine Daten“.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map(([k, label, type]) => (
            <div key={k} className="grid gap-1">
              <Label htmlFor={`m-${k}`}>{label}</Label>
              <Input id={`m-${k}`} type={type ?? "text"} step="0.01" value={f[k]} onChange={(e) => setF((s) => ({ ...s, [k]: e.target.value }))} />
            </div>
          ))}
          <div className="grid gap-1 sm:col-span-2">
            <Label htmlFor="m-desc">Beschreibung des Lieferanten</Label>
            <Textarea id="m-desc" rows={3} value={f.description} onChange={(e) => setF((s) => ({ ...s, description: e.target.value }))} />
          </div>
        </div>
        <DialogFooter>
          <Button
            disabled={busy !== null || !f.title}
            onClick={async () => {
              const body: Record<string, unknown> = {};
              for (const [k, , type] of fields) if (f[k] !== "") body[k] = type === "number" ? Number(f[k]) : f[k];
              if (f.description) body.description = f.description;
              const r = await run("add", () => api("/products", "POST", body), "Produkt angelegt und bewertet", ["/products"]);
              if (r) setOpen(false);
            }}
          >
            Anlegen und bewerten
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ProductDetail({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data, error, isLoading } = useApi<{ product: Product; offers: Offer[]; unit_economics: UnitEconomics | null }>(id ? `/products/${id}` : null);
  const { busy, run } = useRunner();
  const [reason, setReason] = useState("");
  const p = data?.product;

  async function patch(body: Record<string, unknown>, msg: string) {
    return run("patch", () => api(`/products/${id}`, "PATCH", body), msg, ["/products"]);
  }

  return (
    <Sheet open={id != null} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-3xl">
        {isLoading && <Loading />}
        {error && <LoadError error={error} />}
        {p && (
          <>
            <SheetHeader>
              <SheetTitle className="pr-8">{p.title}</SheetTitle>
              <SheetDescription className="flex flex-wrap items-center gap-2">
                <StatusPill status={p.status} labels={PRODUCT_STATUS} />
                <SimTag show={p.is_simulated} />
                <span>{p.category || "ohne Kategorie"}</span>
                <span>Quelle: {p.source}</span>
                {p.source_url && <a className="underline" href={p.source_url} target="_blank" rel="noreferrer">Angebot öffnen</a>}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-5 px-4 pb-8">
              <div className="flex flex-wrap gap-2">
                <Button size="sm" disabled={busy !== null || p.status === "blocked" || p.status === "approved" || p.status === "listed"} onClick={() => patch({ status: "approved" }, "Produkt freigegeben – der Shop-Agent kann es jetzt anlegen")}>
                  <Check /> Für den Shop freigeben
                </Button>
                <Button size="sm" variant="outline" disabled={busy !== null || p.status === "rejected"} onClick={() => patch({ status: "rejected" }, "Produkt abgelehnt")}>
                  <X /> Ablehnen
                </Button>
                <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => run("rescore", () => api(`/products/${p.id}/rescore`, "POST"), "Signale aktualisiert, neu bewertet", ["/products"])}>
                  <RefreshCw /> Neu bewerten
                </Button>
                <Button size="sm" variant="ghost" className="text-danger" disabled={busy !== null} onClick={async () => { if (confirm("Produkt und zugehörige Angebote löschen?")) { await run("del", () => api(`/products/${p.id}`, "DELETE"), "Gelöscht", ["/products"]); onClose(); } }}>
                  <Trash2 /> Löschen
                </Button>
              </div>

              <section>
                <div className="flex items-baseline justify-between">
                  <h3 className="font-semibold">KI-Score</h3>
                  <ScoreBar score={p.score} coverage={p.score_coverage} />
                </div>
                <p className="mt-1 text-sm text-muted-foreground">{p.score_summary}</p>
                <table className="mt-3 w-full text-sm">
                  <thead className="text-left text-xs text-muted-foreground">
                    <tr><th className="py-1 pr-3 font-medium">Kriterium</th><th className="pr-3 text-right font-medium">Gewicht</th><th className="pr-3 text-right font-medium">Score</th><th className="font-medium">Messwert und Quelle</th></tr>
                  </thead>
                  <tbody>
                    {p.score_breakdown.map((c) => (
                      <tr key={c.key} className="border-t align-top">
                        <td className="py-2 pr-3 font-medium">{c.label}</td>
                        <td className="py-2 pr-3 text-right tabular-nums text-muted-foreground">{c.weight}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{c.score == null ? <span className="text-muted-foreground">–</span> : Math.round(c.score)}</td>
                        <td className="py-2 text-muted-foreground">
                          <span className="text-foreground">{c.value}</span>
                          {c.source && c.source !== "-" && c.source !== "none" && (
                            <span className="text-xs"> ({c.source}, Sicherheit {CONFIDENCE[c.confidence] ?? c.confidence})</span>
                          )}
                          <div className="text-xs">{c.rationale}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>

              <section className="space-y-2">
                <h3 className="font-semibold">Recht und Produktsicherheit</h3>
                {p.compliance.blocks.map((b) => (
                  <Notice key={b.rule} tone="danger" title={b.message}>Treffer: {b.matched.join(", ")}</Notice>
                ))}
                {p.compliance.warnings.map((w) => (
                  <Notice key={w.rule} tone="signal" title={w.message}>{w.matched.length ? `Treffer: ${w.matched.join(", ")}` : null}</Notice>
                ))}
                {p.compliance.status === "ok" && <Notice tone="live" title="Keine Auffälligkeiten in der automatischen Prüfung" />}
                <p className="text-xs text-muted-foreground">{p.compliance.disclaimer}</p>
                {p.compliance.override_reason && <p className="text-sm">Ausnahme begründet: {p.compliance.override_reason}</p>}
                {p.status === "blocked" && (
                  <div className="grid gap-2 rounded-lg border border-danger/40 p-3">
                    <Label htmlFor="override">Fehlalarm? Ausnahme begründen (wird protokolliert)</Label>
                    <Textarea id="override" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="z. B. „Fake“ bezieht sich auf Kunstpflanze, kein Markenprodukt" />
                    <Button size="sm" variant="outline" className="w-fit" disabled={reason.trim().length < 15 || busy !== null} onClick={() => patch({ override_reason: reason, status: "candidate" }, "Ausnahme gespeichert")}>
                      Ausnahme speichern
                    </Button>
                  </div>
                )}
              </section>

              <section>
                <h3 className="mb-2 font-semibold">Stückrechnung</h3>
                <UnitCalc key={p.id} initial={{ price: data.unit_economics?.sale_price_gross ?? p.target_price ?? p.market_price, purchase: p.purchase_price, shipping: p.shipping_cost }} />
              </section>

              <section>
                <h3 className="mb-2 font-semibold">Lieferanten-Angebote</h3>
                {data.offers.length ? (
                  <div className="overflow-x-auto">
                  <table className="w-full min-w-[520px] text-sm tabular-nums [&_td]:pr-3 [&_td]:whitespace-nowrap [&_th]:pr-3">
                    <thead className="text-left text-xs text-muted-foreground"><tr><th className="font-medium">Lieferant</th><th className="font-medium">Preis</th><th className="font-medium">Versand</th><th className="font-medium">Lieferzeit</th><th className="font-medium">Lager</th><th /></tr></thead>
                    <tbody>
                      {data.offers.map((o) => (
                        <tr key={o.id} className={cn("border-t", o.is_simulated && "sim-hatch")}>
                          <td className="py-1.5">{o.supplier} <span className="text-xs text-muted-foreground">ab {o.ship_from || "?"}</span></td>
                          <td>{eur(o.price)}</td>
                          <td>{eur(o.shipping_cost)}</td>
                          <td>{o.shipping_days_min ?? "?"}–{o.shipping_days_max ?? "?"} T.</td>
                          <td>{o.stock ?? "–"}</td>
                          <td>{o.active ? <Pill tone="live">aktiv</Pill> : <span className="text-xs text-muted-foreground">geprüft {when(o.last_checked)}</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  </div>
                ) : (
                  <Empty title="Keine Angebote erfasst" />
                )}
              </section>

              <section>
                <h3 className="mb-1 font-semibold">Rohsignale</h3>
                <pre className="max-h-64 overflow-auto rounded-md bg-panel p-3 text-xs">{JSON.stringify(p.signals, null, 2)}</pre>
              </section>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

export default function ProductsPage() {
  const { data, error, isLoading } = useApi<Product[]>("/products");
  const integrations = useApi<Integration[]>("/integrations");
  const [filter, setFilter] = useState<string>("");
  const [open, setOpen] = useState<number | null>(null);
  const [bulk, setBulk] = useState(false);

  const list = (data ?? []).filter((p) => !filter || p.status === filter).sort((a, b) => (b.score ?? -1) - (a.score ?? -1));

  return (
    <>
      <PageHeader
        title="Produktrecherche"
        description="Score 0–100 aus elf gewichteten Kriterien. Fehlen Daten, steht dort „keine Daten“ statt einer Schätzung; die Prozentzahl zeigt die Datenbasis."
      >
        <Button
          variant="outline"
          disabled={bulk}
          onClick={async () => { setBulk(true); await runTask("research", "rescore", {}); setBulk(false); }}
        >
          {bulk ? <Loader2 className="animate-spin" /> : <RefreshCw />} Alle neu bewerten
        </Button>
      </PageHeader>
      <SearchBar integrations={integrations.data} />

      <div className="mt-6 flex flex-wrap gap-1" role="tablist" aria-label="Status filtern">
        {FILTERS.map(([v, label]) => {
          const count = (data ?? []).filter((p) => !v || p.status === v).length;
          return (
            <button key={v} role="tab" aria-selected={filter === v} onClick={() => setFilter(v)}
              className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", filter === v && "bg-accent text-foreground")}>
              {label} <span className="tabular-nums text-xs">{count}</span>
            </button>
          );
        })}
      </div>

      <div className="mt-3 overflow-x-auto rounded-xl border bg-card">
        {isLoading ? <div className="p-4"><Loading /></div> : error ? <div className="p-4"><LoadError error={error} /></div> : !list.length ? (
          <div className="p-4"><Empty title="Keine Produkte in dieser Ansicht">Starte oben eine Suche oder lege ein Produkt manuell an.</Empty></div>
        ) : (
          <table className="w-full min-w-[860px] text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Produkt</th>
                <th className="px-2 font-medium">Score (Datenbasis)</th>
                <th className="px-2 font-medium">Prüfung</th>
                <th className="px-2 font-medium">Einkauf + Versand</th>
                <th className="px-2 font-medium">Lieferzeit</th>
                <th className="px-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.id} className={cn("cursor-pointer border-b last:border-0 hover:bg-accent/40", p.is_simulated && "sim-edge")} onClick={() => setOpen(p.id)}>
                  <td className="px-4 py-2.5">
                    <button className="text-left font-medium hover:underline" onClick={(e) => { e.stopPropagation(); setOpen(p.id); }}>{p.title}</button>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">{p.category} <SimTag show={p.is_simulated} /></div>
                  </td>
                  <td className="px-2"><ScoreBar score={p.score} coverage={p.score_coverage} /></td>
                  <td className="px-2"><StatusPill status={p.compliance?.status ?? "ok"} labels={COMPLIANCE_LABEL} /></td>
                  <td className="px-2 tabular-nums">{p.purchase_price == null ? "–" : eur((p.purchase_price ?? 0) + (p.shipping_cost ?? 0))}</td>
                  <td className="px-2 tabular-nums">{p.shipping_days_max ? `${p.shipping_days_min}–${p.shipping_days_max} T.` : "–"}</td>
                  <td className="px-2"><StatusPill status={p.status} labels={PRODUCT_STATUS} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <ProductDetail id={open} onClose={() => setOpen(null)} />
    </>
  );
}

