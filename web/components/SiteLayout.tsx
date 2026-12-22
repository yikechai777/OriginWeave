import { siteLocale } from "@/lib/site-locale";
import { SiteLanguageButton } from "@/components/SiteLanguage";
import { BrandLogo } from "@/components/BrandLogo";
import { ModularBlockPattern } from "@/components/ModularBlockPattern";
import { Button } from "@/components/ui/button";
import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, ArrowUp } from "lucide-react";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
const navigation = [
  { href: "/products", labelKey: "nav.products" },
  { href: "/how-it-works", labelKey: "nav.how" },
  { href: "/standards", labelKey: "nav.standards" },
  { href: "/workspace", labelKey: "nav.workspace" },
  { href: "/operations", labelKey: "nav.operations" },
  { href: "/create", labelKey: "nav.create" },
] as const;
export async function SiteLayout({
  current,
  children,
  lang,
  reserveChatSpace = false,
  brandFooter = false,
}: {
  current?: (typeof navigation)[number]["href"];
  children: ReactNode;
  lang?: Lang;
  reserveChatSpace?: boolean;
  brandFooter?: boolean;
}) {
  const passportLanguage = lang;
  lang ??= await siteLocale();
  const zh = lang === "zh";
  const homeLabel = t(lang, "nav.home");
  const mainLabel = t(lang, "nav.main");
  const startLabel = zh ? "开始使用" : "Get started";
  const links = navigation.map(({ href, labelKey }) => (
    <Link
      key={href}
      href={href}
      aria-current={href === current ? "page" : undefined}
    >
      {href === "/workspace" && (!lang || lang === "en")
        ? "Workspace"
        : t(lang, labelKey)}
    </Link>
  ));
  return (
    <>
      <header
        id="page-start"
        tabIndex={-1}
        className={"site-head brand-header no-print" + (brandFooter ? " brand-header--home" : "")}
      >
        <BrandLogo label={homeLabel} />
        <nav className="brand-nav" aria-label={mainLabel}>{links.slice(0, 3)}</nav>
        <div className="brand-header-actions">
          {!passportLanguage && <SiteLanguageButton />}
          <Button className="brand-start" asChild>
            <Link href="/workspace">{startLabel}<ArrowRight aria-hidden /></Link>
          </Button>
          <details className="brand-mobile">
            <summary>{zh ? "菜单" : "Menu"}</summary>
            <nav className="brand-nav" aria-label={mainLabel}>{links}</nav>
          </details>
        </div>
      </header>
      <main className="site-main">{children}</main>
      <footer
        className={
          "site-foot brand-footer no-print" + (brandFooter ? " brand-footer--home" : "")
        }
      >
        {brandFooter && <ModularBlockPattern variant="footer" className="footer-matrix" interactive />}
        <BrandLogo label={homeLabel} />
        <nav className="brand-nav" aria-label={t(lang, "nav.footer")}>{links}</nav>
        <div className="brand-footer-end">
          <small>© 2026 OriginWeave</small>
          <a className="brand-to-top" href="#page-start">{zh ? "返回顶部" : "Back to top"} <ArrowUp size={15} aria-hidden /></a>
        </div>
      </footer>
      {reserveChatSpace && <div aria-hidden className="h-28" />}
    </>
  );
}
