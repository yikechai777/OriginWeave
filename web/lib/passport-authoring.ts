import { digitalLinkPath, PUBLIC_API_BASE_URL, type DigitalLinkParams, type ProductIdentity } from "@/lib/api";
import type { TextileDigitalProductPassport } from "@/lib/generated/textile-dpp";

export type PassportData = TextileDigitalProductPassport;
export type EndOfLife = PassportData["lifecycleGuidance"]["endOfLifeOptions"][number];

export const END_OF_LIFE_OPTIONS = [
  "reuse", "repair", "recycle", "compost", "incinerate", "landfill",
] as const satisfies readonly EndOfLife[];

export type PassportDraft = {
  data: PassportData;
  manufacturer: string;
  change_summary: string | null;
};

type SchemaIssue = { path: (string | number)[]; error: string };
type SemanticWarning = { severity: "info" | "warning" | "error"; field: string | null; message: string };

export type ValidationResult = {
  schema_errors: SchemaIssue[];
  semantic_warnings: SemanticWarning[];
  ok: boolean;
  semantic_status?: "not_requested" | "completed" | "unavailable";
};

type CreatedPassport = { id: string; product_id: string; lot: string | null; serial: string | null };

async function post<T>(path: string, payload: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${PUBLIC_API_BASE_URL}${path}`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(45000),
    });
  } catch {
    throw new Error("Could not reach the passport service. Check the connection and try again.");
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    if (typeof detail === "string") throw new Error(detail);
    if (detail && Array.isArray(detail.errors)) {
      throw new Error(detail.errors.map((issue: SchemaIssue) => `${issue.path.join(".")}: ${issue.error}`).join("\n"));
    }
    if (Array.isArray(detail)) {
      throw new Error(detail.map((issue: { loc: string[]; msg: string }) => `${issue.loc.join(".")}: ${issue.msg}`).join("\n"));
    }
    throw new Error(`The passport service returned HTTP ${response.status}.`);
  }
  return response.json() as Promise<T>;
}

export async function checkPassport(draft: PassportDraft): Promise<ValidationResult> {
  const result = await post<{ schema_errors: SchemaIssue[]; ok: boolean }>("/api/validate/basic", {
    schema_version: draft.data.schemaVersion,
    data: draft.data,
  });
  return { ...result, semantic_warnings: [], semantic_status: "not_requested" };
}

export async function reviewPassport(draft: PassportDraft): Promise<ValidationResult> {
  const result = await post<ValidationResult>("/api/validate/semantic", {
    schema_version: draft.data.schemaVersion,
    data: draft.data,
  });
  return { ...result, semantic_status: "completed" };
}

export function createProduct({ data, manufacturer }: PassportDraft) {
  return post<ProductIdentity>("/api/products", {
    gtin: data.identification.gtin,
    name: data.identification.productName,
    category: "textile",
    manufacturer: manufacturer || null,
  });
}

export function createPassport(productId: string, { data }: PassportDraft) {
  const { lot, serial } = data.identification;
  return post<CreatedPassport>("/api/dpp", {
    product_id: productId,
    schema_version: data.schemaVersion,
    lot: lot ?? null,
    serial: serial ?? null,
    data,
  });
}

export async function findPublishedPassport(productId: string, params: DigitalLinkParams) {
  const resolved = await fetch(`${PUBLIC_API_BASE_URL}${digitalLinkPath(params)}`, {
    cache: "no-store",
    headers: { Accept: "application/ld+json" },
    signal: AbortSignal.timeout(10000),
  });
  if (resolved.status === 404) return false;
  if (!resolved.ok) throw new Error("Could not check whether the passport was already saved. Try again shortly.");
  const body = await resolved.json() as { "opendpp:recordId"?: string };
  if (!body["opendpp:recordId"]) return false;

  const record = await fetch(`${PUBLIC_API_BASE_URL}/api/dpp/${encodeURIComponent(body["opendpp:recordId"])}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
  if (!record.ok) throw new Error("Could not confirm ownership of the saved passport. Try again shortly.");
  return (await record.json() as CreatedPassport).product_id === productId;
}

export function publishedQrUrl(params: DigitalLinkParams, format: "svg" | "png") {
  return `${PUBLIC_API_BASE_URL}/api/qr${digitalLinkPath(params)}?format=${format}&size=8`;
}
