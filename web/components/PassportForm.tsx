"use client";
import { useSiteCopy, useSiteLocale } from "@/components/SiteLanguage";

import { useEffect, useRef, useState, type FormEvent, type InputHTMLAttributes, type ReactNode } from "react";
import Link from "next/link";
import { ArrowUpRight, CheckCircle, Plus, Trash2 } from "lucide-react";
import { BatchChoice } from "@/components/BatchChoice";
import { PassportQr } from "@/components/PassportQr";
import { AttachmentPanel } from "@/components/AttachmentPanel";
import { ConsumerView } from "@/components/views/ConsumerView";
import { useIdentity } from "@/components/AuthGate";
import { Button } from "@/components/ui/button";
import { digitalLinkPath, type DigitalLinkParams, type ProductIdentity, type PassportAttachment } from "@/lib/api";
import {
  checkPassport, reviewPassport, createProduct, END_OF_LIFE_OPTIONS,
  type PassportDraft, type ValidationResult,
} from "@/lib/passport-authoring";
import { workspaceRequest, WorkspaceError, type WorkspaceRecord, type WorkspacePage } from "@/lib/workspace";
import { readDraft, stableJson } from "@/lib/passport-form-data";
import { VIEW_LABELS, VIEW_TYPES } from "@/lib/views";

const inputClass = "min-h-10 w-full min-w-0 rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

export function PassportForm({ existingProduct, initialRecord, onSaved, onDirtyChange, onReload }: { existingProduct?: ProductIdentity; initialRecord?: WorkspaceRecord; onSaved?: () => void; onDirtyChange?: (dirty: boolean) => void; onReload?: (record: WorkspaceRecord) => void }) {
  const locale = useSiteLocale();
  const ui = useSiteCopy();
  const identity = useIdentity();
  const formRef = useRef<HTMLFormElement>(null);
  const initial = initialRecord?.data;
  const [materialRows, setMaterialRows] = useState(() => initial?.composition?.materials?.map((_, i) => i) ?? [0]);
  const [supplyRows, setSupplyRows] = useState(() => initial?.origin?.supplyChain?.map((_, i) => i) ?? []);
  const [certificateRows, setCertificateRows] = useState(() => initial?.compliance?.certifications?.map((_, i) => i) ?? []);
  const nextMaterial = useRef(initial?.composition?.materials?.length ?? 1);
  const nextSupply = useRef(initial?.origin?.supplyChain?.length ?? 0);
  const nextCertificate = useRef(initial?.compliance?.certifications?.length ?? 0);
  const [step, setStep] = useState(0);
  const [previewFiles, setPreviewFiles] = useState<PassportAttachment[]>([]);
  const [previewAccepted, setPreviewAccepted] = useState(false);
  const [previewWidth, setPreviewWidth] = useState<"phone" | "desktop">("phone");
  const [savedRecord, setSavedRecord] = useState(initialRecord);
  const [savedMessage, setSavedMessage] = useState("");
  const [checked, setChecked] = useState<{ draft: PassportDraft; result: ValidationResult; totalIssue?: string; noteIssue?: string }>();
  const [product, setProduct] = useState(existingProduct);
  const [published, setPublished] = useState<{ params: DigitalLinkParams; recovered: boolean }>();
  const [busy, setBusy] = useState<"checking" | "reviewing" | "creating-product" | "creating-passport" | "saving-draft">();
  const [error, setError] = useState("");
  const [dirty, setDirty] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [attachmentBusy, setAttachmentBusy] = useState(false);
  const publishAttempt = useRef<{ id: string; data: string; revision: number } | undefined>(undefined);
  useEffect(() => {
    onDirtyChange?.(dirty);
    if (!dirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    const beforeLink = (event: MouseEvent) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return;
      const link = event.target instanceof Element ? event.target.closest("a") : null;
      if (!link || link.hasAttribute("download") || (link.target && link.target !== "_self")) return;
      const destination = new URL(link.href, window.location.href);
      if (destination.pathname === window.location.pathname && destination.search === window.location.search) return;
      if (!window.confirm(ui("Leave without saving your changes?"))) { event.preventDefault(); event.stopPropagation(); }
    };
    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", beforeLink, true);
    return () => { window.removeEventListener("beforeunload", beforeUnload); document.removeEventListener("click", beforeLink, true); };
  }, [dirty, onDirtyChange]);

  function markChanged() { invalidate(); setDirty(true); }
  function failed(failure: unknown) {
    setError(errorMessage(failure));
    if (failure instanceof WorkspaceError && failure.status === 409) setConflict(true);
  }
  async function reloadDraft() {
    if (!savedRecord || !onReload || busy) return;
    if (dirty && !window.confirm(ui("Replace your unsaved changes with the latest saved draft?"))) return;
    setBusy("checking");
    try {
      const latest = await workspaceRequest<WorkspaceRecord>(`/api/dpp/${savedRecord.id}`);
      if (latest.status !== "draft") throw new Error(ui("This version is no longer an editable draft. Return to My workspace to view its history."));
      onReload({ ...initialRecord, ...latest, product: product! });
    } catch (failure) { failed(failure); }
    finally { setBusy(undefined); }
  }

  const hasErrors = checked && (
    checked.result.schema_errors.length > 0 || checked.totalIssue || checked.noteIssue
  );
  const ownershipPending = identity?.role === "member" && product && !product.ownership_verified;

  function revisionNoteIssue(draft: PassportDraft) {
    return initialRecord && initialRecord.version > 1 && !draft.change_summary
      ? ui("Add a public update note explaining what changed in this version. Visitors see this note on the passport.")
      : undefined;
  }

  function invalidate() {
    setChecked(undefined);
    setPreviewAccepted(false);
    setError("");
    setSavedMessage("");
  }

  async function validate(event?: FormEvent<HTMLFormElement>, openPreview = false) {
    event?.preventDefault();
    if (busy) return;
    if (!formRef.current) return;
    invalidate();
    try {
      const draft = readDraft(new FormData(formRef.current), product, Boolean(existingProduct) && !initialRecord, false, initial);
      setBusy("checking");
      const result = await checkPassport(draft);
      const total = draft.data.composition.materials.reduce((sum, material) => sum + material.percentage, 0);
      const totalIssue = Math.abs(total - 100) > 0.000001 &&
        !result.semantic_warnings.some((issue) => issue.field === "composition.materials" && issue.severity === "error")
        ? `Material percentages must total 100%. Current total: ${Number(total.toFixed(6))}%.`
        : undefined;
      const noteIssue = revisionNoteIssue(draft);
      setChecked({ draft, result, totalIssue, noteIssue });
      if (openPreview && result.schema_errors.length === 0 && !totalIssue && !noteIssue) {
        const record = await saveRecord(draft);
        const currentProduct = await workspaceRequest<ProductIdentity>(`/api/products/${record.product_id}`);
        setProduct(currentProduct);
        const files = await workspaceRequest<{ items: PassportAttachment[]; edit_revision: number }>(`/api/dpp/${record.id}/attachments`);
        if (files.edit_revision !== record.edit_revision) throw new Error(ui("This draft changed while opening the preview. Reload it before publishing."));
        if (files.items.some(item => item.claim_links.some(link => link.status !== "current"))) throw new Error(ui("A linked declaration changed. Review its document links in the Files step before publishing."));
        setPreviewFiles(files.items.filter(item => item.visibility === "public")); setPreviewAccepted(false); setStep(3);
      } else if (result.schema_errors.length || totalIssue || noteIssue) setStep(1);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(undefined);
    }
  }

  async function runAIReview() {
    if (!checked || busy || hasErrors) return;
    setBusy("reviewing");
    try {
      const result = await reviewPassport(checked.draft);
      setChecked(current => current ? { ...current, result: { ...current.result, semantic_warnings: result.semantic_warnings, semantic_status: "completed" } } : current);
    } catch {
      setChecked(current => current ? { ...current, result: { ...current.result, semantic_status: "unavailable" } } : current);
    } finally { setBusy(undefined); }
  }

  async function nextStep() {
    if (busy || attachmentBusy || !formRef.current) return;
    if (step === 0) {
      try { readDraft(new FormData(formRef.current), product, Boolean(existingProduct) && !initialRecord, true, initial); setError(""); setStep(1); }
      catch (failure) { failed(failure); }
    } else if (step === 1) {
      setBusy("checking"); setError("");
      try {
        const draft = readDraft(new FormData(formRef.current), product, Boolean(existingProduct) && !initialRecord, false, initial);
        const result = await checkPassport(draft);
        const noteIssue = revisionNoteIssue(draft);
        setChecked({ draft, result, noteIssue });
        if (!result.schema_errors.length && !noteIssue) { await saveRecord(draft); setStep(2); }
      } catch (failure) { failed(failure); }
      finally { setBusy(undefined); }
    } else if (step === 2) await validate(undefined, true);
  }

  async function saveRecord(draft: PassportDraft) {
    let savedProduct = product;
    if (!savedProduct) {
      try { savedProduct = await createProduct(draft); }
      catch (failure) {
        const rows = await workspaceRequest<ProductIdentity[]>(`/api/products/mine?${new URLSearchParams({ gtin: draft.data.identification.gtin })}`).catch(() => []);
        savedProduct = rows.find(row => row.gtin === draft.data.identification.gtin && row.name === draft.data.identification.productName && (row.manufacturer ?? "") === draft.manufacturer);
        if (!savedProduct) throw failure;
      }
      setProduct(savedProduct);
    }
    const payload = { product_id: savedProduct.id, schema_version: draft.data.schemaVersion,
      lot: draft.data.identification.lot ?? null, serial: draft.data.identification.serial ?? null, data: draft.data, status: "draft", change_summary: draft.change_summary,
      ...(savedRecord && { expected_revision: savedRecord.edit_revision }) };
    let result: WorkspaceRecord;
    try {
      result = await workspaceRequest<WorkspaceRecord>(savedRecord ? `/api/dpp/${savedRecord.id}` : "/api/dpp", savedRecord ? "PUT" : "POST", payload);
    } catch (failure) {
      if (savedRecord) throw failure;
      let recovered: WorkspaceRecord | undefined;
      for (let offset = 0; !recovered; offset += 100) {
        const query = new URLSearchParams({ gtin: savedProduct.gtin, status: "draft", limit: "100", offset: String(offset) });
        if (payload.lot) query.set("lot", payload.lot);
        const history = await workspaceRequest<WorkspacePage>(`/api/workspace/passports?${query}`).catch(() => null);
        if (!history) break;
        recovered = history.items.find(row => row.product_id === savedProduct!.id && row.lot === payload.lot && row.serial === payload.serial && row.schema_version === payload.schema_version && stableJson(row.data) === stableJson(payload.data) && row.change_summary === payload.change_summary);
        if (recovered || offset + 100 >= history.total) break;
      }
      if (!recovered) throw failure;
      result = recovered;
    }
    const record = { ...result, product: savedProduct };
    setSavedRecord(record); setDirty(false); setConflict(false);
    onSaved?.();
    return record;
  }

  async function saveDraft() {
    if (busy || attachmentBusy || !formRef.current) return;
    setError(""); setSavedMessage(""); setBusy("saving-draft");
    try {
      const draft = readDraft(new FormData(formRef.current), product, false, true, initial);
      await saveRecord(draft);
      setSavedMessage(ui("Draft saved privately. Continue here or find it in My workspace."));
    } catch (failure) { failed(failure); }
    finally { setBusy(undefined); }
  }

  async function publish() {
    if (busy || attachmentBusy || !checked || hasErrors || !previewAccepted || step !== 3) return;
    setError(""); setBusy("creating-passport");
    try {
      if (savedRecord) {
        const current = await workspaceRequest<WorkspaceRecord>(`/api/dpp/${savedRecord.id}`);
        if (current.status === "published") {
          if (publishAttempt.current?.id !== current.id || publishAttempt.current.revision + 1 !== current.edit_revision || publishAttempt.current.data !== stableJson({ data: current.data, change_summary: current.change_summary }) || publishAttempt.current.data !== stableJson({ data: checked.draft.data, change_summary: checked.draft.change_summary })) throw new Error(ui("This version was published in another session. Your changes have not been applied. Open My workspace to review the saved version."));
          setDirty(false); setPublished({ params: current.data.identification, recovered: true });
          return;
        }
      }
      const record = await saveRecord(checked.draft);
      publishAttempt.current = { id: record.id, data: stableJson({ data: record.data, change_summary: record.change_summary }), revision: record.edit_revision };
      await workspaceRequest(`/api/dpp/${record.id}/publish`, "POST", { expected_revision: record.edit_revision });
      setPublished({ params: checked.draft.data.identification, recovered: false });
      onSaved?.();
    } catch (failure) { failed(failure); }
    finally { setBusy(undefined); }
  }

  if (published) return <PublishedPassport {...published} />;

  return (
    <div className="space-y-6">
    <nav aria-label={ui("Passport creation steps")}><ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">{[ui("Product identity"), ui("Details & declarations"), ui("Images & evidence"), ui("Preview & publish")].map((label, index) => <li key={label}><button type="button" aria-current={step === index ? "step" : undefined} disabled={Boolean(busy) || attachmentBusy || index > step} onClick={() => setStep(index)} className={`flex h-full w-full items-start gap-3 rounded-lg border p-3 text-start text-sm ${step === index ? "border-primary bg-primary/5 text-primary" : "bg-card text-muted-foreground"}`}><span className="font-semibold">0{index + 1}</span><span>{label}</span></button></li>)}</ol></nav>
    <form ref={formRef} noValidate onSubmit={validate} onChange={markChanged} className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <fieldset disabled={Boolean(busy) || attachmentBusy} className="min-w-0 space-y-5 disabled:opacity-75">
        <div hidden={step !== 0}>
        <FormSection title={ui("Product identity")}>
          <Input label={ui("Product name")} name="productName" defaultValue={initial?.identification?.productName ?? existingProduct?.name} required readOnly={Boolean(product) && !initialRecord} maxLength={255} />
          <Input label={ui("Brand")} name="brand" defaultValue={initial?.identification?.brand} required />
          <Input label="GTIN" name="gtin" defaultValue={existingProduct?.gtin} required readOnly={Boolean(product)} inputMode="numeric" maxLength={14}
            help={ui("Use an 8, 12, 13 or 14 digit GTIN.")} />
          <Input label={ui("Manufacturer (optional)")} name="manufacturer" defaultValue={existingProduct?.manufacturer ?? ""} readOnly={Boolean(product)} maxLength={255} />
          <Input label={existingProduct ? ui("Batch or lot") : ui("Batch or lot (optional)")} name="lot" defaultValue={initialRecord?.lot ?? ""} readOnly={Boolean(initialRecord || savedRecord)} required={Boolean(existingProduct) && !initialRecord} maxLength={20} />
          <Input label={ui("Serial number (optional)")} name="serial" defaultValue={initialRecord?.serial ?? ""} readOnly={Boolean(initialRecord || savedRecord)} maxLength={20}
            help={ui("A serial number requires a batch or lot.")} />
        </FormSection>
        </div>
        <div hidden={step !== 1} className="space-y-5">
        <FormSection title={ui("Material composition")}>
          <p className="text-sm text-muted-foreground sm:col-span-2">{ui("Enter each material’s percentage by weight. The total must be 100%.")}</p>
          <div className="space-y-3 sm:col-span-2">
            {materialRows.map((id, index) => (
              <div key={id} className="grid grid-cols-[minmax(0,1fr)_minmax(0,5.5rem)_auto] items-end gap-2 sm:gap-3">
                <input type="hidden" name="materialRowId" value={id} />
                <BatchChoice group="material" onCommit={markChanged} label={ui("Material") + " " + (index + 1)} name="materialName" defaultValue={initial?.composition?.materials?.[id]?.name} required />
                <Input label={ui("Share (%)")} name="materialPercentage" defaultValue={initial?.composition?.materials?.[id]?.percentage} type="number" step="any" inputMode="decimal" required />
                <Button type="button" variant="outline" size="icon" disabled={materialRows.length === 1}
                  aria-label={`Remove material ${index + 1}`} onClick={() => {
                    setMaterialRows((rows) => rows.filter((row) => row !== id));
                    markChanged();
                  }}><Trash2 aria-hidden /></Button>
              </div>
            ))}
          </div>
          <Button type="button" variant="outline" className="w-fit" onClick={() => {
            setMaterialRows((rows) => [...rows, nextMaterial.current++]);
            markChanged();
          }}><Plus aria-hidden /> {ui("Add material")}</Button>
        </FormSection>
        <FormSection title={ui("Origin and responsible operator")}>
          <BatchChoice group="country" onCommit={markChanged} label={ui("Country of manufacture")} name="countryOfManufacture" defaultValue={initial?.origin?.countryOfManufacture} required maxLength={2} />
          <BatchChoice group="country" onCommit={markChanged} label={ui("Country of final processing (optional)")} name="countryOfFinalProcessing" defaultValue={initial?.origin?.countryOfFinalProcessing} maxLength={2} />
          <Input label={ui("Manufacturing date")} name="manufacturingDate" defaultValue={initial?.manufacturing?.manufacturingDate} required type="date" />
          <Input label={ui("Economic operator name")} name="operatorName" defaultValue={initial?.authority?.economicOperator?.name} required />
          <BatchChoice group="country" onCommit={markChanged} label={ui("Economic operator country")} name="operatorCountry" defaultValue={initial?.authority?.economicOperator?.country} required maxLength={2} />
        </FormSection>
        <FormSection title={ui("Supply chain")}>
          <p className="text-sm text-muted-foreground sm:col-span-2">{ui("Add the steps you can substantiate, in production order. Country codes and supplier references are saved exactly as entered.")}</p>
          <div className="space-y-4 sm:col-span-2">{supplyRows.map((id, index) => <div key={id} className="space-y-3 rounded-lg border bg-background p-4"><input type="hidden" name="supplyRowId" value={id} /><div className="flex items-center justify-between gap-3"><h3 className="text-xl">{ui("Step")} {index + 1}</h3><Button type="button" variant="outline" size="icon" aria-label={`Remove supply step ${index + 1}`} onClick={() => { setSupplyRows(rows => rows.filter(row => row !== id)); markChanged(); }}><Trash2 /></Button></div><div className="grid gap-3 sm:grid-cols-2"><BatchChoice group="process" onCommit={markChanged} label={ui("Process or step")} name={`supplyStep:${id}`} defaultValue={initial?.origin?.supplyChain?.[id]?.step} required maxLength={255} /><BatchChoice group="country" onCommit={markChanged} label={ui("Country")} name={`supplyCountry:${id}`} defaultValue={initial?.origin?.supplyChain?.[id]?.country} required maxLength={2} /><Input label={ui("Supplier reference or DID (optional)")} name={`supplySupplier:${id}`} defaultValue={initial?.origin?.supplyChain?.[id]?.supplierId} maxLength={512} /><Input label={ui("Attestation credential reference (optional)")} name={`supplyCredential:${id}`} defaultValue={initial?.origin?.supplyChain?.[id]?.attestationCredentialId} maxLength={512} /></div></div>)}</div>
          <Button type="button" variant="outline" className="w-fit" disabled={supplyRows.length >= 20} onClick={() => { setSupplyRows(rows => [...rows, nextSupply.current++]); markChanged(); }}><Plus />{ui("Add supply step")}</Button>
        </FormSection>
        <FormSection title={ui("Certifications")}>
          <p className="text-sm text-muted-foreground sm:col-span-2">{ui("A certificate you enter is a publisher declaration. Upload its supporting document in the next step; supplier credentials are signed separately.")}</p>
          <div className="space-y-4 sm:col-span-2">{certificateRows.map((id, index) => <div key={id} className="space-y-3 rounded-lg border bg-background p-4"><input type="hidden" name="certificateRowId" value={id} /><div className="flex items-center justify-between gap-3"><h3 className="text-xl">{ui("Certificate")} {index + 1}</h3><Button type="button" variant="outline" size="icon" aria-label={`Remove certificate ${index + 1}`} onClick={() => { setCertificateRows(rows => rows.filter(row => row !== id)); markChanged(); }}><Trash2 /></Button></div><div className="grid gap-3 sm:grid-cols-2"><BatchChoice group="certification" onCommit={markChanged} label={ui("Certification scheme")} name={`certificateScheme:${id}`} defaultValue={initial?.compliance?.certifications?.[id]?.scheme} required maxLength={255} /><Input label={ui("Certificate number")} name={`certificateId:${id}`} defaultValue={initial?.compliance?.certifications?.[id]?.identifier} required maxLength={255} /><Input label={ui("Issued on (optional)")} name={`certificateIssued:${id}`} defaultValue={initial?.compliance?.certifications?.[id]?.issuedOn} type="date" /><Input label={ui("Valid until (optional)")} name={`certificateUntil:${id}`} defaultValue={initial?.compliance?.certifications?.[id]?.validUntil} type="date" /><Input label={ui("Credential reference (optional)")} name={`certificateCredential:${id}`} defaultValue={initial?.compliance?.certifications?.[id]?.verifiableCredentialId} maxLength={512} /></div></div>)}</div>
          <Button type="button" variant="outline" className="w-fit" disabled={certificateRows.length >= 20} onClick={() => { setCertificateRows(rows => [...rows, nextCertificate.current++]); markChanged(); }}><Plus />{ui("Add certification")}</Button>
        </FormSection>
        <FormSection title={ui("Care and end of life")}>
          <label className="grid gap-1.5 text-sm font-medium sm:col-span-2">
            {ui("Care instructions")}
            <textarea className={inputClass} name="careInstructions" defaultValue={initial?.lifecycleGuidance?.careInstructions?.join("\n")} rows={3} required aria-describedby="care-instructions-help" />
            <span id="care-instructions-help" className="text-xs font-normal text-muted-foreground">{ui("Enter one instruction per line.")}</span>
          </label>
          <label className="grid gap-1.5 text-sm font-medium">
            {ui("Preferred end-of-life option")}
            <select className={inputClass} name="endOfLife" defaultValue={initial?.lifecycleGuidance?.endOfLifeOptions?.[0] ?? ""} required>
              <option value="" disabled>{ui("Select an option")}</option>
              {END_OF_LIFE_OPTIONS.map((option) => <option key={option} value={option}>{ui(option)}</option>)}
            </select>
          </label>
          <Input label={ui("Repair guidance (optional)")} name="repairGuidance" defaultValue={initial?.lifecycleGuidance?.repairGuidance} />
        </FormSection>
        <FormSection title={ui("What changed in this version")}><label className="grid gap-2 text-sm sm:col-span-2">{ui("Public update note")}<textarea name="changeSummary" defaultValue={initialRecord?.change_summary ?? ""} rows={3} maxLength={1000} className={inputClass} /><span className="text-xs text-muted-foreground">{ui("Explain the correction or new information in plain language. This note appears on the public passport and is required when you revise a published version. Do not include private information.")}</span></label></FormSection>
        </div>
        <div hidden={step !== 2}>{savedRecord ? <AttachmentPanel recordId={savedRecord.id} editable revision={savedRecord.edit_revision} onRevision={revision => { setSavedRecord(current => current ? { ...current, edit_revision: revision } : current); invalidate(); onSaved?.(); }} onBusy={setAttachmentBusy} onConflict={message => { setError(message); setConflict(true); }} /> : <section className="rounded-xl border bg-card p-5"><h3 className="text-2xl">{ui("Images & supporting documents")}</h3><p className="mt-2 text-sm text-muted-foreground">{ui("Save a private draft first, then attach product images, test reports or certificates to this version.")}</p></section>}</div>
        {step === 3 && checked && <section aria-label={ui("Consumer passport preview")} className="min-w-0 space-y-4"><div className="rounded-lg border bg-card p-4"><h2 className="text-3xl">{ui("Before anyone scans.")}</h2><p className="mt-2 text-sm text-muted-foreground">{ui("This uses the same consumer view as the public passport. Only files marked public are included. The draft is still private; its QR code and supplier credentials are available after publication.")}</p><div className="mt-4 flex gap-2">{(["phone", "desktop"] as const).map(width => <Button key={width} type="button" size="sm" variant={previewWidth === width ? "default" : "outline"} onClick={() => setPreviewWidth(width)}>{width === "phone" ? ui("Phone") : ui("Wide view")}</Button>)}</div>{!previewFiles.some(file => file.kind === "product_image") && <p className="mt-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">{ui("No public product image is attached to this version, so visitors will see an illustrative sample or a placeholder. Add an image in step 3 and choose “Use as public passport cover”.")}</p>}</div><div className={`mx-auto min-w-0 overflow-hidden rounded-xl border shadow-sm ${previewWidth === "phone" ? "max-w-[390px]" : "w-full"}`}><ConsumerView lang={locale} preview dpp={{ ...checked.draft.data, "opendpp:version": savedRecord?.version, "opendpp:changeSummary": checked.draft.change_summary }} attachments={previewFiles} json={JSON.stringify(checked.draft.data, null, 2)} /></div><div className="rounded-lg border bg-card p-4"><h3 className="text-xl">{ui("Files visitors can download")}</h3>{previewFiles.length ? <ul className="mt-3 space-y-1 text-sm">{previewFiles.map(file => <li key={file.id}>{file.name} {ui("· public")}</li>)}</ul> : <p className="mt-2 text-sm text-muted-foreground">{ui("No public files selected.")}</p>}<p className="mt-3 text-xs text-muted-foreground">{ui("Private files are excluded from this preview and the public passport.")}</p></div></section>}
      </fieldset>

      <aside aria-labelledby="check-and-create" className="space-y-4 rounded-lg border bg-card p-5 lg:sticky lg:top-5">
        <h2 id="check-and-create" className="text-2xl">{ui("Save and publish")}</h2>
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">{ui("Step")} {step + 1} {ui("of 4")}</p>
        <p className="text-sm text-muted-foreground">{ui("Save your draft at any time after entering a product name and GTIN. Publishing makes checked details and explicitly public files available. Product accounts need reviewed GTIN ownership.")}</p>
        <Link href={`/reviews${product?.gtin ? `?gtin=${encodeURIComponent(product.gtin)}` : ""}`} className="inline-block text-sm font-semibold text-primary hover:underline">{ui("Submit ownership evidence →")}</Link>
        {ownershipPending && <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">{ui("GTIN ownership review is required before publication. You can finish your draft, upload evidence and preview it while the review is pending.")}</p>}
        <Button type="button" variant="outline" className="w-full" disabled={Boolean(busy) || attachmentBusy} onClick={saveDraft}>{busy === "saving-draft" ? ui("Saving draft…") : ui("Save private draft")}</Button>
        {savedMessage && <p role="status" className="text-sm text-primary">{savedMessage} <Link href="/workspace" className="font-semibold underline">{ui("My workspace")}</Link></p>}
        <Button type="submit" variant="outline" className="w-full" disabled={Boolean(busy) || attachmentBusy}>
          {busy === "checking" ? ui("Checking passport…") : ui("Run basic validation")}
        </Button>
        {checked && (
          <div role="status" className="space-y-2 rounded-md border bg-background p-3 text-sm">
            <p className="font-semibold">{hasErrors ? ui("Complete the required details") : ui("Basic validation passed")}</p>
            {!hasErrors && <p className="text-muted-foreground">{ui("Review the public preview before publishing. AI review is optional and does not establish factual accuracy.")}</p>}
            {checked.result.semantic_status === "unavailable" && <p className="text-amber-900">{ui("AI review is unavailable. Basic validation and publishing remain available.")}</p>}
            {checked.result.semantic_status === "completed" && <p className="text-muted-foreground">{ui("AI advisory review completed. Treat its notes as suggestions.")}</p>}
            <ul className="space-y-2 wrap-anywhere">
              {checked.result.schema_errors.map((issue, index) => (
                <li key={index} className="text-destructive">
                  {issue.path.length > 0 && <strong>{issue.path.join(".")} · </strong>}{issue.error}
                </li>
              ))}
              {checked.result.semantic_warnings.map((issue, index) => (
                <li key={index} className={issue.severity === "error" ? "text-destructive" : "text-muted-foreground"}>
                  <strong className="capitalize">{ui("AI suggestion ·")} {issue.severity}</strong>{issue.field && ` · ${issue.field}`}<br />{issue.message}
                </li>
              ))}
              {checked.totalIssue && <li className="text-destructive">{checked.totalIssue}</li>}
              {checked.noteIssue && <li className="text-destructive">{checked.noteIssue}</li>}
            </ul>
          </div>
        )}
        <Button type="button" variant="outline" className="w-full" disabled={!checked || Boolean(hasErrors) || Boolean(busy) || attachmentBusy} onClick={runAIReview}>{busy === "reviewing" ? ui("Running AI review…") : ui("Optional AI review")}</Button>
        {product && !existingProduct && <p role="status" className="text-sm text-primary">{ui("Product saved for GTIN")} {product.gtin}{ui(". You can retry creating the passport here.")}</p>}
        {dirty && <p className="text-xs text-muted-foreground">{ui("You have unsaved changes.")}</p>}
        {conflict && <div className="space-y-3 rounded-lg border border-[#d4c8ab] bg-[#faf4e7] p-3 text-sm"><p>{ui("A newer saved version is available. Your local changes have been kept in this form.")}</p>{onReload && <Button type="button" variant="outline" className="w-full" disabled={Boolean(busy) || attachmentBusy} onClick={reloadDraft}>{ui("Open latest saved draft")}</Button>}<Link href="/workspace" className="block font-semibold text-primary hover:underline">{ui("Review in My workspace")}</Link></div>}
        {error && <p role="alert" className="whitespace-pre-line wrap-anywhere rounded border border-destructive/40 p-3 text-sm text-destructive">{error}</p>}
        {step > 0 && <Button type="button" variant="outline" className="w-full" disabled={Boolean(busy) || attachmentBusy} onClick={() => { setPreviewAccepted(false); setStep(value => value - 1); }}>{ui("Back")}</Button>}
        {step < 3 && <Button type="button" className="w-full" disabled={Boolean(busy) || attachmentBusy} onClick={nextStep}>{busy ? ui("Please wait…") : step === 0 ? ui("Continue to details") : step === 1 ? ui("Save details & continue") : ui("Open public preview")}</Button>}
        {step === 3 && <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={previewAccepted} disabled={Boolean(busy)} onChange={event => { event.stopPropagation(); setPreviewAccepted(event.target.checked); }} className="mt-1" /><span>{ui("I reviewed the public details, update note and public files in this preview.")}</span></label>}
        {step === 3 && <Button type="button" className="w-full" disabled={!checked || !previewAccepted || Boolean(ownershipPending) || Boolean(hasErrors) || Boolean(busy) || attachmentBusy} onClick={publish}>
          {busy === "creating-product" ? ui("Creating product…") : busy === "creating-passport" ? ui("Creating passport…") : ui("Publish passport")}
        </Button>}
      </aside>
    </form>
    </div>
  );
}

function FormSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border bg-card p-4 sm:p-6">
      <h2 className="mb-4 text-2xl">{title}</h2>
      <div className="grid gap-4 sm:grid-cols-2">{children}</div>
    </section>
  );
}

function Input({ label, help, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; help?: string }) {
  const helpId = help ? `${props.name}-help` : undefined;
  return (
    <label className="grid min-w-0 gap-1.5 self-start text-sm font-medium">
      {label}
      <input className={inputClass} aria-describedby={helpId} {...props} />
      {help && <span id={helpId} className="text-xs font-normal text-muted-foreground">{help}</span>}
    </label>
  );
}


function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

function PublishedPassport({ params, recovered }: { params: DigitalLinkParams; recovered: boolean }) {
  const ui = useSiteCopy();
  const path = digitalLinkPath(params);
  const publicUrl = new URL(path, process.env.NEXT_PUBLIC_SITE_URL ?? window.location.origin).href;

  return (
    <section aria-labelledby="published-heading" className="grid items-start gap-6 rounded-lg border bg-card p-5 sm:p-8 md:grid-cols-[minmax(0,1fr)_auto]">
      <div className="min-w-0 space-y-4">
        <CheckCircle aria-hidden className="forest" size={30} />
        <h2 id="published-heading" className="text-4xl">{recovered ? ui("Passport already saved") : ui("Your passport is ready")}</h2>
        <p className="text-muted-foreground">{recovered ? ui("Open the saved record to check the published details.") : ui("Open the passport or download the QR code for your product.")}</p>
        <a href={path} className="block wrap-anywhere rounded border bg-background p-3 font-mono text-sm text-primary hover:underline">{publicUrl}</a>
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm font-semibold">
          {VIEW_TYPES.map((view) => (
            <Link key={view} href={`${path}?view=${view}`} className="text-primary hover:underline">
              {VIEW_LABELS[view]} <ArrowUpRight aria-hidden className="inline" size={14} />
            </Link>
          ))}
          <Link href="/workspace" className="text-primary hover:underline">{ui("My workspace")}</Link>
        </div>
      </div>
      <PassportQr params={params} />
    </section>
  );
}
