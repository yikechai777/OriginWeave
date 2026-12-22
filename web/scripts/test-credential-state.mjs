import assert from "node:assert/strict";
import { test } from "node:test";
import { credentialState, findCredentialFor, findCredentialsFor } from "../lib/credential-state.ts";

const now = Date.parse("2026-11-21T12:00:00Z");
function vc(changes = {}) {
  return { id: "statement", status: "active", temporal_status: "valid", revoked_at: null, body: { credentialSubject: { certificationScheme: "GOTS", certificationId: "ABC-1" } }, ...changes };
}
test("a revoked or expired statement can never acquire a signed state", () => {
  assert.equal(credentialState(vc({ status: "revoked" }), now), "revoked");
  assert.equal(credentialState(vc({ revoked_at: "2026-11-20T00:00:00Z" }), now), "revoked");
  assert.equal(credentialState(vc({ temporal_status: "expired" }), now), "expired");
  assert.equal(credentialState(vc({ temporal_status: "invalid" }), now), "unknown");
});
test("validity is checked again when server metadata is older than the current clock", () => {
  assert.equal(credentialState(vc({ body: { validUntil: "2026-11-20T23:59:59Z", credentialSubject: {} } }), now), "expired");
  assert.equal(credentialState(vc({ body: { validFrom: "2026-12-01", credentialSubject: {} } }), now), "not_yet_valid");
  assert.equal(credentialState(vc({ body: { validUntil: "invalid date", credentialSubject: {} } }), now), "unknown");
});
test("a date-only expiry includes its entire UTC day", () => {
  assert.equal(credentialState(vc({ body: { credentialSubject: { certification: { validUntil: "2026-11-21" } } } }), now), "signed");
});
test("certificate matching preserves exact identifiers and supports both issued claim formats", () => {
  const nested = vc({ id: "nested", body: { credentialSubject: { certification: { scheme: "GOTS", identifier: "ABC-1" } } } });
  assert.equal(findCredentialsFor([vc(), nested], "GOTS", "ABC-1").length, 2);
  assert.equal(findCredentialsFor([vc()], "gots", "ABC-1").length, 0);
  assert.equal(findCredentialsFor([vc()], "GOTS", "abc-1").length, 0);
  assert.equal(findCredentialsFor([vc()], "GOTS", undefined).length, 0);
});
test("an earlier revoked match cannot hide a current signed statement", () => {
  const revoked = vc({ id: "old", status: "revoked" });
  const active = vc({ id: "current" });
  assert.equal(findCredentialFor([revoked, active], "GOTS", "ABC-1").id, "current");
  assert.equal(findCredentialsFor([revoked, active], "GOTS", "ABC-1")[0].status, "revoked");
});
