"use client";
import Link from "next/link";
import { Check, ChevronDown } from "lucide-react";
import { SUPPORTED_LANGS, type Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

const LANG_LABELS: Record<Lang, string> = {
  en: "EN",
  de: "DE",
  fr: "FR",
  ar: "AR",
  zh: "中文",
};

const LANG_NAMES: Record<Lang, string> = {
  en: "English",
  de: "Deutsch",
  fr: "Français",
  ar: "العربية",
  zh: "简体中文",
};

export function LanguageSwitcher({
  basePath,
  current,
  view,
}: {
  basePath: string;
  current: Lang;
  view: string;
}) {
  return (
    <nav aria-label={t(current, "language.label")} className="no-print">
      <details className="relative">
        <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-lg border bg-card px-2.5 py-1.5 text-xs font-semibold text-primary hover:bg-muted" title={LANG_NAMES[current]}>
          {LANG_LABELS[current]} <ChevronDown aria-hidden size={13} />
        </summary>
        <ul className="absolute end-0 z-50 mt-2 w-44 rounded-lg border bg-card p-1 shadow-lg">
          {SUPPORTED_LANGS.map((lang) => {
            const active = current === lang;
            return (
              <li key={lang}>
                <Link
                  href={`${basePath}?view=${view}&lang=${lang}`}
                  onClick={() => {
                    if (lang === "en" || lang === "zh") document.cookie = "originweave-language=" + lang + "; Path=/; Max-Age=31536000; SameSite=Lax";
                  }}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center justify-between gap-3 rounded-md px-3 py-2 text-sm ${active ? "bg-muted font-semibold text-primary" : "hover:bg-muted"}`}
                >
                  <span>{LANG_NAMES[lang]}</span>
                  <span className="flex items-center gap-2 text-xs text-muted-foreground">
                    {LANG_LABELS[lang]}
                    {active && <Check aria-hidden size={13} />}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </details>
    </nav>
  );
}
