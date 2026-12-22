import type { TextileDigitalProductPassport } from "@/lib/generated/textile-dpp";

const API_BASE_URL =
  process.env.API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type DPPJsonLd = TextileDigitalProductPassport & {
  "@context"?: Record<string, string>;
  "@type"?: string | string[];
  "@id"?: string;
  "opendpp:recordId"?: string;
  "opendpp:version"?: number;
  "opendpp:changeSummary"?: string | null;
  "opendpp:publishedAt"?: string | null;
};

export const SUPPORTED_LANGS = ["en", "de", "fr", "ar", "zh"] as const;
export type Lang = (typeof SUPPORTED_LANGS)[number];
export const RTL_LANGS: Lang[] = ["ar"];

/** `cn`, `zh-CN`, `zh-Hans` and `zh-Hant` are accepted as aliases for `zh`. */
export function normalizeLang(input: unknown): Lang | undefined {
  if (typeof input !== "string") return undefined;
  const value = input.trim().toLowerCase();
  if (value === "cn" || value === "zh-cn" || value === "zh-hans" || value === "zh-hant") return "zh";
  return SUPPORTED_LANGS.find((supported) => supported === value);
}

export type DigitalLinkParams = {
  gtin: string;
  lot?: string;
  serial?: string;
};

export function digitalLinkPath({ gtin, lot, serial }: DigitalLinkParams): string {
  let path = `/01/${encodeURIComponent(gtin)}`;
  if (lot !== undefined) path += `/10/${encodeURIComponent(lot)}`;
  if (serial !== undefined) path += `/21/${encodeURIComponent(serial)}`;
  return path;
}

export class DPPNotFoundError extends Error {}
export type WithdrawalNotice = {
  id: string; status: "withdrawn"; version: number; withdrawal_record_id: string;
  withdrawal_reason: string | null; withdrawn_at: string | null; withdrawn_by: string | null;
};
export class DPPWithdrawnError extends Error {
  constructor(public readonly notice: WithdrawalNotice) {
    super("This passport has been withdrawn.");
    this.name = "DPPWithdrawnError";
  }
}

export async function fetchDPP(params: DigitalLinkParams): Promise<DPPJsonLd> {
  const url = `${API_BASE_URL}${digitalLinkPath(params)}`;
  const res = await fetch(url, {
    headers: { Accept: "application/ld+json" },
    signal: AbortSignal.timeout(8000),
    cache: "no-store",
  });
  if (res.status === 410) throw new DPPWithdrawnError(await res.json() as WithdrawalNotice);
  if (res.status === 404) {
    throw new DPPNotFoundError(`No DPP found for ${digitalLinkPath(params)}`);
  }
  if (!res.ok) {
    throw new Error(`API error ${res.status} fetching ${url}`);
  }
  return (await res.json()) as DPPJsonLd;
}

export type DPPRecordSummary = {
  materials: TextileDigitalProductPassport["composition"]["materials"] | null;
  cover_attachment_id: string | null;
  can_add_batch: boolean;
  id: string;
  product_id: string;
  lot: string | null;
  serial: string | null;
  identification: TextileDigitalProductPassport["identification"];
};

export type ProductIdentity = {
  ownership_verified?: boolean;
  id: string;
  gtin: string;
  name: string;
  manufacturer: string | null;
};

export async function listProducts(offset = 0, gtin = "", sessionCookie = ""): Promise<ProductIdentity[]> {
  const query = new URLSearchParams({ offset: String(offset), limit: "25", ...(gtin && { gtin }) });
  const res = await fetch(`${API_BASE_URL}/api/products/mine?${query}`, {
    headers: { Cookie: sessionCookie }, cache: "no-store", signal: AbortSignal.timeout(5000),
  });
  if (!res.ok) throw new Error(`Product directory returned HTTP ${res.status}.`);
  return await res.json() as ProductIdentity[];
}

export async function fetchProduct(id: string, sessionCookie = ""): Promise<ProductIdentity | null> {
  const res = await fetch(`${API_BASE_URL}/api/products/${encodeURIComponent(id)}`, {
    headers: { Cookie: sessionCookie }, cache: "no-store", signal: AbortSignal.timeout(5000),
  });
  if (res.status === 404 || res.status === 422) return null;
  if (!res.ok) throw new Error(`Product lookup returned HTTP ${res.status}.`);
  return await res.json() as ProductIdentity;
}

export type PassportCatalog = { items: DPPRecordSummary[]; total: number; limit: number; offset: number };

export async function listDPPRecords(query = "", sessionCookie = ""): Promise<PassportCatalog> {
  const response = await fetch(`${API_BASE_URL}/api/catalog/passports?${query}`, {
    headers: { Cookie: sessionCookie },
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error(`Passport directory returned HTTP ${response.status}.`);
  return (await response.json()) as PassportCatalog;
}

export function qrUrl(
  params: DigitalLinkParams,
  opts: { format?: "svg" | "png"; size?: number } = {},
): string {
  const q = new URLSearchParams();
  if (opts.format) q.set("format", opts.format);
  if (opts.size) q.set("size", String(opts.size));
  const qs = q.toString();
  return `${API_BASE_URL}/api/qr${digitalLinkPath(params)}${qs ? `?${qs}` : ""}`;
}

/** Server-side helper: fetch a DPP translated into `lang`. Returns the
 *  translated `data` payload (same shape as the JSON-LD body, without
 *  the @context wrapper). Falls back to the original if the API errors.
 */
export async function fetchTranslatedDPP(
  recordId: string,
  lang: Lang,
  clientIp?: string,
): Promise<TextileDigitalProductPassport | null> {
  if (lang === "en") return null;
  const res = await fetch(
    `${API_BASE_URL}/api/dpp/${encodeURIComponent(recordId)}/translate?lang=${lang}`,
    { cache: "no-store", ...(clientIp && { headers: { "X-Forwarded-For": clientIp } }) },
  );
  if (!res.ok) return null;
  const body = (await res.json()) as {
    data: TextileDigitalProductPassport;
    lang: Lang;
    cached: boolean;
  };
  return body.data;
}

/** Browser-visible API base URL. The web container talks to `api:8000`
 *  server-side (RSC), but the browser must hit the host-mapped port. */
export const PUBLIC_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8080";

export type VerifiableCredential = {
  id: string;
  attestation_type: string;
  subject_id: string;
  jwt: string;
  body: {
    issuer: string;
    validFrom?: string;
    type: string[];
    credentialSubject: Record<string, unknown> & {
      certificationScheme?: string;
      certificationId?: string;
      certification?: { scheme?: string; identifier?: string; issuedOn?: string; validUntil?: string };
    };
    [k: string]: unknown;
  };
  supplier: { name: string; did: string };
  status: "active" | "revoked"; temporal_status: string;
  revoked_at: string | null; revocation_reason: string | null; revoked_by: string | null;
};

export type PassportAttachment = {
  id: string; record_id: string; kind: "product_image" | "report" | "certificate";
  visibility: "private" | "public"; name: string; content_type: string; byte_size: number;
  sha256: string; created_at: string; is_cover: boolean;
  claim_links: { path: string; label: string; status: "current" | "needs_review" }[];
};

export const attachmentFileUrl = (id: string, download = false) => `${PUBLIC_API_BASE_URL}/api/attachments/${encodeURIComponent(id)}/file${download ? "?download=true" : ""}`;

export async function fetchPublicAttachments(recordId: string): Promise<PassportAttachment[]> {
  const response = await fetch(`${API_BASE_URL}/api/dpp/${encodeURIComponent(recordId)}/attachments`, { cache: "no-store" });
  if (!response.ok) return [];
  return (await response.json() as { items: PassportAttachment[] }).items.filter(item => item.visibility === "public");
}

export type OwnershipSummary = { gtin: string; ownership_verified: boolean; legal_name: string | null };

export async function fetchOwnership(gtin: string): Promise<OwnershipSummary | undefined> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/trust/products/${encodeURIComponent(gtin)}`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!response.ok) return undefined;
    return await response.json() as OwnershipSummary;
  } catch {
    return undefined;
  }
}

export async function fetchCredentials(recordId: string, options?: { reportUnavailable: boolean }): Promise<VerifiableCredential[]> {
  const res = await fetch(`${API_BASE_URL}/api/vc/dpp/${encodeURIComponent(recordId)}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
  });
  if (!res.ok) {
    if (options?.reportUnavailable) throw new Error(`Credential service returned HTTP ${res.status}`);
    return [];
  }
  return (await res.json()) as VerifiableCredential[];
}

export type AnchorProof = {
  id: string;
  chain: string;
  snapshot_hash: string;
  tx_hash: string;
  block_number: number;
  explorer_tx_url: string | null;
  anchored_at: string;
};

export async function fetchAnchorProofs(recordId: string, options?: { reportUnavailable: boolean }): Promise<AnchorProof[]> {
  const res = await fetch(
    `${API_BASE_URL}/api/anchor/${encodeURIComponent(recordId)}/proof`,
    { cache: "no-store", signal: AbortSignal.timeout(8000) },
  );
  if (!res.ok) {
    if (options?.reportUnavailable) throw new Error(`Anchor proof service returned HTTP ${res.status}`);
    return [];
  }
  return (await res.json()) as AnchorProof[];
}
