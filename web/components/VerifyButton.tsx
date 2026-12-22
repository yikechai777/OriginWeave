"use client";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { PUBLIC_API_BASE_URL, type Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

type Verification = { valid: boolean; signature_valid: boolean; platform_status: string; temporal_status: string; passport_status: string; issuer_verified: boolean; issuer: string | null; error: string | null };
export function VerifyButton({ jwt, lang }: { jwt: string; lang?: Lang }) {
  const [result, setResult] = useState<Verification>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { setResult(undefined); setError(""); }, [jwt]);
  async function run() {
    setBusy(true); setResult(undefined); setError("");
    try {
      const response = await fetch(`${PUBLIC_API_BASE_URL}/api/vc/verify`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jwt }), signal: AbortSignal.timeout(20000) });
      if (!response.ok) throw new Error(t(lang, "credential.verifyHttp", { status: response.status }));
      setResult(await response.json() as Verification);
    } catch (failure) { setError(failure instanceof Error ? failure.message : t(lang, "credential.verifyError")); }
    finally { setBusy(false); }
  }
  return <div className="passport-verification space-y-3 text-sm">
    <Button type="button" variant="outline" size="sm" onClick={run} disabled={busy} aria-busy={busy}>{busy ? t(lang, "credential.checking") : t(lang, "credential.check")}</Button>
    {error && <p role="alert" className="text-destructive">{error}</p>}
    {result && <div role="status" data-check={result.valid ? "passed" : "failed"} className="credential-check-result border bg-background p-4">
      <p className={`font-semibold ${result.valid ? "text-primary" : "text-[#8a6428]"}`}>{result.valid ? t(lang, "credential.pass") : t(lang, "credential.fail")}</p>
      <dl className="mt-3 grid gap-2 sm:grid-cols-2">
        <div><dt className="text-muted-foreground">{t(lang, "credential.signature")}</dt><dd>{result.signature_valid ? t(lang, "credential.sigMatch") : t(lang, "credential.sigFail")}</dd></div>
        <div><dt className="text-muted-foreground">{t(lang, "credential.platform")}</dt><dd>{result.platform_status === "active" ? t(lang, "credential.registered") : result.platform_status === "revoked" ? t(lang, "credential.revokedShort") : t(lang, "credential.unknownPlatform")}</dd></div>
        <div><dt className="text-muted-foreground">{t(lang, "credential.validity")}</dt><dd>{result.temporal_status === "valid" ? t(lang, "credential.within") : result.temporal_status === "expired" ? t(lang, "credential.expiredShort") : result.temporal_status === "not_yet_valid" ? t(lang, "credential.notYetShort") : t(lang, "credential.unknownValidity")}</dd></div>
        <div><dt className="text-muted-foreground">{t(lang, "credential.passport")}</dt><dd>{result.passport_status === "active" ? t(lang, "credential.published") : result.passport_status === "withdrawn" ? t(lang, "credential.withdrawn") : t(lang, "credential.noPassport")}</dd></div>
        <div><dt className="text-muted-foreground">{t(lang, "credential.issuer")}</dt><dd>{result.issuer_verified ? t(lang, "credential.reviewedIssuer") : t(lang, "credential.notApproved")}</dd></div>
      </dl>
      {result.issuer && <p className="mt-3 break-all font-mono text-xs text-muted-foreground"><bdi dir="ltr">{result.issuer}</bdi></p>}
      {result.error && <p className="mt-3 text-[#8a6428]">{result.error}</p>}
      <p className="mt-3 text-xs text-muted-foreground">{t(lang, "credential.proofNote")}</p>
    </div>}
  </div>;
}
