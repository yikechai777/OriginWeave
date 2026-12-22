import Link from "next/link";
import { SiteLayout } from "@/components/SiteLayout";
import { ShieldAlert } from "lucide-react";
import type { Lang, WithdrawalNotice } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { t } from "@/lib/i18n";

export function WithdrawnPassport({ notice, lang }: { notice: WithdrawalNotice; lang?: Lang }) {
  return <SiteLayout current="/products" lang={lang}><section className="mx-auto max-w-3xl px-5 py-14 sm:py-24">
      <div className="border-t border-primary pt-6 sm:pt-10"><ShieldAlert aria-hidden className="mb-5 text-[#8a6428]" size={32} />
        <p className="mb-3 text-xs font-semibold uppercase tracking-[.16em] text-muted-foreground">{t(lang, "withdrawn.eyebrow")}</p>
        <h1 className="text-4xl sm:text-5xl">{t(lang, "withdrawn.title")}</h1>
        <p className="mt-5 leading-relaxed text-muted-foreground">{t(lang, "withdrawn.intro")}</p>
        <dl className="mt-7 space-y-4 border-y py-5 text-sm">
          <div><dt className="font-semibold">{t(lang, "withdrawn.reason")}</dt><dd className="mt-1 whitespace-pre-wrap wrap-anywhere text-muted-foreground">{notice.withdrawal_reason ?? t(lang, "withdrawn.noReason")}</dd></div>
          <div><dt className="font-semibold">{t(lang, "withdrawn.at")}</dt><dd className="mt-1 text-muted-foreground">{notice.withdrawn_at ? formatDateTime(notice.withdrawn_at) : t(lang, "withdrawn.notRecorded")}</dd></div>
          <div><dt className="font-semibold">{t(lang, "withdrawn.version")}</dt><dd className="mt-1 text-muted-foreground">{notice.version}</dd></div>
        </dl>
        <p className="mt-5 text-sm leading-relaxed text-muted-foreground">{t(lang, "withdrawn.keep")}</p>
        <Link href="/products" className="mt-7 inline-block rounded-lg bg-primary px-5 py-3 text-sm font-semibold text-primary-foreground">{t(lang, "withdrawn.explore")}</Link>
      </div>
    </section>
  </SiteLayout>;
}
