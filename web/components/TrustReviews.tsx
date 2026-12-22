"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import { useEffect, useState, type FormEvent } from "react";
import { useIdentity } from "@/components/AuthGate";
import { Button } from "@/components/ui/button";
import { workspaceRequest } from "@/lib/workspace";

type Review = { id: string; gtin?: string; supplier_id?: string; legal_name: string; contact: string; evidence: string; evidence_url: string | null; registration_id: string | null; status: string; review_reason: string | null; created_at: string; reviewed_at: string | null; is_own_submission: boolean };
type ReviewPage = { items: Review[]; total: number; limit: number; offset: number };
type Supplier = { id: string; name: string; verification_status: string };
const inputClass = "min-h-11 w-full min-w-0 rounded-lg border bg-background px-3 py-2 text-sm outline-none focus:border-primary";

export function TrustReviews({ initialGtin = "" }: { initialGtin?: string }) {
  const ui = useSiteCopy();
  const identity = useIdentity();
  const admin = identity?.role === "admin";
  const supplierAccess = admin || identity?.role === "issuer";
  const [tab, setTab] = useState<"claims" | "supplier-reviews">(identity?.role === "issuer" ? "supplier-reviews" : "claims");
  const [page, setPage] = useState<ReviewPage>();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError(""); setPage(undefined);
    const query = new URLSearchParams({ limit: "12", offset: String(offset), ...(status && { status }) });
    Promise.all([
      workspaceRequest<ReviewPage>(`/api/${tab}?${query}`, "GET", undefined, controller.signal),
      tab === "supplier-reviews" ? workspaceRequest<Supplier[]>("/api/supplier-reviews/eligible", "GET", undefined, controller.signal) : Promise.resolve([]),
    ]).then(([result, eligible]) => { setPage(result); setSuppliers(eligible); })
      .catch(e => { if (!controller.signal.aborted) setError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [tab, offset, status, reload]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return;
    const form = event.currentTarget, data = new FormData(form);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    const payload = { legal_name: text("legal_name"), contact: text("contact"), evidence: text("evidence"),
      ...(text("evidence_url") && { evidence_url: text("evidence_url") }), ...(text("registration_id") && { registration_id: text("registration_id") }),
      ...(tab === "claims" ? { gtin: text("gtin") } : { supplier_id: text("supplier_id") }),
    };
    setBusy(true); setError(""); setMessage("");
    try {
      await workspaceRequest(`/api/${tab}`, "POST", payload); form.reset(); setOffset(0); setStatus(""); setReload(v => v + 1);
      setMessage(ui("Evidence submitted. An administrator other than the submitter must review it. Submission does not grant publishing or signing rights."));
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not submit evidence.")); }
    finally { setBusy(false); }
  }

  async function review(event: FormEvent<HTMLFormElement>, row: Review) {
    event.preventDefault(); if (busy) return;
    const data = new FormData(event.currentTarget);
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    if (!submitter || !["approve", "reject"].includes(submitter.value)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await workspaceRequest(`/api/${tab}/${row.id}/review`, "POST", { decision: submitter.value, reason: String(data.get("reason")).trim() });
      setMessage(ui("Review saved with its reason and operator audit trail.")); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not save the review.")); }
    finally { setBusy(false); }
  }

  return <div className="space-y-6">
    <nav aria-label={ui("Review type")} className="flex flex-wrap gap-5 border-b text-sm font-semibold">{([...(identity?.role !== "issuer" ? ["claims"] : []), ...(supplierAccess ? ["supplier-reviews"] : [])] as ("claims" | "supplier-reviews")[]).map(value => <button key={value} type="button" className={`border-b-2 pb-3 ${tab === value ? "border-primary text-primary" : "border-transparent text-muted-foreground"}`} onClick={() => { setTab(value); setOffset(0); setStatus(""); setMessage(""); }}>{value === "claims" ? ui("GTIN ownership") : ui("Supplier organizations")}</button>)}</nav>
    {error && <p role="alert" className="whitespace-pre-line rounded-lg border border-destructive/30 p-4 text-sm text-destructive">{error}<button type="button" className="ms-3 underline" onClick={() => setReload(v => v + 1)}>{ui("Reload reviews")}</button></p>}
    {message && <p role="status" className="rounded-lg border border-primary/20 bg-primary/5 p-4 text-sm text-primary">{message}</p>}
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,.85fr)_minmax(0,1.15fr)]">
      <section className="min-w-0 rounded-xl border bg-card p-5 sm:p-6"><h2 className="text-3xl">{tab === "claims" ? ui("Connect your organization to a GTIN.") : ui("Submit supplier evidence.")}</h2>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{tab === "claims" ? ui("You can apply even when the code has already been registered. Review checks account ownership evidence; it does not certify product quality.") : ui("Only assigned supplier representatives and administrators may submit. Organization approval and signing permission are separate requirements.")}</p>
        <form key={tab} onSubmit={submit} className="mt-5 space-y-4"><fieldset disabled={busy} className="min-w-0 space-y-4">
          {tab === "claims" ? <label className="grid gap-2 text-sm font-medium">GTIN<input name="gtin" required pattern="(?:[0-9]{8}|[0-9]{12}|[0-9]{13}|[0-9]{14})" maxLength={14} inputMode="numeric" defaultValue={initialGtin} className={inputClass} /></label> : <label className="grid gap-2 text-sm font-medium">{ui("Supplier")}<select aria-label={ui("Supplier organization")} name="supplier_id" required defaultValue="" className={inputClass}><option value="" disabled>{ui("Select your assigned supplier")}</option>{suppliers.map(row => <option key={row.id} value={row.id}>{row.name} · {row.verification_status}</option>)}</select></label>}
          <label className="grid gap-2 text-sm font-medium">{ui("Legal organization name")}<input name="legal_name" minLength={2} maxLength={255} required className={inputClass} /></label>
          <label className="grid gap-2 text-sm font-medium">{ui("Contact details")}<input name="contact" minLength={3} maxLength={254} required className={inputClass} /></label>
          <label className="grid gap-2 text-sm font-medium">{ui("Registration identifier (optional)")}<input name="registration_id" maxLength={255} className={inputClass} /></label>
          <label className="grid gap-2 text-sm font-medium">{ui("Ownership evidence")}<textarea name="evidence" minLength={10} maxLength={10000} required rows={4} className={inputClass} /></label>
          <label className="grid gap-2 text-sm font-medium">{ui("HTTPS evidence link (optional)")}<input name="evidence_url" type="url" pattern="https://.*" maxLength={2048} className={inputClass} /></label>
        </fieldset><p className="text-xs leading-relaxed text-muted-foreground">{ui("Evidence and contacts remain private to the permitted reviewers. An approved transfer withdraws the previous publisher’s public records; their private drafts and files stay isolated.")}</p><Button type="submit" disabled={busy || (tab === "supplier-reviews" && !suppliers.length)}>{busy ? ui("Saving…") : ui("Submit for review")}</Button></form>
      </section>
      <section className="min-w-0 space-y-4"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-3xl">{admin ? ui("Review queue") : ui("Your submissions")}</h2><label className="flex items-center gap-2 text-sm">{ui("Status")}<select aria-label={ui("Review status filter")} value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }} className="rounded-lg border bg-card p-2"><option value="">{ui("All")}</option>{["pending", "approved", "rejected", "superseded"].map(value => <option key={value} value={value}>{ui(value)}</option>)}</select></label></div>
        {loading ? <p role="status" className="text-sm text-muted-foreground">{ui("Loading reviews…")}</p> : page?.items.length === 0 ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">{ui("No submissions match this filter.")}</p> : page?.items.map(row => <article key={row.id} className="min-w-0 space-y-3 rounded-xl border bg-card p-5"><div className="flex flex-wrap justify-between gap-2"><h3 className="wrap-anywhere text-2xl">{row.legal_name}</h3><span className="h-fit rounded-full bg-primary/10 px-2.5 py-1 text-xs text-primary">{ui(row.status)}</span></div><p className="break-all font-mono text-xs text-muted-foreground">{row.gtin ?? row.supplier_id}</p><p className="whitespace-pre-wrap wrap-anywhere text-sm">{row.evidence}</p><p className="wrap-anywhere text-xs text-muted-foreground">{ui("Contact:")} {row.contact}{row.registration_id && ` · Registration: ${row.registration_id}`}</p>{row.evidence_url && <a href={row.evidence_url} target="_blank" rel="noopener noreferrer" className="inline-block wrap-anywhere text-sm font-semibold text-primary underline">{ui("Open submitted evidence")}</a>}<p className="text-xs text-muted-foreground">{ui("Submitted")} {new Date(row.created_at).toLocaleString()}</p>{row.review_reason && <div className="rounded-lg bg-background p-3 text-sm"><strong>{ui("Review decision")}</strong><p className="mt-1 whitespace-pre-wrap wrap-anywhere text-muted-foreground">{row.review_reason}</p></div>}
          {admin && row.status === "pending" && (row.is_own_submission ? <p className="text-xs text-muted-foreground">{ui("Another administrator must review your submission.")}</p> : <form onSubmit={event => review(event, row)} className="space-y-3 border-t pt-3"><label className="grid gap-2 text-sm font-medium">{ui("Decision reason")}<textarea name="reason" minLength={3} maxLength={2000} required rows={2} className={inputClass} disabled={busy} /></label><div className="flex flex-wrap gap-3"><Button type="submit" name="decision" value="approve" disabled={busy}>{ui("Approve")}</Button><Button type="submit" name="decision" value="reject" variant="outline" disabled={busy}>{ui("Reject")}</Button></div></form>)}
        </article>)}
        {page && <nav aria-label={ui("Review pages")} className="flex items-center gap-4 text-sm text-primary"><Button variant="outline" disabled={busy || loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - 12))}>{ui("Previous")}</Button><span>{page.total} {ui("submissions")}</span><Button variant="outline" disabled={busy || loading || offset + 12 >= page.total} onClick={() => setOffset(offset + 12)}>{ui("Next")}</Button></nav>}
      </section>
    </div>
  </div>;
}
