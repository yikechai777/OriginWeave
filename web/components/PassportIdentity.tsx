import type { ReactNode } from "react";
import { ArrowDown } from "lucide-react";
import { AttachmentImage } from "@/components/AttachmentImage";
import { CopyButton } from "@/components/CopyButton";
import { PassportStatus } from "@/components/PassportStatus";
import { formatDate } from "@/lib/format";
import type { DPPJsonLd, Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { photoSources } from "@/lib/photography";
import "./passport-detail.css";

export function PassportIdentity({ dpp, image, digitalLink, lang, preview, protectedImage, children }: {
  dpp: DPPJsonLd;
  image?: string;
  digitalLink: string;
  lang?: Lang;
  preview?: boolean;
  protectedImage?: boolean;
  children?: ReactNode;
}) {
  const { identification, manufacturing, origin } = dpp;
  const batch = identification.lot ?? manufacturing.batchNumber;
  const version = dpp["opendpp:version"];
  const publishedAt = dpp["opendpp:publishedAt"];
  const countries = new Intl.DisplayNames(lang ?? "en", { type: "region", fallback: "code" });
  const countryName = (code: string) => /^[A-Z]{2}$/.test(code) ? countries.of(code) ?? code : code;

  return (
    <section id="overview" className="passport-identity passport-identity-grid" aria-labelledby="product-name">
      <figure className="passport-cover">
        {image ? protectedImage
          ? <AttachmentImage src={image} alt={identification.productName} className="passport-cover-image" preview />
          : <img src={image} {...photoSources(image, "(max-width:650px) 92vw, 38vw")} alt={identification.productName} className="passport-cover-image" fetchPriority={preview ? undefined : "high"} />
          : <p>{t(lang, "consumer.noImage")}</p>}
      </figure>
      <div className="passport-identity-content">
        <div className="passport-identity-kicker">
          <p className="brand-eyebrow">{t(lang, "app.digitalPassport")}</p>
          {!preview && <PassportStatus status="Published" label={t(lang, "credential.published")} />}
        </div>
        <p className="passport-brand">{identification.brand}</p>
        <h1 id="product-name" className="passport-title"><bdi>{identification.productName}</bdi></h1>
        <p className="passport-origin">
          {t(lang, "consumer.madeIn", { country: countryName(origin.countryOfManufacture) })}
          {origin.countryOfFinalProcessing && origin.countryOfFinalProcessing !== origin.countryOfManufacture &&
            ` · ${t(lang, "consumer.finishedIn", { country: countryName(origin.countryOfFinalProcessing) })}`}
        </p>
        {!preview && <a className="passport-material-jump no-print" href="#materials">{t(lang, "consumer.materials")}<ArrowDown size={14} aria-hidden /></a>}
        <dl className="passport-identity-fields">
          <div><dt>{t(lang, "consumer.gtin")}</dt><dd><bdi dir="ltr">{identification.gtin}</bdi></dd></div>
          {batch && <div><dt>{t(lang, "consumer.batchLabel")}</dt><dd><bdi dir="ltr">{batch}</bdi></dd></div>}
          {identification.serial && <div className="passport-serial-field"><dt>{t(lang, "consumer.serialLabel")}</dt><dd><bdi dir="ltr">{identification.serial}</bdi></dd></div>}
          {version !== undefined && <div><dt>{t(lang, "consumer.versionLabel")}</dt><dd><bdi dir="ltr">{version}</bdi></dd></div>}
        </dl>
        <div className="passport-link-code">
          <div><p>{t(lang, "consumer.gs1Link")}</p><bdi dir="ltr">{digitalLink}</bdi></div>
          <CopyButton value={digitalLink} lang={lang} label={`${t(lang, "actions.copy")} ${t(lang, "consumer.gs1Link")}`} feedback={!preview} />
        </div>
        {!identification.lot && <p className="passport-published-date">{t(lang, "consumer.productLevel")}</p>}
        {publishedAt && <p className="passport-published-date">{t(lang, "consumer.published", { date: formatDate(publishedAt) })}</p>}
        {children}
      </div>
    </section>
  );
}
