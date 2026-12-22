export type PassportStatusValue = "Published" | "Withdrawn" | "No public record" | "Record temporarily unavailable";

export function PassportStatus({ status, label }: { status: PassportStatusValue; label: string }) {
  return <span className="passport-status" data-status={status}>{label}</span>;
}
