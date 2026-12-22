"use client";

import { useState } from "react";
import type { DPPJsonLd, Lang } from "@/lib/api";
import { supplyStepLabel, t } from "@/lib/i18n";

export function SupplyChain({ steps, lang, showIdentifiers = false }: {
  steps: NonNullable<DPPJsonLd["origin"]["supplyChain"]>;
  lang?: Lang;
  showIdentifiers?: boolean;
}) {
  const [selected, setSelected] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const display = hovered ?? selected;
  const current = steps[display];

  if (!current) return <p className="text-sm text-muted-foreground">{t(lang, "consumer.noSupplyChain")}</p>;

  const countries = new Intl.DisplayNames(lang ?? "en", { type: "region", fallback: "code" });
  const countryName = /^[A-Z]{2}$/.test(current.country) ? countries.of(current.country) : current.country;

  return (
    <div className="chain-network">
      <ol aria-label={t(lang, "regulator.supplyChain")} className="chain-nodes">
        {steps.map((step, index) => (
          <li key={`${step.step}:${index}`} data-active={index === display}>
            <button type="button" aria-pressed={selected === index} aria-controls="chain-stage"
              onPointerEnter={event => { if (event.pointerType === "mouse") setHovered(index); }}
              onPointerLeave={() => setHovered(null)}
              onClick={() => { setSelected(index); setHovered(null); }}>
              <span className="chain-node-key"><span className="chain-index">{String(index + 1).padStart(2, "0")}</span><bdi dir="ltr">{step.country}</bdi></span>
              <strong>{supplyStepLabel(lang, step.step)}</strong>
            </button>
          </li>
        ))}
      </ol>
      <div id="chain-stage" className="chain-stage" aria-live={hovered === null ? "polite" : "off"}>
        <div>
          <p className="brand-eyebrow">{countryName} <bdi dir="ltr">· {current.country}</bdi></p>
          <p className="chain-stage-title">{supplyStepLabel(lang, current.step)}</p>
          {showIdentifiers && (current.supplierId || current.attestationCredentialId) && (
            <p className="chain-identifiers">
              {current.supplierId && <bdi dir="ltr">{current.supplierId}</bdi>}
              {current.attestationCredentialId && <bdi dir="ltr">{current.attestationCredentialId}</bdi>}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
