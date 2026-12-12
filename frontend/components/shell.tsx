"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  Bell,
  Bot,
  Boxes,
  CircleUserRound,
  Cog,
  Flame,
  LayoutDashboard,
  Megaphone,
  Menu,
  OctagonX,
  Package,
  Power,
  ReceiptEuro,
  Search,
  ShieldCheck,
  LogOut,
  Store,
  Truck,
  Workflow,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { api, errorText, refresh, useApi, when } from "@/lib/api";
import type { Mode, Overview } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AUTH_MODE, useAuth } from "@/lib/auth";

const NAV = [
  { href: "/", label: "Übersicht", icon: LayoutDashboard },
  { href: "/agents", label: "KI-Agenten", icon: Bot },
  { href: "/products", label: "Produktrecherche", icon: Search },
  { href: "/trends", label: "Trend-Produkte", icon: Flame },
  { href: "/stores", label: "Shop-Builder", icon: Store },
  { href: "/suppliers", label: "Lieferanten", icon: Truck },
  { href: "/marketing", label: "Marketing-Studio", icon: Megaphone },
  { href: "/orders", label: "Bestellungen", icon: Package },
  { href: "/customers", label: "Kunden", icon: CircleUserRound },
  { href: "/finance", label: "Finanzen", icon: ReceiptEuro },
  { href: "/automations", label: "Automatisierungen", icon: Workflow },
  { href: "/settings", label: "Einstellungen", icon: Cog },
];

const MODES: { value: Mode; label: string; hint: string }[] = [
  { value: "manual", label: "Manuell", hint: "Agenten laufen nur, wenn du sie startest." },
  { value: "copilot", label: "Copilot", hint: "Agenten arbeiten automatisch, jede Aktion braucht deine Freigabe." },
  { value: "autopilot", label: "Autopilot", hint: "Freigegebene Routine-Aktionen laufen allein. Geld, Recht und Bestellungen brauchen weiter deine Freigabe." },
];

function NavList({ pending, onNavigate }: { pending: number; onNavigate?: () => void }) {
  const path = usePathname();
  const { profile } = useAuth();
  const items = profile?.role === "admin" ? [...NAV, { href: "/admin", label: "Admin", icon: ShieldCheck }] : NAV;
  return (
    <nav aria-label="Hauptnavigation" className="flex flex-col gap-0.5">
      {items.map(({ href, label, icon: Icon }) => {
        const active = href === "/" ? path === "/" : path.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-[13px] text-sidebar-foreground/85 transition-colors hover:bg-white/[0.06] focus-visible:outline-2 focus-visible:outline-ring",
              active && "bg-white/[0.12] font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.06)]",
            )}
          >
            <Icon className="size-4 text-primary" strokeWidth={2.1} />
            <span className="flex-1">{label}</span>
            {href === "/automations" && pending > 0 && (
              <span className="min-w-5 rounded-full bg-signal px-1.5 text-center text-[11px] leading-[18px] font-semibold text-signal-foreground tabular-nums">{pending}</span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-lg px-2.5 py-1 focus-visible:outline-2 focus-visible:outline-ring">
      <span className="grid size-8 place-items-center rounded-[9px] bg-linear-to-b from-[#4aa3ff] to-[#0a66d8] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.35),0_4px_12px_-4px_rgb(10_132_255/0.7)]">
        <Boxes className="size-4.5" />
      </span>
      <span className="leading-tight">
        <span className="block font-heading text-[15px] font-semibold tracking-tight">DropAI</span>
        <span className="block text-xs text-muted-foreground">Leitstand</span>
      </span>
    </Link>
  );
}

function ModeSwitch({ mode, disabled }: { mode: Mode; disabled: boolean }) {
  async function setMode(m: Mode) {
    try {
      await api("/settings", "PATCH", { mode: m });
      toast.success(`Modus: ${MODES.find((x) => x.value === m)?.label}`);
      refresh();
    } catch (e) {
      toast.error(errorText(e));
    }
  }
  return (
    <div role="radiogroup" aria-label="Betriebsmodus" className="glass-thick flex rounded-full border p-[3px]">
      {MODES.map((m) => (
        <button
          key={m.value}
          role="radio"
          aria-checked={mode === m.value}
          title={m.hint}
          disabled={disabled}
          onClick={() => mode !== m.value && setMode(m.value)}
          className={cn(
            "rounded-full px-3 py-1 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50",
            mode === m.value && "bg-white/[0.16] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.12),0_1px_3px_rgb(0_0_0/0.4)]",
          )}
        >
          {m.label}
        </button>
      ))}
    </div>
  );
}

function KillSwitch({ active }: { active: boolean }) {
  const [confirm, setConfirm] = useState(false);
  async function set(on: boolean) {
    try {
      await api("/kill-switch", "POST", { active: on });
      toast[on ? "warning" : "success"](on ? "Not-Aus aktiv: alle Automatisierungen gestoppt" : "Not-Aus aufgehoben");
      refresh();
    } catch (e) {
      toast.error(errorText(e));
    }
  }
  if (active)
    return (
      <>
        <Button size="sm" variant="outline" className="rounded-full border-danger/70 text-danger" onClick={() => setConfirm(true)}>
          <Power /> Not-Aus aufheben
        </Button>
        <Dialog open={confirm} onOpenChange={setConfirm}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Automatisierungen wieder starten?</DialogTitle>
              <DialogDescription>
                Geplante Agenten laufen danach wieder. Blockierte Aktionen bleiben blockiert und müssen bei Bedarf neu angestoßen werden.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" onClick={() => setConfirm(false)}>Abbrechen</Button>
              <Button onClick={() => { setConfirm(false); set(false); }}>Not-Aus aufheben</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </>
    );
  return (
    <Button size="sm" className="rounded-full bg-danger-fill text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.25)] hover:bg-danger-fill/90" onClick={() => set(true)} title="Stoppt sofort alle Automatisierungen und blockiert offene Aktionen">
      <OctagonX /> Not-Aus
    </Button>
  );
}

function Notifications({ data }: { data?: Overview }) {
  const unread = data?.unread_notifications ?? 0;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button size="icon-sm" variant="ghost" aria-label={`Benachrichtigungen, ${unread} ungelesen`} className="relative rounded-full">
          <Bell />
          {unread > 0 && <span className="absolute top-0.5 right-0.5 size-2 rounded-full bg-signal ring-2 ring-black" />}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-96 max-w-[90vw] rounded-xl">
        <DropdownMenuLabel className="flex items-center justify-between">
          Benachrichtigungen
          {unread > 0 && (
            <button className="text-xs font-normal text-muted-foreground underline-offset-2 hover:underline" onClick={async () => { await api("/notifications/read-all", "POST"); refresh("/overview", "/notifications"); }}>
              Alle als gelesen markieren
            </button>
          )}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {!data?.notifications.length && <div className="px-2 py-4 text-sm text-muted-foreground">Nichts Neues.</div>}
        {data?.notifications.map((n) => (
          <DropdownMenuItem key={n.id} asChild className="items-start">
            <Link href={n.link || "/"} className="flex flex-col items-start gap-0.5">
              <span className="flex w-full items-center gap-2">
                <span className={cn("size-1.5 shrink-0 rounded-full", n.read ? "bg-transparent" : n.level === "critical" ? "bg-danger" : n.level === "warning" ? "bg-signal" : "bg-live")} />
                <span className="flex-1 text-sm font-medium">{n.title}</span>
                <span className="text-xs text-muted-foreground">{when(n.created_at)}</span>
              </span>
              {n.message && <span className="line-clamp-2 pl-3.5 text-xs text-muted-foreground">{n.message}</span>}
            </Link>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function AccountBox() {
  const { profile, session, signOut } = useAuth();
  if (AUTH_MODE !== "supabase" || !session) return null;
  return (
    <div className="flex items-center gap-2 border-t border-sidebar-border px-2.5 pt-3">
      <div className="min-w-0 flex-1 text-xs">
        <div className="truncate font-medium">{profile?.full_name || session.user.email}</div>
        <div className="truncate text-muted-foreground">{profile?.role === "admin" ? "Betreiber" : "Nutzer"}</div>
      </div>
      <Button size="icon" variant="ghost" aria-label="Abmelden" title="Abmelden" onClick={() => void signOut()}>
        <LogOut />
      </Button>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { data, error } = useApi<Overview>("/overview", { refreshInterval: 15000 });
  const [open, setOpen] = useState(false);
  const pending = data?.pending_count ?? 0;

  return (
    <div className="flex min-h-dvh">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 p-2.5 lg:block">
        <div className="glass flex h-full flex-col gap-5 rounded-2xl border border-sidebar-border bg-sidebar px-2 py-3.5">
          <Brand />
          <NavList pending={pending} />
          <div className="mt-auto px-2.5 text-xs leading-relaxed text-muted-foreground">
            Läuft lokal auf deinem Rechner. Verbindliche Aktionen passieren nur mit deiner Freigabe.
          </div>
          <AccountBox />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center gap-2 px-4 py-2.5 before:pointer-events-none before:absolute before:inset-0 before:-z-10 before:bg-black/60 before:backdrop-blur-xl before:backdrop-saturate-150 after:pointer-events-none after:absolute after:inset-x-0 after:top-full after:h-5 after:bg-linear-to-b after:from-black/45 after:to-transparent lg:pr-6 lg:pl-2">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button size="icon" variant="ghost" className="glass-thick rounded-full border lg:hidden" aria-label="Menü öffnen">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 border-sidebar-border p-3">
              <SheetTitle className="sr-only">Navigation</SheetTitle>
              <div className="flex flex-col gap-6 pt-2">
                <Brand />
                <NavList pending={pending} onNavigate={() => setOpen(false)} />
              </div>
            </SheetContent>
          </Sheet>

          {data && <ModeSwitch mode={data.mode} disabled={data.kill_switch} />}
          {data?.simulation_mode && (
            <Link href="/settings#live" className="glass-thick sim-hatch rounded-full border border-sim/50 px-3 py-1 text-xs font-medium text-sim" title="Alle Bestellungen, Zahlungen und Veröffentlichungen sind Tests">
              Simulationsmodus
            </Link>
          )}
          {data && !data.simulation_mode && (
            <span className="glass-thick rounded-full border border-live/50 px-3 py-1 text-xs font-medium text-live">Live-Betrieb</span>
          )}
          {error && <span className="text-xs text-danger">{errorText(error)}</span>}

          <div className="ml-auto flex items-center gap-2">
            {pending > 0 && (
              <Link href="/automations" className="rounded-full bg-signal px-3 py-1 text-xs font-semibold text-signal-foreground shadow-[inset_0_1px_0_rgb(255_255_255/0.35)]">
                {pending} {pending === 1 ? "Freigabe wartet" : "Freigaben warten"}
              </Link>
            )}
            <div className="glass-thick flex items-center gap-1 rounded-full border p-1">
              <Notifications data={data} />
              {data && <KillSwitch active={data.kill_switch} />}
            </div>
          </div>
        </header>

        {data?.kill_switch && (
          <div className="mx-4 mb-2 rounded-xl border border-danger/45 bg-danger/12 px-4 py-2 text-sm text-danger backdrop-blur-xl lg:mr-6 lg:ml-2">
            Not-Aus ist aktiv. Keine Automatisierung läuft, offene Aktionen sind blockiert. Manuelle Analysen bleiben möglich.
          </div>
        )}

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 pt-3 pb-12 lg:pr-6 lg:pl-2">{children}</main>
      </div>
    </div>
  );
}
