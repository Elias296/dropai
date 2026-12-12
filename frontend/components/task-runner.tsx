"use client";

import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Loader2, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, errorText, refresh, useApi } from "@/lib/api";
import type { AgentRun, AgentTask, Post, Product, Store } from "@/lib/types";

/** Runs an agent task and reports the outcome. Returns the run (or undefined on error). */
export async function runTask(agent: string, task: string, params: Record<string, unknown> = {}): Promise<AgentRun | undefined> {
  try {
    const run = await api<AgentRun>(`/agents/${agent}/run`, "POST", { task, params });
    if (run.status === "success") toast.success(run.summary || "Erledigt");
    else if (run.status === "blocked") toast.warning(run.summary || "Blockiert (Not-Aus aktiv?)");
    else toast.error(run.summary || "Fehlgeschlagen");
    await refresh();
    return run;
  } catch (e) {
    toast.error(errorText(e));
    return undefined;
  }
}

function useOptions(type: string) {
  const stores = useApi<Store[]>(type === "store" ? "/stores" : null);
  const products = useApi<Product[]>(type === "product" ? "/products" : null);
  const posts = useApi<Post[]>(type === "post" ? "/posts" : null);
  if (type === "store") return stores.data?.map((s) => ({ value: String(s.id), label: s.name }));
  if (type === "product") return products.data?.map((p) => ({ value: String(p.id), label: `${p.title} (#${p.id})` }));
  if (type === "post") return posts.data?.map((p) => ({ value: String(p.id), label: `#${p.id} ${p.platform}: ${p.hook.slice(0, 50)}` }));
  return undefined;
}

function ParamField({ p, value, onChange }: { p: AgentTask["params"][number]; value: string; onChange: (v: string) => void }) {
  const options = useOptions(p.type);
  const id = `param-${p.name}`;
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>
        {p.label}
        {p.required && <span className="text-signal"> *</span>}
      </Label>
      {options ? (
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="h-9 rounded-md border border-input bg-transparent px-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
        >
          <option value="">{p.required ? "Bitte wählen" : "– keine Auswahl –"}</option>
          {options.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      ) : (
        <Input id={id} type={p.type === "number" ? "number" : "text"} value={value} onChange={(e) => onChange(e.target.value)} />
      )}
    </div>
  );
}

export function TaskDialog({ agent, task, trigger, initial, onDone }: {
  agent: string; task: AgentTask; trigger?: ReactNode; initial?: Record<string, string>; onDone?: (run: AgentRun) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(task.params.map((p) => [p.name, initial?.[p.name] ?? (p.default == null ? "" : String(p.default))])),
  );
  const missing = task.params.filter((p) => p.required && !values[p.name]);

  async function submit() {
    setBusy(true);
    const params: Record<string, unknown> = {};
    for (const p of task.params) {
      const v = values[p.name];
      if (v === "" || v == null) continue;
      params[p.name] = p.type === "number" || p.type === "store" || p.type === "product" || p.type === "post" ? Number(v) : v;
    }
    const run = await runTask(agent, task.key, params);
    setBusy(false);
    if (run) {
      setOpen(false);
      onDone?.(run);
    }
  }

  if (!task.params.length)
    return (
      <Button size="sm" variant="outline" disabled={busy} onClick={async () => { setBusy(true); const r = await runTask(agent, task.key); setBusy(false); if (r) onDone?.(r); }}>
        {busy ? <Loader2 className="animate-spin" /> : <Play />} {task.label}
      </Button>
    );

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button size="sm" variant="outline">
            <Play /> {task.label}
          </Button>
        )}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{task.label}</DialogTitle>
          <DialogDescription>{task.description}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          {task.params.map((p) => (
            <ParamField key={p.name} p={p} value={values[p.name] ?? ""} onChange={(v) => setValues((s) => ({ ...s, [p.name]: v }))} />
          ))}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>Abbrechen</Button>
          <Button disabled={busy || missing.length > 0} onClick={submit}>
            {busy ? <Loader2 className="animate-spin" /> : <Play />} Starten
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** A task button looked up by agent/task key (for use outside the agents page). */
export function AgentTaskButton({ agent, task, initial, label, onDone }: {
  agent: string; task: string; initial?: Record<string, string>; label?: string; onDone?: (run: AgentRun) => void;
}) {
  const { data } = useApi<{ key: string; tasks: AgentTask[] }[]>("/agents");
  const t = data?.find((a) => a.key === agent)?.tasks.find((x) => x.key === task);
  if (!t) return null;
  const shown = label ? { ...t, label } : t;
  return <TaskDialog agent={agent} task={shown} initial={initial} onDone={onDone} />;
}
