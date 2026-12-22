import type { VerifiableCredential } from "./api";

export type CredentialState = "signed" | "revoked" | "expired" | "not_yet_valid" | "unknown";
export function credentialState(vc: VerifiableCredential, now = Date.now()): CredentialState {
  if (vc.status === "revoked" || vc.revoked_at) return "revoked";
  if (vc.status !== "active") return "unknown";
  if (vc.temporal_status === "expired") return "expired";
  if (vc.temporal_status === "not_yet_valid") return "not_yet_valid";
  if (vc.temporal_status !== "valid") return "unknown";
  const certificate = vc.body.credentialSubject.certification;
  const windows = [[vc.body.validFrom, false], [vc.body.validUntil, true], [certificate?.issuedOn, false], [certificate?.validUntil, true]] as const;
  for (const [value, until] of windows) {
    if (value === undefined) continue;
    if (typeof value !== "string") return "unknown";
    const stamp = Date.parse(value.length === 10 ? `${value}T${until ? "23:59:59.999" : "00:00:00.000"}Z` : value);
    if (!Number.isFinite(stamp)) return "unknown";
    if (until && stamp < now) return "expired";
    if (!until && stamp > now) return "not_yet_valid";
  }
  return "signed";
}

export function findCredentialsFor(credentials: VerifiableCredential[] | undefined, scheme: string | undefined, identifier: string | undefined) {
  if (!credentials || !scheme || !identifier) return [];
  return credentials.filter(vc => {
    const subject = vc.body.credentialSubject;
    return (subject.certificationScheme === scheme && subject.certificationId === identifier) ||
      (subject.certification?.scheme === scheme && subject.certification.identifier === identifier);
  });
}

export function findCredentialFor(credentials: VerifiableCredential[] | undefined, scheme: string | undefined, identifier: string | undefined) {
  const matches = findCredentialsFor(credentials, scheme, identifier);
  return matches.find(vc => credentialState(vc) === "signed") ?? matches[0];
}

export const CREDENTIAL_STATE_LABELS: Record<CredentialState, string> = {
  signed: "Supplier signed", revoked: "Revoked", expired: "Expired", not_yet_valid: "Not yet valid", unknown: "Status unavailable",
};
