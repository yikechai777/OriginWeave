"use client";

import { useSiteLocale } from "@/components/SiteLanguage";
import { useState } from "react";
import { Download, QrCode } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { DigitalLinkParams, Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { publishedQrUrl } from "@/lib/passport-authoring";

type QrSize = "sm" | "md";

export function PassportQr({ params, disclosure = false, lang, size = "md" }: {
  params: DigitalLinkParams;
  disclosure?: boolean;
  lang?: Lang;
  size?: QrSize;
}) {
  const locale = useSiteLocale();
  lang ??= locale;
  if (!disclosure) return <QrContent params={params} lang={lang} size={size} />;

  return (
    <details className="relative ms-auto no-print">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-lg border bg-card px-2.5 py-1.5 text-xs font-semibold text-primary hover:bg-muted">
        <QrCode aria-hidden size={14} /> {t(lang, "qr.show")}
      </summary>
      <div className="absolute end-0 z-30 mt-2 w-56 rounded-lg border bg-card p-4 shadow-lg">
        <QrContent params={params} lang={lang} size="md" />
      </div>
    </details>
  );
}

export function QrDownloadButton({ params, compact = false, lang }: { params: DigitalLinkParams; compact?: boolean; lang?: Lang }) {
  const locale = useSiteLocale();
  lang ??= locale;
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);

  async function download() {
    setError("");
    setDownloading(true);
    try {
      const response = await fetch(publishedQrUrl(params, "png"), { signal: AbortSignal.timeout(10000) });
      if (!response.ok) throw new Error("QR download failed");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      const suffix = [params.gtin, params.lot, params.serial].filter(Boolean).map(
        (part) => part?.replace(/[^A-Za-z0-9._-]/g, "_"),
      ).join("-");
      link.href = url;
      link.download = `originweave-${suffix}-qr.png`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError(t(lang, "qr.error"));
    } finally {
      setDownloading(false);
    }
  }

  return <span className="inline-flex flex-col items-start gap-2"><Button type="button" variant="outline" size={compact ? "sm" : "default"} disabled={downloading} onClick={download}><Download aria-hidden />{downloading ? t(lang, "qr.downloading") : t(lang, "qr.download")}</Button>{error && <span role="alert" className="max-w-52 text-xs text-destructive">{error}</span>}</span>;
}

function QrContent({ params, lang, size }: { params: DigitalLinkParams; lang?: Lang; size: QrSize }) {
  const [imageFailed, setImageFailed] = useState(false);
  const pixels = size === "sm" ? 96 : 180;

  return (
    <div className={size === "sm" ? "flex flex-wrap items-center gap-3" : "space-y-3"}>
      {imageFailed ? <p className="text-sm text-muted-foreground">{t(lang, "qr.unavailable")}</p> : (
        <img src={publishedQrUrl(params, "svg")} alt={t(lang, "qr.alt")} width={pixels} height={pixels}
          className="rounded border bg-white p-2" loading="lazy" onError={() => setImageFailed(true)} />
      )}
      <QrDownloadButton params={params} lang={lang} compact={size === "sm"} />
    </div>
  );
}
