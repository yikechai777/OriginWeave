import { VerifiedBadge } from "@/components/VerifiedBadge";
import { VerifyButton } from "@/components/VerifyButton";
import { credentialState } from "@/lib/credential-state";
import type { Lang, VerifiableCredential } from "@/lib/api";
import { formatDate, formatDateTime, localizedRevocationReason } from "@/lib/format";
import { t } from "@/lib/i18n";

export function CredentialStatus({ vc, lang }: { vc: VerifiableCredential; lang?: Lang }) {
  const state = credentialState(vc);
  const from = vc.body.validFrom ?? vc.body.credentialSubject.certification?.issuedOn;
  const until = vc.body.validUntil ?? vc.body.credentialSubject.certification?.validUntil;
  return <div className="space-y-2 text-xs">
    <VerifiedBadge vc={vc} lang={lang} />
    {state === "revoked" && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-950">
      <p className="font-semibold">{t(lang, "credential.revoked")}</p>
      <p className="mt-1 leading-relaxed">{localizedRevocationReason(lang, vc.revocation_reason) || t(lang, "credential.noReason")}</p>
      {vc.revoked_at && <p className="mt-1 text-[11px] tabular-nums opacity-80">{t(lang, "credential.revokedAt", { date: formatDateTime(vc.revoked_at) })}</p>}
    </div>}
    {state === "expired" && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 leading-relaxed text-amber-950">
      <p className="font-semibold">{t(lang, "credential.expired")}</p>
      <p className="mt-1">{t(lang, "credential.expiredNote")}</p>
    </div>}
    {state === "not_yet_valid" && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 leading-relaxed text-amber-950">
      <p className="font-semibold">{t(lang, "credential.notYet")}</p>
      <p className="mt-1">{t(lang, "credential.notYetNote")}</p>
    </div>}
    {state === "unknown" && <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 leading-relaxed text-amber-950">{t(lang, "credential.unknownNote")}</p>}
    {(typeof from === "string" || typeof until === "string") && <p className="tabular-nums text-muted-foreground">
      {typeof from === "string" && t(lang, "credential.validFrom", { date: formatDate(from) })}
      {typeof from === "string" && typeof until === "string" && " · "}
      {typeof until === "string" && t(lang, "credential.validUntil", { date: formatDate(until) })}
    </p>}
    <VerifyButton jwt={vc.jwt} lang={lang} />
  </div>;
}
