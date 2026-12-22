import { Badge } from "@/components/ui/badge";
import type { Lang, VerifiableCredential } from "@/lib/api";
import { credentialState } from "@/lib/credential-state";
import { credentialStateLabel } from "@/lib/credential-label";

export { findCredentialFor, findCredentialsFor } from "@/lib/credential-state";

export function VerifiedBadge({ vc, lang }: { vc: VerifiableCredential; lang?: Lang }) {
  const state = credentialState(vc);
  const label = credentialStateLabel(state, lang);
  return (
    <Badge
      variant="default"
      title={`${label} · ${vc.supplier.name} (${vc.supplier.did})`}
      className={`gap-1 border ${state === "signed" ? "border-primary/20 bg-primary/10 text-primary" : state === "revoked" ? "border-red-200 bg-red-50 text-red-900" : "border-amber-300 bg-amber-50 text-amber-950"}`}
    >
      <span>{label} · {vc.supplier.name}</span>
    </Badge>
  );
}
