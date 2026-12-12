"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Clock, LoaderCircle, ShieldX } from "lucide-react";

import { Shell } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { AUTH_MODE, AuthProvider, useAuth } from "@/lib/auth";

const PUBLIC_ROUTES = ["/login", "/registrieren"];

/** Centred glass card used by the login, registration and waiting screens. */
export function AuthCard({ title, description, children }: { title: string; description?: ReactNode; children?: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="glass-thick w-full max-w-sm rounded-2xl border p-6">
        <div className="mb-5 flex items-center gap-2.5">
          <span className="grid size-9 place-items-center rounded-xl bg-primary-fill text-sm font-bold text-white">D</span>
          <span className="text-sm font-semibold">DropAI</span>
        </div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{description}</p>}
        {children && <div className="mt-5">{children}</div>}
      </div>
    </main>
  );
}

function Gate({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { loading, session, profile, reload, signOut } = useAuth();
  const isPublic = PUBLIC_ROUTES.includes(path.replace(/\/$/, "") || "/");

  useEffect(() => {
    if (AUTH_MODE !== "supabase" || loading) return;
    if (!session && !isPublic) router.replace("/login");
    if (session && profile?.status === "approved" && isPublic) router.replace("/");
  }, [loading, session, profile, isPublic, router]);

  if (AUTH_MODE === "off") return isPublic ? <>{children}</> : <Shell>{children}</Shell>;

  if (AUTH_MODE === "missing") {
    return (
      <AuthCard
        title="Login noch nicht eingerichtet"
        description="Für diese Seite fehlt die Verbindung zu Supabase. Der Betreiber muss NEXT_PUBLIC_SUPABASE_URL und NEXT_PUBLIC_SUPABASE_ANON_KEY hinterlegen und die Seite neu bauen."
      />
    );
  }

  if (loading) {
    return (
      <main className="flex min-h-dvh items-center justify-center text-sm text-muted-foreground">
        <LoaderCircle className="mr-2 size-4 animate-spin" /> Anmeldung wird geprüft …
      </main>
    );
  }

  if (isPublic) return <>{children}</>;
  if (!session) return null; // redirecting to /login

  if (!profile || profile.status === "pending") {
    return (
      <AuthCard
        title="Freigabe ausstehend"
        description={
          <>
            Danke für deine Registrierung, {profile?.full_name || session.user.email}. Der Betreiber prüft deinen Zugang. Sobald er ihn
            bestätigt, kannst du die Seite nutzen.
          </>
        }
      >
        <div className="flex items-center gap-2 rounded-xl border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-warning">
          <Clock className="size-4 shrink-0" /> Status: wartet auf Freigabe
        </div>
        <div className="mt-4 flex gap-2">
          <Button className="flex-1" onClick={() => void reload()}>Erneut prüfen</Button>
          <Button variant="outline" onClick={() => void signOut()}>Abmelden</Button>
        </div>
      </AuthCard>
    );
  }

  if (profile.status === "rejected") {
    return (
      <AuthCard title="Zugang abgelehnt" description="Der Betreiber hat deine Registrierung nicht angenommen. Bei Fragen wende dich direkt an ihn.">
        <div className="flex items-center gap-2 rounded-xl border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
          <ShieldX className="size-4 shrink-0" /> Status: abgelehnt
        </div>
        <Button variant="outline" className="mt-4 w-full" onClick={() => void signOut()}>Abmelden</Button>
      </AuthCard>
    );
  }

  if (path.startsWith("/admin") && profile.role !== "admin") {
    return (
      <Shell>
        <div className="py-16 text-center text-sm text-muted-foreground">
          Nur der Betreiber hat Zugriff auf diesen Bereich. <Link className="text-primary underline" href="/">Zur Übersicht</Link>
        </div>
      </Shell>
    );
  }

  return <Shell>{children}</Shell>;
}

export function AuthGate({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <Gate>{children}</Gate>
    </AuthProvider>
  );
}
