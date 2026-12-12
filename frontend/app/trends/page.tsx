"use client";

import Link from "next/link";
import { useState } from "react";
import { Loader2, RefreshCw, Search } from "lucide-react";

import { SERIES } from "@/components/charts";
import { Empty, Loading, LoadError, Notice, PageHeader, Panel, Pill, SimTag } from "@/components/dropai";
import { runTask } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { num, useApi, when } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Trend {
  id: number;
  keyword: string;
  geo: string;
  traffic: string;
  commerce_relevant: boolean;
  news: { title: string; url: string; source: string }[];
  fetched_at: string;
}
interface Monthly { month: string; views: number }
interface Rising {
  id: number;
  title: string;
  score: number | null;
  trend_pct: number | null;
  yoy_pct: number | null;
  google_trend: { keyword: string; geo: string; traffic: string } | null;
  monthly: Monthly[];
  article: string | null;
  article_url: string | null;
  is_simulated: boolean;
}
interface Interest { article: string; avg_last3: number; trend_pct: number | null; yoy_pct: number | null; monthly: Monthly[] }

const GEOS = ["DE", "AT", "CH", "GB", "US"];

function monthLabel(m: string) {
  return new Date(Number(m.slice(0, 4)), Number(m.slice(4, 6)) - 1).toLocaleDateString("de-DE", { month: "short", year: "2-digit" });
}

/** Small monthly bar strip with hover values; last three months are the "current" window. */
function MonthlyBars({ data, height = 48 }: { data: Monthly[]; height?: number }) {
  const max = Math.max(...data.map((d) => d.views), 1);
  return (
    <div className="flex items-end gap-0.5" style={{ height }} role="img" aria-label={`Monatliche Wikipedia-Aufrufe, zuletzt ${num(data.at(-1)?.views)}`}>
      {data.map((d, i) => (
        <div key={d.month} className="group relative flex-1">
          <div
            className="rounded-t-[3px]"
            style={{ height: `${Math.max((d.views / max) * height, 2)}px`, background: SERIES.revenue, opacity: i >= data.length - 3 ? 1 : 0.45 }}
          />
          <span className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 rounded border bg-popover px-1.5 py-0.5 text-xs whitespace-nowrap group-hover:block">
            {monthLabel(d.month)}: {num(d.views)}
          </span>
        </div>
      ))}
    </div>
  );
}

function Change({ v, label }: { v: number | null; label: string }) {
  if (v == null) return <span className="text-xs text-muted-foreground">{label}: –</span>;
  return (
    <span className={cn("text-xs tabular-nums", v > 0 ? "text-live" : v < 0 ? "text-danger" : "text-muted-foreground")}>
      {label} {v > 0 ? "+" : ""}{num(v)} %
    </span>
  );
}

function InterestTool() {
  const [kw, setKw] = useState("");
  const [lang, setLang] = useState("de");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<{ summary: string; data: Interest | null } | null>(null);
  return (
    <Panel title="Interesse an einem Begriff" description="15 Monate Wikipedia-Seitenaufrufe als frei verfügbarer Nachfrage-Indikator. Kein Ersatz für Verkaufszahlen.">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          const run = await runTask("trend", "interest", { keyword: kw, lang });
          setBusy(false);
          if (run) setRes(run.output as { summary: string; data: Interest | null });
        }}
      >
        <div className="grid min-w-48 flex-1 gap-1">
          <Label htmlFor="ikw">Begriff</Label>
          <Input id="ikw" value={kw} onChange={(e) => setKw(e.target.value)} placeholder="z. B. Luftbefeuchter" />
        </div>
        <div className="grid gap-1">
          <Label htmlFor="ilang">Wikipedia</Label>
          <select id="ilang" value={lang} onChange={(e) => setLang(e.target.value)} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
            <option value="de">Deutsch</option>
            <option value="en">Englisch</option>
          </select>
        </div>
        <Button type="submit" variant="outline" disabled={busy || !kw.trim()}>{busy ? <Loader2 className="animate-spin" /> : <Search />} Prüfen</Button>
      </form>
      {res && (
        <div className="mt-4">
          <p className="text-sm">{res.summary}</p>
          {res.data && (
            <div className="mt-3 max-w-xl">
              <MonthlyBars data={res.data.monthly} height={72} />
              <div className="mt-1 flex justify-between text-xs text-muted-foreground">
                <span>{monthLabel(res.data.monthly[0].month)}</span>
                <span>{monthLabel(res.data.monthly.at(-1)!.month)}</span>
              </div>
              <div className="mt-2 flex gap-4"><Change v={res.data.trend_pct} label="Letzte 3 vs. 3 Monate davor" /><Change v={res.data.yoy_pct} label="Gegenüber Vorjahr" /></div>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}

export default function TrendsPage() {
  const [geo, setGeo] = useState("DE");
  const [onlyRelevant, setOnlyRelevant] = useState(false);
  const [busy, setBusy] = useState(false);
  const { data, error, isLoading } = useApi<{ trends: Trend[]; rising_products: Rising[] }>(`/trends?geo=${geo}${onlyRelevant ? "&relevant=true" : ""}`);

  return (
    <>
      <PageHeader
        title="Trend-Produkte"
        description="Tagesaktuelle Google-Suchtrends je Land und Produkte, deren Interesse messbar steigt. TikTok- und Amazon-Daten sind ohne offiziellen Zugang nicht verfügbar."
      >
        <Button variant="outline" disabled={busy} onClick={async () => { setBusy(true); await runTask("trend", "scan", {}); setBusy(false); }}>
          {busy ? <Loader2 className="animate-spin" /> : <RefreshCw />} Trends jetzt abrufen
        </Button>
      </PageHeader>

      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
          <Panel title="Produkte mit steigendem Interesse" description="Aus deinem Sortiment; Basis sind gemessene Wikipedia-Aufrufe und Google-Trend-Treffer.">
            {!data.rising_products.length ? (
              <Empty title="Noch keine Zeitreihen">Produkte bekommen Interessensdaten, sobald die Recherche sie bewertet und ein passender Wikipedia-Artikel existiert.</Empty>
            ) : (
              <ul className="divide-y">
                {data.rising_products.map((r) => (
                  <li key={r.id} className="grid grid-cols-[1fr_8rem] items-center gap-4 py-3">
                    <div className="min-w-0">
                      <Link href="/products" className="font-medium hover:underline">{r.title}</Link>
                      <div className="mt-0.5 flex flex-wrap items-center gap-3">
                        <Change v={r.trend_pct} label="3 Monate" />
                        <Change v={r.yoy_pct} label="Vorjahr" />
                        {r.google_trend && <Pill tone="live">Google-Trend {r.google_trend.geo}</Pill>}
                        <SimTag show={r.is_simulated} />
                      </div>
                      {r.article && (
                        <a href={r.article_url ?? undefined} target="_blank" rel="noreferrer" className="text-xs text-muted-foreground underline-offset-2 hover:underline">
                          Gemessen am Wikipedia-Artikel „{r.article}“
                        </a>
                      )}
                    </div>
                    {r.monthly.length > 0 && <MonthlyBars data={r.monthly} height={36} />}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel
            title="Google-Suchtrends"
            actions={
              <div className="flex flex-wrap items-center gap-1">
                {GEOS.map((g) => (
                  <button key={g} onClick={() => setGeo(g)} aria-pressed={geo === g}
                    className={cn("rounded-md px-2 py-1 text-xs text-muted-foreground hover:text-foreground", geo === g && "bg-accent text-foreground")}>
                    {g}
                  </button>
                ))}
                <label className="ml-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                  <input type="checkbox" checked={onlyRelevant} onChange={(e) => setOnlyRelevant(e.target.checked)} /> nur kaufnahe
                </label>
              </div>
            }
          >
            {!data.trends.length ? (
              <Empty title="Keine Trends geladen">Klick auf „Trends jetzt abrufen“. Die Daten kommen aus dem öffentlichen Google-Trends-Feed.</Empty>
            ) : (
              <>
                <p className="mb-2 text-xs text-muted-foreground">Abgerufen {when(data.trends[0].fetched_at)}. „Kaufnah“ ist eine Stichwort-Heuristik, keine Garantie.</p>
                <ul className="divide-y">
                  {data.trends.map((t) => (
                    <li key={t.id} className="py-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{t.keyword}</span>
                        {t.traffic && <span className="text-xs text-muted-foreground">{t.traffic} Suchen</span>}
                        {t.commerce_relevant && <Pill tone="signal">kaufnah</Pill>}
                      </div>
                      {t.news.slice(0, 2).map((n) => (
                        <a key={n.url} href={n.url} target="_blank" rel="noreferrer" className="block truncate text-xs text-muted-foreground hover:text-foreground">
                          {n.source}: {n.title}
                        </a>
                      ))}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Panel>
        </div>
      )}
      <div className="mt-4"><InterestTool /></div>
      <div className="mt-4">
        <Notice tone="signal" title="Warum keine TikTok-, Instagram- oder Amazon-Bestseller?">
          Diese Plattformen bieten keinen offiziellen, kostenlosen Datenzugang für Produkttrends; Scraping verstößt gegen ihre Nutzungsbedingungen.
          DropAI nutzt deshalb nur Google Trends, Wikipedia, YouTube (mit API-Schlüssel), eBay und AliExpress (mit Partnerzugang).
        </Notice>
      </div>
    </>
  );
}
