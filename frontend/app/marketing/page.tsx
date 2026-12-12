"use client";

import { useMemo, useState } from "react";
import { toast } from "sonner";
import { BarChart3, Download, Film, ImageIcon, Loader2, Pencil, Send, Trash2 } from "lucide-react";

import { Empty, Loading, LoadError, Notice, PageHeader, Panel, Pill, StatusPill, useRunner } from "@/components/dropai";
import { AgentTaskButton, runTask } from "@/components/task-runner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { API_BASE, api, errorText, getToken, num, useApi } from "@/lib/api";
import { POST_STATUS, type Integration, type Post } from "@/lib/types";
import { cn } from "@/lib/utils";

const PLATFORMS: Record<string, string> = {
  tiktok: "TikTok",
  instagram_reels: "Instagram Reels",
  youtube_shorts: "YouTube Shorts",
  pinterest: "Pinterest",
  facebook: "Facebook",
};
// Which integration publishes which platform; TikTok has no API access → export only.
const PLATFORM_INTEGRATION: Record<string, string | null> = {
  tiktok: null,
  instagram_reels: "meta",
  facebook: "meta",
  pinterest: "pinterest",
  youtube_shorts: "youtube_upload",
};
const ANGLES: Record<string, string> = {
  problem_solution: "Problem → Lösung",
  demo: "Produkt-Demo",
  how_to: "Anleitung / Tipp",
  unboxing: "Ehrliches Unboxing",
};
const METRICS = [["views", "Aufrufe"], ["likes", "Likes"], ["comments", "Kommentare"], ["shares", "Geteilt"], ["clicks", "Link-Klicks"], ["orders", "Bestellungen"]];

async function downloadExport(post: Post) {
  try {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/posts/${post.id}/export`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!res.ok) throw new Error(`Export fehlgeschlagen (HTTP ${res.status})`);
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: `dropai-post-${post.id}-${post.platform}.zip` });
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    toast.error(errorText(e));
  }
}

function EditPost({ post, onClose }: { post: Post | null; onClose: () => void }) {
  const [f, setF] = useState<{ hook: string; caption: string; hashtags: string; scheduled_for: string; metrics: Record<string, string> } | null>(null);
  const { busy, run } = useRunner();
  const init = post && {
    hook: post.hook,
    caption: post.caption,
    hashtags: post.hashtags.join(" "),
    scheduled_for: post.scheduled_for ? post.scheduled_for.slice(0, 16) : "",
    metrics: Object.fromEntries(METRICS.map(([k]) => [k, post.metrics[k] != null ? String(post.metrics[k]) : ""])),
  };
  const v = f ?? init;
  return (
    <Dialog open={!!post} onOpenChange={(o) => { if (!o) { setF(null); onClose(); } }}>
      <DialogContent className="sm:max-w-2xl">
        {post && v && (
          <>
            <DialogHeader>
              <DialogTitle>Beitrag #{post.id} bearbeiten</DialogTitle>
              <DialogDescription>{PLATFORMS[post.platform] ?? post.platform}, Variante {post.variant}. Nach dem Speichern wird der Text erneut auf irreführende Aussagen geprüft.</DialogDescription>
            </DialogHeader>
            <div className="grid gap-3">
              <div className="grid gap-1"><Label htmlFor="e-hook">Hook (erste 2 Sekunden)</Label><Input id="e-hook" value={v.hook} onChange={(e) => setF({ ...v, hook: e.target.value })} /></div>
              <div className="grid gap-1"><Label htmlFor="e-cap">Beschreibung</Label><Textarea id="e-cap" rows={4} value={v.caption} onChange={(e) => setF({ ...v, caption: e.target.value })} /></div>
              <div className="grid gap-1"><Label htmlFor="e-tags">Hashtags (Leerzeichen getrennt, ohne #)</Label><Input id="e-tags" value={v.hashtags} onChange={(e) => setF({ ...v, hashtags: e.target.value })} /></div>
              <div className="grid gap-1"><Label htmlFor="e-when">Geplant für (UTC)</Label><Input id="e-when" type="datetime-local" value={v.scheduled_for} onChange={(e) => setF({ ...v, scheduled_for: e.target.value })} /></div>
              <fieldset className="grid gap-2 rounded-lg border p-3">
                <legend className="px-1 text-sm font-medium">Kennzahlen nach Veröffentlichung (aus der Plattform-Statistik abschreiben)</legend>
                <div className="grid grid-cols-3 gap-2">
                  {METRICS.map(([k, l]) => (
                    <div key={k} className="grid gap-1"><Label htmlFor={`m-${k}`} className="text-xs">{l}</Label>
                      <Input id={`m-${k}`} type="number" min={0} value={v.metrics[k]} onChange={(e) => setF({ ...v, metrics: { ...v.metrics, [k]: e.target.value } })} /></div>
                  ))}
                </div>
              </fieldset>
            </div>
            <DialogFooter>
              <Button disabled={busy !== null} onClick={async () => {
                const body = {
                  hook: v.hook, caption: v.caption,
                  hashtags: v.hashtags.split(/[\s,]+/).map((t) => t.replace(/^#/, "")).filter(Boolean),
                  scheduled_for: v.scheduled_for ? `${v.scheduled_for}:00Z` : null,
                  metrics: Object.fromEntries(Object.entries(v.metrics).filter(([, x]) => x !== "").map(([k, x]) => [k, Number(x)])),
                };
                const r = await run("save", () => api<Post>(`/posts/${post.id}`, "PATCH", body), (p) => p.compliance.status === "ok" ? "Gespeichert, keine Auffälligkeiten" : "Gespeichert – bitte Hinweise prüfen", ["/posts"]);
                if (r) { setF(null); onClose(); }
              }}>Speichern</Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function PostCard({ post, integrations, onEdit }: { post: Post; integrations?: Integration[]; onEdit: () => void }) {
  const { busy, run } = useRunner();
  const [ack, setAck] = useState(false);
  const integ = PLATFORM_INTEGRATION[post.platform];
  const connected = integ ? integrations?.find((i) => i.key === integ)?.status === "configured" : false;
  const needsAck = post.compliance.status === "review";
  const media = post.media_path;

  return (
    <article className="flex flex-col rounded-xl border bg-card">
      <header className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5 text-xs">
        <span className="text-sm font-semibold">{PLATFORMS[post.platform] ?? post.platform}</span>
        <Pill>Variante {post.variant}</Pill>
        <span className="text-muted-foreground">{ANGLES[post.angle] ?? post.angle}</span>
        <span className="ml-auto"><StatusPill status={post.status} labels={POST_STATUS} /></span>
      </header>
      <div className="flex flex-1 flex-col gap-3 p-4 text-sm">
        {media && (media.endsWith(".mp4") ? (
          <video src={media} controls className="max-h-72 w-full rounded-md bg-black" />
        ) : (
          // eslint-disable-next-line @next/next/no-img-element -- locally generated creative
          <img src={media} alt={`Creative für ${post.product_title}`} className="max-h-72 w-full rounded-md object-contain" />
        ))}
        <p className="text-base font-semibold leading-snug">{post.hook}</p>
        {post.script.length > 0 && (
          <ol className="space-y-1 text-xs text-muted-foreground">
            {post.script.map((s, i) => (
              <li key={i}><span className="text-foreground">Szene {i + 1}:</span> {s.visual} {s.text_overlay && <>– Text: „{s.text_overlay}“</>}</li>
            ))}
          </ol>
        )}
        <p className="whitespace-pre-line">{post.caption}</p>
        <p className="flex flex-wrap gap-x-2 text-xs text-muted-foreground">
          {post.hashtags.map((h) => <span key={h} title={`Quelle: ${post.hashtag_sources[h] ?? "unbekannt"}`}>#{h}</span>)}
        </p>
        {needsAck && (
          <Notice tone="signal" title="Werbetext prüfen">
            <ul className="list-disc pl-4">{post.compliance.findings.map((f, i) => <li key={i}>„{f.match}“: {f.message}</li>)}</ul>
          </Notice>
        )}
        {Object.keys(post.metrics).length > 0 && (
          <p className="text-xs text-muted-foreground">
            {METRICS.filter(([k]) => post.metrics[k] != null).map(([k, l]) => `${l} ${num(post.metrics[k])}`).join(", ")} ({post.metrics_source})
          </p>
        )}
        <p className="mt-auto text-xs text-muted-foreground">
          {post.product_title} · Kampagne {post.campaign} · Texte: {post.generated_by === "template" ? "Vorlage" : post.generated_by}
          {!integ && " · TikTok hat keine offene Posting-API: Export-Paket nutzen"}
          {integ && !connected && " · Plattform nicht verbunden: Export-Paket nutzen oder Zugang hinterlegen"}
        </p>
      </div>
      <footer className="flex flex-wrap items-center gap-2 border-t px-4 py-2.5">
        <Button size="sm" variant="ghost" onClick={onEdit}><Pencil /> Bearbeiten</Button>
        {post.kind === "video" ? (
          <Button size="sm" variant="ghost" disabled={busy !== null} onClick={() => run("v", () => runTask("video", "render", { post_id: post.id }))}>
            {busy === "v" ? <Loader2 className="animate-spin" /> : <Film />} {busy === "v" ? "Rendert (ca. 1 Min.)" : "Video rendern"}
          </Button>
        ) : (
          <Button size="sm" variant="ghost" disabled={busy !== null} onClick={() => run("i", () => runTask("marketing", "create_images", { campaign: post.campaign }))}>
            {busy === "i" ? <Loader2 className="animate-spin" /> : <ImageIcon />} Bild erzeugen
          </Button>
        )}
        <Button size="sm" variant="ghost" onClick={() => downloadExport(post)}><Download /> Export</Button>
        <Button size="icon-sm" variant="ghost" aria-label="Beitrag löschen" onClick={() => confirm("Beitrag löschen?") && run("d", () => api(`/posts/${post.id}`, "DELETE"), "Gelöscht", ["/posts"])}><Trash2 /></Button>
        {!["published", "exported", "awaiting_approval"].includes(post.status) && (
          <div className="ml-auto flex items-center gap-2">
            {needsAck && (
              <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> geprüft</label>
            )}
            <Button size="sm" disabled={busy !== null || (needsAck && !ack)}
              onClick={() => run("pub", () => api(`/posts/${post.id}/publish`, "POST", { compliance_ack: ack }), "Zur Freigabe vorgelegt", ["/"])}>
              <Send /> Veröffentlichen anfragen
            </Button>
          </div>
        )}
      </footer>
    </article>
  );
}

export default function MarketingPage() {
  const { data, error, isLoading } = useApi<Post[]>("/posts");
  const integrations = useApi<Integration[]>("/integrations");
  const [platform, setPlatform] = useState("");
  const [campaign, setCampaign] = useState("");
  const [editing, setEditing] = useState<Post | null>(null);
  const [analysis, setAnalysis] = useState<string | null>(null);

  const campaigns = useMemo(() => [...new Set((data ?? []).map((p) => p.campaign))], [data]);
  const list = (data ?? []).filter((p) => (!platform || p.platform === platform) && (!campaign || p.campaign === campaign));
  const byDay = new Map<string, Post[]>();
  for (const p of [...list].sort((a, b) => (a.scheduled_for ?? "9").localeCompare(b.scheduled_for ?? "9"))) {
    const d = p.scheduled_for ? new Date(p.scheduled_for).toLocaleDateString("de-DE", { weekday: "long", day: "2-digit", month: "long" }) : "Ohne Termin";
    byDay.set(d, [...(byDay.get(d) ?? []), p]);
  }

  return (
    <>
      <PageHeader title="Marketing-Studio" description="Organisch zuerst: Skripte, Hooks, Bilder und Videos mit A/B-Varianten. Jede Veröffentlichung braucht deine Freigabe; Bewertungen und Kundenstimmen werden nie erfunden.">
        <AgentTaskButton agent="marketing" task="plan_campaign" />
        <AgentTaskButton agent="video" task="render_pending" />
        <Button variant="outline" onClick={async () => { const r = await runTask("marketing", "analyze", {}); if (r) setAnalysis(r.summary); }}><BarChart3 /> Performance analysieren</Button>
      </PageHeader>

      {analysis && <div className="mb-4"><Notice tone="live" title="Auswertung">{analysis}</Notice></div>}

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <select aria-label="Plattform filtern" value={platform} onChange={(e) => setPlatform(e.target.value)} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
          <option value="">Alle Plattformen</option>
          {Object.entries(PLATFORMS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <select aria-label="Kampagne filtern" value={campaign} onChange={(e) => setCampaign(e.target.value)} className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
          <option value="">Alle Kampagnen</option>
          {campaigns.map((c) => <option key={c}>{c}</option>)}
        </select>
        <span className="text-sm text-muted-foreground">{list.length} Beiträge</span>
      </div>

      {isLoading && <Loading />}
      {error && <LoadError error={error} />}
      {data && !list.length && <Empty title="Noch keine Beiträge">Plane eine Kampagne für ein freigegebenes Produkt. DropAI erstellt dann einen Content-Kalender mit Varianten je Plattform.</Empty>}
      <div className="space-y-6">
        {[...byDay.entries()].map(([d, posts]) => (
          <section key={d}>
            <h2 className="mb-2 text-sm font-semibold text-muted-foreground">{d}</h2>
            <div className={cn("grid gap-3 md:grid-cols-2 2xl:grid-cols-3")}>
              {posts.map((p) => <PostCard key={p.id} post={p} integrations={integrations.data} onEdit={() => setEditing(p)} />)}
            </div>
          </section>
        ))}
      </div>
      <Panel className="mt-6" title="Bezahlte Werbung">
        <p className="text-sm text-muted-foreground">
          DropAI schaltet keine Anzeigen. Wenn organische Beiträge messbar funktionieren, kannst du sie selbst im Werbe-Manager der Plattform bewerben.
          Werbekosten trägst du unter Finanzen als Ausgabe ein, damit der echte Gewinn stimmt.
        </p>
      </Panel>
      <EditPost post={editing} onClose={() => setEditing(null)} />
    </>
  );
}
