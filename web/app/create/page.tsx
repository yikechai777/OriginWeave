import { siteCopy } from "@/lib/site-locale";
import type { Metadata } from "next";
import Link from "next/link";
import { SiteLayout } from "@/components/SiteLayout";
import { PassportForm } from "@/components/PassportForm";
import { fetchProduct, listProducts } from "@/lib/api";
import { AuthGate } from "@/components/AuthGate";
import { cookies } from "next/headers";

export const metadata: Metadata = {
  title: "Create a passport",
  description: "Check and publish a new OriginWeave product or batch passport.",
};

export default async function CreatePassportPage({ searchParams }: {
  searchParams: Promise<{ mode?: string | string[]; product_id?: string | string[]; offset?: string; gtin?: string }>;
}) {
  const ui = await siteCopy();
  const query = await searchParams;
  const productId = typeof query.product_id === "string" ? query.product_id : undefined;
  const batchMode = query.mode === "batch" || Boolean(productId);
  const sessionCookie = (await cookies()).toString();
  const selected = productId ? await fetchProduct(productId, sessionCookie).catch(() => undefined) : undefined;
  const offset = Math.max(0, Math.floor(Number(query.offset) || 0));
  const selectedAccessible = selected && sessionCookie
    ? await listProducts(0, selected.gtin, sessionCookie).then((rows) => rows.some((row) => row.id === selected.id)).catch(() => false)
    : true;
  const products = batchMode && !selected ? await listProducts(offset, query.gtin ?? "", sessionCookie).catch(() => null) : null;
  const batchPage = (value: number) => `/create?${new URLSearchParams({ mode: "batch", offset: String(value), ...(query.gtin && { gtin: query.gtin }) })}`;

  return (
    <SiteLayout current="/create">
      <AuthGate roles={["admin", "operator", "member"]} intent="create">
      <header className="brand-page-heading border-b">
        <p className="mb-3 text-xs font-semibold uppercase tracking-widest text-primary">{ui("Textile Digital Product Passport")}</p>
        <h1 className="text-4xl leading-none sm:text-6xl">{batchMode ? ui("Add a batch") : ui("Create a passport")}</h1>
        <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">
          {batchMode
            ? ui("Select an existing product and enter the details for its new batch. Each batch has its own passport and QR code.")
            : ui("Save a private draft as you go. Check the completed data and publish when ready to share your passport and QR code.")}
        </p>
        <nav aria-label={ui("Creation mode")} className="mt-5 flex flex-wrap gap-4 text-sm font-semibold">
          <Link href="/create" aria-current={!batchMode ? "page" : undefined}
            className="console-mode">{ui("New product")}</Link>
          <Link href="/create?mode=batch" aria-current={batchMode ? "page" : undefined}
            className="console-mode">{ui("Existing product")}</Link>
        </nav>
      </header>
      <div className="px-5 py-8 lg:px-10">
        {!batchMode && <PassportForm key="new-product" />}
        {selected && (
          <>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-4">
              <p className="min-w-0 wrap-anywhere text-sm"><strong>{selected.name}</strong> · GTIN {selected.gtin}</p>
              <Link href="/create?mode=batch" className="text-sm font-semibold text-primary hover:underline">{ui("Change product")}</Link>
            </div>
            {selectedAccessible ? <PassportForm key={selected.id} existingProduct={selected} /> : (
              <section className="rounded-lg border bg-card p-5">
                <p role="alert" className="text-sm">{ui("You can add batches to products in your own workspace.")}</p>
                <Link href="/create?mode=batch" className="mt-3 inline-block text-sm font-semibold text-primary hover:underline">{ui("Choose one of your products")}</Link>
              </section>
            )}
          </>
        )}
        {batchMode && !selected && (
          <section className="max-w-2xl space-y-4 rounded-lg border bg-card p-5 sm:p-6">
            <h2 className="text-2xl">{ui("Select a product")}</h2>
            <form action="/create" className="flex flex-wrap items-end gap-3 text-sm">
              <input type="hidden" name="mode" value="batch" />
              <label className="grid gap-1">{ui("Find by GTIN")}<input name="gtin" defaultValue={query.gtin} className="min-w-0 rounded border bg-background p-2" /></label>
              <button type="submit" className="rounded border px-3 py-2">{ui("Search products")}</button>
            </form>
            {productId && <p role="alert" className="text-sm text-destructive">
              {selected === null ? ui("That product could not be found.") : ui("The selected product could not be loaded. Try selecting it again.")}
            </p>}
            {products === null && <p className="text-sm text-muted-foreground">{ui("The product directory is temporarily unavailable.")}</p>}
            {products?.length === 0 && <p className="text-sm text-muted-foreground">
              {ui("Create a product before adding a batch.")} <Link href="/create" className="font-semibold text-primary hover:underline">{ui("Create a product")}</Link>
            </p>}
            {!!products?.length && (
              <form action="/create" className="flex flex-wrap items-end gap-3">
                <label className="grid min-w-0 flex-1 gap-1.5 text-sm font-medium">
                  {ui("Product and GTIN")}
                  <select name="product_id" defaultValue="" required className="min-h-10 min-w-0 rounded-md border bg-background px-3 py-2">
                    <option value="" disabled>{ui("Select a product")}</option>
                    {products.map((product) => <option key={product.id} value={product.id}>{product.name} · {product.gtin}</option>)}
                  </select>
                </label>
                <button type="submit" className="forest-bg rounded-md px-4 py-2.5 text-sm font-semibold">{ui("Continue")}</button>
              </form>
            )}
            <nav aria-label={ui("Product pages")} className="flex gap-4 text-sm text-primary">
              {offset > 0 && <Link href={batchPage(Math.max(0, offset - 25))}>{ui("Previous")}</Link>}
              {products?.length === 25 && <Link href={batchPage(offset + 25)}>{ui("Next")}</Link>}
            </nav>
          </section>
        )}
      </div>
      </AuthGate>
    </SiteLayout>
  );
}
