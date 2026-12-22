"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useIdentity } from "@/components/AuthGate";
import { Button } from "@/components/ui/button";
import { AnchorCard } from "@/components/AnchorCard";
import { CredentialIssuer, CredentialRevocation } from "@/components/CredentialIssuer";
import { AIUsagePanel } from "@/components/AIUsagePanel";
import { EmailStatusPanel } from "@/components/EmailStatusPanel";
import { AnchorBudgetPanel } from "@/components/AnchorBudgetPanel";
import { HistoricalCredentials } from "@/components/HistoricalCredentials";
import { VerifyButton } from "@/components/VerifyButton";
import {
  digitalLinkPath, PUBLIC_API_BASE_URL, type AnchorProof, type DPPRecordSummary, type PassportCatalog, type VerifiableCredential,
} from "@/lib/api";

type Supplier = { id: string; name: string; did: string };
type ChainConfig = { chain: string; configured: boolean; contract_address: string | null; expected_chain_id?: number | null };
type Job = { id: string; record_id: string; status: string; chain: string; tx_hash: string | null; attempts: number; error: string | null };
type Evidence = { recordId: string; proofs: AnchorProof[]; credentials: VerifiableCredential[]; jobs: Job[] };
type Audit = { items: { id: string; actor: string; action: string; resource_id: string; created_at: string }[] };
type IssueResponse = { id: string; jwt: string; body: Record<string, unknown>; supplier_did: string };

const inputClass = "min-h-10 w-full min-w-0 rounded-md border bg-background px-3 py-2 text-sm";

async function request<T>(path: string, method = "GET", payload?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${PUBLIC_API_BASE_URL}${path}`, {
    method, credentials: "include", cache: "no-store", signal: signal ?? AbortSignal.timeout(120000),
    ...(payload !== undefined && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    if (typeof error?.detail === "string") throw new Error(error.detail);
    if (Array.isArray(error?.detail)) throw new Error(error.detail.map((item: { msg: string }) => item.msg).join("\n"));
    throw new Error(`The service returned HTTP ${response.status}. Try again.`);
  }
  return response.json() as Promise<T>;
}

const errorMessage = (error: unknown) => error instanceof Error ? error.message : "The request failed. Please try again.";

export function OperationsPanel() {
  const identity = useIdentity();
  const canAnchor = identity?.role === "admin" || identity?.role === "operator";
  const [offset, setOffset] = useState(0);
  const [filters, setFilters] = useState("");
  const [total, setTotal] = useState(0);
  const [audit, setAudit] = useState<Audit>();
  const [catalog, setCatalog] = useState<{ records: DPPRecordSummary[]; suppliers: Supplier[]; config: ChainConfig }>();
  const [loadError, setLoadError] = useState("");
  const [selected, setSelected] = useState("");
  const [evidence, setEvidence] = useState<Evidence>();
  const [evidenceError, setEvidenceError] = useState("");
  const [busy, setBusy] = useState<"anchor" | "issue">();
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [issued, setIssued] = useState<IssueResponse>();
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoadError("");
    Promise.all([
      request<PassportCatalog>(`/api/catalog/passports?limit=25&offset=${offset}&${filters}`, "GET", undefined, controller.signal),
      request<Supplier[]>("/api/vc/suppliers", "GET", undefined, controller.signal),
      request<ChainConfig>("/api/anchor/config", "GET", undefined, controller.signal),
    ]).then(([records, suppliers, config]) => {
      setCatalog({ records: records.items, suppliers, config });
      setTotal(records.total);
      request<Audit>("/api/audit?limit=10").then(setAudit).catch(() => setAudit(undefined));
    }).catch((failure) => { if (!controller.signal.aborted) setLoadError(errorMessage(failure)); });
    return () => controller.abort();
  }, [reload, offset, filters]);

  const refreshEvidence = useCallback(async (recordId: string, signal?: AbortSignal) => {
    const [proofs, credentials, jobs] = await Promise.all([
      request<AnchorProof[]>(`/api/anchor/${recordId}/proof`, "GET", undefined, signal),
      request<VerifiableCredential[]>(`/api/vc/dpp/${recordId}`, "GET", undefined, signal),
      canAnchor ? request<Job[]>(`/api/anchor/${recordId}/jobs`, "GET", undefined, signal) : Promise.resolve([]),
    ]);
    setEvidence({ recordId, proofs, credentials, jobs });
  }, [canAnchor]);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    setEvidence(undefined);
    setEvidenceError("");
    refreshEvidence(selected, controller.signal).catch((failure) => {
      if (!controller.signal.aborted) setEvidenceError(errorMessage(failure));
    });
    return () => controller.abort();
  }, [selected, reload, refreshEvidence]);

  const record = catalog?.records.find((item) => item.id === selected);
  const readyEvidence = evidence?.recordId === selected ? evidence : undefined;
  const path = record && digitalLinkPath({
    gtin: record.identification.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined,
  });

  useEffect(() => {
    if (!selected || !canAnchor) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      refreshEvidence(selected, controller.signal).catch((failure) => {
        if (!controller.signal.aborted) setEvidenceError(errorMessage(failure));
      });
    }, 3000);
    return () => { window.clearInterval(timer); controller.abort(); };
  }, [selected, canAnchor, refreshEvidence]);

  async function anchor(jobId?: string) {
    if (!record || busy) return;
    setBusy("anchor"); setError(""); setMessage("");
    try {
      const job = await request<Job>(jobId ? `/api/anchor/jobs/${jobId}/retry` : `/api/anchor/${record.id}`, "POST");
      setMessage(`Anchor job ${job.status}. Its status will update automatically.`);
      await refreshEvidence(record.id);
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(undefined); }
  }

  if (loadError) return <div role="alert" className="space-y-3 rounded-lg border bg-card p-5">
    <p>{loadError}</p><Button variant="outline" onClick={() => setReload((value) => value + 1)}>Retry loading</Button>
  </div>;
  if (!catalog) return <p role="status">Loading passports and issuers…</p>;

  return (
    <div className="space-y-6">
      <section className="space-y-3 rounded-lg border bg-card p-5">
        <form className="flex flex-wrap items-end gap-3 text-sm" onSubmit={(event) => {
          event.preventDefault(); const data = new FormData(event.currentTarget);
          setSelected(""); setOffset(0); setFilters(new URLSearchParams({ gtin: String(data.get("gtin")), lot: String(data.get("lot")) }).toString());
        }}>
          <label className="grid gap-1">GTIN<input name="gtin" className={inputClass} /></label>
          <label className="grid gap-1">Batch or lot<input name="lot" className={inputClass} /></label>
          <Button type="submit" variant="outline" disabled={Boolean(busy)}>Search</Button>
        </form>
        <nav aria-label="Passport pages" className="flex flex-wrap items-center gap-3 text-sm">
          <Button variant="outline" disabled={offset === 0 || Boolean(busy)} onClick={() => { setSelected(""); setOffset(Math.max(0, offset - 25)); }}>Previous</Button>
          <span>{total} records</span>
          <Button variant="outline" disabled={offset + 25 >= total || Boolean(busy)} onClick={() => { setSelected(""); setOffset(offset + 25); }}>Next</Button>
        </nav>
        <label className="grid gap-2 text-sm font-semibold">
          Passport
          <select aria-label="Passport" className={inputClass} value={selected} disabled={Boolean(busy)} onChange={(event) => {
            setSelected(event.target.value); setMessage(""); setError(""); setIssued(undefined);
          }}>
            <option value="">Select a passport</option>
            {catalog.records.map((item) => <option key={item.id} value={item.id}>
              {item.identification.productName} · {item.identification.gtin}
              {item.lot && ` · ${item.lot}`}{item.serial && ` · ${item.serial}`}
            </option>)}
          </select>
        </label>
        {catalog.records.length === 0 && <Link href="/create" className="text-sm font-semibold text-primary">Create your first passport</Link>}
        {path && <Link className="inline-block text-sm font-semibold text-primary hover:underline" href={`${path}?view=regulator`}>Open regulator view ↗</Link>}
      </section>
      {record && (
        <>
          <div className="grid items-start gap-5 lg:grid-cols-2">
            <section className="space-y-4 rounded-lg border bg-card p-5">
              <h2 className="text-3xl">Anchor snapshot</h2>
              {catalog.config.expected_chain_id === 11155111 && <p className="rounded-lg border bg-background p-3 text-sm text-primary">Sepolia testnet · Transactions use faucet test ETH. Evidence is recorded on the test network.</p>}
              <dl className="space-y-2 text-sm">
                <div className="flex gap-4"><dt className="text-muted-foreground">Network</dt><dd>{catalog.config.chain}</dd></div>
                <div><dt className="text-muted-foreground">Contract</dt><dd className="wrap-anywhere font-mono">{catalog.config.contract_address ?? "Not configured"}</dd></div>
              </dl>
              <p className="text-sm text-muted-foreground">Records a hash of this passport on the configured chain. A background worker submits the transaction and retries interruptions.</p>
              {!catalog.config.configured && <p className="text-sm text-destructive">Configure the signing key and contract before anchoring.</p>}
              <Button type="button" onClick={() => anchor()} disabled={Boolean(busy) || !canAnchor || !catalog.config.configured}>
                {busy === "anchor" ? "Queuing…" : "Anchor current snapshot"}
              </Button>
            </section>
            <CredentialIssuer key={selected} recordId={record.id} suppliers={catalog.suppliers} disabled={Boolean(busy)} onBusy={value => setBusy(value ? "issue" : undefined)} onIssued={async result => {
              setIssued(result); setMessage("Signed credential saved. Check its current status below.");
              await refreshEvidence(record.id).catch(() => setEvidenceError("Credential saved. Refresh evidence to reload the list."));
            }} />
          </div>
          {error && <p role="alert" className="whitespace-pre-line wrap-anywhere rounded-lg border border-destructive/40 p-4 text-sm text-destructive">{error}</p>}
          {message && <p role="status" className="rounded-lg border bg-card p-4 text-sm text-primary">{message}</p>}
          {issued && <section className="space-y-3 rounded-lg border bg-card p-5">
            <h2 className="text-2xl">Issued credential</h2>
            <p className="wrap-anywhere font-mono text-xs">{issued.supplier_did}</p>
            <VerifyButton key={issued.id} jwt={issued.jwt} />
            <details><summary className="cursor-pointer text-sm">View signed JWT</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-all text-xs">{issued.jwt}</pre></details>
          </section>}
          <section className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-3xl">Saved evidence</h2>
              <Button type="button" variant="outline" disabled={Boolean(busy)} onClick={() => setReload((value) => value + 1)}>Refresh evidence</Button>
            </div>
            {evidenceError && <p role="alert" className="text-sm text-destructive">{evidenceError}</p>}
            {!readyEvidence && !evidenceError && <p role="status" className="text-sm">Loading evidence…</p>}
            {readyEvidence && <>
              <ul className="space-y-3">{readyEvidence.jobs.map((job) => (
                <li key={job.id} className="space-y-2 rounded-lg border bg-card p-4 text-sm">
                  <strong>Anchor task · {job.status}</strong>
                  <p className="wrap-anywhere font-mono text-xs">{job.tx_hash ?? job.id}</p>
                  {job.error && <p className="text-destructive">{job.error}</p>}
                  {job.status === "failed" && <Button variant="outline" disabled={Boolean(busy)} onClick={() => anchor(job.id)}>Retry anchor task</Button>}
                </li>
              ))}</ul>
              <AnchorCard key={selected + readyEvidence.proofs.map((proof) => proof.id).join()} recordId={selected} proofs={readyEvidence.proofs} />
              <ul className="space-y-3">{readyEvidence.credentials.map((credential) => <li key={credential.id} className="space-y-3 rounded-lg border bg-card p-5">
                <h3 className="text-xl">{credential.attestation_type}</h3>
                <p className="text-sm">{credential.supplier.name}</p>
                <p className="text-sm text-muted-foreground">Platform status: {credential.status} · Validity period: {credential.temporal_status}</p>
                {credential.revocation_reason && <p className="text-sm text-[#8a6428]">Revocation reason: {credential.revocation_reason}</p>}
                <VerifyButton key={`${credential.id}-${credential.status}`} jwt={credential.jwt} />
                <CredentialRevocation credentialId={credential.id} revoked={credential.status === "revoked"} disabled={Boolean(busy)} onRevoked={async () => { setIssued(undefined); await refreshEvidence(selected).catch(() => setEvidenceError("Revocation saved. Refresh evidence to reload the list.")); }} />
                <details><summary className="cursor-pointer text-sm">View credential body</summary><pre className="mt-2 max-h-64 overflow-auto text-xs">{JSON.stringify(credential.body, null, 2)}</pre></details>
              </li>)}</ul>
              {readyEvidence.credentials.length === 0 && <p className="text-sm text-muted-foreground">No credentials attached.</p>}
            </>}
          </section>
        </>
      )}
      <HistoricalCredentials />
      <AIUsagePanel />
      <EmailStatusPanel />
      <AnchorBudgetPanel />
      {audit && <section className="rounded-lg border bg-card p-5">
        <h2 className="mb-3 text-2xl">Recent activity</h2>
        <ul className="divide-y text-sm">{audit.items.map((item) => <li key={item.id} className="py-2">
          <p>{item.actor} · {item.action}</p><p className="wrap-anywhere text-xs text-muted-foreground">{item.resource_id} · {item.created_at}</p>
        </li>)}</ul>
      </section>}
    </div>
  );
}
