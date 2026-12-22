import Link from "next/link";
import { ArrowUpRight, Link2 } from "lucide-react";
import type { AnchorProof, Lang } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { t } from "@/lib/i18n";

export function AnchorStatusCard({ proofs, lang, showLearnLink = true }: { proofs: AnchorProof[] | null; lang?: Lang; showLearnLink?: boolean }) {
  const proof = [...(proofs ?? [])].sort((a, b) => new Date(b.anchored_at).getTime() - new Date(a.anchored_at).getTime())[0];
  return <section id="on-chain-proof" className="passport-section passport-anchor">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="flex items-center gap-2 text-lg"><Link2 aria-hidden size={17} /> {t(lang, "anchor.title")}</h2>
      <span className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${proof ? "border-primary/20 bg-primary/10 text-primary" : "border-amber-300 bg-amber-50 text-amber-950"}`}>
        {proof ? t(lang, "anchor.anchored") : t(lang, proofs === null ? "anchor.unavailable" : "anchor.unanchored")}
      </span>
    </div>
    {proof ? <dl className="mt-3 grid gap-2 text-xs">
      <div className="flex flex-wrap gap-x-5 gap-y-1"><dt className="text-muted-foreground">{t(lang, "anchor.chain")}</dt><dd className="font-mono tabular-nums"><bdi dir="ltr">{proof.chain}</bdi></dd><dt className="text-muted-foreground">{t(lang, "anchor.block")}</dt><dd className="font-mono tabular-nums">{proof.block_number}</dd></div>
      <div><dt className="text-muted-foreground">{t(lang, "anchor.anchoredAt", { date: formatDateTime(proof.anchored_at) })}</dt></div>
      <div><dt className="text-muted-foreground">{t(lang, "anchor.snapshot")}</dt><dd className="mt-0.5 break-all font-mono tabular-nums"><bdi dir="ltr">{proof.snapshot_hash}</bdi></dd></div>
      <div><dt className="text-muted-foreground">{t(lang, "anchor.tx")}</dt><dd className="mt-0.5 break-all font-mono tabular-nums">
        {proof.explorer_tx_url ? <a href={proof.explorer_tx_url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline"><bdi dir="ltr">{proof.tx_hash}</bdi> <ArrowUpRight aria-hidden className="inline" size={12} /></a> : <bdi dir="ltr">{proof.tx_hash}</bdi>}
      </dd></div>
      {proof.chain === "sepolia" && <p className="text-[11px] text-muted-foreground">{t(lang, "anchor.testnet")}</p>}
    </dl> : <div className="mt-3 space-y-2 text-sm text-muted-foreground">
      <p>{t(lang, proofs === null ? "anchor.unavailableNote" : "anchor.offchain")}</p>
    </div>}
    {showLearnLink && <Link href="/standards#anchoring" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
      {t(lang, "anchor.learn")} <ArrowUpRight aria-hidden size={12} />
    </Link>}
  </section>;
}
