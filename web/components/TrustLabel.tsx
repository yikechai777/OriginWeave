"use client";

import { useEffect, useState } from "react";
import { BadgeCheck, Info } from "lucide-react";
import { PUBLIC_API_BASE_URL, type Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

type Ownership = { gtin: string; ownership_verified: boolean; legal_name: string | null };

export function TrustLabel({ gtin, lang }: { gtin: string; lang?: Lang }) {
  const [result, setResult] = useState<Ownership>();
  const [failedGtin, setFailedGtin] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    fetch(`${PUBLIC_API_BASE_URL}/api/trust/products/${encodeURIComponent(gtin)}`, { cache: "no-store", signal: controller.signal })
      .then(async response => { if (!response.ok) throw new Error("Unable to load ownership status"); return response.json() as Promise<Ownership>; })
      .then(value => { if (!controller.signal.aborted) { setResult(value); setFailedGtin(""); } })
      .catch(() => { if (!controller.signal.aborted) setFailedGtin(gtin); });
    return () => controller.abort();
  }, [gtin]);
  const current = result?.gtin === gtin ? result : undefined;
  return <section aria-label={t(lang, "trust.reviewed")} className="min-w-0 rounded-lg border bg-card px-4 py-3 text-sm">
    <div className="flex items-start gap-2 font-semibold text-primary">
      {current?.ownership_verified ? <BadgeCheck size={18} className="mt-0.5 shrink-0" aria-hidden /> : <Info size={18} className="mt-0.5 shrink-0" aria-hidden />}
      <p className="min-w-0 break-words">{failedGtin === gtin ? t(lang, "trust.unavailable") : !current ? t(lang, "trust.checking") : current.ownership_verified ? t(lang, "trust.reviewed") : t(lang, "trust.self")}
        {current?.ownership_verified && current.legal_name && <span className="mt-1 block font-normal">{current.legal_name}</span>}
      </p>
    </div>
    <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{current && !current.ownership_verified ? t(lang, "trust.selfNote") : t(lang, "trust.reviewedNote")}</p>
  </section>;
}
