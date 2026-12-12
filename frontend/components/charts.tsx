"use client";

import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { eur, num } from "@/lib/api";
import type { SeriesPoint } from "@/lib/types";
import { cn } from "@/lib/utils";

// macOS system blue + a slightly deepened system green, validated on the black glass surface #0d0d0e
// (dataviz validator: lightness band, chroma, CVD ΔE 30.6 protan / 6.9 tritan, contrast ≥ 3:1).
// The tritan pair sits in the 6–8 band, so the series also differ by mark (bars vs line) and carry a legend.
export const SERIES = { revenue: "#0a84ff", profit: "#2db84f" };
const AXIS = "#98989f";
const GRID = "rgba(255,255,255,0.07)";

function shortDay(d: string) {
  const [, m, dd] = d.split("-");
  return `${dd}.${m}.`;
}

type TipProps = { active?: boolean; label?: string; payload?: { payload: SeriesPoint }[] };

function RevenueTip({ active, payload, label }: TipProps) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="glass-thick rounded-xl border px-3 py-2 text-xs">
      <div className="mb-1 font-medium">{label ? new Date(label).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit" }) : ""}</div>
      <div className="flex items-center gap-2"><span className="size-2 rounded-sm" style={{ background: SERIES.revenue }} />Umsatz <span className="ml-auto pl-4 tabular-nums">{eur(p.revenue)}</span></div>
      <div className="flex items-center gap-2"><span className="h-0.5 w-2" style={{ background: SERIES.profit }} />Gewinn <span className="ml-auto pl-4 tabular-nums">{eur(p.profit)}</span></div>
      <div className="mt-1 text-muted-foreground">{p.orders} Bestellung{p.orders === 1 ? "" : "en"}</div>
    </div>
  );
}

/** Daily revenue (bars) and profit (line) on one shared € axis. */
export function RevenueChart({ data }: { data: SeriesPoint[] }) {
  const total = data.reduce((s, d) => s + d.revenue, 0);
  return (
    <figure>
      <figcaption className="mb-2 flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: SERIES.revenue }} />Umsatz brutto je Tag</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-3" style={{ background: SERIES.profit }} />Gewinn je Tag (nach allen variablen Kosten)</span>
      </figcaption>
      <div className="h-64" role="img" aria-label={`Umsatz und Gewinn der letzten ${data.length} Tage, Umsatz gesamt ${eur(total)}`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
            <CartesianGrid vertical={false} stroke={GRID} strokeDasharray="0" />
            <XAxis dataKey="date" tickFormatter={shortDay} tick={{ fill: AXIS, fontSize: 11 }} axisLine={false} tickLine={false} minTickGap={24} />
            <YAxis tickFormatter={(v: number) => `${num(v)} €`} tick={{ fill: AXIS, fontSize: 11 }} axisLine={false} tickLine={false} width={56} />
            <Tooltip content={<RevenueTip />} cursor={{ fill: "rgba(255,255,255,0.06)" }} />
            <Bar dataKey="revenue" fill={SERIES.revenue} radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
            <Line dataKey="profit" stroke={SERIES.profit} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#000", strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-xs text-muted-foreground">
        <summary className="cursor-pointer">Als Tabelle anzeigen</summary>
        <table className="mt-2 w-full max-w-md tabular-nums">
          <thead><tr className="text-left"><th className="font-medium">Tag</th><th className="text-right font-medium">Umsatz</th><th className="text-right font-medium">Gewinn</th><th className="text-right font-medium">Bestellungen</th></tr></thead>
          <tbody>{data.map((d) => <tr key={d.date}><td>{shortDay(d.date)}</td><td className="text-right">{eur(d.revenue)}</td><td className="text-right">{eur(d.profit)}</td><td className="text-right">{d.orders}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}

/** Sorted horizontal bars for one measure (e.g. cost buckets). Values are written as text. */
export function BarList({ items, format = eur }: { items: { label: string; value: number; hint?: string }[]; format?: (v: number) => string }) {
  const max = Math.max(...items.map((i) => Math.abs(i.value)), 1);
  return (
    <ul className="space-y-2">
      {items.map((i) => (
        <li key={i.label} className="grid grid-cols-[minmax(8rem,12rem)_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate text-muted-foreground" title={i.hint ?? i.label}>{i.label}</span>
          <span className="h-2 rounded-r-full bg-white/[0.07]">
            <span className="block h-full rounded-r-full" style={{ width: `${(Math.abs(i.value) / max) * 100}%`, background: SERIES.revenue }} />
          </span>
          <span className="text-right tabular-nums">{format(i.value)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Budget meter: spent and projected month-end spend against the monthly budget. Status is text + colour. */
export function BudgetMeter({ budget, spent, projected, level }: { budget: number; spent: number; projected: number; level: string }) {
  const scale = Math.max(budget, projected, spent, 1);
  const tone = level === "exceeded" ? "bg-danger" : level === "warning" ? "bg-signal" : "bg-live";
  const label = level === "exceeded" ? "Budget überschritten" : level === "warning" ? "Budget fast erreicht" : "Im Budget";
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className={cn("font-medium", level === "exceeded" ? "text-danger" : level === "warning" ? "text-signal" : "text-live")}>{label}</span>
        <span className="tabular-nums text-muted-foreground">{eur(spent)} von {eur(budget)}</span>
      </div>
      <div className="relative mt-2 h-2.5 rounded-full bg-white/10" role="meter" aria-valuemin={0} aria-valuemax={budget} aria-valuenow={spent} aria-label="Ausgaben im Monat">
        <div className="absolute inset-y-0 left-0 rounded-full border border-dashed border-muted-foreground/60" style={{ width: `${(projected / scale) * 100}%` }} />
        <div className={cn("absolute inset-y-0 left-0 rounded-full", tone)} style={{ width: `${(spent / scale) * 100}%` }} />
        <div className="absolute -top-1 -bottom-1 w-0.5 bg-foreground/70" style={{ left: `${(budget / scale) * 100}%` }} title="Monatsbudget" />
      </div>
      <p className="mt-1.5 text-xs text-muted-foreground">Hochrechnung bis Monatsende: {eur(projected)} (gestrichelt)</p>
    </div>
  );
}
