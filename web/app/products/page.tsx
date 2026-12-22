import { siteCopy, siteLocale } from "@/lib/site-locale";
import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { ArrowUpRight, Grid2X2, List, Search } from "lucide-react";
import { SiteLayout } from "@/components/SiteLayout";
import { Button } from "@/components/ui/button";
import { readSampleEntries } from "@/components/SampleProductGrid";
import { DirectoryEntries } from "@/components/DirectoryEntries";
import { EditionMotion } from "@/components/EditionMotion";
import { attachmentFileUrl, listDPPRecords } from "@/lib/api";
import { SAMPLE_PRODUCTS, sampleProductImage } from "@/lib/sample-products";
import "./directory.css";

export const metadata = { title: "Products" };

async function readPublished(
  q: string,
  gtin: string,
  lot: string,
  start: number,
) {
  const params = new URLSearchParams({
    limit: "25", offset: String(start),
    ...(q && { q }), ...(gtin && { gtin }), ...(lot && { lot }),
  });
  return listDPPRecords(params.toString(), (await cookies()).toString());
}
export default async function ProductsPage({
  searchParams,
}: {
  searchParams: Promise<{
    tab?: string;
    view?: string;
    q?: string;
    gtin?: string;
    lot?: string;
    offset?: string;
  }>;
}) {
  const ui = await siteCopy();
  const lang = await siteLocale();
  const raw = await searchParams;
  const p = Object.fromEntries(
    Object.entries(raw).map(([key, value]) => [
      key,
      Array.isArray(value) ? value[0] : value,
    ]),
  ) as typeof raw;
  const tab =
    p.tab === "published" || p.gtin || p.lot || p.offset
      ? "published"
      : "samples";
  const layout = p.view === "list" ? "list" : "grid";
  const query = (p.q ?? "").trim().toLowerCase();
  const offset = Math.max(0, Math.floor(Number(p.offset) || 0));
  const samples = tab === "samples" ? (await readSampleEntries(SAMPLE_PRODUCTS)).filter(({ product, record }) =>
    [record?.identification.productName, record?.identification.brand, product.name, product.brand,
      product.link.gtin, product.link.lot, product.link.serial].some((v) => v?.toLowerCase().includes(query)),
  ) : [];
  const extras = new URLSearchParams();
  for (const [key, value] of Object.entries(raw)) {
    if (["tab", "view", "q", "offset", "gtin", "lot"].includes(key) || value === undefined) continue;
    for (const part of Array.isArray(value) ? value : [value]) extras.append(key, part);
  }
  const published =
    tab === "published"
      ? await readPublished(query, p.gtin ?? "", p.lot ?? "", offset).catch(
          () => null,
        )
      : null;
  function url(nextTab: string, view: string, nextOffset = 0, clear = false) {
    const params = new URLSearchParams(extras);
    for (const [key, value] of Object.entries({
      tab: nextTab,
      view,
      ...(!clear && p.q && { q: p.q }),
      ...(nextOffset && { offset: String(nextOffset) }),
      ...(!clear && nextTab === "published" && p.gtin && { gtin: p.gtin }),
      ...(!clear && nextTab === "published" && p.lot && { lot: p.lot }),
    })) params.set(key, value);
    return "/products?" + params;
  }
  if (published && offset > 0 && offset >= published.total)
    redirect(
      url(
        tab,
        layout,
        Math.max(0, Math.floor((published.total - 1) / 25) * 25),
      ),
    );
  const filtered = Boolean(query || p.gtin || p.lot);
  const total = tab === "samples" ? samples.length : published?.total;
  return (
    <SiteLayout current="/products">
      <section className="catalog passport-directory">
        <header className="catalog-title">
          <div>
            <h1>{ui("Passport directory")}</h1>
            <p>{ui("Find a product’s published passport by name, GTIN, batch or serial.")}</p>
          </div>
          <div className="brand-actions">
            <Button asChild size="lg">
              <Link href="/create">{ui("Create a passport")} <ArrowUpRight aria-hidden /></Link>
            </Button>
            <Link href="/workspace" className="brand-text-link">{ui("My workspace")}</Link>
          </div>
        </header>
        <form className="catalog-form" action="/products" role="search">
          <div className="catalog-search">
            <input type="hidden" name="tab" value={tab} />
            <input type="hidden" name="view" value={layout} />
            {[...extras].map(([key, value], index) => <input type="hidden" key={index} name={key} value={value} />)}
            <div className="directory-search-field">
              <Search size={19} aria-hidden />
              <input key={p.q ?? ""} name="q" defaultValue={p.q} type="search"
                aria-label={ui("Search passports")} placeholder={ui("Product name, GTIN, batch or serial")} />
            </div>
            <Button type="submit">{ui("Search")}</Button>
          </div>
          {(tab === "published" || filtered) && <div className="directory-search-tools">
            {tab === "published" && <details className="catalog-filters" open={p.gtin || p.lot ? true : undefined}>
              <summary>{ui("Identifier filters")}</summary>
              <label>GTIN<input name="gtin" defaultValue={p.gtin} key={p.gtin ?? ""} /></label>
              <label>{ui("Batch or lot")}<input name="lot" defaultValue={p.lot} key={p.lot ?? ""} /></label>
              <Button type="submit" variant="outline">{ui("Apply filters")}</Button>
            </details>}
            {filtered && <Link className="brand-text-link" href={url(tab, layout, 0, true)}>{ui("Clear search")}</Link>}
          </div>}
        </form>
        <div className="catalog-bar">
          <nav aria-label={ui("Passport collection")}>
            {["samples", "published"].map((v) => (
              <Link
                key={v}
                aria-current={v === tab ? "page" : undefined}
                href={url(v, layout)}
              >
                {v === "samples" ? ui("Sample passports") : ui("Published passports")}
              </Link>
            ))}
          </nav>
          <nav aria-label={ui("Catalog layout")}>
            {(["grid", "list"] as const).map((v) => (
              <Link
                key={v}
                href={url(tab, v, offset)}
                aria-label={ui(v === "grid" ? "Grid view" : "List view")}
                aria-current={layout === v ? "true" : undefined}
              >
                {v === "grid" ? <Grid2X2 size={17} aria-hidden /> : <List size={17} aria-hidden />}
                <span>{ui(v === "grid" ? "Grid" : "List")}</span>
              </Link>
            ))}
          </nav>
        </div>
        <div className="directory-results">
          {total !== undefined && <p className="folio catalog-count" role="status">{total} {total === 1 ? ui("record") : ui("records")}</p>}
          <EditionMotion />
        </div>
        {tab === "published" && !published ? (
          <p role="alert">
            {ui("The directory is temporarily unavailable.")}{" "}
            <Link href={url(tab, layout, offset)}>{ui("Retry")}</Link>
          </p>
        ) : !total ? (
          <p className="catalog-empty">
            {query || p.gtin || p.lot
              ? ui("No passports match your search.")
              : ui("No published passports yet.")}{" "}
            {!filtered && <Link href="/create">{ui("Create a passport")} ↗</Link>}
          </p>
        ) : tab === "samples" ? (
          <DirectoryEntries
            rows={samples.map(({ product, record, status }) => ({
              identity: product.link, name: record?.identification.productName ?? product.name,
              brand: record?.identification.brand ?? product.brand, image: product.image,
              materials: record?.composition.materials, status,
            }))}
            list={layout === "list"}
            lang={lang}
          />
        ) : (
          <>
            <DirectoryEntries
              rows={(published?.items ?? []).map(record => ({
                identity: { gtin: record.identification.gtin, lot: record.lot ?? undefined, serial: record.serial ?? undefined },
                name: record.identification.productName, brand: record.identification.brand, materials: record.materials,
                image: record.cover_attachment_id ? attachmentFileUrl(record.cover_attachment_id) : sampleProductImage(record.identification.gtin, "consumer"),
                status: "Published",
                addBatch: record.can_add_batch ? "/create?product_id=" + encodeURIComponent(record.product_id) : undefined,
              }))}
              list={layout === "list"}
              lang={lang}
            />{" "}
            <nav className="pager">
              {offset > 0 && (
                <Link href={url(tab, layout, Math.max(0, offset - 25))}>
                  {ui("Previous")}
                </Link>
              )}
              {offset + 25 < (total ?? 0) && (
                <Link href={url(tab, layout, offset + 25)}>{ui("Next")}</Link>
              )}
            </nav>
          </>
        )}
      </section>
    </SiteLayout>
  );
}
