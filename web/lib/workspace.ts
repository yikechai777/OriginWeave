import { PUBLIC_API_BASE_URL, type ProductIdentity } from "@/lib/api";
import type { PassportData } from "@/lib/passport-authoring";

export type WorkspaceRecord = {
  id: string; product_id: string; lot: string | null; serial: string | null;
  schema_version: string; status: "draft" | "published" | "discarded" | "withdrawn"; version: number; edit_revision: number;
  is_latest_published: boolean; can_revise: boolean; can_edit: boolean; can_discard: boolean; can_withdraw: boolean;
  has_public_passport: boolean;
  withdrawal_reason: string | null; withdrawn_at: string | null; withdrawn_by: string | null;
  previous_record_id: string | null; published_at: string | null;
  change_summary: string | null;
  created_at: string; updated_at: string; data: PassportData; product: ProductIdentity;
};
export type WorkspacePage = { items: WorkspaceRecord[]; total: number; limit: number; offset: number };

export class WorkspaceError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function workspaceRequest<T>(path: string, method = "GET", payload?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${PUBLIC_API_BASE_URL}${path}`, {
    method, credentials: "include", cache: "no-store", signal: signal ?? AbortSignal.timeout(30000),
    ...(payload !== undefined && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (typeof body?.detail === "string") throw new WorkspaceError(body.detail, response.status);
    if (body?.detail?.errors) throw new Error(body.detail.errors.map((issue: { path: string[]; error: string }) => `${issue.path.join(".")}: ${issue.error}`).join("\n"));
    throw new Error(`The workspace service returned HTTP ${response.status}.`);
  }
  return body as T;
}
