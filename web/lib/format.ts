import type { Lang } from "./api";

/** Treat API timestamps without an offset as UTC so dates don't shift by timezone. */
function asUtc(value: string): string {
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value);
  return /^\d{4}-\d{2}-\d{2}T/.test(value) && !hasZone ? `${value}Z` : value;
}

/** Render a date-only or timestamp value without exposing raw ISO strings. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "";
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const date = new Date(dateOnly ? `${value}T00:00:00Z` : asUtc(value));
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-CA", { timeZone: "UTC", year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}

/** Fixed, locale-independent date + time format, always in UTC. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(asUtc(value));
  if (Number.isNaN(date.getTime())) return value;
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "UTC", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(date);
  const pick = (type: string) => parts.find(part => part.type === type)?.value ?? "";
  return `${pick("year")}-${pick("month")}-${pick("day")} ${pick("hour")}:${pick("minute")} UTC`;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10 * 1024 ? 1 : 0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const SCOPE_ZH: Record<string, string> = {
  "cradle-to-gate": "摇篮到大门",
  "cradle-to-grave": "摇篮到坟墓",
  "gate-to-gate": "大门到大门",
};

export function scopeLabel(lang: Lang | undefined, value: string | undefined): string {
  if (!value) return "";
  if (lang === "zh") return SCOPE_ZH[value] ?? value.replaceAll("-", " ");
  return value;
}

export function methodologyLabel(lang: Lang | undefined, value: string | undefined): string {
  if (!value) return "";
  if (lang === "zh" && value === "PEF") return "PEF 方法";
  return value;
}

const REVOCATION_ZH: Record<string, string> = {
  "Issuer withdrew this statement after a re-audit.": "签发方在复审后撤销了该声明。",
};

/**
 * Supplier reasons are free text. Keep the interface in one language: known
 * reasons are localized, other non-Chinese reasons fall back to a neutral
 * Chinese sentence instead of leaking an English paragraph into a Chinese UI.
 */
export function localizedRevocationReason(lang: Lang | undefined, reason: string | null | undefined): string {
  if (!reason) return "";
  const hasChinese = /[\u4e00-\u9fff]/.test(reason);
  if (lang === "zh") {
    if (REVOCATION_ZH[reason]) return REVOCATION_ZH[reason];
    if (hasChinese) return reason;
    return "签发方已撤销该声明，具体原因由签发方提供。";
  }
  if (hasChinese) return "The issuer revoked this statement; the supplier provided the reason in another language.";
  return reason;
}
