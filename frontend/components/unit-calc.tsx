"use client";

import { useEffect, useState } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, eur, pct } from "@/lib/api";
import type { UnitEconomics } from "@/lib/types";
import { cn } from "@/lib/utils";

const neg = (v: number) => (v ? -v : 0);

/** Live unit economics for one sale, using the fee/VAT settings stored in the backend. */
export function UnitCalc({ initial }: { initial?: { price?: number | null; purchase?: number | null; shipping?: number | null } }) {
  const [price, setPrice] = useState(String(initial?.price ?? 24.99));
  const [purchase, setPurchase] = useState(String(initial?.purchase ?? 6));
  const [shipping, setShipping] = useState(String(initial?.shipping ?? 3));
  const [ads, setAds] = useState("");
  const [country, setCountry] = useState("DE");
  const [r, setR] = useState<UnitEconomics | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        setErr("");
        setR(await api<UnitEconomics>("/calc/unit-economics", "POST", {
          price: Number(price), purchase: Number(purchase), shipping: Number(shipping), country,
          ad_cost: ads === "" ? null : Number(ads),
        }));
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e));
      }
    }, 250);
    return () => clearTimeout(t);
  }, [price, purchase, shipping, ads, country]);

  const rows: [string, number | undefined, boolean?][] = r
    ? [
        ["Verkaufspreis (brutto)", r.sale_price_gross],
        [`Umsatzsteuer (${r.vat_rate_pct} %)`, neg(r.vat)],
        ["Einkauf", neg(r.purchase)],
        ["Versand vom Lieferanten", neg(r.shipping)],
        ["Zahlungsgebühr", neg(r.payment_fee)],
        ["Plattformgebühr", neg(r.platform_fee)],
        ["Werbekosten je Bestellung", neg(r.ad_cost)],
        ["Erwarteter Retourenverlust", neg(r.expected_return_loss)],
        ["Gewinn je Verkauf", r.profit, true],
      ]
    : [];

  return (
    <div className="grid gap-4 md:grid-cols-[minmax(0,14rem)_1fr]">
      <div className="grid grid-cols-2 gap-2 md:grid-cols-1">
        {[
          ["Verkaufspreis €", price, setPrice],
          ["Einkaufspreis €", purchase, setPurchase],
          ["Versand Lieferant €", shipping, setShipping],
          ["Werbung je Bestellung €", ads, setAds],
        ].map(([label, v, set]) => (
          <div key={label as string} className="grid gap-1">
            <Label className="text-xs">{label as string}</Label>
            <Input type="number" step="0.01" value={v as string} placeholder={label === "Werbung je Bestellung €" ? "aus Einstellungen" : undefined} onChange={(e) => (set as (s: string) => void)(e.target.value)} />
          </div>
        ))}
        <div className="grid gap-1">
          <Label className="text-xs">Lieferland</Label>
          <select value={country} onChange={(e) => setCountry(e.target.value)} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
            {["DE", "AT", "CH", "FR", "NL", "IT", "ES", "BE", "PL"].map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
      </div>
      <div>
        {err && <p className="text-sm text-danger">{err}</p>}
        {r && (
          <>
            <table className="w-full text-sm tabular-nums">
              <tbody>
                {rows.map(([label, v, total]) => (
                  <tr key={label} className={cn(total && "border-t font-semibold")}>
                    <td className="py-1 text-muted-foreground">{label}</td>
                    <td className={cn("py-1 text-right", total && (r.profit < 0 ? "text-danger" : "text-live"))}>{eur(v)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted-foreground">
              Marge {pct(r.margin_pct)} vom Nettoumsatz. Bis {eur(r.max_ad_cost_breakeven)} Werbekosten je Bestellung bleibt der Verkauf ohne Verlust.
              Fixkosten (Hosting, Tools) sind hier nicht enthalten.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
