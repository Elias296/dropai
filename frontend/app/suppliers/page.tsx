"use client";

import { useState } from "react";
import { Plus } from "lucide-react";

import { Empty, Loading, LoadError, PageHeader, Panel, Pill, SimTag, useRunner } from "@/components/dropai";
import { AgentTaskButton } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, eur, num, useApi, when } from "@/lib/api";
import type { Offer, Product } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Supplier { id: number; name: string; platform: string; country: string; rating: number | null; is_simulated: boolean; offers: number; active_offers: number }

function AddOffer() {
  const products = useApi<Product[]>("/products");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Record<string, string>>({ product_id: "", supplier_name: "", country: "", title: "", price: "", shipping_cost: "", shipping_days_min: "", shipping_days_max: "", stock: "", url: "" });
  const { busy, run } = useRunner();
  const num_ = new Set(["product_id", "price", "shipping_cost", "shipping_days_min", "shipping_days_max", "stock"]);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="outline"><Plus /> Angebot erfassen</Button></DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Lieferanten-Angebot erfassen</DialogTitle>
          <DialogDescription>Für Lieferanten ohne API, z. B. ein Angebot aus einem Großhandels-Portal. Neue Angebote sind zunächst inaktiv.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="grid gap-1 sm:col-span-2">
            <Label htmlFor="o-p">Produkt</Label>
            <select id="o-p" value={f.product_id} onChange={(e) => setF((s) => ({ ...s, product_id: e.target.value }))} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
              <option value="">Bitte wählen</option>
              {products.data?.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
            </select>
          </div>
          {[["supplier_name", "Lieferant"], ["country", "Versand ab (Land)"], ["title", "Titel beim Lieferanten"], ["url", "Link"], ["price", "Stückpreis €"], ["shipping_cost", "Versand €"], ["shipping_days_min", "Lieferzeit min. (Tage)"], ["shipping_days_max", "Lieferzeit max. (Tage)"], ["stock", "Lagerbestand"]].map(([k, l]) => (
            <div key={k} className="grid gap-1">
              <Label htmlFor={`o-${k}`}>{l}</Label>
              <Input id={`o-${k}`} type={num_.has(k) ? "number" : "text"} step="0.01" value={f[k]} onChange={(e) => setF((s) => ({ ...s, [k]: e.target.value }))} />
            </div>
          ))}
        </div>
        <DialogFooter>
          <Button disabled={!f.product_id || !f.supplier_name || !f.price || busy !== null} onClick={async () => {
            const body = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "").map(([k, v]) => [k, num_.has(k) ? Number(v) : v]));
            if (await run("add", () => api("/offers", "POST", body), "Angebot gespeichert", ["/suppliers", "/products"])) setOpen(false);
          }}>Speichern</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function SuppliersPage() {
  const { data, error, isLoading } = useApi<{ suppliers: Supplier[]; offers: Offer[] }>("/suppliers");
  const { busy, run } = useRunner();

  const byProduct = new Map<number, Offer[]>();
  for (const o of data?.offers ?? []) byProduct.set(o.product_id, [...(byProduct.get(o.product_id) ?? []), o]);

  return (
    <>
      <PageHeader title="Lieferanten" description="Angebote je Produkt im Vergleich: Einstandspreis (Ware + Versand), Lieferzeit und Lager. Ein Lieferantenwechsel braucht immer deine Freigabe.">
        <AgentTaskButton agent="supplier" task="monitor" />
        <AddOffer />
      </PageHeader>
      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2.2fr)]">
          <Panel title="Lieferanten">
            {!data.suppliers.length ? <Empty title="Noch keine Lieferanten">Sie entstehen automatisch beim Import oder wenn du ein Angebot erfasst.</Empty> : (
              <ul className="divide-y">
                {data.suppliers.map((s) => (
                  <li key={s.id} className={cn("py-2.5", s.is_simulated && "sim-edge pl-3")}>
                    <div className="flex items-center gap-2"><span className="font-medium">{s.name}</span><SimTag show={s.is_simulated} /></div>
                    <div className="text-xs text-muted-foreground">
                      {s.platform} · {s.country || "Land unbekannt"} · {s.rating != null ? `Bewertung ${num(s.rating, 1)}` : "ohne Bewertung"} · {s.active_offers}/{s.offers} Angebote aktiv
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <div className="space-y-4">
            {!byProduct.size && <Empty title="Keine Angebote" />}
            {[...byProduct.entries()].map(([pid, offers]) => {
              const ranked = [...offers].sort((a, b) => (a.price ?? 1e9) + (a.shipping_cost ?? 0) - ((b.price ?? 1e9) + (b.shipping_cost ?? 0)));
              const best = ranked[0];
              return (
                <Panel key={pid} title={offers[0].product_title ?? offers[0].title}
                  actions={<AgentTaskButton agent="supplier" task="compare" initial={{ product_id: String(pid) }} label="Vergleichen" />}>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[640px] text-sm tabular-nums">
                      <thead className="text-left text-xs text-muted-foreground">
                        <tr><th className="pb-1 font-medium">Lieferant</th><th className="font-medium">Ware</th><th className="font-medium">Versand</th><th className="font-medium">Einstand</th><th className="font-medium">Lieferzeit</th><th className="font-medium">Lager</th><th className="font-medium">Geprüft</th><th /></tr>
                      </thead>
                      <tbody>
                        {ranked.map((o) => (
                          <tr key={o.id} className={cn("border-t", o.is_simulated && "sim-hatch")}>
                            <td className="py-2">{o.supplier} <span className="text-xs text-muted-foreground">{o.ship_from}</span></td>
                            <td>{eur(o.price)}</td>
                            <td>{eur(o.shipping_cost)}</td>
                            <td className={cn("font-medium", o === best && "text-live")}>{eur((o.price ?? 0) + (o.shipping_cost ?? 0))}</td>
                            <td>{o.shipping_days_min ?? "?"}–{o.shipping_days_max ?? "?"} T.</td>
                            <td className={cn(o.stock != null && o.stock < 20 && "text-signal")}>{o.stock ?? "–"}</td>
                            <td className="text-xs text-muted-foreground">{when(o.last_checked)}</td>
                            <td className="text-right">
                              {o.active ? <Pill tone="live">aktiv</Pill> : (
                                <Button size="xs" variant="outline" disabled={busy !== null}
                                  onClick={() => run(`o${o.id}`, () => api(`/offers/${o.id}/activate`, "POST"), "Wechsel zur Freigabe vorgelegt", ["/"])}>
                                  Wechsel anfragen
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
}
