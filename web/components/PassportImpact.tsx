import type { DPPJsonLd, Lang } from "@/lib/api";
import { methodologyLabel, scopeLabel } from "@/lib/format";
import { t } from "@/lib/i18n";
import { ViewportReveal } from "@/components/ViewportReveal";

export function PassportImpact({ dpp, lang }: { dpp: DPPJsonLd; lang?: Lang }) {
  const footprint = dpp.environmental?.carbonFootprint;
  const water = dpp.environmental?.waterUsageLiters;
  return (
    <ViewportReveal className="passport-impact-visual">
      <dl className="passport-impact">
        <div><dt>{t(lang, "consumer.carbon")}</dt><dd>{footprint ? <bdi dir="ltr">{footprint.valueKgCO2e} <small>kg CO₂e</small></bdi> : "—"}</dd></div>
        <div><dt>{t(lang, "consumer.waterShort")}</dt><dd>{water !== undefined ? <bdi dir="ltr">{water} <small>L</small></bdi> : "—"}</dd></div>
        <div><dt>{t(lang, "consumer.traceSteps")}</dt><dd>{dpp.origin.supplyChain?.length ?? 0}</dd></div>
      </dl>
      {footprint && <dl className="passport-impact-meta">
        <div><dt>{t(lang, "regulator.scope")}</dt><dd>{scopeLabel(lang, footprint.scope)}</dd></div>
        {footprint.methodology && <div><dt>{t(lang, "regulator.methodology")}</dt><dd>{methodologyLabel(lang, footprint.methodology)}</dd></div>}
      </dl>}
    </ViewportReveal>
  );
}
