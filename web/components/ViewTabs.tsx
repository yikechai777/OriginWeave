import Link from "next/link";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { VIEW_TYPES, viewLabel, type ViewType } from "@/lib/views";

export function ViewTabs({ basePath, current, lang }: {
  basePath: string;
  current: ViewType;
  lang: Lang;
}) {
  return (
    <nav aria-label={t(lang, "view.audience")} className="passport-view-tabs no-print">
      {VIEW_TYPES.map((view) => {
        const active = current === view;
        return (
          <Link
            key={view}
            href={`${basePath}?view=${view}&lang=${lang}`}
            aria-current={active ? "page" : undefined}
            className="passport-view-tab"
          >
            {viewLabel(lang, view)}
          </Link>
        );
      })}
    </nav>
  );
}
