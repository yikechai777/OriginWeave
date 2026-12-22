import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

export function InformationSources({ lang }: { lang?: Lang }) {
  return <section aria-label={t(lang, "consumer.sourcesTitle")} className="space-y-3 rounded-lg border bg-background p-4 text-xs leading-relaxed text-muted-foreground"><h2 className="text-xl text-foreground">{t(lang, "consumer.sourcesTitle")}</h2><p>{t(lang, "consumer.sourcesDeclared")}</p><p>{t(lang, "consumer.sourcesCredential")}</p><p>{t(lang, "consumer.sourcesOwnership")}</p></section>;
}
