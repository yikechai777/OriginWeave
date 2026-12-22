import type { Lang } from "./api";
import type { CredentialState } from "./credential-state";
import { t, type MessageKey } from "./i18n";

const STATE_KEYS: Record<CredentialState, MessageKey> = {
  signed: "credential.signed",
  revoked: "credential.revoked",
  expired: "credential.expired",
  not_yet_valid: "credential.notYet",
  unknown: "credential.unknown",
};

export function credentialStateLabel(state: CredentialState, lang?: Lang) {
  return t(lang, STATE_KEYS[state]);
}
