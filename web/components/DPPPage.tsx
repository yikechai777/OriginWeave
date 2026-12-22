import Link from "next/link";
import { cache } from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { headers } from "next/headers";
import { SiteLayout } from "@/components/SiteLayout";
import { TrustLabel } from "@/components/TrustLabel";
import { ReleaseNotes } from "@/components/ReleaseNotes";
import { InformationSources } from "@/components/InformationSources";
import { AttachmentPanel } from "@/components/AttachmentPanel";
import { WithdrawnPassport } from "@/components/WithdrawnPassport";
import { ChatDrawer } from "@/components/ChatDrawer";
import { EditionMotion } from "@/components/EditionMotion";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { PassportChapters, type Chapter } from "@/components/PassportChapters";
import { PassportExportMenu } from "@/components/PassportExportMenu";
import { PassportIdentity } from "@/components/PassportIdentity";
import { PassportQr } from "@/components/PassportQr";
import { ViewTabs } from "@/components/ViewTabs";
import { ConsumerView } from "@/components/views/ConsumerView";
import { RecyclerView } from "@/components/views/RecyclerView";
import { RegulatorView } from "@/components/views/RegulatorView";
import {
  DPPNotFoundError, DPPWithdrawnError, attachmentFileUrl, digitalLinkPath, fetchAnchorProofs, fetchCredentials, fetchDPP,
  fetchOwnership, fetchPublicAttachments, fetchTranslatedDPP, normalizeLang, RTL_LANGS,
  type DigitalLinkParams, type DPPJsonLd, type Lang,
} from "@/lib/api";
import { t, type MessageKey } from "@/lib/i18n";
import { SAMPLE_PRODUCTS, sampleProductImage } from "@/lib/sample-products";
import { siteLocale } from "@/lib/site-locale";
import { parseView } from "@/lib/views";

type QueryValue = string | string[] | undefined;

async function passportLanguage(raw: QueryValue) {
  return normalizeLang(Array.isArray(raw) ? raw[0] : raw) ?? await siteLocale();
}

const loadPassport = cache((gtin: string, lot?: string, serial?: string) => fetchDPP({ gtin, lot, serial }));

const loadTranslation = cache(async (recordId: string, lang: Lang) => {
  const clientIp = (await headers()).get("x-forwarded-for") ?? undefined;
  return fetchTranslatedDPP(recordId, lang, clientIp);
});

// The local mock provider prepends these exact markers to translatable text.
const mockTranslationPrefix = { ar: "[AR] ", de: "[DE] ", fr: "[FR] " } as const;

function usableTranslation(lang: Lang, originalName: string, translated: DPPJsonLd | null) {
  if (!translated || lang === "en" || lang === "zh") return translated;
  return translated.identification.productName === mockTranslationPrefix[lang] + originalName ? null : translated;
}

const translationUnavailable: Record<Exclude<Lang, "en">, string> = {
  ar: "ترجمة السجل غير متاحة حاليًا. يتم عرض السجل الأصلي.",
  de: "Für diesen Pass liegt derzeit keine Übersetzung vor. Angezeigt wird der Originaldatensatz.",
  fr: "La traduction de ce passeport est indisponible. Le dossier original est affiché.",
  zh: "护照译文暂不可用，当前显示原始记录。",
};

export async function passportMetadata(params: DigitalLinkParams, rawLang: QueryValue): Promise<Metadata> {
  const lang = await passportLanguage(rawLang);
  try {
    const source = await loadPassport(params.gtin, params.lot, params.serial);
    const recordId = source["opendpp:recordId"];
    const translated = lang !== "en" && recordId ? await loadTranslation(recordId, lang) : null;
    const originalName = source.identification.productName;
    return { title: usableTranslation(lang, originalName, translated)?.identification.productName ?? originalName };
  } catch {
    return { title: t(lang, "app.digitalPassport") };
  }
}

export async function DPPPage({ params, view: rawView, lang: rawLang }: {
  params: DigitalLinkParams;
  view: QueryValue;
  lang: QueryValue;
}) {
  const view = parseView(Array.isArray(rawView) ? rawView[0] : rawView);
  const lang = await passportLanguage(rawLang);
  const basePath = digitalLinkPath(params);

  let source;
  try {
    source = await loadPassport(params.gtin, params.lot, params.serial);
  } catch (error) {
    if (error instanceof DPPWithdrawnError) return <WithdrawnPassport notice={error.notice} lang={lang} />;
    if (error instanceof DPPNotFoundError) notFound();
    throw error;
  }

  const recordId = source["opendpp:recordId"];
  const [translated, credentials, anchorProofs, attachments, ownership] = await Promise.all([
    lang !== "en" && recordId ? loadTranslation(recordId, lang) : null,
    recordId && view !== "recycler" ? fetchCredentials(recordId) : [],
    recordId ? fetchAnchorProofs(recordId, { reportUnavailable: true }).catch(() => null) : null,
    recordId ? fetchPublicAttachments(recordId) : [],
    view === "consumer" ? fetchOwnership(params.gtin) : undefined,
  ]);
  const translation = usableTranslation(lang, source.identification.productName, translated);
  const dpp = translation ? { ...source, ...translation } : source;
  const json = JSON.stringify(source, null, 2);
  const images = attachments.filter(item => item.kind === "product_image" && item.visibility === "public" && item.content_type.startsWith("image/"));
  const cover = images.find(item => item.is_cover) ?? images[0];
  const image = cover ? attachmentFileUrl(cover.id) : sampleProductImage(params.gtin, view);

  const chapters: Chapter[] = [];
  function chapter(id: string, key: MessageKey) {
    chapters.push({ id, label: t(lang, key) });
  }
  chapter("overview", "regulator.overview");
  if (view === "consumer" && dpp["opendpp:changeSummary"]) chapter("change", "consumer.changeTitle");
  if (view !== "consumer") chapter("facts", "consumer.productFacts");
  chapter("materials", "consumer.materials");
  if (view === "recycler") {
    chapter("treatment", "recycler.treatment");
    chapter("substances", "recycler.substances");
  }
  if (view !== "regulator" || dpp.environmental?.carbonFootprint || dpp.environmental?.waterUsageLiters !== undefined) chapter("environment", "consumer.environment");
  chapter(view === "regulator" ? "supply-chain" : "traceability", "consumer.traceability");
  if (view === "regulator") {
    chapter("evidence", "regulator.claimsEvidence");
    chapter("certifications", "consumer.certifications");
    chapter("provenance", "regulator.provenance");
    if (credentials.length) chapter("credentials", "consumer.credentials");
    chapter("treatment", "regulator.lifecycle");
  }
  if (view === "consumer") {
    chapter("certifications", "consumer.certificationsCredentials");
    chapter("care", "consumer.care");
    chapter("files", "consumer.anchorFiles");
  }
  chapter("on-chain-proof", "anchor.title");
  chapters.push({ id: "source", label: "JSON-LD" });
  if (recordId) chapter(view === "consumer" ? "releases" : "files", view === "consumer" ? "release.title" : "consumer.anchorFiles");

  return (
    <SiteLayout current="/products" lang={lang}>
      <div className="passport-record" lang={lang} dir={RTL_LANGS.includes(lang) ? "rtl" : "ltr"}>
        <div className="passport-frame">
          <div className="passport-toolbar no-print">
            <div className="passport-toolbar-top">
              <nav aria-label={t(lang, "passport.products")} className="passport-breadcrumb">
                <Link href="/products">{t(lang, "passport.products")}</Link>
                <span aria-hidden>/</span>
                <span aria-current="page">{dpp.identification.productName}</span>
              </nav>
              <EditionMotion lang={lang} />
            </div>
            <div className="passport-toolbar-controls">
              <ViewTabs basePath={basePath} current={view} lang={lang} />
              <div className="passport-actions">
                {recordId && <ChatDrawer key={recordId} recordId={recordId} lang={lang} />}
                <PassportExportMenu json={json} gtin={params.gtin} lang={lang} />
                <PassportQr params={params} disclosure lang={lang} />
                <LanguageSwitcher basePath={basePath} current={lang} view={view} />
              </div>
            </div>
          </div>

          <PassportIdentity dpp={dpp} image={image} digitalLink={source["@id"] ?? basePath} lang={lang}>
            {lang !== "en" && !translation && <p className="passport-translation-note">{translationUnavailable[lang]}</p>}
            {view === "consumer" && <span className="passport-declaration" title={ownership?.legal_name ?? undefined}>
              {ownership?.ownership_verified === true ? t(lang, "trust.reviewed") : t(lang, "consumer.badgePublisher")}
            </span>}
            {view === "regulator" && <details className="passport-sample no-print">
              <summary>{t(lang, "regulator.switchSample")}</summary>
              <ul>
                {SAMPLE_PRODUCTS.map(product => {
                  const path = digitalLinkPath(product.link);
                  return <li key={path}><Link aria-current={path === basePath ? "page" : undefined} href={`${path}?view=regulator&lang=${lang}`}>{product.name}</Link></li>;
                })}
              </ul>
            </details>}
          </PassportIdentity>

          <div className="passport-layout">
            <PassportChapters key={view + lang} chapters={chapters} label={t(lang, "consumer.anchorNav")} />
            <div className="passport-body">
              {view !== "consumer" && <TrustLabel gtin={params.gtin} lang={lang} />}
              {view === "consumer" && <ConsumerView dpp={dpp} credentials={credentials} attachments={attachments} json={json} lang={lang} anchorProofs={anchorProofs} />}
              {view === "recycler" && <RecyclerView dpp={dpp} lang={lang} json={json} anchorProofs={anchorProofs} />}
              {view === "regulator" && <RegulatorView dpp={dpp} credentials={credentials} anchorProofs={anchorProofs} lang={lang} json={json} />}
              {view !== "consumer" && <InformationSources lang={lang} />}
              {view !== "consumer" && recordId && <section id="files"><AttachmentPanel recordId={recordId} lang={lang} /></section>}
              {view === "consumer" && recordId && <section id="releases"><ReleaseNotes recordId={recordId} lang={lang} /></section>}
            </div>
          </div>
        </div>
      </div>
    </SiteLayout>
  );
}
