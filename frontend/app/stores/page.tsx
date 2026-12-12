"use client";

import { useState } from "react";
import { ExternalLink, Plus, Rocket, Save, Trash2 } from "lucide-react";

import { Empty, Loading, LoadError, Notice, PageHeader, Panel, Pill, SimTag, StatusPill, useRunner } from "@/components/dropai";
import { AgentTaskButton } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { API_BASE, api, day, eur, useApi } from "@/lib/api";
import type { AgentRun, Store, StoreProduct } from "@/lib/types";
import { cn } from "@/lib/utils";

const LEGAL_TABS: [string, string][] = [
  ["impressum", "Impressum"],
  ["privacy", "Datenschutz"],
  ["terms", "AGB"],
  ["withdrawal", "Widerrufsbelehrung"],
  ["shipping", "Versand"],
];
const PLATFORM = { own: "Eigener Shop", shopify: "Shopify", woocommerce: "WooCommerce" } as Record<string, string>;

interface BrandIdea { name: string; trademark_conflict: string[]; trademark_check: string; euipo_check: string; domains: Record<string, boolean | null> }

function BrandIdeas() {
  const [ideas, setIdeas] = useState<BrandIdea[] | null>(null);
  return (
    <Panel title="Markennamen finden" description="Namensvorschläge mit Domain-Check (.com/.de über RDAP). Markenrecht prüfst du selbst im DPMA-Register – die Links stehen daneben."
      actions={<AgentTaskButton agent="design" task="brand_ideas" label="Ideen erzeugen" onDone={(r: AgentRun) => setIdeas((r.output.ideas as BrandIdea[]) ?? [])} />}>
      {!ideas ? (
        <p className="text-sm text-muted-foreground">Noch keine Vorschläge abgefragt.</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2">
          {ideas.map((i) => (
            <li key={i.name} className="rounded-lg border px-3 py-2 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{i.name}</span>
                {i.trademark_conflict.length > 0 && <Pill tone="danger">ähnlich zu {i.trademark_conflict.join(", ")}</Pill>}
              </div>
              <div className="mt-1 flex flex-wrap gap-3 text-xs text-muted-foreground">
                {Object.entries(i.domains).map(([tld, reg]) => (
                  <span key={tld} className={reg === false ? "text-live" : reg ? "text-danger" : undefined}>
                    .{tld} {reg === false ? "frei" : reg ? "vergeben" : "unbekannt"}
                  </span>
                ))}
                <a href={i.trademark_check} target="_blank" rel="noreferrer" className="underline">DPMA prüfen</a>
                <a href={i.euipo_check} target="_blank" rel="noreferrer" className="underline">EU-Marken</a>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ProductRow({ sp }: { sp: StoreProduct }) {
  const [price, setPrice] = useState(String(sp.price));
  const { busy, run } = useRunner();
  const save = (body: Partial<StoreProduct>, msg: string) => run("p", () => api(`/store-products/${sp.id}`, "PATCH", body), msg, ["/stores"]);
  return (
    <tr className="border-t">
      <td className="py-2 pr-2">
        <div className="font-medium">{sp.title}</div>
        <div className="text-xs text-muted-foreground">{sp.category} · Texte: {sp.generated_by === "template" ? "Vorlage" : sp.generated_by}{sp.external_id ? ` · extern ${sp.external_id}` : ""}</div>
      </td>
      <td className="w-36 py-2 pr-2">
        <div className="flex items-center gap-1">
          <Input type="number" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} className="h-8 w-24" aria-label={`Preis ${sp.title}`} />
          {Number(price) !== sp.price && <Button size="icon-sm" variant="ghost" aria-label="Preis speichern" onClick={() => save({ price: Number(price) }, `Preis auf ${eur(Number(price))} gesetzt`)}><Save /></Button>}
        </div>
      </td>
      <td className="py-2 pr-2">
        <Switch checked={sp.published} disabled={busy !== null} onCheckedChange={(v) => save({ published: v }, v ? "Im Shop sichtbar" : "Ausgeblendet")} aria-label="Im Shop sichtbar" />
      </td>
      <td className="py-2 text-right">
        <Button size="icon-sm" variant="ghost" aria-label="Aus dem Shop entfernen" onClick={() => confirm("Produkt aus diesem Shop entfernen?") && run("d", () => api(`/store-products/${sp.id}`, "DELETE"), "Entfernt", ["/stores"])}><Trash2 /></Button>
      </td>
    </tr>
  );
}

function StoreEditor({ id }: { id: number }) {
  const { data, error, isLoading } = useApi<{ store: Store; products: StoreProduct[]; visits_30d: number }>(`/stores/${id}`);
  const { busy, run } = useRunner();
  const [pages, setPages] = useState<Record<string, string>>({});
  const [faq, setFaq] = useState<{ q: string; a: string }[]>([]);
  const [legal, setLegal] = useState<Record<string, string>>({});
  const [legalTab, setLegalTab] = useState("impressum");
  const [ack, setAck] = useState(false);
  // Copy server values into the editable drafts whenever that section changed on the server,
  // per section, so saving the FAQ does not wipe unsaved edits in the legal texts.
  const [synced, setSynced] = useState({ pages: "", faq: "", legal: "" });
  if (data) {
    const s = data.store;
    const next = { pages: JSON.stringify(s.pages), faq: JSON.stringify(s.faq), legal: JSON.stringify(s.legal) };
    if (next.pages !== synced.pages || next.faq !== synced.faq || next.legal !== synced.legal) {
      if (next.pages !== synced.pages)
        setPages({ hero_headline: String(s.pages.hero_headline ?? ""), hero_subline: String(s.pages.hero_subline ?? ""), about: String(s.pages.about ?? "") });
      if (next.faq !== synced.faq) setFaq(s.faq);
      if (next.legal !== synced.legal) setLegal(s.legal);
      setSynced(next);
    }
  }

  if (isLoading) return <Loading />;
  if (error || !data) return <LoadError error={error} />;
  const s = data.store;
  const pal = s.brand.palette as Record<string, string>;
  const checks = (s.brand.palette.checks ?? {}) as Record<string, number>;
  const patch = (body: Record<string, unknown>, msg: string) => run("s", () => api(`/stores/${s.id}`, "PATCH", body), msg, ["/stores"]);
  const legalDirty = LEGAL_TABS.some(([k]) => (legal[k] ?? "") !== (s.legal[k] ?? ""));
  const missingGaps = LEGAL_TABS.filter(([k]) => (legal[k] ?? "").includes("[FEHLT")).map(([, l]) => l);

  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-center gap-4">
          {/* eslint-disable-next-line @next/next/no-img-element -- inline SVG logo as data URI; <img> never runs scripts */}
          <img className="h-12 w-auto max-w-56 object-contain object-left" alt={`Logo ${s.name}`} src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(s.brand.logo_svg)}`} />
          <div className="min-w-60 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">{s.name}</h2>
              <SimTag show={s.is_simulated} />
              <Pill>{PLATFORM[s.platform] ?? s.platform}</Pill>
              {s.published ? <Pill tone="live">Veröffentlicht</Pill> : <Pill tone="signal">Vorschau (nicht öffentlich)</Pill>}
              {s.legal_reviewed ? <Pill tone="live">Rechtstexte geprüft {day(s.legal_reviewed_at)}</Pill> : <Pill tone="danger">Rechtstexte ungeprüft</Pill>}
            </div>
            <p className="text-sm text-muted-foreground">{s.brand.tagline} · {data.visits_30d} Besuche in 30 Tagen</p>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2 border-t pt-4">
            {s.platform === "own" && (
              <Button variant="outline" asChild>
                <a href={`${API_BASE}/store/${s.slug}/`} target="_blank" rel="noreferrer"><ExternalLink /> Shop ansehen</a>
              </Button>
            )}
            <AgentTaskButton agent="shop" task="add_products" initial={{ store_id: String(s.id) }} label="Freigegebene Produkte hinzufügen" />
            <AgentTaskButton agent="shop" task="seo_audit" initial={{ store_id: String(s.id) }} />
            {s.platform !== "own" && <AgentTaskButton agent="shop" task="request_sync" initial={{ store_id: String(s.id) }} />}
            <Button
              disabled={!s.legal_reviewed || s.published || busy !== null}
              title={!s.legal_reviewed ? "Erst Rechtstexte prüfen und bestätigen" : undefined}
              className="bg-signal text-signal-foreground hover:bg-signal/90"
              onClick={() => run("pub", () => api(`/stores/${s.id}/publish`, "POST"), "Veröffentlichung zur Freigabe vorgelegt (Automatisierungen)", ["/"])}
            >
              <Rocket /> Veröffentlichen anfragen
            </Button>
        </div>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Farben und Lesbarkeit" description="Automatisch geprüft nach WCAG-Kontrast (AA = mindestens 4,5:1).">
          <div className="flex flex-wrap gap-2">
            {["primary", "accent", "background", "surface", "text", "muted", "border"].map((k) => pal[k] && (
              <div key={k} className="text-xs">
                <div className="h-10 w-16 rounded-md border" style={{ background: pal[k] }} />
                <div className="mt-1">{k}</div>
                <div className="text-muted-foreground">{pal[k]}</div>
              </div>
            ))}
          </div>
          <ul className="mt-3 space-y-0.5 text-sm">
            {Object.entries(checks).map(([k, v]) => (
              <li key={k} className={v >= 4.5 ? "text-live" : "text-danger"}>
                {{ text_on_background: "Text auf Hintergrund", button_text_on_primary: "Button-Text", muted_on_surface: "Grauer Text" }[k] ?? k}: {v.toFixed(1)}:1
              </li>
            ))}
          </ul>
        </Panel>

        <Panel title="Startseite" actions={<Button size="sm" variant="outline" disabled={busy !== null} onClick={() => patch({ pages: { ...s.pages, ...pages } }, "Startseite gespeichert")}><Save /> Speichern</Button>}>
          <div className="grid gap-3">
            {[["hero_headline", "Überschrift"], ["hero_subline", "Unterzeile"], ["about", "Über uns"]].map(([k, l]) => (
              <div key={k} className="grid gap-1">
                <Label htmlFor={`pg-${k}`}>{l}</Label>
                {k === "about" ? (
                  <Textarea id={`pg-${k}`} rows={3} value={pages[k] ?? ""} onChange={(e) => setPages((p) => ({ ...p, [k]: e.target.value }))} />
                ) : (
                  <Input id={`pg-${k}`} value={pages[k] ?? ""} onChange={(e) => setPages((p) => ({ ...p, [k]: e.target.value }))} />
                )}
              </div>
            ))}
            <p className="text-xs text-muted-foreground">Erstellt von: {s.generated_by === "template" ? "Vorlage (lokale KI war nicht aktiv)" : s.generated_by}</p>
          </div>
        </Panel>
      </div>

      <Panel title={`Produkte im Shop (${data.products.length})`} description="Preis und Sichtbarkeit direkt ändern. Die Produktseiten nennen die Lieferzeit des Lieferanten.">
        {!data.products.length ? (
          <Empty title="Noch keine Produkte">Gib in der Produktrecherche Produkte frei und füge sie dann hier hinzu.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead className="text-left text-xs text-muted-foreground"><tr><th className="pb-1 font-medium">Produkt</th><th className="font-medium">Preis</th><th className="font-medium">Sichtbar</th><th /></tr></thead>
              <tbody>{data.products.map((sp) => <ProductRow key={sp.id} sp={sp} />)}</tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="FAQ" actions={
        <>
          <Button size="sm" variant="ghost" onClick={() => setFaq((f) => [...f, { q: "", a: "" }])}><Plus /> Frage</Button>
          <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => patch({ faq: faq.filter((f) => f.q.trim()) }, "FAQ gespeichert")}><Save /> Speichern</Button>
        </>
      }>
        <div className="grid gap-3">
          {faq.map((f, i) => (
            <div key={i} className="grid gap-1.5 rounded-lg border p-3">
              <div className="flex gap-2">
                <Input aria-label="Frage" value={f.q} onChange={(e) => setFaq((all) => all.map((x, j) => (j === i ? { ...x, q: e.target.value } : x)))} />
                <Button size="icon" variant="ghost" aria-label="Frage entfernen" onClick={() => setFaq((all) => all.filter((_, j) => j !== i))}><Trash2 /></Button>
              </div>
              <Textarea aria-label="Antwort" rows={2} value={f.a} onChange={(e) => setFaq((all) => all.map((x, j) => (j === i ? { ...x, a: e.target.value } : x)))} />
            </div>
          ))}
        </div>
      </Panel>

      <Panel
        title="Rechtstexte"
        description="Entwürfe mit Lücken ([FEHLT: …]). Sie ersetzen keine Rechtsberatung: Lass sie von einer Anwältin, einem Anwalt oder einem Rechtstexte-Dienst prüfen, bevor der Shop öffentlich wird."
        className={s.legal_reviewed ? undefined : "border-danger/40"}
        actions={<Button size="sm" variant="outline" disabled={!legalDirty || busy !== null} onClick={() => patch({ legal }, s.legal_reviewed ? "Gespeichert – Prüfung zurückgesetzt" : "Rechtstexte gespeichert")}><Save /> Speichern</Button>}
      >
        {s.legal.notice && <Notice tone="signal" title={s.legal.notice} />}
        <div className="mt-3 flex flex-wrap gap-1" role="tablist">
          {LEGAL_TABS.map(([k, l]) => (
            <button key={k} role="tab" aria-selected={legalTab === k} onClick={() => setLegalTab(k)}
              className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", legalTab === k && "bg-accent text-foreground")}>
              {l}{(legal[k] ?? "").includes("[FEHLT") && <span className="ml-1 text-signal">•</span>}
            </button>
          ))}
        </div>
        <Textarea className="mt-2 min-h-72 font-[inherit] text-sm" value={legal[legalTab] ?? ""} onChange={(e) => setLegal((l) => ({ ...l, [legalTab]: e.target.value }))} aria-label="Rechtstext bearbeiten" />
        {missingGaps.length > 0 && <p className="mt-2 text-sm text-signal">Noch Lücken in: {missingGaps.join(", ")}. Geschäftsdaten in den Einstellungen ergänzen oder direkt hier eintragen.</p>}
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t pt-4">
          {s.legal_reviewed ? (
            <>
              <span className="text-sm text-live">Als geprüft bestätigt am {day(s.legal_reviewed_at)}.</span>
              <Button size="sm" variant="ghost" onClick={() => patch({ legal_reviewed: false }, "Prüfung zurückgenommen – Shop ist wieder Vorschau")}>Bestätigung zurücknehmen</Button>
            </>
          ) : (
            <>
              <label className="flex max-w-2xl items-start gap-2 text-sm">
                <input type="checkbox" className="mt-1" checked={ack} onChange={(e) => setAck(e.target.checked)} />
                Ich habe alle Rechtstexte vollständig ausgefüllt und rechtlich prüfen lassen (oder geprüfte Texte eines Rechtstexte-Dienstes eingefügt). Ich bin für die Texte verantwortlich.
              </label>
              <Button size="sm" disabled={!ack || legalDirty || missingGaps.length > 0 || busy !== null} onClick={() => patch({ legal_reviewed: true }, "Rechtstexte als geprüft markiert")}>
                Als geprüft bestätigen
              </Button>
              {legalDirty && <span className="text-xs text-muted-foreground">Erst speichern.</span>}
            </>
          )}
        </div>
      </Panel>
    </div>
  );
}

export default function StoresPage() {
  const { data, error, isLoading } = useApi<Store[]>("/stores");
  const [sel, setSel] = useState<number | null>(null);
  const current = sel ?? data?.[0]?.id ?? null;

  return (
    <>
      <PageHeader title="Shop-Builder" description="Eigener Shop (läuft lokal mit), Shopify oder WooCommerce. Veröffentlichen geht nur mit geprüften Rechtstexten und deiner Freigabe.">
        <AgentTaskButton agent="shop" task="create_store" label="Neuen Shop erstellen" />
      </PageHeader>
      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && !data.length && (
        <Empty title="Noch kein Shop">Erstelle einen Shop für eine Nische. DropAI erzeugt Marke, Farben, Logo, Startseite, FAQ und Rechtstext-Entwürfe.</Empty>
      )}
      {data && data.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-1">
          {data.map((s) => (
            <button key={s.id} onClick={() => setSel(s.id)} className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground", current === s.id && "bg-accent text-foreground")}>
              {s.name} <StatusPill status={s.published ? "published" : "draft"} labels={{ published: "live", draft: "Vorschau" }} />
            </button>
          ))}
        </div>
      )}
      {current != null && <StoreEditor key={current} id={current} />}
      <div className="mt-4"><BrandIdeas /></div>
    </>
  );
}
