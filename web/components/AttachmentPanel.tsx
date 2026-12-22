"use client";
import { useSiteCopy, useSiteLocale } from "@/components/SiteLanguage";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Download, FileText, ImageIcon, LockKeyhole, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PUBLIC_API_BASE_URL, type Lang, type PassportAttachment } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { attachmentKindLabel, t } from "@/lib/i18n";
import { workspaceRequest, WorkspaceError } from "@/lib/workspace";

type Attachment = PassportAttachment;
export function AttachmentPanel({ recordId, editable = false, revision, onRevision, onBusy, onConflict, lang }: {
  recordId: string; editable?: boolean; revision?: number; onRevision?: (revision: number) => void;
  onBusy?: (busy: boolean) => void; onConflict?: (message: string) => void; lang?: Lang;
}) {
  const locale = useSiteLocale();
  lang ??= locale;
  const ui = useSiteCopy(lang);
  const [items, setItems] = useState<Attachment[]>();
  const [reload, setReload] = useState(0);
  const [targets, setTargets] = useState<{ path: string; label: string }[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [file, setFile] = useState<File>();
  const [kind, setKind] = useState<Attachment["kind"]>("product_image");
  const [visibility, setVisibility] = useState<Attachment["visibility"]>("private");
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<string>();
  const input = useRef<HTMLInputElement>(null);
  const url = (id: string, download = false) => `${PUBLIC_API_BASE_URL}/api/attachments/${id}/file${download ? "?download=true" : ""}`;
  useEffect(() => { onBusy?.(busy); }, [busy, onBusy]);
  useEffect(() => {
    const controller = new AbortController(); setItems(undefined); setError("");
    workspaceRequest<{ items: Attachment[]; edit_revision: number; claim_targets: { path: string; label: string }[] }>(`/api/dpp/${recordId}/attachments`, "GET", undefined, controller.signal)
      .then(result => { setItems(result.items); setTargets(result.claim_targets); }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [recordId, reload, revision]);
  function selectFile(event: ChangeEvent<HTMLInputElement>) { event.stopPropagation(); setFile(event.target.files?.[0]); setError(""); setNotice(""); }
  async function upload() {
    if (!file || !revision || busy) return;
    if (file.size > 5 * 1024 * 1024) { setError(ui("Files must be at most 5 MB.")); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const query = new URLSearchParams({ expected_revision: String(revision), kind, visibility });
      const response = await fetch(`${PUBLIC_API_BASE_URL}/api/dpp/${recordId}/attachments?${query}`, {
        method: "POST", credentials: "include", body: file,
        headers: { "X-Filename": encodeURIComponent(file.name), "Content-Type": file.type || "application/octet-stream" }, signal: AbortSignal.timeout(30000),
      });
      const result = await response.json();
      if (!response.ok) { if (response.status === 409) onConflict?.(result.detail); throw new Error(typeof result.detail === "string" ? result.detail : ui("The file could not be uploaded.")); }
      onRevision?.(result.edit_revision); setFile(undefined); if (input.current) input.current.value = "";
      setNotice(result.attachment.content_type.startsWith("image/") ? ui("File saved to this draft. Image metadata has been removed and the image optimized.") : ui("PDF saved to this draft. Check the document for confidential information before publishing.")); setReload(v => v + 1);
    } catch (e) { setError(e instanceof Error ? e.message : ui("Upload failed. Reload the saved draft before retrying if the result is uncertain.")); }
    finally { setBusy(false); }
  }
  async function remove(id: string) {
    if (!revision || busy) return; setBusy(true); setError("");
    try {
      const result = await workspaceRequest<{ edit_revision: number }>(`/api/attachments/${id}`, "DELETE", { expected_revision: revision });
      onRevision?.(result.edit_revision); setRemoving(undefined); setReload(v => v + 1); setNotice(ui("File removed from this draft. Published copies remain unchanged."));
    } catch (e) { const message = e instanceof Error ? e.message : ui("Could not remove the file."); setError(message); if (e instanceof WorkspaceError && e.status === 409) onConflict?.(message); }
    finally { setBusy(false); }
  }
  async function metadata(id: string, payload: object) {
    if (!revision || busy) return; setBusy(true); setError("");
    try {
      const result = await workspaceRequest<{ edit_revision: number }>(`/api/attachments/${id}/metadata`, "PUT", { expected_revision: revision, ...payload });
      onRevision?.(result.edit_revision); setReload(value => value + 1); setNotice(ui("File settings saved. Review the public preview before publishing."));
    } catch (failure) { const message = failure instanceof Error ? failure.message : ui("Could not update file settings."); setError(message); if (failure instanceof WorkspaceError && failure.status === 409) onConflict?.(message); }
    finally { setBusy(false); }
  }
  return <section aria-label={t(lang, "attachments.title")} className="min-w-0 space-y-4 rounded-xl border bg-card p-4 sm:p-5">
    <div><h3 className="text-2xl">{t(lang, "attachments.title")}</h3><p className="mt-2 text-sm leading-relaxed text-muted-foreground">{t(lang, "attachments.intro")}</p></div>
    {editable && <div className="space-y-3 rounded-lg border bg-background p-4">
      <div className="grid gap-3 sm:grid-cols-2"><label className="grid gap-1.5 text-sm font-medium">{ui("File category")}<select aria-label={ui("File category")} value={kind} disabled={busy} onChange={event => { event.stopPropagation(); setKind(event.target.value as Attachment["kind"]); }} className="min-h-10 min-w-0 rounded border bg-card px-3"><option value="product_image">{ui("Product image")}</option><option value="report">{ui("Test report")}</option><option value="certificate">{ui("Certificate")}</option></select></label>
        <label className="grid gap-1.5 text-sm font-medium">{ui("Visibility")}<select aria-label={ui("File visibility")} value={visibility} disabled={busy} onChange={event => { event.stopPropagation(); setVisibility(event.target.value as Attachment["visibility"]); }} className="min-h-10 min-w-0 rounded border bg-card px-3"><option value="private">{ui("Private · uploader and administrators")}</option><option value="public">{ui("Public after passport publication")}</option></select></label></div>
      <label className="grid min-w-0 gap-2 text-sm font-medium">{ui("Choose a file")}<input ref={input} aria-label={ui("Choose attachment file")} type="file" disabled={busy} accept={kind === "product_image" ? ".png,.jpg,.jpeg,.webp" : ".png,.jpg,.jpeg,.webp,.pdf"} onChange={selectFile} className="min-w-0 max-w-full text-xs file:me-3 file:rounded file:border file:bg-card file:px-3 file:py-2" /></label>
      <p className="text-xs leading-relaxed text-muted-foreground">{ui("PNG, JPEG and WebP; reports and certificates may also be PDF. Up to 5 MB each and 10 files per version. Private files are not shared with visitors or automatically handed to a new product owner.")}</p>
      {visibility === "public" && <p className="flex items-start gap-2 text-xs text-primary"><LockKeyhole size={14} className="mt-0.5 shrink-0" aria-hidden />{ui("Publishing this passport will make this file available to anyone. Check it for confidential information before uploading.")}</p>}
      <Button type="button" variant="outline" disabled={!file || busy} onClick={upload}><Upload size={15} />{busy ? ui("Saving file…") : ui("Upload to this draft")}</Button>
    </div>}
    {error && <p role="alert" className="text-sm text-destructive">{error}<button type="button" disabled={busy} className="ms-3 underline" onClick={() => setReload(v => v + 1)}>{ui("Reload files")}</button></p>}
    {notice && <p role="status" className="text-sm text-primary">{notice}</p>}
    {!items && !error && <p role="status" className="text-sm text-muted-foreground">{t(lang, "attachments.loading")}</p>}
    {items?.length === 0 && <p className="text-sm text-muted-foreground">{editable ? ui("No files saved to this version yet.") : t(lang, "attachments.empty")}</p>}
    <div className="grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-3">{items?.map(item => <article key={item.id} className="min-w-0 overflow-hidden rounded-lg border bg-background">
      {item.kind === "product_image" && item.content_type.startsWith("image/") ? <a href={url(item.id)} target="_blank" rel="noopener noreferrer"><img src={url(item.id)} alt={item.name} className="aspect-[4/3] w-full object-cover" loading="lazy" /></a> : <div className="px-4 pt-4 text-primary">{item.content_type.startsWith("image/") ? <ImageIcon aria-hidden /> : <FileText aria-hidden />}</div>}
      <div className="space-y-3 p-4"><p className="wrap-anywhere text-sm font-semibold">{item.name}</p><p className="text-xs text-muted-foreground">{attachmentKindLabel(lang, item.kind)} · {item.visibility === "public" ? t(lang, "attachments.public") : t(lang, "attachments.private")} · {formatBytes(item.byte_size)}</p>
        {item.is_cover && <p className="text-xs font-semibold text-primary">{t(lang, "attachments.cover")}</p>}
        {editable && item.kind === "product_image" && !item.is_cover && <div className="space-y-1"><Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => metadata(item.id, { visibility: "public", is_cover: true })}>{ui("Use as public passport cover")}</Button><p className="text-xs text-muted-foreground">{ui("Makes this image public and uses it as the first image on the public passport.")}</p></div>}
        {item.claim_links?.length > 0 && <ul className="space-y-1 text-xs">{item.claim_links.map(link => <li key={link.path} className={link.status === "current" ? "text-muted-foreground" : "text-amber-900"}>{link.label} · {link.status === "current" ? t(lang, "attachments.linked") : t(lang, "attachments.needsReview")}</li>)}</ul>}
        <a href={url(item.id, true)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-primary hover:underline"><Download size={14} /> {t(lang, "attachments.download")}</a>
        <details><summary className="cursor-pointer text-xs text-muted-foreground">{t(lang, "attachments.fingerprint")}</summary><p className="mt-2 break-all font-mono text-[10px]">SHA-256 {item.sha256}</p></details>
        {editable && <FileSettings key={`${item.id}:${revision}`} item={item} targets={targets} busy={busy} onSave={payload => metadata(item.id, payload)} />}
        {editable && <div>{removing !== item.id ? <button type="button" disabled={busy} className="text-xs text-destructive hover:underline" onClick={() => setRemoving(item.id)}>{ui("Remove from draft")}</button> : <div className="space-y-2 text-xs"><p>{ui("Remove this file from the draft?")}</p><div className="flex flex-wrap gap-3"><button type="button" disabled={busy} className="font-semibold text-destructive" onClick={() => remove(item.id)}>{ui("Confirm removal")}</button><button type="button" disabled={busy} onClick={() => setRemoving(undefined)}>{ui("Keep file")}</button></div></div>}</div>}
      </div>
    </article>)}</div>
  </section>;
}

function FileSettings({ item, targets, busy, onSave }: { item: Attachment; targets: { path: string; label: string }[]; busy: boolean; onSave: (payload: object) => Promise<void> }) {
  const ui = useSiteCopy();
  const [visibility, setVisibility] = useState(item.visibility);
  const [paths, setPaths] = useState(item.claim_links.map(link => link.path));
  return <details className="text-xs" onChange={event => event.stopPropagation()}><summary className="cursor-pointer font-semibold text-primary">{ui("Visibility & declaration links")}</summary><div className="mt-3 space-y-3">
    <label className="grid gap-1.5">{ui("Visibility")}<select aria-label={`Visibility for ${item.name}`} value={visibility} disabled={busy} onChange={event => setVisibility(event.target.value as Attachment["visibility"])} className="min-h-10 min-w-0 rounded border bg-card px-2"><option value="private">{ui("Private")}</option><option value="public">{ui("Public after publication")}</option></select></label>
    {visibility === "public" && item.visibility !== "public" && <p className="text-amber-900">{ui("This file will be available to everyone after publication.")}</p>}
    {item.kind !== "product_image" && <fieldset disabled={busy} className="space-y-2"><legend className="mb-2 font-semibold">{ui("Declarations supported by this file")}</legend>{targets.map(target => <label key={target.path} className="flex items-start gap-2"><input type="checkbox" checked={paths.includes(target.path)} onChange={event => setPaths(current => event.target.checked ? [...current, target.path] : current.filter(path => path !== target.path))} /><span className="min-w-0 wrap-anywhere">{target.label}</span></label>)}<p className="text-muted-foreground">{ui("Links refer to saved data. Save your draft details before linking documents. Saving these selections confirms them against the current saved declaration.")}</p></fieldset>}
    <Button type="button" variant="outline" size="sm" disabled={busy || paths.length > 10} onClick={() => onSave({ visibility, ...(item.kind !== "product_image" && { claim_paths: paths.filter(path => targets.some(target => target.path === path)) }) })}>{ui("Save file settings")}</Button>
    {paths.some(path => !targets.some(target => target.path === path)) && <p className="text-amber-900">{ui("Links to removed declarations will be cleared when you save.")}</p>}
  </div></details>;
}
