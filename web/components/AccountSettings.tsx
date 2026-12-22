"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import { useEffect, useState, type FormEvent } from "react";
import { KeyRound, Monitor, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useIdentity } from "@/components/AuthGate";
import { workspaceRequest } from "@/lib/workspace";

type Session = { id: string; created_at: string; expires_at: string; is_current: boolean; user_agent: string };
const field = "h-11 w-full min-w-0 rounded-lg border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10";
const date = (value: string) => new Date(value).toLocaleString();

export function AccountSettings() {
  const ui = useSiteCopy();
  const identity = useIdentity();
  const [sessions, setSessions] = useState<Session[]>();
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    const controller = new AbortController(); setLoadError(""); setSessions(undefined);
    workspaceRequest<{ items: Session[] }>("/api/auth/sessions", "GET", undefined, controller.signal)
      .then(result => setSessions(result.items)).catch(e => { if (!controller.signal.aborted) setLoadError(e.message); });
    return () => controller.abort();
  }, [reload]);

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return;
    const form = event.currentTarget, data = new FormData(form);
    if (data.get("new_password") !== data.get("confirmation")) { setError(ui("The new passwords don’t match.")); return; }
    setBusy(true); setError(""); setMessage("");
    try {
      await workspaceRequest("/api/auth/password/change", "POST", { current_password: data.get("current_password"), new_password: data.get("new_password") });
      form.reset(); setMessage(ui("Password updated. Your other sessions have been signed out, and this session has been renewed.")); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not update your password.")); }
    finally { setBusy(false); }
  }

  async function revoke(id?: string) {
    if (busy) return; setBusy(true); setError(""); setMessage("");
    try {
      const result = await workspaceRequest<{ signed_out?: boolean; revoked?: number }>(id ? `/api/auth/sessions/${id}` : "/api/auth/sessions/revoke-others", id ? "DELETE" : "POST");
      if (result.signed_out) { window.location.assign("/account"); return; }
      setMessage(id ? ui("Session signed out.") : `${result.revoked ?? 0} other sessions signed out.`); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not sign out this session.")); }
    finally { setBusy(false); }
  }

  return <div className="px-5 pb-10 lg:px-10">
    <header className="border-b pb-7 pt-5"><p className="mb-3 text-xs font-semibold uppercase tracking-[.18em] text-primary">{ui("Your account")}</p><h1 className="text-5xl sm:text-6xl">{ui("A safer workspace.")}</h1><p className="mt-4 max-w-2xl text-muted-foreground">{ui("Update your password and control where you’re signed in.")}</p></header>
    <section className="my-6 flex flex-wrap items-center gap-3 rounded-xl border bg-[#e8ece2] p-5"><ShieldCheck className="text-primary" aria-hidden /><div className="min-w-0"><p className="wrap-anywhere text-sm font-semibold">{identity?.email}</p><p className="mt-1 text-xs text-muted-foreground">{ui("Verified email ·")} {identity?.username}</p></div></section>
    {error && <p role="alert" className="mb-5 rounded-lg border border-destructive/30 p-4 text-sm text-destructive">{error}</p>}
    {message && <p role="status" className="mb-5 rounded-lg border border-primary/20 bg-primary/5 p-4 text-sm text-primary">{message}</p>}
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <section className="min-w-0 rounded-xl border bg-card p-5 sm:p-7"><KeyRound size={23} className="mb-4 text-primary" aria-hidden /><h2 className="text-3xl">{ui("Change password")}</h2><p className="mt-3 text-sm leading-relaxed text-muted-foreground">{ui("Changing your password renews this session, signs out every other session and invalidates pending recovery codes.")}</p>
        <form onSubmit={changePassword} onChange={() => setError("")} className="mt-6 space-y-4"><fieldset disabled={busy} className="min-w-0 space-y-4">
          <label className="grid gap-2 text-sm font-medium">{ui("Current password")}<input name="current_password" type="password" required maxLength={1024} autoComplete="current-password" className={field} /></label>
          <label className="grid gap-2 text-sm font-medium">{ui("New password")}<input name="new_password" type="password" required minLength={12} maxLength={1024} autoComplete="new-password" className={field} /><span className="text-xs font-normal text-muted-foreground">{ui("Use at least 12 characters.")}</span></label>
          <label className="grid gap-2 text-sm font-medium">{ui("Confirm new password")}<input name="confirmation" type="password" required minLength={12} maxLength={1024} autoComplete="new-password" className={field} /></label>
        </fieldset><Button type="submit" className="mt-2 w-full" disabled={busy}>{busy ? ui("Please wait…") : ui("Update password")}</Button></form>
      </section>
      <section className="min-w-0 rounded-xl border bg-card p-5 sm:p-7"><div className="flex flex-wrap items-start justify-between gap-4"><div><Monitor size={23} className="mb-4 text-primary" aria-hidden /><h2 className="text-3xl">{ui("Active sessions")}</h2></div><Button variant="outline" disabled={busy || !sessions?.some(item => !item.is_current)} onClick={() => revoke()}>{ui("Sign out other sessions")}</Button></div><p className="mt-3 text-sm leading-relaxed text-muted-foreground">{ui("Browser details are supplied by the client. Use the sign-in and expiry times to help identify a session.")}</p>
        {loadError ? <p role="alert" className="mt-5 text-sm text-destructive">{loadError}<button className="ms-3 underline" onClick={() => setReload(v => v + 1)}>{ui("Retry")}</button></p> : !sessions ? <p role="status" className="mt-5 text-sm text-muted-foreground">{ui("Loading sessions…")}</p> : <ul className="mt-5 divide-y">{sessions.map(session => <li key={session.id} className="space-y-3 py-4"><div className="flex flex-wrap items-center justify-between gap-3"><span className={`rounded-full px-2.5 py-1 text-xs ${session.is_current ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"}`}>{session.is_current ? ui("This session") : ui("Other session")}</span>{!session.is_current && <button disabled={busy} onClick={() => revoke(session.id)} className="text-sm font-semibold text-primary hover:underline">{ui("Sign out session")}</button>}</div><p className="wrap-anywhere text-xs leading-relaxed text-muted-foreground">{session.user_agent || ui("Browser details unavailable")}</p><dl className="grid gap-1 text-xs text-muted-foreground"><div><dt className="inline font-semibold">{ui("Signed in:")} </dt><dd className="inline">{date(session.created_at)}</dd></div><div><dt className="inline font-semibold">{ui("Expires:")} </dt><dd className="inline">{date(session.expires_at)}</dd></div></dl></li>)}</ul>}
      </section>
    </div>
  </div>;
}
