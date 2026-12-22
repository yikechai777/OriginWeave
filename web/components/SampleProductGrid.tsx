import { siteCopy } from "@/lib/site-locale";
import {photoSources} from "@/lib/photography";
import type { SampleProduct } from "@/lib/sample-products";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { DPPQrCode } from "@/components/DPPQrCode";
import {
  digitalLinkPath,
  fetchDPP,
  DPPNotFoundError,
  DPPWithdrawnError,
} from "@/lib/api";
import { SAMPLE_PRODUCTS } from "@/lib/sample-products";
import { PassportStatus, type PassportStatusValue } from "@/components/PassportStatus";

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3030";

export async function SampleProductGrid({
  products = SAMPLE_PRODUCTS,
  list = false,
  showDetails = false,
}) {
  return (
    <SampleEntries
      entries={await readSampleEntries(products)}
      list={list}
      showDetails={showDetails}
    />
  );
}
export function readSampleEntries(products: SampleProduct[]) {
  return Promise.all(
    products.map(async (product) => {
      try {
        const record = await fetchDPP(product.link);
        return { product, record, status: "Published" as const };
      } catch (error) {
        const status: PassportStatusValue =
          error instanceof DPPWithdrawnError
            ? "Withdrawn"
            : error instanceof DPPNotFoundError
              ? "No public record"
              : "Record temporarily unavailable";
        return { product, status };
      }
    }),
  );
}
export async function SampleEntries({
  entries,
  list = false,
  showDetails = false,
  editorial = false,
}: {
  entries: Awaited<ReturnType<typeof readSampleEntries>>;
  list?: boolean;
  showDetails?: boolean;
  editorial?: boolean;
}) {
  const ui = await siteCopy();
  return (
    <ul className={"sample-index " + (list ? "as-list" : "")}>
      {entries.map(({ product, record, status }) => {
        const path = digitalLinkPath(product.link);
        const available = !!record || status === "Withdrawn";
        const name = record?.identification.productName ?? product.name;
        const sizes = editorial ? "(max-width:740px) 92vw, 55vw" : "(max-width:680px) 96vw, 34vw";
        const photo = <img src={product.image} {...photoSources(product.image, sizes)} alt={name} loading="lazy" />;
        return (
          <li key={path} data-passport-status={status}>
            {available ? (
              <Link href={path} aria-label={name} className="product-photo pixel-reveal">
                {photo}
                {editorial && record && <span className="product-photo-id" aria-hidden="true">{record.identification.gtin}</span>}
              </Link>
            ) : (
              <div className="product-photo pixel-reveal">{photo}</div>
            )}
            <div className="product-info">
              <p className="product-meta">
                <span className="brand-eyebrow">{record?.identification.brand ?? product.brand}</span>
                <PassportStatus status={status} label={ui(status)} />
              </p>
              <h3>{available ? <Link href={path}>{name}</Link> : name}</h3>
              {record && (
                <p>
                  {record.composition.materials
                    .map((m) => m.percentage + "% " + m.name)
                    .join(" · ")}
                </p>
              )}
              {editorial && record && (
                <div className="fiber-proportions" aria-hidden="true">
                  {record.composition.materials.map((m, i) => (
                    <span key={i} style={{ width: m.percentage + "%" }} />
                  ))}
                </div>
              )}
              {showDetails && editorial && (
                <dl className="product-identifiers">
                  <dt>GTIN</dt><dd>{product.link.gtin}</dd>
                  {product.link.lot && <><dt>{ui("Batch")}</dt><dd>{product.link.lot}</dd></>}
                  {product.link.serial && <><dt>{ui("Serial")}</dt><dd>{product.link.serial}</dd></>}
                </dl>
              )}
              {showDetails && !editorial && (
                <p className="technical">
                  GTIN {product.link.gtin}
                  {product.link.lot && " / " + product.link.lot}
                  {product.link.serial && " / " + product.link.serial}
                </p>
              )}
              {available && (
                <Link href={path} className="product-open">
                  {record ? ui("Open passport") : ui("Read withdrawal notice")}{" "}
                  <ArrowUpRight size={16} />
                </Link>
              )}
              {record && (
                <details>
                  <summary>{ui("Show QR")}</summary>
                  <div className="w-fit bg-white p-2">
                    <DPPQrCode
                      url={new URL(path, siteUrl).href}
                      alt={"QR code for " + name}
                      size={144}
                    />
                  </div>
                </details>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

