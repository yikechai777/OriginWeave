import { siteCopy } from "@/lib/site-locale";
import { SiteLayout } from "@/components/SiteLayout";
export default async function Loading() {
  const ui = await siteCopy();
  return (
    <SiteLayout current="/products">
      <section className="catalog" role="status">
        {ui("Loading passport directory…")}
      </section>
    </SiteLayout>
  );
}
