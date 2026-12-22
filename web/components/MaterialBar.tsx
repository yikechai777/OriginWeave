import type { Lang } from "@/lib/api";
import type { TextileDigitalProductPassport } from "@/lib/generated/textile-dpp";
import { t } from "@/lib/i18n";

export function MaterialBar({ materials, lang }: {
  materials: TextileDigitalProductPassport["composition"]["materials"];
  lang?: Lang;
}) {
  return (
    <ul className="space-y-3 text-sm passport-materials">
      {materials.map((material) => (
        <li key={material.name}>
          <div className="flex flex-wrap justify-between gap-x-3">
            <span>{material.name}</span>
            <span>
              <bdi dir="ltr" className="passport-material-value">{material.percentage}%</bdi>
              {!!material.recycledContentPercentage && (
                <span className="ms-2 text-xs text-muted-foreground">{t(lang, "consumer.recycled", { percent: material.recycledContentPercentage })}</span>
              )}
            </span>
          </div>
          <div aria-hidden className="mt-1.5 h-2 overflow-hidden bg-muted">
            <div className="material-fill h-full bg-primary" style={{ width: `${material.percentage}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
