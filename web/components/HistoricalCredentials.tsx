"use client";
import { useState, type FormEvent } from "react";
import { useIdentity } from "@/components/AuthGate";
import { CredentialRevocation } from "@/components/CredentialIssuer";
import { VerifyButton } from "@/components/VerifyButton";
import { Button } from "@/components/ui/button";
import { workspaceRequest } from "@/lib/workspace";
import type { VerifiableCredential } from "@/lib/api";

export function HistoricalCredentials() {
  const identity = useIdentity(); const [recordId, setRecordId] = useState(""); const [items, setItems] = useState<VerifiableCredential[]>(); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  async function load(id: string) { setBusy(true); setError(""); try { setItems(await workspaceRequest<VerifiableCredential[]>(`/api/vc/manage/${encodeURIComponent(id)}`)); setRecordId(id); } catch (e) { setItems(undefined); setError(e instanceof Error ? e.message : "Could not load credentials."); } finally { setBusy(false); } }
  function search(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const data = new FormData(event.currentTarget); void load(String(data.get("record_id")).trim()); }
  if (!identity || !["admin", "issuer"].includes(identity.role)) return null;
  return <section aria-label="Historical credential management" className="space-y-4 rounded-xl border bg-card p-5"><h2 className="text-3xl">Historical credentials</h2><p className="text-sm leading-relaxed text-muted-foreground">Look up a passport record ID from version history to manage its credentials, including after the passport is withdrawn. Only authorized supplier representatives and administrators can access this view.</p><form onSubmit={search} className="grid gap-3 sm:flex sm:flex-wrap sm:items-end"><label className="grid min-w-0 flex-1 gap-2 text-sm font-medium">Passport record ID<input name="record_id" required maxLength={36} className="min-h-11 min-w-0 rounded-lg border bg-background px-3 font-mono text-xs" /></label><Button type="submit" disabled={busy}>{busy ? "Loading…" : "Find historical credentials"}</Button></form>{error && <p role="alert" className="text-sm text-destructive">{error}</p>}{items?.length === 0 && <p className="text-sm text-muted-foreground">No credentials are stored for this record.</p>}<ul className="space-y-4">{items?.map(row => <li key={row.id} className="space-y-3 rounded-lg border bg-background p-4"><h3 className="text-2xl">{row.attestation_type}</h3><p className="text-sm">{row.supplier.name} · {row.status}</p>{row.revocation_reason && <p className="text-sm text-muted-foreground">Revocation reason: {row.revocation_reason}</p>}<VerifyButton key={row.id + row.status} jwt={row.jwt} /><CredentialRevocation credentialId={row.id} revoked={row.status === "revoked"} disabled={busy} onRevoked={() => load(recordId)} /></li>)}</ul></section>;
}
