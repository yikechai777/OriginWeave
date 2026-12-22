"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, FileText, Layers, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PassportForm } from "@/components/PassportForm";
import { PassportHistory } from "@/components/PassportHistory";
import { PassportQr, QrDownloadButton } from "@/components/PassportQr";
import { WorkspaceTasks } from "@/components/WorkspaceTasks";
import { ProductBatches } from "@/components/ProductBatches";
import { digitalLinkPath, type ProductIdentity } from "@/lib/api";
import { workspaceRequest, type WorkspacePage, type WorkspaceRecord } from "@/lib/workspace";

export function Workspace() {
  const ui = useSiteCopy();
  const [tab, setTab] = useState<"passports" | "products">("passports");
  const [page, setPage] = useState<WorkspacePage>();
  const [products, setProducts] = useState<ProductIdentity[]>([]);
  const [productTotal, setProductTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [filters, setFilters] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [editingDirty, setEditingDirty] = useState(false);
  const [editorEpoch, setEditorEpoch] = useState(0);
  const [withdrawing, setWithdrawing] = useState<WorkspaceRecord>();
  const [discarding, setDiscarding] = useState<WorkspaceRecord>();
  const [editing, setEditing] = useState<WorkspaceRecord>();
  const [viewing, setViewing] = useState<WorkspaceRecord>();
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setBusy(true); setError(""); setPage(undefined); setProducts([]); setProductTotal(0); setViewing(undefined); setDiscarding(undefined); setWithdrawing(undefined);
    const query = new URLSearchParams(filters); query.set("offset", String(offset)); query.set("limit", "12");
    if (tab === "passports") {
      if (status) query.set("status", status);
      workspaceRequest<WorkspacePage>(`/api/workspace/passports?${query}`, "GET", undefined, controller.signal).then(setPage)
        .catch(e => { if (!controller.signal.aborted) setError(e.message); }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    } else {
      // The product directory carries its total in the response header.
      import("@/lib/api").then(async ({ PUBLIC_API_BASE_URL }) => {
        const response = await fetch(`${PUBLIC_API_BASE_URL}/api/products/mine?${query}`, { credentials: "include", cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error(ui("Could not load your products."));
        setProducts(await response.json()); setProductTotal(Number(response.headers.get("X-Total-Count") ?? 0));
      }).catch(e => { if (!controller.signal.aborted) setError(e.message); }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    }
    return () => controller.abort();
  }, [tab, offset, filters, status, reload]);

  async function revise(record: WorkspaceRecord) {
    setBusy(true); setError("");
    try {
      const revision = await workspaceRequest<WorkspaceRecord>(`/api/dpp/${record.id}/revisions`, "POST");
      setEditing({ ...revision, product: record.product }); setViewing(undefined);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not start a revision.")); }
    finally { setBusy(false); }
  }
  async function discard() {
    if (!discarding || busy) return;
    setBusy(true); setError("");
    try {
      await workspaceRequest(`/api/dpp/${discarding.id}/discard`, "POST", { expected_revision: discarding.edit_revision });
      setDiscarding(undefined); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not discard this draft.")); }
    finally { setBusy(false); }
  }
  async function withdraw(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!withdrawing || busy) return;
    const data = new FormData(event.currentTarget); setBusy(true); setError("");
    try {
      await workspaceRequest(`/api/dpp/${withdrawing.id}/withdraw`, "POST", { expected_revision: withdrawing.edit_revision, reason: String(data.get("reason")).trim() });
      setWithdrawing(undefined); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Could not withdraw this passport.")); }
    finally { setBusy(false); }
  }
  function closeEditor() {
    if (editingDirty && !window.confirm(ui("Leave this draft without saving your changes?"))) return;
    setEditing(undefined); setEditingDirty(false); setReload(v => v + 1);
  }
  async function openTask(id: string, product: ProductIdentity) {
    setBusy(true); setError("");
    try {
      const record = await workspaceRequest<WorkspaceRecord>(`/api/dpp/${id}`);
      if (record.status !== "draft") throw new Error(ui("This draft is no longer editable. Refresh the workspace to see its current status."));
      setEditingDirty(false); setEditing({ ...record, product });
    } catch (failure) { setError(failure instanceof Error ? failure.message : ui("Could not open this draft.")); }
    finally { setBusy(false); }
  }
  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget);
    const query = new URLSearchParams();
    for (const field of ["gtin", "lot"]) {
      const value = String(data.get(field) ?? "").trim();
      if (value) query.set(field, value);
    }
    setFilters(query.toString()); setOffset(0);
  }
  if (editing) return <div className="px-5 pb-10 lg:px-10"><button className="mb-5 text-sm font-semibold text-primary hover:underline" onClick={closeEditor}>{ui("← Back to workspace")}</button><h1 className="mb-2 text-4xl">{ui("Edit draft · v")}{editing.version}</h1><p className="mb-6 text-sm text-muted-foreground">{ui("Published versions stay unchanged. This draft becomes public only when you publish it.")}</p><PassportForm key={`${editing.id}:${editorEpoch}`} initialRecord={editing} existingProduct={editing.product} onDirtyChange={setEditingDirty} onReload={record => { setEditing(record); setEditorEpoch(v => v + 1); setEditingDirty(false); }} onSaved={() => setReload(v => v + 1)} /></div>;
  const applied = new URLSearchParams(filters);
  const filtered = Boolean(filters || (tab === "passports" && status));
  const total = tab === "passports" ? page?.total ?? 0 : productTotal;
  return <div className="px-5 pb-10 lg:px-10">
    <header className="flex flex-wrap items-end justify-between gap-5 border-b pb-7 pt-5">
      <div><p className="mb-3 text-xs font-semibold uppercase tracking-[.18em] text-primary">{ui("Your product workspace")}</p><h1 className="text-5xl sm:text-6xl">{ui("Every product, together.")}</h1><p className="mt-4 max-w-2xl text-muted-foreground">{ui("Keep drafts private, publish when ready and preserve the story of every version.")}</p></div>
      <Link href="/create" className="forest-bg inline-flex items-center gap-2 rounded-lg px-4 py-3 text-sm font-semibold"><Plus size={16} /> {ui("Create a passport")}</Link>
    </header>
    <WorkspaceTasks reload={reload} onEdit={openTask} onProduct={gtin => { setTab("products"); setOffset(0); setFilters(new URLSearchParams({ gtin }).toString()); }} />
    <div className="my-6 flex gap-5 border-b text-sm font-semibold">{(["passports", "products"] as const).map(value => <button key={value} className={`flex items-center gap-2 border-b-2 pb-3 ${tab === value ? "border-primary text-primary" : "border-transparent text-muted-foreground"}`} onClick={() => { setTab(value); setOffset(0); setViewing(undefined); setFilters(""); }}>{value === "passports" ? <FileText size={16} /> : <Layers size={16} />}{value === "passports" ? ui("My passports") : ui("My products")}</button>)}</div>
    <form onSubmit={search} key={tab + ":" + filters} className="mb-6 flex flex-wrap items-end gap-3 rounded-lg border bg-card p-4 text-sm">
      <label className="grid min-w-0 gap-1.5">GTIN<input name="gtin" defaultValue={applied.get("gtin") ?? ""} className="min-w-0 max-w-full rounded border bg-background p-2" /></label>
      {tab === "passports" && <><label className="grid min-w-0 gap-1.5">{ui("Batch or lot")}<input name="lot" defaultValue={applied.get("lot") ?? ""} className="min-w-0 max-w-full rounded border bg-background p-2" /></label><label className="grid gap-1.5">{ui("Status")}<select value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }} className="rounded border bg-background p-2"><option value="">{ui("All versions")}</option><option value="draft">{ui("Drafts")}</option><option value="published">{ui("Published")}</option><option value="discarded">{ui("Discarded")}</option><option value="withdrawn">{ui("Withdrawn")}</option></select></label></>}
      <Button variant="outline" type="submit">{ui("Search")}</Button>
    </form>
    {withdrawing && <section aria-label={ui("Withdraw passport confirmation")} className="mb-5 space-y-4 rounded-xl border border-[#d4c8ab] bg-[#faf4e7] p-5"><h2 className="text-2xl">{ui("Withdraw this public passport?")}</h2><p className="text-sm leading-relaxed text-muted-foreground">{withdrawing.product.name} {ui("· Version")} {withdrawing.version}{ui(". The public link will show a withdrawal notice. Previous records, signed credentials and chain evidence stay in history. A new reviewed version is needed to publish again.")}</p><form onSubmit={withdraw} className="space-y-3"><label className="grid gap-2 text-sm font-medium">{ui("Public withdrawal reason")}<textarea name="reason" required minLength={3} maxLength={1000} rows={3} disabled={busy} className="min-w-0 rounded-lg border bg-card p-3" /></label><p className="text-xs text-muted-foreground">{ui("This reason is public. Do not include private contacts or confidential evidence.")}</p><div className="flex flex-wrap gap-3"><Button disabled={busy} type="submit">{ui("Withdraw passport")}</Button><Button disabled={busy} type="button" variant="outline" onClick={() => setWithdrawing(undefined)}>{ui("Keep published")}</Button></div></form></section>}
    {discarding && <section aria-label={ui("Discard draft confirmation")} className="mb-5 rounded-xl border border-[#d4c8ab] bg-[#faf4e7] p-5"><h2 className="text-2xl">{ui("Discard this draft?")}</h2><p className="mt-3 text-sm leading-relaxed text-muted-foreground">{discarding.product.name} {ui("· Version")} {discarding.version}{ui(". Discarded drafts stay in your private history and cannot be edited or published. Existing published passports stay available.")}</p><div className="mt-4 flex gap-3"><Button disabled={busy} onClick={discard}>{ui("Discard draft")}</Button><Button disabled={busy} variant="outline" onClick={() => setDiscarding(undefined)}>{ui("Keep draft")}</Button></div></section>}
    {error && <div role="alert" className="mb-5 whitespace-pre-line rounded-lg border border-destructive/30 p-4 text-sm text-destructive">{error}<button className="ms-3 underline" onClick={() => setReload(v => v + 1)}>{ui("Retry")}</button></div>}
    {busy ? <p role="status" className="py-8 text-sm text-muted-foreground">{ui("Loading your workspace…")}</p> : error ? null : total === 0 && filtered ? (
      <section aria-label={ui("Filtered results")} className="border-y py-7">
        <h2 className="text-2xl">{tab === "passports" ? ui("No passports match your filters.") : ui("No products match your filters.")}</h2>
        <button className="mt-4 underline" onClick={() => { setFilters(""); setStatus(""); setOffset(0); }}>{ui("Clear filters")}</button>
      </section>
    ) : total === 0 ? <section className="rounded-xl border bg-[#e8ece2] p-7"><h2 className="text-3xl">{ui("Start your product’s story.")}</h2><p className="mt-3 text-sm text-muted-foreground">{ui("Your products and saved drafts will appear here. You can save a draft before filling in every detail.")}</p><Link href="/create" className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-primary">{ui("Create your first passport")} <ArrowRight size={16} /></Link></section> : tab === "products" ? <div className="grid gap-4 md:grid-cols-2">{products.map(product => <article key={product.id} className="min-w-0 rounded-xl border bg-card p-5"><h2 className="wrap-anywhere text-2xl">{product.name}</h2><p className="mt-2 font-mono text-xs text-muted-foreground">{product.gtin}</p><p className="mt-2 text-sm text-muted-foreground">{product.manufacturer}</p><p className="mt-3 text-xs text-muted-foreground">{product.ownership_verified ? ui("Ownership reviewed") : ui("Ownership review required before publishing")}</p><div className="mt-5 flex flex-wrap gap-4 text-sm font-semibold text-primary"><Link href={`/create?product_id=${product.id}`} className="hover:underline">{ui("Add a batch →")}</Link><Link href={`/reviews?gtin=${product.gtin}`} className="hover:underline">{ui("Ownership review")}</Link></div><ProductBatches product={product} reload={reload} initialOpen={new URLSearchParams(filters).get("gtin") === product.gtin} onEdit={record => { setEditingDirty(false); setEditing(record); }} onView={setViewing} /></article>)}</div> : <ul className="divide-y rounded-xl border bg-card">{page?.items.map(record => <li key={record.id} className="flex flex-wrap items-center justify-between gap-4 p-5">
      <div className="min-w-0"><div className="mb-2 flex gap-2 text-xs"><span className={`rounded-full px-2 py-1 ${record.status === "draft" ? "bg-[#efe4ca] text-[#735b27]" : record.status === "discarded" ? "bg-muted text-muted-foreground" : "bg-[#e8ece2] text-primary"}`}>{record.status === "draft" ? ui("Private draft") : record.status === "discarded" ? ui("Discarded") : record.status === "withdrawn" ? ui("Withdrawn") : ui("Published")}</span><span className="py-1 text-muted-foreground">{ui("Version")} {record.version}</span></div><h2 className="wrap-anywhere text-2xl">{record.data.identification?.productName || record.product.name}</h2><p className="mt-2 wrap-anywhere text-xs text-muted-foreground">GTIN {record.product.gtin}{record.lot && ` · Batch ${record.lot}`}{record.serial && ` · Serial ${record.serial}`}</p></div>
      <div className="flex flex-wrap gap-x-4 gap-y-3 text-sm font-semibold text-primary"><Link href={`/create?product_id=${record.product_id}`} className="hover:underline">{ui("Add batch")}</Link>{record.can_edit && <button onClick={() => { setEditingDirty(false); setEditing(record); }} className="hover:underline">{ui("Edit draft")}</button>}{record.can_discard && <button onClick={() => setDiscarding(record)} className="hover:underline">{ui("Discard")}</button>}{record.status === "published" && <Link href={digitalLinkPath({ gtin: record.product.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined })} className="hover:underline">{ui("Open latest")}</Link>}{record.can_withdraw && <button onClick={() => setWithdrawing(record)} className="hover:underline">{ui("Withdraw")}</button>}{record.status === "withdrawn" && <Link href={digitalLinkPath({ gtin: record.product.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined })} className="hover:underline">{ui("Public notice")}</Link>}{record.can_revise && <button disabled={busy} onClick={() => revise(record)} className="hover:underline">{ui("Create revision")}</button>}<button onClick={() => setViewing(viewing?.id === record.id ? undefined : record)} className="hover:underline">{ui("View this version")}</button>{record.has_public_passport && <QrDownloadButton compact params={{ gtin: record.product.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined }} />}</div>
    </li>)}</ul>}
    {viewing && <section className="mt-6 rounded-xl border bg-card p-5"><div className="mb-4 flex items-center justify-between gap-3"><h2 className="text-2xl">{ui("Passport history")}</h2><button className="text-sm text-primary" onClick={() => setViewing(undefined)}>{ui("Close")}</button></div><PassportHistory key={viewing.id} record={viewing} />{viewing.status === "published" && <div className="mt-5 border-t pt-5"><p className="mb-4 text-sm text-muted-foreground">{ui("This product QR code opens the latest published version.")}</p><PassportQr params={{ gtin: viewing.product.gtin, lot: viewing.lot ?? undefined, serial: viewing.serial ?? undefined }} /></div>}</section>}
    <nav aria-label={ui("Workspace pages")} className="mt-6 flex items-center gap-5 text-sm text-primary"><Button variant="outline" disabled={busy || offset === 0} onClick={() => setOffset(Math.max(0, offset - 12))}>{ui("Previous")}</Button><span>{total} {tab === "passports" ? ui("versions") : ui("products")}</span><Button variant="outline" disabled={busy || offset + 12 >= total} onClick={() => setOffset(offset + 12)}>{ui("Next")}</Button></nav>
  </div>;
}
