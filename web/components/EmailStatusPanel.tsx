"use client";
import { useEffect, useState } from "react";
import { Mail } from "lucide-react";
import { useIdentity } from "@/components/AuthGate";
import { Button } from "@/components/ui/button";
import { workspaceRequest } from "@/lib/workspace";

type MailStatus = { mode: string; configured: boolean; queued: boolean; counts_24h: Record<string, number>; pending: number; oldest_pending_at: string | null; max_attempts: number; recent: { id: string; status: string; attempts: number; error: string | null; created_at: string; sent_at: string | null }[] };
export function EmailStatusPanel() {
  const identity = useIdentity();
  const [data, setData] = useState<MailStatus>(); const [error, setError] = useState(""); const [reload, setReload] = useState(0);
  useEffect(() => {
    if (identity?.role !== "admin") return;
    const controller = new AbortController(); setError("");
    workspaceRequest<MailStatus>("/api/operations/email-status", "GET", undefined, controller.signal).then(setData).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [identity?.role, reload]);
  if (identity?.role !== "admin") return null;
  return <section aria-label="Email delivery" className="space-y-4 rounded-xl border bg-card p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="flex items-center gap-3 text-3xl"><Mail size={23} className="text-primary" />Email delivery</h2><Button variant="outline" onClick={() => setReload(v => v + 1)}>Refresh delivery</Button></div>
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {!data && !error && <p role="status" className="text-sm">Loading delivery status…</p>}
    {data && <>
      <p className={`rounded-lg border p-3 text-sm ${data.mode === "internal_test" ? "border-amber-300 bg-amber-50 text-amber-950" : "bg-primary/5 text-primary"}`}>{data.mode === "internal_test" ? "Internal test mailbox · external delivery is not enabled." : "External SMTP"} {data.configured ? "Transport configuration is present." : "Transport configuration needs attention."}</p>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[["Pending now", data.pending], ["SMTP accepted · 24h", data.counts_24h.sent ?? 0], ["Failed · 24h", data.counts_24h.failed ?? 0], ["Cancelled · 24h", data.counts_24h.cancelled ?? 0]].map(([label, value]) => <div key={label} className="rounded-lg border bg-background p-3"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="mt-2 text-lg font-semibold">{value}</dd></div>)}</dl>
      <p className="text-xs leading-relaxed text-muted-foreground">{data.queued ? `Encrypted queue · up to ${data.max_attempts} attempts. Expired and replaced codes are cancelled.` : "Inline delivery · queue statistics apply only to queued emails."} SMTP acceptance does not confirm inbox delivery. Addresses and codes are omitted from this log.</p>
      {data.oldest_pending_at && <p className="text-xs text-muted-foreground">Oldest pending: {new Date(data.oldest_pending_at).toLocaleString()}</p>}
      <ul className="divide-y text-xs">{data.recent.map(row => <li key={row.id} className="flex flex-wrap justify-between gap-2 py-2"><span>{row.status} · {row.attempts} attempts{row.error && ` · ${row.error}`}</span><span className="text-muted-foreground">{new Date(row.created_at).toLocaleString()}</span></li>)}</ul>
    </>}
  </section>;
}
