"use client";

import { createContext, useContext, useTransition } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeftRight } from "lucide-react";
import { copyFor, type SiteLocale } from "@/lib/site-copy";

export const SiteLanguage = createContext<SiteLocale>("zh");
export const useSiteLocale = () => useContext(SiteLanguage);
export function useSiteCopy(override?: string) {
  const locale = useSiteLocale();
  return copyFor(override ?? locale);
}

export function SiteLanguageProvider({ locale, children }: { locale: SiteLocale; children: React.ReactNode }) {
  return <SiteLanguage.Provider value={locale}>{children}</SiteLanguage.Provider>;
}

export function SiteLanguageButton() {
  const locale = useSiteLocale();
  const router = useRouter();
  const [pending, start] = useTransition();
  const next = locale === "zh" ? "en" : "zh";
  return <button type="button" disabled={pending} className="site-language"
    onClick={() => {
      document.cookie = "originweave-language=" + next + "; Path=/; Max-Age=31536000; SameSite=Lax";
      start(() => router.refresh());
    }} lang={next} aria-label={next === "zh" ? "切换到简体中文" : "Switch to English"}>
    {next === "zh" ? "简体中文" : "English"}
    <ArrowLeftRight size={13} aria-hidden />
  </button>;
}
