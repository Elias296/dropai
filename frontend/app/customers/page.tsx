"use client";

import { useState } from "react";
import { Plus, Save, Send, UserX } from "lucide-react";

import { Empty, Loading, LoadError, NeedsIntegration, Notice, PageHeader, Panel, Pill, SimTag, StatusPill, useRunner } from "@/components/dropai";
import { AgentTaskButton } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, eur, useApi, when } from "@/lib/api";
import { TICKET_STATUS, type Customer, type Integration, type Ticket } from "@/lib/types";
import { cn } from "@/lib/utils";

const INTENT: Record<string, string> = {
  order_status: "Wo ist meine Bestellung?",
  shipping: "Versand / Lieferzeit",
  return: "Rückgabe / Widerruf",
  refund: "Erstattung",
  complaint: "Reklamation / Beschwerde",
  product_question: "Produktfrage",
  cancel: "Stornierung",
  legal: "Rechtliches",
  other: "Sonstiges",
};
const SENTIMENT: Record<string, string> = { negative: "verärgert", neutral: "neutral", positive: "freundlich" };

function NewTicket() {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ customer_name: "", customer_email: "", subject: "", message: "" });
  const { busy, run } = useRunner();
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="outline"><Plus /> Anfrage erfassen</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Kundenanfrage erfassen</DialogTitle>
          <DialogDescription>Für Anfragen per Telefon, Instagram-DM oder aus einem Postfach ohne Verbindung. Danach „Anfragen einordnen“ starten.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          {(["customer_name", "customer_email", "subject"] as const).map((k) => (
            <div key={k} className="grid gap-1">
              <Label htmlFor={`t-${k}`}>{{ customer_name: "Name", customer_email: "E-Mail", subject: "Betreff" }[k]}</Label>
              <Input id={`t-${k}`} value={f[k]} onChange={(e) => setF((s) => ({ ...s, [k]: e.target.value }))} />
            </div>
          ))}
          <div className="grid gap-1"><Label htmlFor="t-msg">Nachricht</Label><Textarea id="t-msg" rows={5} value={f.message} onChange={(e) => setF((s) => ({ ...s, message: e.target.value }))} /></div>
        </div>
        <DialogFooter>
          <Button disabled={!f.message || busy !== null} onClick={async () => { if (await run("t", () => api("/tickets", "POST", f), "Anfrage gespeichert", ["/tickets"])) setOpen(false); }}>Speichern</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TicketView({ t }: { t: Ticket }) {
  const [draft, setDraft] = useState(t.draft_reply);
  const { busy, run } = useRunner();
  const dirty = draft !== t.draft_reply;
  const facts = Object.entries(t.facts_used ?? {}).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length));

  return (
    <div className="space-y-4">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-semibold">{t.subject || "(ohne Betreff)"}</h2>
          <StatusPill status={t.status} labels={TICKET_STATUS} />
          <SimTag show={t.is_simulated} />
        </div>
        <p className="text-sm text-muted-foreground">
          {t.customer_name} &lt;{t.customer_email}&gt; · {when(t.created_at)} · Kanal {t.channel}
          {t.order_number && <> · Bestellung {t.order_number}</>}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {t.intent && <Pill>{INTENT[t.intent] ?? t.intent}</Pill>}
          {t.sentiment && <Pill tone={t.sentiment === "negative" ? "signal" : "neutral"}>Stimmung: {SENTIMENT[t.sentiment] ?? t.sentiment}</Pill>}
          {t.language && <Pill>Sprache: {t.language.toUpperCase()}</Pill>}
        </div>
      </div>
      <blockquote className="rounded-lg border bg-panel px-4 py-3 text-sm whitespace-pre-line">{t.message}</blockquote>

      {t.status === "escalated" && (
        <Notice tone="signal" title="An dich eskaliert">{t.escalation_reason || "Diese Anfrage braucht eine menschliche Entscheidung."}</Notice>
      )}

      <div className="grid gap-1.5">
        <Label htmlFor="draft">Antwortentwurf {t.generated_by && <span className="font-normal text-muted-foreground">({t.generated_by === "template" ? "Vorlage" : t.generated_by})</span>}</Label>
        <Textarea id="draft" rows={9} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Noch kein Entwurf. „Anfragen einordnen“ erstellt einen auf Basis der Bestelldaten." />
        <p className="text-xs text-muted-foreground">Der Agent nennt nur Fakten aus der Bestellung (Status, Sendungsnummer, Lieferspanne des Lieferanten) und verspricht keine Termine oder Erstattungen.</p>
      </div>
      {facts.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">Verwendete Fakten ({facts.length})</summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {facts.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted-foreground">{k}</dt>
                <dd>{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={!dirty || busy !== null} onClick={() => run("s", () => api(`/tickets/${t.id}`, "PATCH", { draft_reply: draft }), "Entwurf gespeichert", ["/tickets"])}><Save /> Entwurf speichern</Button>
        <Button disabled={!draft || dirty || busy !== null || ["answered", "closed", "awaiting_approval"].includes(t.status)}
          onClick={() => run("send", () => api(`/tickets/${t.id}/send`, "POST"), "Antwort zur Freigabe vorgelegt", ["/"])}>
          <Send /> Senden anfragen
        </Button>
        {t.status !== "escalated" && t.status !== "closed" && (
          <Button variant="ghost" disabled={busy !== null} onClick={() => run("e", () => api(`/tickets/${t.id}`, "PATCH", { status: "escalated" }), "Als eskaliert markiert", ["/tickets"])}>Selbst übernehmen</Button>
        )}
        {t.status !== "closed" && (
          <Button variant="ghost" disabled={busy !== null} onClick={() => run("c", () => api(`/tickets/${t.id}`, "PATCH", { status: "closed" }), "Erledigt", ["/tickets", "/overview"])}>Erledigt</Button>
        )}
      </div>
    </div>
  );
}

function Inbox() {
  const { data, error, isLoading } = useApi<Ticket[]>("/tickets", { refreshInterval: 20000 });
  const [sel, setSel] = useState<number | null>(null);
  const [filter, setFilter] = useState<"open" | "all">("open");
  if (isLoading) return <Loading />;
  if (error) return <LoadError error={error} />;
  const list = (data ?? []).filter((t) => filter === "all" || !["answered", "closed"].includes(t.status));
  const current = list.find((t) => t.id === sel) ?? list[0];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,22rem)_1fr]">
      <div className="rounded-xl border bg-card">
        <div className="flex gap-1 border-b p-2">
          {(["open", "all"] as const).map((f) => (
            <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f} className={cn("rounded-md px-3 py-1 text-sm text-muted-foreground", filter === f && "bg-accent text-foreground")}>
              {f === "open" ? "Offen" : "Alle"}
            </button>
          ))}
        </div>
        {!list.length ? <div className="p-3"><Empty title="Keine offenen Anfragen" /></div> : (
          <ul className="max-h-[60vh] divide-y overflow-y-auto">
            {list.map((t) => (
              <li key={t.id}>
                <button onClick={() => setSel(t.id)} className={cn("w-full px-3 py-2.5 text-left hover:bg-accent/40", current?.id === t.id && "bg-accent/60", t.is_simulated && "sim-edge")}>
                  <div className="flex items-center gap-2">
                    <span className="min-w-0 flex-1 truncate text-sm font-medium">{t.subject || t.message.slice(0, 50)}</span>
                    <StatusPill status={t.status} labels={TICKET_STATUS} />
                  </div>
                  <div className="text-xs text-muted-foreground">{t.customer_name || t.customer_email} · {when(t.created_at)}</div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <Panel>{current ? <TicketView key={`${current.id}:${current.draft_reply}`} t={current} /> : <Empty title="Keine Anfrage ausgewählt" />}</Panel>
    </div>
  );
}

function Customers() {
  const { data } = useApi<Customer[]>("/customers");
  const { busy, run } = useRunner();
  if (!data) return <Loading />;
  if (!data.length) return <Empty title="Noch keine Kund:innen" />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm tabular-nums">
        <thead className="text-left text-xs text-muted-foreground"><tr><th className="pb-1 font-medium">Name</th><th className="font-medium">Land</th><th className="font-medium">Bestellungen</th><th className="font-medium">Umsatz</th><th className="font-medium">Werbe-Einwilligung</th><th /></tr></thead>
        <tbody>
          {data.map((c) => (
            <tr key={c.id} className={cn("border-t", c.is_simulated && "sim-hatch")}>
              <td className="py-2">{c.name}<div className="text-xs text-muted-foreground">{c.email}</div></td>
              <td>{c.country}</td>
              <td>{c.orders}</td>
              <td>{eur(c.revenue)}</td>
              <td>{c.marketing_consent ? "ja" : "nein"}</td>
              <td className="text-right">
                {c.name !== "Gelöscht" && (
                  <Button size="xs" variant="ghost" disabled={busy !== null} title="DSGVO-Löschung: Name, E-Mail und Adresse werden anonymisiert"
                    onClick={() => confirm(`Personenbezogene Daten von ${c.name} anonymisieren? Das lässt sich nicht rückgängig machen. Rechnungsbeträge bleiben für die Aufbewahrungspflicht erhalten.`) &&
                      run("d", () => api(`/customers/${c.id}`, "DELETE"), "Daten anonymisiert", ["/customers", "/orders", "/tickets"])}>
                    <UserX /> Löschen (DSGVO)
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function CustomersPage() {
  const integrations = useApi<Integration[]>("/integrations");
  const mail = integrations.data?.find((i) => i.key === "imap");
  return (
    <>
      <PageHeader title="Kunden und Support" description="Anfragen werden eingeordnet und mit Bestelldaten beantwortet. Rechtliches, Beschwerden und Unklares landen bei dir; jede Antwort geht erst nach Freigabe raus.">
        <AgentTaskButton agent="support" task="fetch_inbox" />
        <AgentTaskButton agent="support" task="triage" />
        <NewTicket />
      </PageHeader>
      {mail && mail.status !== "configured" && (
        <div className="mb-4">
          <NeedsIntegration name="E-Mail-Postfach (IMAP/SMTP)">Ohne Postfach kannst du Anfragen manuell erfassen; Antworten werden in der Simulation nur protokolliert.</NeedsIntegration>
        </div>
      )}
      <Inbox />
      <Panel className="mt-6" title="Kund:innen" description="Personenbezogene Daten bleiben lokal in deiner Datenbank. Löschanfragen nach Art. 17 DSGVO hier umsetzen.">
        <Customers />
      </Panel>
    </>
  );
}
