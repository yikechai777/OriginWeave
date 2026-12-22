"use client";
import { useEffect, useState } from "react";
import { PUBLIC_API_BASE_URL, type Lang } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { t } from "@/lib/i18n";
import { Button } from "@/components/ui/button";

type Releases = { total: number; items: { version: number; status: string; published_at: string | null; change_summary: string | null }[] };
export function ReleaseNotes({ recordId, lang }: { recordId: string; lang?: Lang }) {
  const [open, setOpen] = useState(false); const [offset, setOffset] = useState(0); const [data, setData] = useState<Releases>(); const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController(); setData(undefined); setError("");
    fetch(`${PUBLIC_API_BASE_URL}/api/dpp/${recordId}/releases?limit=5&offset=${offset}`, { cache: "no-store", signal: controller.signal }).then(async response => { if (!response.ok) throw new Error(t(lang, "release.error")); return response.json(); }).then(setData).catch(error => { if (!controller.signal.aborted) setError(error.message); });
    return () => controller.abort();
  }, [open, offset, recordId, lang]);
  return <details className="mx-auto mt-5 max-w-[660px] rounded-lg border bg-card p-4" onToggle={event => setOpen(event.currentTarget.open)}><summary className="cursor-pointer text-sm font-semibold text-primary">{t(lang, "release.title")}</summary><p className="mt-3 text-xs text-muted-foreground">{t(lang, "release.intro")}</p>{error && <p role="status" className="mt-3 text-sm text-muted-foreground">{error}</p>}{!data && !error && open && <p className="mt-3 text-sm">{t(lang, "release.loading")}</p>}<ol className="mt-3 divide-y text-sm">{data?.items.map(item => <li key={item.version} className="space-y-2 py-3"><p className="font-semibold">{t(lang, "release.version", { version: item.version })}{item.published_at && ` · ${formatDate(item.published_at)}`}</p><p className="whitespace-pre-line text-muted-foreground">{item.status === "withdrawn" ? t(lang, "release.withdrawn") : item.change_summary || t(lang, "release.noNote")}</p></li>)}</ol>{data && data.total > 5 && <nav aria-label={t(lang, "release.title")} className="flex flex-wrap gap-3"><Button type="button" variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(value => value - 5)}>{t(lang, "release.newer")}</Button><Button type="button" variant="outline" size="sm" disabled={offset + 5 >= data.total} onClick={() => setOffset(value => value + 5)}>{t(lang, "release.older")}</Button></nav>}</details>;
}
