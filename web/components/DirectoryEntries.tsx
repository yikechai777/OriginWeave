import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { CatalogPhoto } from "@/components/CatalogPhoto";
import { MaterialComposition } from "@/components/MaterialComposition";
import { PassportQr } from "@/components/PassportQr";
import { PassportStatus, type PassportStatusValue } from "@/components/PassportStatus";
import { ViewportReveal } from "@/components/ViewportReveal";
import { digitalLinkPath, type DigitalLinkParams, type DPPRecordSummary, type Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { siteCopy } from "@/lib/site-locale";

type DirectoryEntry = {
  identity: DigitalLinkParams;
  name: string;
  brand: string;
  image?: string;
  materials?: DPPRecordSummary["materials"];
  status: PassportStatusValue;
  addBatch?: string;
};

export async function DirectoryEntries({ rows, list, lang }: { rows: DirectoryEntry[]; list: boolean; lang: Lang }) {
  const ui = await siteCopy();
  return (
    <ul className="directory-entries" data-layout={list ? "list" : "grid"} aria-label={ui("Passport directory")}>
      {rows.map(({ identity, name, brand, image, materials, status, addBatch }) => {
        const path = digitalLinkPath(identity);
        const published = status === "Published";
        const available = published || status === "Withdrawn";
        const picture = image ? (
          <CatalogPhoto src={image} name={name} sizes={list ? "96px" : "(max-width:640px) 92vw, (max-width:950px) 46vw, 32vw"} />
        ) : <span className="directory-no-photo">{ui("No public photograph provided.")}</span>;
        const content = <>{picture}{image && !list && <span className="directory-scan" aria-hidden><bdi dir="ltr">GTIN {identity.gtin}</bdi></span>}</>;
        return (
          <li key={path} className="directory-entry">
            <ViewportReveal className="directory-photo-frame">
              {available && image ? <Link className="directory-photo" href={path} aria-label={name}>{content}</Link>
                : <div className="directory-photo">{content}</div>}
            </ViewportReveal>
            <div className="directory-product">
              <p className="brand-eyebrow">{brand}</p>
              <h2>{available ? <Link href={path}>{name}</Link> : name}</h2>
            </div>
            <div className="directory-identity">
              <div className="directory-identity-label">
                <span>{t(lang, "app.digitalPassport")}</span>
                <PassportStatus status={status} label={ui(status)} />
              </div>
              <dl>
                <div><dt>GTIN</dt><dd><bdi dir="ltr">{identity.gtin}</bdi></dd></div>
                {identity.lot && <div><dt>{ui("Batch")}</dt><dd><bdi dir="ltr">{identity.lot}</bdi></dd></div>}
                {identity.serial && <div><dt>{ui("Serial")}</dt><dd><bdi dir="ltr">{identity.serial}</bdi></dd></div>}
              </dl>
            </div>
            {!list && <div className="directory-materials">
              {materials?.length ? <MaterialComposition compact materials={materials} lang={lang} />
                : published && <p>{ui("Material composition not provided.")}</p>}
            </div>}
            {available && <div className="directory-entry-actions">
              <Link href={path}>{ui(published ? "Open passport" : "Read withdrawal notice")}<ArrowUpRight size={16} aria-hidden /></Link>
              {published && <PassportQr params={identity} disclosure lang={lang} />}
              {addBatch && <Link className="directory-add-batch" href={addBatch}>{ui("Add batch ↗")}</Link>}
            </div>}
          </li>
        );
      })}
    </ul>
  );
}
