import Link from "next/link";

export function BrandLogo({ label }: { label: string }) {
  return (
    <Link href="/" className="brand-lockup" aria-label={label}>
      <svg className="brand-mark" viewBox="0 0 32 32" fill="currentColor" aria-hidden="true">
        <path d="M11 0h21L21 11h11v10H21L10 32H0V21h11V11H0v10l11-10z" />
        <path d="M11 21h10V11z" />
      </svg>
      <span>OriginWeave</span>
    </Link>
  );
}
