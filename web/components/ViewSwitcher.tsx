import Link from "next/link";
import type { Lang } from "@/lib/api";
import { VIEW_TYPES, viewLabel, type ViewType } from "@/lib/views";

export function ViewSwitcher({ basePath, current, lang }: {
  basePath: string;
  current: ViewType;
  lang: Lang;
}) {
  return (
    <nav aria-label="Audience">
      <ul>
        {VIEW_TYPES.map((view) => (
          <li key={view}>
            <Link href={`${basePath}?view=${view}&lang=${lang}`}
              aria-current={current === view ? "page" : undefined}
              className="block rounded px-3 py-2 text-sm hover:bg-muted aria-[current=page]:font-semibold aria-[current=page]:text-primary">
              {viewLabel(lang, view)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
