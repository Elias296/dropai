"use client";

import { useState } from "react";
import { PackageCheck, Send, Undo2 } from "lucide-react";

import { ActionQueue, Empty, Loading, LoadError, Notice, PageHeader, Panel, Pill, SimTag, StatusPill, useRunner } from "@/components/dropai";
import { AgentTaskButton } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { api, eur, useApi, when } from "@/lib/api";
import { ORDER_STATUS, PAYMENT_STATUS, RETURN_STATUS, type Action, type Customer, type Order } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Issue { id: number; kind: string; severity: string; entity_type: string; entity_id: number | null; title: string; description: string; suggestion: string; status: string; created_at: string }
interface ReturnReq { id: number; order_id: number; order_number: string; reason: string; status: string; refund_amount: number; return_shipping_cost: number; is_simulated: boolean; created_at: string }
interface OrderItem { id: number; title: string; quantity: number; unit_price: number; unit_cost: number }

const CHANNEL: Record<string, string> = { own: "Eigener Shop", shopify: "Shopify", woocommerce: "WooCommerce", manual: "Manuell" };

function OrderDetail({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data, error, isLoading } = useApi<{ order: Order; items: OrderItem[]; actions: Action[]; returns: ReturnReq[]; customer: Customer | null; issues: Issue[] }>(id ? `/orders/${id}` : null);
  const { busy, run } = useRunner();
  const [tracking, setTracking] = useState("");
  const [carrier, setCarrier] = useState("");
  const [refund, setRefund] = useState("");
  const [reason, setReason] = useState("");
  const o = data?.order;
  const keys = ["/orders", "/overview", "/actions", "/returns", "/issues"];

  const net = o ? o.total / (1 + o.vat_rate / 100) : 0;
  const profit = o ? net - o.supplier_cost - o.supplier_shipping_cost - o.payment_fee - o.platform_fee - o.refunded_amount / (1 + o.vat_rate / 100) : 0;

  return (
    <Sheet open={id != null} onOpenChange={(v) => !v && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        {isLoading && <Loading />}
        {error && <LoadError error={error} />}
        {o && data && (
          <>
            <SheetHeader>
              <SheetTitle>Bestellung {o.number}</SheetTitle>
              <SheetDescription className="flex flex-wrap items-center gap-2">
                <StatusPill status={o.status} labels={ORDER_STATUS} />
                <StatusPill status={o.payment_status} labels={PAYMENT_STATUS} />
                <SimTag show={o.is_simulated} />
                {CHANNEL[o.channel] ?? o.channel}, {new Date(o.created_at).toLocaleString("de-DE")}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-5 px-4 pb-8 text-sm">
              {data.issues.map((i) => <Notice key={i.id} title={i.title}>{i.description} {i.suggestion && <>Vorschlag: {i.suggestion}</>}</Notice>)}

              <section className="grid gap-4 sm:grid-cols-2">
                <div>
                  <h3 className="mb-1 font-semibold">Kund:in</h3>
                  <p>{data.customer?.name}<br />{data.customer?.email}</p>
                  <p className="mt-1 text-muted-foreground">{[o.shipping_address.line1, o.shipping_address.line2, `${o.shipping_address.zip ?? ""} ${o.shipping_address.city ?? ""}`, o.country].filter(Boolean).join(", ")}</p>
                </div>
                <div>
                  <h3 className="mb-1 font-semibold">Versand</h3>
                  <p>Lieferant: {o.supplier_order_id || "noch nicht bestellt"}</p>
                  <p>Sendung: {o.tracking_number ? `${o.tracking_number}${o.carrier ? ` (${o.carrier})` : ""}` : "–"}</p>
                  {o.tracking_status && <p className="text-muted-foreground">{o.tracking_status}</p>}
                  {o.delivery_days_max && <p className="text-muted-foreground">Zugesagte Spanne: {o.delivery_days_min}–{o.delivery_days_max} Werktage</p>}
                  <p className="text-muted-foreground">Bestätigung {o.confirmation_sent ? "verschickt" : "noch nicht verschickt"}</p>
                </div>
              </section>

              <section>
                <h3 className="mb-1 font-semibold">Positionen und Ergebnis</h3>
                <table className="w-full tabular-nums">
                  <tbody>
                    {data.items.map((i) => (
                      <tr key={i.id} className="border-t"><td className="py-1">{i.quantity} × {i.title}</td><td className="text-right">{eur(i.unit_price * i.quantity)}</td></tr>
                    ))}
                    <tr className="border-t"><td className="py-1 text-muted-foreground">Versand berechnet</td><td className="text-right">{eur(o.shipping_charged)}</td></tr>
                    <tr className="border-t font-medium"><td className="py-1">Gesamt (brutto)</td><td className="text-right">{eur(o.total)}</td></tr>
                    <tr><td className="py-0.5 text-muted-foreground">Umsatzsteuer {o.vat_rate} %</td><td className="text-right text-muted-foreground">−{eur(o.total - net)}</td></tr>
                    <tr><td className="py-0.5 text-muted-foreground">Einkauf + Lieferantenversand</td><td className="text-right text-muted-foreground">−{eur(o.supplier_cost + o.supplier_shipping_cost)}</td></tr>
                    <tr><td className="py-0.5 text-muted-foreground">Zahlungs- und Plattformgebühren</td><td className="text-right text-muted-foreground">−{eur(o.payment_fee + o.platform_fee)}</td></tr>
                    {o.refunded_amount > 0 && <tr><td className="py-0.5 text-muted-foreground">Erstattet (netto)</td><td className="text-right text-muted-foreground">−{eur(o.refunded_amount / (1 + o.vat_rate / 100))}</td></tr>}
                    <tr className="border-t font-semibold"><td className="py-1">Deckungsbeitrag</td><td className={cn("text-right", profit < 0 ? "text-danger" : "text-live")}>{eur(profit)}</td></tr>
                  </tbody>
                </table>
                <p className="mt-1 text-xs text-muted-foreground">Ohne Werbe- und Fixkosten; die stehen unter Finanzen.</p>
              </section>

              <section className="grid gap-3">
                <h3 className="font-semibold">Aktionen</h3>
                <div className="flex flex-wrap gap-2">
                  {o.status === "new" && (
                    <Button size="sm" disabled={busy !== null} onClick={() => run("fw", () => api(`/orders/${o.id}/forward`, "POST"), "Lieferantenbestellung zur Freigabe vorgelegt", keys)}>
                      <Send /> Beim Lieferanten bestellen (Freigabe)
                    </Button>
                  )}
                  {o.status === "shipped" && (
                    <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => run("dl", () => api(`/orders/${o.id}/update`, "POST", { status: "delivered" }), "Als zugestellt markiert", keys)}>
                      <PackageCheck /> Als zugestellt markieren
                    </Button>
                  )}
                  {o.payment_status === "pending" && (
                    <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => run("pd", () => api(`/orders/${o.id}/update`, "POST", { payment_status: "paid" }), "Als bezahlt markiert", keys)}>
                      Zahlungseingang bestätigen
                    </Button>
                  )}
                  {o.status === "new" && (
                    <Button size="sm" variant="ghost" disabled={busy !== null} onClick={() => confirm("Bestellung stornieren? Eine bereits erfolgte Zahlung musst du separat erstatten.") && run("cx", () => api(`/orders/${o.id}/update`, "POST", { status: "cancelled" }), "Storniert", keys)}>
                      Stornieren
                    </Button>
                  )}
                </div>
                <div className="flex flex-wrap items-end gap-2">
                  <div className="grid gap-1"><Label htmlFor="trk">Sendungsnummer</Label><Input id="trk" value={tracking} onChange={(e) => setTracking(e.target.value)} className="w-48" /></div>
                  <div className="grid gap-1"><Label htmlFor="car">Versanddienst</Label><Input id="car" value={carrier} onChange={(e) => setCarrier(e.target.value)} className="w-36" placeholder="z. B. DHL" /></div>
                  <Button size="sm" variant="outline" disabled={!tracking || busy !== null} onClick={() => run("tr", () => api(`/orders/${o.id}/update`, "POST", { tracking_number: tracking, carrier }), "Sendungsnummer gespeichert", keys)}>Speichern</Button>
                </div>
                <div className="flex flex-wrap items-end gap-2">
                  <div className="grid gap-1"><Label htmlFor="ref">Erstattung €</Label><Input id="ref" type="number" step="0.01" value={refund} onChange={(e) => setRefund(e.target.value)} placeholder={String((o.total - o.refunded_amount).toFixed(2))} className="w-32" /></div>
                  <Button size="sm" variant="outline" disabled={busy !== null || o.refunded_amount >= o.total} onClick={() => run("rf", () => api(`/orders/${o.id}/refund`, "POST", { amount: refund ? Number(refund) : null }), "Erstattung zur Freigabe vorgelegt", keys)}>
                    <Undo2 /> Erstattung anfragen
                  </Button>
                </div>
                <div className="flex flex-wrap items-end gap-2">
                  <div className="grid flex-1 gap-1"><Label htmlFor="rsn">Retoure anlegen: Grund</Label><Input id="rsn" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
                  <Button size="sm" variant="outline" disabled={!reason || busy !== null} onClick={() => run("rt", () => api("/returns", "POST", { order_id: o.id, reason }), "Retoure angelegt", keys)}>Anlegen</Button>
                </div>
              </section>

              {data.actions.length > 0 && (
                <section>
                  <h3 className="mb-1 font-semibold">Freigaben zu dieser Bestellung</h3>
                  <ActionQueue actions={data.actions} compact />
                </section>
              )}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

function Returns() {
  const { data } = useApi<ReturnReq[]>("/returns");
  const { busy, run } = useRunner();
  if (!data?.length) return <Empty title="Keine Retouren" />;
  return (
    <ul className="divide-y">
      {data.map((r) => (
        <li key={r.id} className={cn("flex flex-wrap items-center gap-2 py-2.5 text-sm", r.is_simulated && "sim-edge pl-3")}>
          <span className="font-medium">{r.order_number}</span>
          <StatusPill status={r.status} labels={RETURN_STATUS} />
          <span className="ml-auto text-xs text-muted-foreground">{when(r.created_at)}</span>
          <span className="w-full text-muted-foreground">{r.reason}</span>
          {r.status === "requested" && <Button size="xs" variant="outline" disabled={busy !== null} onClick={() => run("a", () => api(`/returns/${r.id}`, "PATCH", { status: "approved" }), "Retoure genehmigt", ["/returns"])}>Genehmigen</Button>}
          {r.status === "approved" && <Button size="xs" variant="outline" disabled={busy !== null} onClick={() => run("r", () => api(`/returns/${r.id}`, "PATCH", { status: "received", request_refund: true }), "Wareneingang gebucht, Erstattung zur Freigabe vorgelegt", ["/"])}>Ware erhalten</Button>}
        </li>
      ))}
    </ul>
  );
}

function Issues() {
  const { data } = useApi<Issue[]>("/issues");
  const { busy, run } = useRunner();
  if (!data?.length) return <Empty title="Keine offenen Probleme">Der Lieferanten-Agent prüft regelmäßig auf fehlende Weiterleitungen, fehlendes Tracking und Lieferverzug.</Empty>;
  return (
    <ul className="divide-y">
      {data.map((i) => (
        <li key={i.id} className="py-2.5 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone={i.severity === "critical" ? "danger" : "signal"}>{i.severity === "critical" ? "kritisch" : "Hinweis"}</Pill>
            <span className="font-medium">{i.title}</span>
            <span className="ml-auto flex gap-1">
              <Button size="xs" variant="ghost" disabled={busy !== null} onClick={() => run("r", () => api(`/issues/${i.id}`, "PATCH", { status: "resolved" }), "Als erledigt markiert", ["/issues", "/overview"])}>Erledigt</Button>
              <Button size="xs" variant="ghost" disabled={busy !== null} onClick={() => run("i", () => api(`/issues/${i.id}`, "PATCH", { status: "ignored" }), "Ignoriert", ["/issues", "/overview"])}>Ignorieren</Button>
            </span>
          </div>
          <p className="text-muted-foreground">{i.description}</p>
          {i.suggestion && <p className="text-xs">Vorschlag: {i.suggestion}</p>}
        </li>
      ))}
    </ul>
  );
}

export default function OrdersPage() {
  const [status, setStatus] = useState("");
  const { data, error, isLoading } = useApi<Order[]>(`/orders${status ? `?status=${status}` : ""}`, { refreshInterval: 20000 });
  const [open, setOpen] = useState<number | null>(null);

  return (
    <>
      <PageHeader title="Bestellungen" description="Eingang aus eigenem Shop, Shopify und WooCommerce. Lieferantenbestellungen und Erstattungen gehen erst nach deiner Freigabe raus.">
        <AgentTaskButton agent="supplier" task="check_orders" />
        <AgentTaskButton agent="supplier" task="forward_paid" />
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div>
          <div className="mb-3 flex flex-wrap gap-1">
            {[["", "Alle"], ...Object.entries(ORDER_STATUS)].map(([k, l]) => (
              <button key={k} onClick={() => setStatus(k)} aria-pressed={status === k} className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", status === k && "bg-accent text-foreground")}>{l}</button>
            ))}
          </div>
          <div className="overflow-x-auto rounded-xl border bg-card">
            {isLoading ? <div className="p-4"><Loading /></div> : error ? <div className="p-4"><LoadError error={error} /></div> : !data?.length ? (
              <div className="p-4"><Empty title="Keine Bestellungen">Bestellungen erscheinen hier, sobald jemand im Shop kauft oder ein Webhook von Shopify/WooCommerce ankommt.</Empty></div>
            ) : (
              <table className="w-full min-w-[720px] text-sm tabular-nums">
                <thead className="border-b text-left text-xs text-muted-foreground">
                  <tr><th className="px-4 py-2.5 font-medium">Nummer</th><th className="font-medium">Kund:in</th><th className="font-medium">Betrag</th><th className="font-medium">Zahlung</th><th className="font-medium">Status</th><th className="font-medium">Eingang</th></tr>
                </thead>
                <tbody>
                  {data.map((o) => (
                    <tr key={o.id} onClick={() => setOpen(o.id)} className={cn("cursor-pointer border-b last:border-0 hover:bg-accent/40", o.is_simulated && "sim-edge")}>
                      <td className="px-4 py-2.5"><button className="font-medium hover:underline" onClick={(e) => { e.stopPropagation(); setOpen(o.id); }}>{o.number}</button></td>
                      <td>{o.customer_name}<div className="text-xs text-muted-foreground">{o.country}{o.utm?.utm_source ? `, über ${o.utm.utm_source}` : ""}</div></td>
                      <td>{eur(o.total)}</td>
                      <td><StatusPill status={o.payment_status} labels={PAYMENT_STATUS} /></td>
                      <td><StatusPill status={o.status} labels={ORDER_STATUS} /></td>
                      <td className="pr-4 text-xs whitespace-nowrap text-muted-foreground">{when(o.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
        <div className="space-y-4">
          <Panel title="Probleme"><Issues /></Panel>
          <Panel title="Retouren"><Returns /></Panel>
        </div>
      </div>
      <OrderDetail id={open} onClose={() => setOpen(null)} />
    </>
  );
}
