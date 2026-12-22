"use client";

import { useEffect, useState } from "react";
import { Download, FileText, X } from "lucide-react";
import { attachmentFileUrl, type Lang, type PassportAttachment } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { attachmentKindLabel, t } from "@/lib/i18n";

function fileType(contentType: string) {
  if (contentType === "application/pdf") return "PDF";
  if (contentType === "image/png") return "PNG";
  if (contentType === "image/jpeg") return "JPG";
  if (contentType === "image/webp") return "WebP";
  return contentType.split("/").pop()?.toUpperCase() || "FILE";
}

export function PublicAttachments({ attachments, lang }: { attachments: PassportAttachment[]; lang?: Lang }) {
  const [preview, setPreview] = useState<PassportAttachment | null>(null);
  const items = attachments.filter(item => item.visibility === "public");

  useEffect(() => {
    if (!preview) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setPreview(null);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [preview]);

  if (!items.length) return <p className="text-sm text-muted-foreground">{t(lang, "attachments.empty")}</p>;

  return <>
    <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 xl:grid-cols-4">
      {items.map(item => {
        const isImage = item.content_type.startsWith("image/");
        return <article key={item.id} className="min-w-0 overflow-hidden rounded-lg border bg-background">
          {isImage ? <button type="button" onClick={() => setPreview(item)} className="block aspect-[4/3] w-full overflow-hidden bg-muted/60" aria-label={`${t(lang, "attachments.preview")}: ${item.name}`}>
            <img src={attachmentFileUrl(item.id)} alt={item.name} className="h-full w-full object-cover" loading="lazy" />
          </button> : <a href={attachmentFileUrl(item.id)} target="_blank" rel="noopener noreferrer" className="flex aspect-[4/3] items-center justify-center bg-muted/60" aria-label={item.name}>
            <FileText aria-hidden className="text-primary" size={26} />
          </a>}
          <div className="space-y-1.5 p-2.5">
            <p className="wrap-anywhere text-xs font-semibold leading-snug">{item.name}</p>
            <p className="text-[11px] text-muted-foreground">{fileType(item.content_type)} · {formatBytes(item.byte_size)}</p>
            <p className="text-[11px] text-muted-foreground">{attachmentKindLabel(lang, item.kind)}{item.is_cover && ` · ${t(lang, "attachments.cover")}`}</p>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
              <a href={attachmentFileUrl(item.id, true)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline">
                <Download aria-hidden size={12} /> {t(lang, "attachments.download")}
              </a>
              <details className="text-muted-foreground">
                <summary className="cursor-pointer">{t(lang, "attachments.fingerprint")}</summary>
                <p className="mt-1 break-all font-mono text-[9px] tabular-nums">{item.sha256}</p>
              </details>
            </div>
          </div>
        </article>;
      })}
    </div>

    {preview && <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label={preview.name} onClick={() => setPreview(null)}>
      <div className="max-h-[92vh] w-full max-w-4xl overflow-hidden rounded-xl border bg-card shadow-2xl" onClick={event => event.stopPropagation()}>
        <div className="flex items-center justify-between gap-3 border-b p-3">
          <div className="min-w-0"><p className="truncate text-sm font-semibold">{preview.name}</p><p className="text-[11px] text-muted-foreground">{fileType(preview.content_type)} · {formatBytes(preview.byte_size)}</p></div>
          <button type="button" onClick={() => setPreview(null)} className="rounded-md border p-1.5 text-muted-foreground hover:bg-muted" aria-label={t(lang, "attachments.close")}><X aria-hidden size={16} /></button>
        </div>
        <div className="flex max-h-[76vh] items-center justify-center bg-muted/40 p-3">
          <img src={attachmentFileUrl(preview.id)} alt={preview.name} className="max-h-[72vh] w-auto max-w-full object-contain" />
        </div>
        <div className="flex items-center justify-between gap-3 border-t p-3 text-xs">
          <span className="text-muted-foreground">{attachmentKindLabel(lang, preview.kind)}</span>
          <a href={attachmentFileUrl(preview.id, true)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"><Download aria-hidden size={13} /> {t(lang, "attachments.download")}</a>
        </div>
      </div>
    </div>}
  </>;
}
