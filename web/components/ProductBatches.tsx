"use client";
import { useSiteCopy } from "@/components/SiteLanguage";
import { useEffect, useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { QrDownloadButton } from "@/components/PassportQr";
import { digitalLinkPath, type ProductIdentity } from "@/lib/api";
import { workspaceRequest, type WorkspacePage, type WorkspaceRecord } from "@/lib/workspace";

export function ProductBatches({ product, initialOpen = false, reload, onEdit, onView }: { product: ProductIdentity; initialOpen?: boolean; reload: number; onEdit: (record: WorkspaceRecord) => void; onView: (record: WorkspaceRecord) => void }) {
  const ui = useSiteCopy();
  const [open, setOpen] = useState(initialOpen); const [offset, setOffset] = useState(0); const [page, setPage] = useState<WorkspacePage>(); const [error, setError] = useState("");
  useEffect(() => { if (initialOpen) setOpen(true); }, [initialOpen]);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController(); setPage(undefined); setError("");
    workspaceRequest<WorkspacePage>(`/api/products/${product.id}/batches?limit=6&offset=${offset}`, "GET", undefined, controller.signal).then(setPage).catch(error => { if (!controller.signal.aborted) setError(error.message); });
    return () => controller.abort();
  }, [open, product.id, offset, reload]);
  return <div className="mt-5 border-t pt-4"><button type="button" aria-expanded={open} className="text-sm font-semibold text-primary hover:underline" onClick={() => setOpen(value => !value)}>{open ? ui("Hide batches") : ui("Show batches & current versions")}</button>{open && <div className="mt-3 space-y-3">{error && <p role="alert" className="text-xs text-destructive">{error}</p>}{!page && !error && <p role="status" className="text-xs">{ui("Loading batches…")}</p>}{page?.total === 0 && <p className="text-xs text-muted-foreground">{ui("No batches saved. Add the first batch to start its passport.")}</p>}{page?.items.map(record => <div key={record.id} className="space-y-2 rounded-lg border bg-background p-3"><p className="wrap-anywhere text-sm font-semibold">{record.lot ? ui("Batch") + " " + record.lot : ui("Product-level passport")}{record.serial && ` · ${record.serial}`}</p><p className="text-xs text-muted-foreground">v{record.version} · {record.status === "draft" ? ui("Private draft · public version stays unchanged") : ui(record.status)}</p><div className="flex flex-wrap items-center gap-3 text-xs font-semibold text-primary">{record.can_edit && <button type="button" className="underline" onClick={() => onEdit(record)}>{ui("Edit draft")}</button>}<button type="button" className="underline" onClick={() => onView(record)}>{ui("Version history")}</button>{record.has_public_passport && <><Link className="underline" href={digitalLinkPath({ gtin: product.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined })}>{ui("Open passport")}</Link><QrDownloadButton compact params={{ gtin: product.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined }} /></>}</div></div>)}{page && page.total > 6 && <nav aria-label={`Batch pages for ${product.name}`} className="flex flex-wrap items-center gap-3"><Button type="button" variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(value => value - 6)}>{ui("Previous batches")}</Button><span className="text-xs">{page.total} {ui("identities")}</span><Button type="button" variant="outline" size="sm" disabled={offset + 6 >= page.total} onClick={() => setOffset(value => value + 6)}>{ui("More batches")}</Button></nav>}</div>}</div>;
}
