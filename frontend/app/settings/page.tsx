"use client";

import { useState, type ReactNode } from "react";
import { ExternalLink, FlaskConical, KeyRound, Save, Trash2 } from "lucide-react";

import { Loading, LoadError, Notice, PageHeader, Panel, Pill, StatusPill, useRunner } from "@/components/dropai";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { api, getToken, setToken, useApi } from "@/lib/api";
import { IMPLEMENTATION, INTEGRATION_STATUS, type Integration, type LlmStatus, type Settings, type SettingsResponse } from "@/lib/types";
import { cn } from "@/lib/utils";

type Section = keyof Settings;
const CATEGORY: Record<string, string> = {
  research: "Recherche und Daten", supplier: "Lieferanten", shop: "Shop-Plattformen", payment: "Zahlung",
  marketing: "Soziale Netzwerke", email: "E-Mail", ai: "KI",
};

function Field({ id, label, children, hint }: { id: string; label: string; children: ReactNode; hint?: string }) {
  return (
    <div className="grid gap-1">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

function NumberGrid<T extends Record<string, number>>({ prefix, values, labels, onChange }: { prefix: string; values: T; labels: Record<string, string>; onChange: (v: T) => void }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
      {Object.keys(labels).map((k) => (
        <Field key={k} id={`${prefix}-${k}`} label={labels[k]}>
          <Input id={`${prefix}-${k}`} type="number" step="0.01" value={values[k] ?? ""} onChange={(e) => onChange({ ...values, [k]: e.target.value === "" ? 0 : Number(e.target.value) })} />
        </Field>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ live mode & operator
function LiveMode({ s, blockers }: { s: Settings; blockers: string[] }) {
  const [op, setOp] = useState(s.operator);
  const { busy, run } = useRunner();
  const dirty = JSON.stringify(op) !== JSON.stringify(s.operator);

  return (
    <Panel title="Betreiber und Live-Modus" description="Solange die Simulation läuft, wird nichts Verbindliches ausgeführt: keine echten Bestellungen, Zahlungen, E-Mails oder Beiträge." className={s.simulation_mode ? undefined : "border-live/50"}>
      <div id="live" className="grid gap-5 lg:grid-cols-2">
        <fieldset className="grid gap-3">
          <legend className="mb-1 text-sm font-semibold">Rechtliche Voraussetzungen</legend>
          <div className="grid gap-1.5 text-sm">
            <span>Bist du volljährig (18+)?</span>
            <div className="flex gap-4">
              {[[true, "Ja"], [false, "Nein, ich bin minderjährig"]].map(([v, l]) => (
                <label key={String(v)} className="flex items-center gap-2">
                  <input type="radio" name="adult" checked={op.is_adult === v} onChange={() => setOp({ ...op, is_adult: v as boolean })} /> {l as string}
                </label>
              ))}
            </div>
          </div>
          {op.is_adult === false && (
            <Notice tone="signal" title="Für Minderjährige gelten besondere Regeln">
              Für ein eigenes Gewerbe brauchst du die Zustimmung deiner Erziehungsberechtigten und in der Regel eine Genehmigung des Familiengerichts (§ 112 BGB).
              Kläre das gemeinsam mit ihnen, bevor du echte Verkäufe startest. Verträge mit Lieferanten, Zahlungsanbietern und Plattformen schließen sonst ggf. sie für dich ab.
            </Notice>
          )}
          {op.is_adult === false && (
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={op.guardian_consent} onChange={(e) => setOp({ ...op, guardian_consent: e.target.checked })} />
              Meine Erziehungsberechtigten stimmen zu und wirken mit; nötige Genehmigungen liegen vor.
            </label>
          )}
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={op.business_registered} onChange={(e) => setOp({ ...op, business_registered: e.target.checked })} />
            Mein Gewerbe ist angemeldet (oder es gibt eine andere rechtliche Grundlage für den Verkauf), und ich kümmere mich um Steuern, Verpackungsregister (LUCID) und Produktsicherheit (GPSR).
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={op.legal_review_ack} onChange={(e) => setOp({ ...op, legal_review_ack: e.target.checked })} />
            Ich lasse Rechtstexte prüfen, bevor ein Shop öffentlich wird, und verantworte alle Freigaben selbst.
          </label>
          <Button variant="outline" className="w-fit" disabled={!dirty || busy !== null} onClick={() => run("op", () => api("/settings", "PATCH", { operator: op }), "Angaben gespeichert", ["/settings"])}><Save /> Angaben speichern</Button>
        </fieldset>

        <div className="grid content-start gap-3">
          <div className="flex items-center justify-between rounded-lg border p-4">
            <div>
              <div className="font-semibold">{s.simulation_mode ? "Simulationsmodus" : "Live-Modus"}</div>
              <p className="text-sm text-muted-foreground">{s.simulation_mode ? "Alle Aktionen werden nur geprobt." : "Freigegebene Aktionen werden wirklich ausgeführt."}</p>
            </div>
            <Switch
              checked={!s.simulation_mode}
              disabled={busy !== null || (s.simulation_mode && blockers.length > 0) || dirty}
              aria-label="Live-Modus"
              onCheckedChange={(live) => {
                if (live && !confirm("Live-Modus einschalten?\n\nFreigegebene Aktionen werden dann wirklich ausgeführt: Bestellungen beim Lieferanten, Erstattungen, E-Mails an Kund:innen und Beiträge. Simulierte Testdaten werden aus Auswertungen ausgeblendet.")) return;
                run("sim", () => api("/settings", "PATCH", { simulation_mode: !live }), live ? "Live-Modus aktiv" : "Zurück in der Simulation", ["/"]);
              }}
            />
          </div>
          {s.simulation_mode && blockers.length > 0 && (
            <Notice tone="signal" title="Live-Modus noch gesperrt">
              <ul className="list-disc pl-4">{blockers.map((b) => <li key={b}>{b}</li>)}</ul>
            </Notice>
          )}
          {dirty && <p className="text-xs text-muted-foreground">Erst die Angaben speichern.</p>}
          <SimulationData />
        </div>
      </div>
    </Panel>
  );
}

function SimulationData() {
  const { busy, run } = useRunner();
  return (
    <div className="rounded-lg border p-4">
      <div className="font-semibold">Testdaten</div>
      <p className="mb-3 text-sm text-muted-foreground">Die Demo legt Produkte, einen Shop, eine Kampagne und 30 Tage simulierte Bestellungen an. Alles ist als Simulation markiert.</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={busy !== null} onClick={() => run("demo", () => api("/simulation/demo", "POST"), "Demo-Daten angelegt", ["/"])}><FlaskConical /> Demo-Daten erzeugen</Button>
        <Button variant="ghost" className="text-danger" disabled={busy !== null}
          onClick={() => confirm("Alle simulierten Daten löschen? Echte Daten bleiben erhalten.") && run("clear", () => api("/simulation", "DELETE"), "Simulierte Daten gelöscht", ["/"])}>
          <Trash2 /> Testdaten löschen
        </Button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ integrations
function IntegrationCard({ i }: { i: Integration }) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const { busy, run } = useRunner();
  const filled = Object.fromEntries(Object.entries(vals).filter(([, v]) => v.trim() !== ""));
  return (
    <article className={cn("flex flex-col rounded-xl border bg-card p-4", i.status === "not_available" && "opacity-80")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{i.name}</h3>
          <p className="text-sm text-muted-foreground">{i.purpose}</p>
        </div>
        <StatusPill status={i.status} labels={INTEGRATION_STATUS} />
      </div>
      <div className="mt-2 flex flex-wrap gap-2 text-xs">
        <Pill tone={i.implementation === "live_tested" ? "live" : i.implementation === "not_available" ? "muted" : "signal"}>{IMPLEMENTATION[i.implementation]}</Pill>
        {i.cost && <Pill>{i.cost}</Pill>}
        {i.last_test_ok != null && <Pill tone={i.last_test_ok ? "live" : "danger"}>Test {i.last_test_ok ? "ok" : "fehlgeschlagen"}</Pill>}
      </div>
      {i.notes && <p className="mt-2 text-xs text-muted-foreground">{i.notes}</p>}
      {i.last_test_message && <p className={cn("mt-1 text-xs", i.last_test_ok ? "text-live" : "text-danger")}>{i.last_test_message}</p>}
      {i.creds.length > 0 && (
        <div className="mt-3 grid gap-2">
          {i.creds.map((c) => (
            <Field key={c.name} id={`c-${c.name}`} label={c.label}>
              <Input id={`c-${c.name}`} type={c.secret ? "password" : "text"} autoComplete="off" placeholder={c.set ? (c.secret ? `gespeichert (${c.preview})` : c.preview) : "nicht gesetzt"}
                value={vals[c.name] ?? ""} onChange={(e) => setVals((v) => ({ ...v, [c.name]: e.target.value }))} />
            </Field>
          ))}
        </div>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-3">
        {i.creds.length > 0 && (
          <Button size="sm" disabled={!Object.keys(filled).length || busy !== null}
            onClick={async () => { if (await run("s", () => api("/integrations/secrets", "PUT", filled), "Zugangsdaten gespeichert", ["/integrations"])) setVals({}); }}>
            <KeyRound /> Speichern
          </Button>
        )}
        {i.testable && (
          <Button size="sm" variant="outline" disabled={busy !== null}
            onClick={() => run("t", () => api<{ ok: boolean; message: string }>(`/integrations/${i.key}/test`, "POST"), (r) => (r.ok ? `Verbindung ok: ${r.message}` : `Test fehlgeschlagen: ${r.message}`), ["/integrations"])}>
            Verbindung testen
          </Button>
        )}
        {i.docs_url && <a href={i.docs_url} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground underline">Doku <ExternalLink className="size-3" /></a>}
      </div>
    </article>
  );
}

function Integrations() {
  const { data, error, isLoading } = useApi<Integration[]>("/integrations");
  if (isLoading) return <Loading />;
  if (error || !data) return <LoadError error={error} />;
  const groups = new Map<string, Integration[]>();
  for (const i of data) groups.set(i.category, [...(groups.get(i.category) ?? []), i]);
  return (
    <section id="integrationen" className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Integrationen</h2>
        <p className="text-sm text-muted-foreground">
          Schlüssel werden verschlüsselt in der lokalen Datenbank gespeichert und nie an den Browser zurückgegeben. „Code fertig, ungetestet“ heißt: Die Anbindung ist programmiert,
          konnte aber ohne deinen Zugang nicht gegen das echte System geprüft werden. Teste sie nach dem Eintragen mit „Verbindung testen“.
        </p>
      </div>
      {[...groups.entries()].map(([cat, list]) => (
        <div key={cat}>
          <h3 className="mb-2 text-sm font-semibold text-muted-foreground">{CATEGORY[cat] ?? cat}</h3>
          <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">{list.map((i) => <IntegrationCard key={i.key} i={i} />)}</div>
        </div>
      ))}
    </section>
  );
}

// ------------------------------------------------------------------ AI
function Ai({ s, save }: { s: Settings; save: (sec: Section, v: unknown, msg: string) => void }) {
  const [llm, setLlm] = useState(s.llm);
  const status = useApi<LlmStatus>("/llm/status");
  return (
    <Panel title="Lokale KI" description="Texte, Skripte und Antwortentwürfe entstehen mit einem lokalen Modell über Ollama (kostenlos) oder einer OpenAI-kompatiblen API. Ohne KI nutzt DropAI geprüfte Vorlagen."
      actions={<Button size="sm" variant="outline" onClick={() => save("llm", llm, "KI-Einstellungen gespeichert")}><Save /> Speichern</Button>}>
      <div id="ki" className="grid gap-4 lg:grid-cols-2">
        <div className="grid gap-3">
          <Field id="llm-p" label="Anbieter">
            <select id="llm-p" value={llm.provider} onChange={(e) => setLlm({ ...llm, provider: e.target.value })} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
              <option value="ollama">Ollama (lokal, kostenlos)</option>
              <option value="openai_compatible">OpenAI-kompatible API</option>
              <option value="none">Keine KI, nur Vorlagen</option>
            </select>
          </Field>
          {llm.provider === "ollama" && (
            <>
              <Field id="llm-u" label="Ollama-Adresse"><Input id="llm-u" value={llm.base_url} onChange={(e) => setLlm({ ...llm, base_url: e.target.value })} /></Field>
              <Field id="llm-m" label="Modell" hint="Muss vorher installiert sein, z. B. mit: ollama pull llama3.2:3b">
                <Input id="llm-m" list="llm-models" value={llm.model} onChange={(e) => setLlm({ ...llm, model: e.target.value })} />
                <datalist id="llm-models">{status.data?.models.map((m) => <option key={m} value={m} />)}</datalist>
              </Field>
            </>
          )}
          {llm.provider === "openai_compatible" && (
            <>
              <Field id="llm-ou" label="API-Adresse" hint="z. B. https://api.openai.com/v1 oder eine lokale LM-Studio-Adresse. Den Schlüssel trägst du unter Integrationen ein."><Input id="llm-ou" value={llm.openai_base_url} onChange={(e) => setLlm({ ...llm, openai_base_url: e.target.value })} /></Field>
              <Field id="llm-om" label="Modell"><Input id="llm-om" value={llm.openai_model} onChange={(e) => setLlm({ ...llm, openai_model: e.target.value })} /></Field>
            </>
          )}
        </div>
        <div>
          {status.data && (
            <Notice tone={status.data.available ? "live" : "signal"} title={status.data.available ? `Verbunden: ${status.data.model}` : "KI nicht erreichbar"}>
              {status.data.message}
              {status.data.models.length > 0 && <div className="mt-1">Installierte Modelle: {status.data.models.join(", ")}</div>}
            </Notice>
          )}
        </div>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------ business
function Business({ s, save }: { s: Settings; save: (sec: Section | "multi", v: unknown, msg: string) => void }) {
  const [b, setB] = useState(s.business);
  const [fees, setFees] = useState(s.fees);
  const [pricing, setPricing] = useState(s.pricing);
  const [budget, setBudget] = useState(s.budget);
  const [fixed, setFixed] = useState(s.fixed_costs_monthly);
  const [th, setTh] = useState(s.thresholds);
  const [markets, setMarkets] = useState(s.markets.join(", "));
  const [langs, setLangs] = useState(s.languages.join(", "));
  const [vat, setVat] = useState(s.vat);
  const list = (v: string) => v.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean);

  return (
    <>
      <Panel title="Geschäftsdaten" description="Erscheinen im Impressum, in Bestellbestätigungen und Rechnungen. Fehlende Angaben bleiben in den Rechtstexten als [FEHLT] markiert."
        actions={<Button size="sm" variant="outline" onClick={() => save("business", b, "Geschäftsdaten gespeichert")}><Save /> Speichern</Button>}>
        <div className="grid gap-3 md:grid-cols-2">
          {([["name", "Shop-/Markenname"], ["legal_name", "Inhaber:in bzw. Firma"], ["address", "Anschrift (ladungsfähig)"], ["email", "E-Mail"], ["phone", "Telefon"], ["vat_id", "USt-IdNr. (falls vorhanden)"], ["country", "Land (ISO, z. B. DE)"]] as const).map(([k, l]) => (
            <Field key={k} id={`b-${k}`} label={l}><Input id={`b-${k}`} value={b[k]} onChange={(e) => setB({ ...b, [k]: e.target.value })} /></Field>
          ))}
          <label className="flex items-start gap-2 self-end text-sm">
            <input type="checkbox" className="mt-1" checked={b.kleinunternehmer} onChange={(e) => setB({ ...b, kleinunternehmer: e.target.checked })} />
            Kleinunternehmerregelung (§ 19 UStG): keine Umsatzsteuer ausweisen
          </label>
        </div>
      </Panel>

      <Panel title="Kosten, Preise und Budget" description="Grundlage für jede Gewinnrechnung. Trag die echten Konditionen deines Zahlungsanbieters und deiner Plattform ein."
        actions={<Button size="sm" variant="outline" onClick={() => save("multi", { fees, pricing, budget, fixed_costs_monthly: fixed, vat }, "Kosten und Preise gespeichert")}><Save /> Speichern</Button>}>
        <div className="space-y-5">
          <NumberGrid prefix="f" values={fees} onChange={setFees} labels={{ payment_pct: "Zahlungsgebühr %", payment_fixed: "Zahlungsgebühr fix €", platform_pct: "Plattformgebühr %", ad_cost_per_order: "Werbung je Bestellung €", return_rate_pct: "Erwartete Retourenquote %" }} />
          <NumberGrid prefix="p" values={pricing} onChange={setPricing} labels={{ markup_factor: "Aufschlagfaktor auf Einstand", charm_ending: "Preisendung (z. B. 0,99)", shipping_charged: "Versandkosten für Kund:innen €" }} />
          <NumberGrid prefix="bu" values={budget} onChange={setBudget} labels={{ monthly_eur: "Monatsbudget €", warn_at_pct: "Warnung ab % des Budgets" }} />
          <NumberGrid prefix="fx" values={fixed} onChange={setFixed} labels={{ hosting: "Fixkosten Hosting/Domain €/Monat", ai: "Fixkosten KI/APIs €/Monat", tools: "Fixkosten Tools €/Monat" }} />
          <div>
            <div className="mb-2 text-sm font-medium">Umsatzsteuersätze je Lieferland (%)</div>
            <NumberGrid prefix="v" values={vat} onChange={setVat} labels={Object.fromEntries(Object.keys(vat).map((k) => [k, k]))} />
            <p className="mt-1 text-xs text-muted-foreground">Für Verkäufe in andere EU-Länder gilt ab 10.000 € im Jahr der Steuersatz des Ziellandes (OSS-Verfahren). Keine Steuerberatung.</p>
          </div>
        </div>
      </Panel>

      <Panel title="Märkte und Warnschwellen" actions={<Button size="sm" variant="outline" onClick={() => save("multi", { thresholds: th, markets: list(markets).map((m) => m.toUpperCase()), languages: list(langs).map((l) => l.toLowerCase()) }, "Gespeichert")}><Save /> Speichern</Button>}>
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <Field id="mk" label="Zielmärkte (Länder)" hint="z. B. DE, AT, CH, NL"><Input id="mk" value={markets} onChange={(e) => setMarkets(e.target.value)} /></Field>
            <Field id="lg" label="Sprachen für Shop und Support" hint="z. B. de, en, fr"><Input id="lg" value={langs} onChange={(e) => setLangs(e.target.value)} /></Field>
          </div>
          <NumberGrid prefix="th" values={th} onChange={setTh} labels={{ min_margin_pct: "Mindestmarge %", max_shipping_days: "Max. Lieferzeit (Tage)", price_change_alert_pct: "Alarm bei Preisänderung %", low_stock: "Niedriger Lagerbestand ab", order_forward_hours: "Bestellung weiterleiten binnen (Std.)", tracking_missing_days: "Tracking fehlt nach (Tagen)" }} />
        </div>
      </Panel>
    </>
  );
}

function Access() {
  const [token, setTok] = useState("");
  // Only rendered after the settings request finished, i.e. never during server rendering.
  const [stored, setStored] = useState(() => !!getToken());
  return (
    <Panel title="Zugang zum Dashboard" description="Nur nötig, wenn das Backend mit DROPAI_API_TOKEN gestartet wurde (z. B. auf einem Server). Der Token bleibt in diesem Browser.">
      <div className="flex flex-wrap items-end gap-2">
        <Field id="tok" label="API-Token"><Input id="tok" type="password" autoComplete="off" value={token} placeholder={stored ? "gespeichert" : "nicht gesetzt"} onChange={(e) => setTok(e.target.value)} className="w-72" /></Field>
        <Button variant="outline" disabled={!token} onClick={() => { setToken(token); setTok(""); setStored(true); location.reload(); }}>Speichern</Button>
        {stored && <Button variant="ghost" onClick={() => { setToken(""); setStored(false); location.reload(); }}>Entfernen</Button>}
      </div>
    </Panel>
  );
}

export default function SettingsPage() {
  const { data, error, isLoading } = useApi<SettingsResponse>("/settings");
  const { run } = useRunner();
  const save = (sec: Section | "multi", v: unknown, msg: string) =>
    run("save", () => api("/settings", "PATCH", sec === "multi" ? v : { [sec]: v }), msg, ["/settings", "/overview", "/finance", "/llm"]);

  return (
    <>
      <PageHeader title="Einstellungen" description="Betreiber-Angaben, Live-Modus, Zugänge, KI und alle Zahlen, mit denen DropAI rechnet." />
      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && (
        <div className="space-y-6">
          <LiveMode key={JSON.stringify(data.settings.operator)} s={data.settings} blockers={data.live_mode_blockers} />
          <Integrations />
          <Ai key={JSON.stringify(data.settings.llm)} s={data.settings} save={save} />
          <Business
            key={JSON.stringify([data.settings.business, data.settings.fees, data.settings.pricing, data.settings.budget, data.settings.fixed_costs_monthly, data.settings.thresholds, data.settings.markets, data.settings.languages, data.settings.vat])}
            s={data.settings}
            save={save}
          />
          <Access />
        </div>
      )}
    </>
  );
}
