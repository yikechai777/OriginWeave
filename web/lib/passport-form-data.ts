import type { ProductIdentity } from "./api";
import { END_OF_LIFE_OPTIONS, type PassportData, type PassportDraft } from "./passport-authoring";

export function readDraft(form: FormData, product: ProductIdentity | undefined, requireLot: boolean, partial = false, initial?: PassportData): PassportDraft {
  const text = (name: string) => String(form.get(name) ?? "").trim();
  const gtin = product?.gtin ?? text("gtin");
  const productName = initial ? text("productName") : product?.name ?? text("productName");
  const manufacturer = product ? product.manufacturer ?? "" : text("manufacturer");
  const lot = text("lot");
  const serial = text("serial");
  if (!/^(?:[0-9]{8}|[0-9]{12,14})$/.test(gtin)) throw new Error("GTIN must contain 8, 12, 13 or 14 digits.");
  if (!productName) throw new Error("Enter a product name before saving a draft.");
  if (requireLot && !lot) throw new Error("Enter a batch or lot for this product.");
  if (serial && !lot) throw new Error("Enter a batch or lot before adding a serial number.");
  for (const [label, value] of [["Batch or lot", lot], ["Serial number", serial]]) {
    if (value && (!/^[A-Za-z0-9._-]{1,20}$/.test(value) || value === "." || value === "..")) {
      throw new Error(`${label} must use letters, digits, hyphens, underscores or periods and form a valid link segment.`);
    }
  }

  const shares = form.getAll("materialPercentage");
  const materialIds = form.getAll("materialRowId");
  const materials = form.getAll("materialName").map((name, index) => ({
    ...initial?.composition?.materials?.[Number(materialIds[index])],
    name: String(name).trim(),
    percentage: Number(shares[index]),
  }));
  const firstMaterial = materials[0];
  if (!partial && !firstMaterial) throw new Error("Add at least one material.");
  const careInstructions = text("careInstructions").split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const firstInstruction = careInstructions[0];
  if (!partial && !firstInstruction) throw new Error("Enter at least one care instruction.");
  const endOfLife = END_OF_LIFE_OPTIONS.find((option) => option === text("endOfLife"));
  if (!partial && !endOfLife) throw new Error("Select an end-of-life option.");
  const repairGuidance = text("repairGuidance");
  const supplyChain = form.getAll("supplyRowId").map(id => {
    const index = Number(id);
    return {
      ...initial?.origin?.supplyChain?.[index],
      step: text(`supplyStep:${id}`), country: text(`supplyCountry:${id}`),
      supplierId: text(`supplySupplier:${id}`) || undefined,
      attestationCredentialId: text(`supplyCredential:${id}`) || undefined,
    };
  }).filter(row => row.step || row.country || row.supplierId || row.attestationCredentialId);
  const certifications = form.getAll("certificateRowId").map(id => ({
    ...initial?.compliance?.certifications?.[Number(id)],
    scheme: text(`certificateScheme:${id}`), identifier: text(`certificateId:${id}`),
    issuedOn: text(`certificateIssued:${id}`) || undefined,
    validUntil: text(`certificateUntil:${id}`) || undefined,
    verifiableCredentialId: text(`certificateCredential:${id}`) || undefined,
  })).filter(row => row.scheme || row.identifier || row.issuedOn || row.validUntil);

  const data = {
    ...initial,
    schemaVersion: "textile-dpp.v1",
    identification: {
      ...initial?.identification,
      gtin, productName, brand: text("brand"),
      ...(lot && { lot }),
      ...(serial && { serial }),
    },
    composition: { ...initial?.composition, materials: materials.filter(material => material.name) },
    origin: { ...initial?.origin, countryOfManufacture: text("countryOfManufacture"), countryOfFinalProcessing: text("countryOfFinalProcessing") || undefined, supplyChain },
    manufacturing: { ...initial?.manufacturing, manufacturingDate: text("manufacturingDate"), ...(lot && { batchNumber: lot }) },
    compliance: { ...initial?.compliance, certifications },
    lifecycleGuidance: {
      ...initial?.lifecycleGuidance,
      careInstructions,
      endOfLifeOptions: endOfLife ? [endOfLife, ...(initial?.lifecycleGuidance?.endOfLifeOptions?.slice(1) ?? [])] : [],
      repairGuidance: repairGuidance || undefined,
    },
    authority: {
      ...initial?.authority,
      economicOperator: { ...initial?.authority?.economicOperator, name: text("operatorName"), country: text("operatorCountry") },
      dataCarrier: "qr-code",
    },
  } as PassportData;
  return { manufacturer, data, change_summary: text("changeSummary") || null };
}

export function stableJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value !== null && typeof value === "object") return `{${Object.keys(value).filter(key => (value as Record<string, unknown>)[key] !== undefined).sort().map(key => `${JSON.stringify(key)}:${stableJson((value as Record<string, unknown>)[key])}`).join(",")}}`;
  return JSON.stringify(value) ?? "null";
}

