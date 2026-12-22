"use client";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { workspaceRequest } from "@/lib/workspace";
import type { PassportData } from "@/lib/passport-authoring";

export type IssuedCredential = { id: string; jwt: string; body: Record<string, unknown>; supplier_did: string };
type Template = { id: "recycled-content" | "certification"; label: string };
const inputClass = "min-h-10 w-full min-w-0 rounded-md border bg-background px-3 py-2 text-sm";
export function CredentialIssuer({ recordId, suppliers, disabled, onBusy, onIssued }: { recordId: string; suppliers: { id: string; name: string; did: string }[]; disabled: boolean; onBusy: (busy: boolean) => void; onIssued: (credential: IssuedCredential) => Promise<void> }) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [materials, setMaterials] = useState<PassportData["composition"]["materials"][number][]>([]);
  const [template, setTemplate] = useState<Template["id"]>("recycled-content");
  const [materialIndex, setMaterialIndex] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [signing, setSigning] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError("");
    Promise.all([workspaceRequest<{ items: Template[] }>("/api/vc/templates", "GET", undefined, controller.signal), workspaceRequest<{ status: string; data?: PassportData }>(`/api/dpp/${recordId}`, "GET", undefined, controller.signal)])
      .then(([catalog, record]) => { if (record.status !== "published" || !record.data) throw new Error("This passport is no longer available for signing."); setTemplates(catalog.items); setMaterials(record.data.composition.materials); })
      .catch(failure => { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not load signing templates."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [recordId, reload]);
  async function issue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (signing || disabled) return;
    const form = new FormData(event.currentTarget); setError(""); setSigning(true); onBusy(true);
    try {
      const base = { supplier_id: String(form.get("supplier_id")), dpp_record_id: recordId, template };
      const payload = template === "recycled-content" ? { ...base, material_index: materialIndex, recycledContentPercentage: Number(form.get("recycledContentPercentage")) } : { ...base, scheme: String(form.get("scheme")), identifier: String(form.get("identifier")), ...(form.get("issuedOn") && { issuedOn: String(form.get("issuedOn")) }), ...(form.get("validUntil") && { validUntil: String(form.get("validUntil")) }) };
      const result = await workspaceRequest<IssuedCredential>("/api/vc/issue/template", "POST", payload);
      await onIssued(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not issue credential."); }
    finally { setSigning(false); onBusy(false); }
  }
  return <section className="space-y-4 rounded-lg border bg-card p-5">
    <h2 className="text-3xl">Issue a credential</h2>
    <p className="text-sm text-muted-foreground">Use a reviewed supplier and a structured declaration. The signature binds the claim to this passport version.</p>
    {loading ? <p role="status" className="text-sm">Loading signing templates…</p> : <form key={`${recordId}-${template}`} onSubmit={issue} className="space-y-4">
      <fieldset disabled={disabled || signing} className="min-w-0 space-y-4">
        <label className="grid gap-2 text-sm font-medium">Supplier<select name="supplier_id" required defaultValue="" className={inputClass}><option value="" disabled>Select a reviewed issuer</option>{suppliers.map(supplier => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label>
        {suppliers.length === 0 && <p className="text-sm text-muted-foreground">No reviewed suppliers are authorized for this account. Request supplier review and signing permission first.</p>}
        <label className="grid gap-2 text-sm font-medium">Declaration template<select value={template} onChange={event => { setTemplate(event.target.value as Template["id"]); setError(""); }} className={inputClass}>{templates.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
        {template === "recycled-content" ? <>
          <label className="grid gap-2 text-sm font-medium">Material from this passport<select name="material_index" value={materialIndex} onChange={event => setMaterialIndex(Number(event.target.value))} className={inputClass}>{materials.map((material, index) => <option key={index} value={index}>{material.name} · {material.percentage}% of product</option>)}</select></label>
          <label className="grid gap-2 text-sm font-medium">Recycled share of this material (%)<input key={materialIndex} name="recycledContentPercentage" type="number" min={0} max={100} step="any" required defaultValue={materials[materialIndex]?.recycledContentPercentage} className={inputClass} /></label>
          <p className="text-xs leading-relaxed text-muted-foreground">This is the recycled share within the selected material, rather than its share of the entire product. Any published recycled share must match.</p>
        </> : <>
          <label className="grid gap-2 text-sm font-medium">Certification scheme<input name="scheme" required maxLength={255} className={inputClass} /></label>
          <label className="grid gap-2 text-sm font-medium">Certificate identifier<input name="identifier" required maxLength={255} className={inputClass} /></label>
          <div className="grid gap-4 sm:grid-cols-2"><label className="grid gap-2 text-sm font-medium">Issued on (optional)<input name="issuedOn" type="date" className={inputClass} /></label><label className="grid gap-2 text-sm font-medium">Valid until (optional)<input name="validUntil" type="date" className={inputClass} /></label></div>
          <p className="text-xs leading-relaxed text-muted-foreground">The selected supplier attests to the certificate details. OriginWeave does not independently certify the product.</p>
        </>}
      </fieldset>
      <Button type="submit" disabled={disabled || signing || suppliers.length === 0 || templates.length === 0}>{signing ? "Signing…" : "Sign and save credential"}</Button>
    </form>}
    {error && <div role="alert" className="space-y-2 whitespace-pre-line text-sm text-destructive"><p>{error}</p><button type="button" className="underline" onClick={() => setReload(value => value + 1)}>Reload templates</button></div>}
  </section>;
}

export function CredentialRevocation({ credentialId, revoked, disabled, onRevoked }: { credentialId: string; revoked: boolean; disabled: boolean; onRevoked: () => Promise<void> }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState(""); const [saved, setSaved] = useState(false);
  async function revoke(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy || disabled) return;
    const data = new FormData(event.currentTarget); setBusy(true); setError("");
    try { await workspaceRequest(`/api/vc/${credentialId}/revoke`, "POST", { reason: String(data.get("reason")) }); setSaved(true); await onRevoked(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not revoke credential."); }
    finally { setBusy(false); }
  }
  if (revoked || saved) return <p role="status" className="text-sm text-[#8a6428]">Revoked · signature and historical evidence retained.</p>;
  return <details className="border-t pt-3"><summary className="cursor-pointer text-sm font-semibold text-[#8a6428]">Revoke this credential</summary><form onSubmit={revoke} className="mt-3 space-y-3"><p className="text-xs text-muted-foreground">Revocation is permanent. A new declaration requires a new signed credential. Only the supplier’s authorized issuers or an administrator can revoke it.</p><label className="grid gap-2 text-sm">Public revocation reason<textarea name="reason" required maxLength={1000} rows={2} className={inputClass} disabled={busy || disabled} /></label><Button type="submit" variant="outline" disabled={busy || disabled}>{busy ? "Revoking…" : "Revoke credential"}</Button>{error && <p role="alert" className="text-sm text-destructive">{error}</p>}</form></details>;
}
