"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Check, CircleAlert, Loader2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api, errorText, refresh, when } from "@/lib/api";
import { ACTION_STATUS, RISK, type Action, type AgentRun } from "@/lib/types";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------------ pills
type Tone = "neutral" | "live" | "signal" | "danger" | "sim" | "muted";

const TONES: Record<Tone, string> = {
  neutral: "border-white/10 bg-white/[0.07] text-secondary-foreground",
  live: "border-live/35 bg-live/12 text-live",
  signal: "border-signal/40 bg-signal/12 text-signal",
  danger: "border-danger/45 bg-danger/12 text-danger",
  sim: "border-sim/50 text-sim sim-hatch",
  muted: "border-transparent bg-transparent text-muted-foreground",
};

export function Pill({ tone = "neutral", children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] leading-4 font-medium whitespace-nowrap", TONES[tone], className)}
    >
      {children}
    </span>
  );
}

export function SimTag({ show = true, className }: { show?: boolean; className?: string }) {
  if (!show) return null;
  return (
    <Pill tone="sim" className={className} title="Simulierte Testdaten – zählen nicht als echte Ergebnisse">
      Simulation
    </Pill>
  );
}

const STATUS_TONE: Record<string, Tone> = {
  pending: "signal",
  awaiting_approval: "signal",
  escalated: "signal",
  needs_key: "signal",
  warning: "signal",
  review: "signal",
  requested: "signal",
  new: "neutral",
  open: "neutral",
  candidate: "neutral",
  draft: "neutral",
  approved: "live",
  executed: "live",
  success: "live",
  listed: "live",
  delivered: "live",
  paid: "live",
  published: "live",
  answered: "live",
  configured: "live",
  live: "live",
  ok: "live",
  resolved: "live",
  draft_ready: "live",
  exported: "live",
  forwarded: "neutral",
  shipped: "neutral",
  received: "neutral",
  rejected: "muted",
  closed: "muted",
  cancelled: "muted",
  ignored: "muted",
  not_available: "muted",
  failed: "danger",
  error: "danger",
  blocked: "danger",
  refunded: "danger",
  returned: "danger",
  simulated: "sim",
};

export function StatusPill({ status, labels }: { status: string; labels?: Record<string, string> }) {
  return <Pill tone={STATUS_TONE[status] ?? "neutral"}>{labels?.[status] ?? status}</Pill>;
}

export function RiskPill({ risk }: { risk: string }) {
  const tone: Tone = risk === "high" ? "danger" : risk === "medium" ? "signal" : "neutral";
  return <Pill tone={tone}>Risiko {RISK[risk] ?? risk}</Pill>;
}

// ------------------------------------------------------------------ layout pieces
export function PageHeader({ title, description, children }: { title: string; description?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-3xl">
        <h1 className="font-heading text-[28px] leading-tight font-bold tracking-[-0.02em]">{title}</h1>
        {description && <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  );
}

export function Panel({ title, description, actions, children, className, sim }: {
  title?: ReactNode; description?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; sim?: boolean;
}) {
  return (
    <section className={cn("glass relative rounded-2xl border", className)}>
      {sim && <span aria-hidden className="absolute inset-y-4 left-0 w-[3px] rounded-r-full bg-sim/80" />}
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/[0.06] px-4 py-3">
          <div>
            {title && <h2 className="text-[13px] font-semibold tracking-[-0.01em]">{title}</h2>}
            {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Kpi({ label, value, hint, sim, tone }: { label: string; value: ReactNode; hint?: ReactNode; sim?: boolean; tone?: "live" | "signal" | "danger" }) {
  return (
    <div className={cn("glass rounded-2xl border px-4 py-3.5", sim && "sim-hatch")}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div
        className={cn(
          "mt-1 font-heading text-[26px] leading-tight font-semibold tracking-[-0.02em] tabular-nums",
          tone === "live" && "text-live",
          tone === "signal" && "text-signal",
          tone === "danger" && "text-danger",
        )}
      >
        {value}
      </div>
      {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-xl border border-dashed border-white/[0.14] px-4 py-6">
      <div className="text-sm font-medium">{title}</div>
      {children && <div className="max-w-prose text-sm text-muted-foreground">{children}</div>}
      {action}
    </div>
  );
}

export function Notice({ tone = "signal", title, children }: { tone?: "signal" | "danger" | "sim" | "live"; title: string; children?: ReactNode }) {
  const styles = {
    signal: "border-signal/35 bg-signal/[0.08]",
    danger: "border-danger/45 bg-danger/[0.09]",
    sim: "border-sim/40 sim-hatch",
    live: "border-live/35 bg-live/[0.08]",
  }[tone];
  return (
    <div className={cn("flex gap-3 rounded-xl border px-4 py-3 text-sm backdrop-blur-xl", styles)} role="status">
      <CircleAlert className={cn("mt-0.5 size-4 shrink-0", tone === "danger" ? "text-danger" : tone === "sim" ? "text-sim" : tone === "live" ? "text-live" : "text-signal")} />
      <div>
        <div className="font-medium">{title}</div>
        {children && <div className="mt-0.5 text-muted-foreground">{children}</div>}
      </div>
    </div>
  );
}

export function Loading({ label = "Lädt …" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
      <Loader2 className="size-4 animate-spin" /> {label}
    </div>
  );
}

export function LoadError({ error }: { error: unknown }) {
  return <Notice tone="danger" title="Daten konnten nicht geladen werden">{errorText(error)}</Notice>;
}

/** Explains why a feature is not live yet and links to the integration settings. */
export function NeedsIntegration({ name, children }: { name: string; children?: ReactNode }) {
  return (
    <Notice tone="signal" title={`${name} ist nicht verbunden`}>
      {children} <Link href="/settings" className="underline underline-offset-2">Zugang in den Einstellungen hinterlegen</Link>
    </Notice>
  );
}

// ------------------------------------------------------------------ mutations
export function useRunner() {
  const [busy, setBusy] = useState<string | null>(null);
  async function run<T>(key: string, fn: () => Promise<T>, success?: string | ((r: T) => string), refreshKeys: string[] = []) {
    setBusy(key);
    try {
      const r = await fn();
      if (success) toast.success(typeof success === "function" ? success(r) : success);
      await refresh(...refreshKeys);
      return r;
    } catch (e) {
      toast.error(errorText(e));
      return undefined;
    } finally {
      setBusy(null);
    }
  }
  return { busy, run };
}

export function ScoreBar({ score, coverage }: { score: number | null; coverage?: number | null }) {
  if (score == null) return <span className="text-xs text-muted-foreground">keine Daten</span>;
  const tone = score >= 70 ? "bg-live" : score >= 50 ? "bg-signal" : "bg-danger";
  return (
    <div className="flex items-center gap-2" title={coverage != null ? `Datenbasis: ${coverage} % der Kriterien-Gewichtung` : undefined}>
      <span className="w-8 text-right text-sm font-semibold tabular-nums">{Math.round(score)}</span>
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-white/10">
        <div className={cn("h-full rounded-full", tone)} style={{ width: `${score}%`, opacity: coverage != null && coverage < 50 ? 0.5 : 1 }} />
      </div>
      {coverage != null && <span className="text-xs text-muted-foreground tabular-nums">{Math.round(coverage)} %</span>}
    </div>
  );
}

// ------------------------------------------------------------------ approval queue
export function ActionQueue({ actions, compact = false, emptyText }: { actions: Action[]; compact?: boolean; emptyText?: string }) {
  const { busy, run } = useRunner();
  if (!actions.length)
    return <Empty title="Keine offenen Freigaben">{emptyText ?? "Agenten fragen hier nach, bevor etwas Verbindliches passiert."}</Empty>;
  return (
    <ul className="divide-y">
      {actions.map((a) => (
        <li key={a.id} className={cn("flex flex-wrap items-start gap-3 py-3", a.risk === "high" && "first:pt-0")}>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{a.title}</span>
              <RiskPill risk={a.risk} />
              {a.status !== "pending" && <StatusPill status={a.status} labels={ACTION_STATUS} />}
            </div>
            {!compact && a.description && <p className="mt-1 max-w-prose text-sm text-muted-foreground">{a.description}</p>}
            <p className="mt-1 text-xs text-muted-foreground">
              {a.requested_by.replace("agent:", "Agent ")} · {when(a.created_at)}
            </p>
          </div>
          {a.status === "pending" && (
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={busy !== null}
                onClick={() => run(`r${a.id}`, () => api(`/actions/${a.id}/reject`, "POST"), "Abgelehnt", ["/actions", "/overview", "/notifications"])}
              >
                <X /> Ablehnen
              </Button>
              <Button
                size="sm"
                className={a.risk === "high" ? "bg-signal text-signal-foreground hover:bg-signal/90" : undefined}
                disabled={busy !== null}
                onClick={() =>
                  run(
                    `a${a.id}`,
                    () => api<Action>(`/actions/${a.id}/approve`, "POST"),
                    (r) => (r.status === "executed" ? `Ausgeführt${r.simulated ? " (simuliert)" : ""}` : `Status: ${ACTION_STATUS[r.status] ?? r.status}`),
                    ["/"],
                  )
                }
              >
                {busy === `a${a.id}` ? <Loader2 className="animate-spin" /> : <Check />} Freigeben
              </Button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ agent activity
export function RunList({ runs, limit }: { runs: AgentRun[]; limit?: number }) {
  const list = limit ? runs.slice(0, limit) : runs;
  if (!list.length) return <Empty title="Noch keine Agenten-Läufe" />;
  return (
    <ul className="divide-y">
      {list.map((r) => (
        <li key={r.id} className="py-2.5">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium capitalize">{r.agent}</span>
            <span className="text-muted-foreground">{r.task}</span>
            <StatusPill status={r.status} labels={{ success: "ok", error: "Fehler", blocked: "blockiert", running: "läuft" }} />
            <span className="ml-auto text-xs text-muted-foreground">{when(r.started_at)}</span>
          </div>
          {r.summary && <p className="mt-0.5 line-clamp-2 text-sm text-muted-foreground">{r.summary}</p>}
          <p className="text-xs text-muted-foreground/80">
            {r.trigger === "schedule" ? "Automatisch" : r.trigger === "manual" ? "Manuell gestartet" : r.trigger} · KI: {r.llm_used || "keine"}
          </p>
        </li>
      ))}
    </ul>
  );
}
