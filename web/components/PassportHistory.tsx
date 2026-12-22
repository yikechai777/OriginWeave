"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import { useEffect, useMemo, useState } from "react";
import { Download, GitCompareArrows, History } from "lucide-react";
import { AttachmentPanel } from "@/components/AttachmentPanel";
import { Button } from "@/components/ui/button";
import { workspaceRequest, type WorkspaceRecord } from "@/lib/workspace";
import { diffPassportData, previewPassportValue } from "@/lib/passport-diff";

type HistoryPage = { items: WorkspaceRecord[]; total: number; limit: number; offset: number };
const inputClass = "min-h-10 min-w-0 w-full rounded-lg border bg-background px-3 py-2 text-sm";
const PAGE_SIZE = 25;

function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
function text(value: unknown) {
  return (typeof value === "string" && value.length > 0) || typeof value === "number" ? String(value) : "Not provided";
}
function date(value: string | null) {
  if (!value) return "Not published";
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? value : parsed.toLocaleString();
}
function label(record: WorkspaceRecord) {
  return `v${record.version} · ${record.status}`;
}

export function PassportHistory({ record }: { record: WorkspaceRecord }) {
  return <HistoryPanel key={`${record.id}:${record.updated_at}`} record={record} />;
}

function HistoryPanel({ record }: { record: WorkspaceRecord }) {
  const ui = useSiteCopy();
  const [page, setPage] = useState<HistoryPage>();
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(record);
  const [before, setBefore] = useState<WorkspaceRecord>();
  const [after, setAfter] = useState<WorkspaceRecord>();
  const [diffPage, setDiffPage] = useState(0);
  const [exportError, setExportError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setBusy(true); setError("");
    workspaceRequest<HistoryPage>(`/api/dpp/${encodeURIComponent(record.id)}/history?limit=${PAGE_SIZE}&offset=${offset}`, "GET", undefined, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return;
        setPage(result);
        const current = result.items.find(item => item.id === selected.id);
        if (current) setSelected(current);
      })
      .catch(failure => { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : ui("Could not load version history.")); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
    // Selection is intentionally independent of history pagination.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [record.id, offset, reload]);

  const comparison = useMemo(() => before && after ? diffPassportData(before.data, after.data) : undefined, [before, after]);
  const changes = comparison?.changes.slice(diffPage * PAGE_SIZE, (diffPage + 1) * PAGE_SIZE) ?? [];
  const selectable = page?.items ?? [];
  function choose(value: string, side: "before" | "after") {
    const item = selectable.find(item => item.id === value) ?? [before, after, selected].find(item => item?.id === value);
    if (side === "before") setBefore(item); else setAfter(item);
    setDiffPage(0);
  }

  function download() {
    setExportError("");
    try {
      const url = URL.createObjectURL(new Blob([JSON.stringify(selected, null, 2)], { type: "application/json;charset=utf-8" }));
      const link = document.createElement("a");
      link.href = url; link.download = `originweave-passport-v${selected.version}-${selected.id}.json`;
      document.body.appendChild(link); link.click(); link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { setExportError(ui("Could not download this version. Try again.")); }
  }

  const data = object(selected.data);
  const identity = object(data.identification);
  const composition = object(data.composition);
  const origin = object(data.origin);
  const manufacturing = object(data.manufacturing);
  const guidance = object(data.lifecycleGuidance);
  const materials = Array.isArray(composition.materials) ? composition.materials : [];
  const care = Array.isArray(guidance.careInstructions) ? guidance.careInstructions : [];
  const endOfLife = Array.isArray(guidance.endOfLifeOptions) ? guidance.endOfLifeOptions : [];

  return <div className="min-w-0 space-y-6">
    <section aria-label={ui("Passport version history")} className="rounded-xl border bg-[#e8ece2]/50 p-4 sm:p-5">
      <div className="mb-4 flex items-start gap-3"><History size={20} aria-hidden className="mt-1 shrink-0 text-primary" /><div><h3 className="text-2xl">{ui("Version history")}</h3><p className="mt-1 text-sm text-muted-foreground">{ui("One product identity, with each saved version kept in view.")}</p></div></div>
      {error && <p role="alert" className="mb-4 whitespace-pre-line text-sm text-destructive">{error}<button type="button" onClick={() => setReload(value => value + 1)} className="ms-3 font-semibold underline">{ui("Retry history")}</button></p>}
      {busy ? <p role="status" className="py-3 text-sm text-muted-foreground">{ui("Loading version history…")}</p> : !error && !selectable.length ? <p className="text-sm text-muted-foreground">{ui("No version history is available.")}</p> : !error && <ol className="max-h-80 space-y-2 overflow-y-auto overscroll-contain pe-1">
        {selectable.map(item => <li key={item.id} className={`rounded-lg border px-4 py-3 ${selected.id === item.id ? "border-primary/50 bg-card" : "border-transparent"}`}>
          <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-sm font-semibold">{ui("Version")} {item.version}<span className="ms-2 rounded-full bg-background px-2 py-1 text-xs font-normal capitalize">{item.status}</span></p><p className="mt-2 text-xs text-muted-foreground">{item.published_at ? `Published ${date(item.published_at)}` : `Updated ${date(item.updated_at)}`}</p></div><button type="button" onClick={() => { setSelected(item); setExportError(""); }} aria-pressed={selected.id === item.id} className="text-sm font-semibold text-primary underline-offset-4 hover:underline">{selected.id === item.id ? ui("Viewing this version") : ui("View version")}</button></div>
        </li>)}
      </ol>}
      {!!page?.total && <nav aria-label={ui("Version history pages")} className="mt-4 flex flex-wrap items-center gap-3 text-sm"><Button type="button" variant="outline" size="sm" disabled={busy || offset === 0} onClick={() => setOffset(value => Math.max(0, value - PAGE_SIZE))}>{ui("Previous versions")}</Button><span className="text-xs text-muted-foreground">{offset + 1}–{Math.min(offset + page.items.length, page.total)} {ui("of")} {page.total}</span><Button type="button" variant="outline" size="sm" disabled={busy || offset + PAGE_SIZE >= page.total} onClick={() => setOffset(value => value + PAGE_SIZE)}>{ui("More versions")}</Button></nav>}
    </section>

    <section aria-label={ui("Saved version details")} className="space-y-5 rounded-xl border bg-card p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="mb-1 text-xs font-semibold uppercase tracking-widest text-primary">{ui("Saved version")}</p><h3 className="wrap-anywhere text-3xl">{text(identity.productName)} · v{selected.version}</h3><p className="mt-2 text-sm text-muted-foreground">{selected.status === "published" ? ui("Published data is immutable. This is the saved version, not the latest public resolver view.") : selected.status === "draft" ? ui("This draft is private and may still change.") : ui("This draft has been discarded. Its saved data remains in your history.")}</p></div><Button type="button" variant="outline" onClick={download}><Download size={15} aria-hidden />{ui("Export version JSON")}</Button></div>
      {exportError && <p role="alert" className="text-sm text-destructive">{exportError}</p>}
      <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
        <div className="sm:col-span-2"><dt className="text-xs text-muted-foreground">{ui("Public update note")}</dt><dd className="mt-1 whitespace-pre-line">{selected.change_summary || ui("No update note supplied for this version.")}</dd></div>
        {([ ["GTIN", identity.gtin], [ui("Brand"), identity.brand], ["Batch / lot", selected.lot], [ui("Serial"), selected.serial], [ui("Manufactured in"), origin.countryOfManufacture], [ui("Manufacturing date"), manufacturing.manufacturingDate] ] as const).map(([name, value]) => <div key={name} className="min-w-0"><dt className="text-xs text-muted-foreground">{name}</dt><dd className="mt-1 wrap-anywhere">{text(value)}</dd></div>)}
      </dl>
      <div className="grid gap-5 border-t pt-4 sm:grid-cols-2"><div><h4 className="mb-2 text-lg">{ui("Materials")}</h4>{materials.length ? <ul className="space-y-1 text-sm">{materials.map((material, index) => { const item = object(material); return <li key={index} className="wrap-anywhere">{text(item.name)} · {typeof item.percentage === "number" ? `${item.percentage}%` : ui("Percentage not provided")}</li>; })}</ul> : <p className="text-sm text-muted-foreground">{ui("No materials saved.")}</p>}</div><div><h4 className="mb-2 text-lg">{ui("Care & end of life")}</h4>{care.length ? <ul className="space-y-1 text-sm">{care.map((item, index) => <li key={index} className="wrap-anywhere">{text(item)}</li>)}</ul> : <p className="text-sm text-muted-foreground">{ui("No care instructions saved.")}</p>}{endOfLife.length > 0 && <p className="mt-3 wrap-anywhere text-sm">{ui("End of life ·")} {endOfLife.map(text).join(", ")}</p>}</div></div>
      <dl className="space-y-2 border-t pt-4 text-xs text-muted-foreground"><div><dt className="font-semibold">{ui("Record ID")}</dt><dd className="mt-1 break-all font-mono">{selected.id}</dd></div><div><dt className="font-semibold">{ui("Saved / updated")}</dt><dd className="mt-1">{date(selected.created_at)} / {date(selected.updated_at)}</dd></div>{selected.previous_record_id && <div><dt className="font-semibold">{ui("Previous record ID")}</dt><dd className="mt-1 break-all font-mono">{selected.previous_record_id}</dd></div>}</dl>
      <details><summary className="cursor-pointer text-sm font-semibold text-primary">{ui("View exact saved passport JSON")}</summary><pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-background p-3 text-xs">{previewPassportValue(selected.data, 30000)}</pre><p className="mt-2 text-xs text-muted-foreground">{ui("Long previews are shortened. Export includes the complete saved data and version metadata, generated locally in your browser.")}</p></details>
    </section>

    <AttachmentPanel key={selected.id} recordId={selected.id} />

    <section aria-label={ui("Compare passport versions")} className="rounded-xl border bg-card p-4 sm:p-5">
      <div className="mb-4 flex items-start gap-3"><GitCompareArrows size={20} aria-hidden className="mt-1 shrink-0 text-primary" /><div><h3 className="text-2xl">{ui("Compare versions")}</h3><p className="mt-1 text-sm text-muted-foreground">{ui("Choose two versions of this identity. Only saved passport data is compared; keys keep their exact spelling and array entries are compared by position.")}</p></div></div>
      <div className="grid gap-3 sm:grid-cols-2">{(["before", "after"] as const).map(side => { const chosen = side === "before" ? before : after; return <label key={side} className="grid min-w-0 gap-1.5 text-sm font-medium">{side === "before" ? ui("Before version") : ui("After version")}<select aria-label={side === "before" ? ui("Before version") : ui("After version")} value={chosen?.id ?? ""} disabled={busy || !selectable.length} onChange={event => choose(event.target.value, side)} className={inputClass}><option value="">{ui("Choose a version")}</option>{chosen && !selectable.some(item => item.id === chosen.id) && <option value={chosen.id}>{label(chosen)} {ui("· another page")}</option>}{selectable.map(item => <option key={item.id} value={item.id}>{label(item)}</option>)}</select></label>; })}</div>
      <p className="mt-2 text-xs text-muted-foreground">{ui("Selections stay in place when you browse another history page. Paths use JSON Pointer notation; array positions start at 0.")}</p>
      {!comparison ? <p className="mt-5 rounded-lg bg-background p-4 text-sm text-muted-foreground">{ui("Choose a before and after version to see additions, removals and changes.")}</p> : <div className="mt-5 space-y-3" aria-live="polite">
        <p className="text-sm font-semibold">{before && label(before)} → {after && label(after)} · {comparison.changes.length}{comparison.truncated ? "+" : ""} {ui("changes")}</p>
        {comparison.truncated && <p className="rounded-lg border border-[#d2ba86] bg-[#f6edda] p-3 text-sm">{ui("Comparison stopped at 500 changes or 50,000 inspected nodes. The result is partial. Export both versions to inspect the complete data.")}</p>}
        {!comparison.changes.length && <p className="text-sm text-muted-foreground">{comparison.truncated ? ui("No changes found in the inspected portion.") : ui("No differences in the saved passport data.")}</p>}
        <ol className="space-y-3">{changes.map(change => <li key={`${change.kind}:${change.path}`} className="min-w-0 rounded-lg border p-3"><div className="mb-3 flex flex-wrap gap-2 text-xs"><span className="rounded bg-[#e8ece2] px-2 py-1 font-semibold capitalize text-primary">{change.kind}</span><code className="min-w-0 wrap-anywhere py-1">{change.path || "(root)"}</code></div><div className="grid min-w-0 gap-3 sm:grid-cols-2"><div className="min-w-0"><p className="mb-1 text-xs text-muted-foreground">{ui("Before")}</p><pre className="max-h-48 overflow-auto whitespace-pre-wrap break-all rounded bg-background p-2 text-xs">{change.kind === "added" ? ui("Field absent") : previewPassportValue(change.before)}</pre></div><div className="min-w-0"><p className="mb-1 text-xs text-muted-foreground">{ui("After")}</p><pre className="max-h-48 overflow-auto whitespace-pre-wrap break-all rounded bg-background p-2 text-xs">{change.kind === "removed" ? ui("Field absent") : previewPassportValue(change.after)}</pre></div></div></li>)}</ol>
        {comparison.changes.length > PAGE_SIZE && <nav aria-label={ui("Difference pages")} className="flex flex-wrap items-center gap-3"><Button type="button" variant="outline" size="sm" disabled={diffPage === 0} onClick={() => setDiffPage(value => value - 1)}>{ui("Previous changes")}</Button><span className="text-xs text-muted-foreground">{diffPage * PAGE_SIZE + 1}–{Math.min((diffPage + 1) * PAGE_SIZE, comparison.changes.length)} {ui("of")} {comparison.changes.length}</span><Button type="button" variant="outline" size="sm" disabled={(diffPage + 1) * PAGE_SIZE >= comparison.changes.length} onClick={() => setDiffPage(value => value + 1)}>{ui("More changes")}</Button></nav>}
        <p className="text-xs text-muted-foreground">{ui("Long values are shortened for display. Comparison does not validate product claims or signatures.")}</p>
      </div>}
    </section>
  </div>;
}
