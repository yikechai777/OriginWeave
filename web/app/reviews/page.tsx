import { siteCopy } from "@/lib/site-locale";
import type { Metadata } from "next";
import { AuthGate } from "@/components/AuthGate";
import { SiteLayout } from "@/components/SiteLayout";
import { TrustReviews } from "@/components/TrustReviews";

export const metadata: Metadata = {
  title: "Ownership reviews",
  description: "Submit GTIN ownership evidence and review supplier organizations.",
};

export default async function ReviewsPage({ searchParams }: { searchParams: Promise<{ gtin?: string | string[] }> }) {
  const ui = await siteCopy();
  const query = await searchParams;
  const gtin = typeof query.gtin === "string" ? query.gtin : "";
  return <SiteLayout><AuthGate roles={["member", "admin", "operator", "issuer"]}>
    <header className="border-b px-5 py-10 sm:py-14 lg:px-10">
      <p className="mb-3 text-xs font-semibold uppercase tracking-widest text-primary">{ui("Identity and accountability")}</p>
      <h1 className="text-4xl leading-tight sm:text-6xl">{ui("A clearer connection to origin.")}</h1>
      <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">{ui("Submit evidence that connects a product or supplier to its organization. An independent administrator reviews each request before it can carry a reviewed identity label.")}</p>
    </header>
    <div className="px-5 py-8 lg:px-10"><TrustReviews initialGtin={gtin} /></div>
  </AuthGate></SiteLayout>;
}
