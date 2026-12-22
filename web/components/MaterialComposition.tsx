"use client";

import { useState, type CSSProperties } from "react";
import { ViewportReveal } from "@/components/ViewportReveal";
import type { Lang } from "@/lib/api";
import type { TextileDigitalProductPassport } from "@/lib/generated/textile-dpp";
import { t } from "@/lib/i18n";
import "./material-composition.css";

type Materials = TextileDigitalProductPassport["composition"]["materials"];

export function MaterialComposition({ materials, lang, compact = false }: {
  materials: Materials; lang?: Lang; compact?: boolean;
}) {
  const [hovered, setHovered] = useState<number | null>(null);
  const [focused, setFocused] = useState<number | null>(null);
  const active = hovered ?? focused;
  const whole = materials.reduce((sum, material) => sum + material.percentage, 0);
  const stacked = Math.abs(whole - 100) < 1e-9;
  const matrix = !compact && whole === 100 && materials.every(({ percentage }) => Number.isInteger(percentage) && percentage >= 0);
  const cells = matrix ? materials.flatMap(({ percentage }, index) => Array<number>(percentage).fill(index)) : [];
  if (!materials.length) return null;

  return (
    <ViewportReveal className={`material-composition ${compact ? "material-composition-compact" : "material-composition-detail"}`}>
      <div aria-hidden="true" className={matrix ? "material-matrix" : stacked ? "material-stack" : "material-individual"}>
        {matrix ? cells.map((material, index) => (
          <span key={index} data-fiber={material % 6} data-dimmed={active !== null && active !== material}
            style={{ "--material-delay": `${(Math.floor(index / 10) + (index % 10)) * 19}ms` } as CSSProperties} />
        )) : materials.map(({ percentage }, index) => (
          <span key={index} data-fiber={index % 6} data-dimmed={active !== null && active !== index} style={{ width: `${percentage}%` }} />
        ))}
      </div>
      <ul className="material-legend">
        {materials.map((material, index) => (
          <li key={`${material.name}:${index}`} tabIndex={compact ? undefined : 0}
            onPointerEnter={() => setHovered(index)} onPointerLeave={() => setHovered(null)}
            onFocus={() => setFocused(index)} onBlur={() => setFocused(null)}>
            <span className="material-swatch" data-fiber={index % 6} aria-hidden />
            <span>{material.name}</span>
            <bdi dir="ltr">{material.percentage}%</bdi>
            {!!material.recycledContentPercentage && <small>{t(lang, "consumer.recycled", { percent: material.recycledContentPercentage })}</small>}
          </li>
        ))}
      </ul>
    </ViewportReveal>
  );
}
