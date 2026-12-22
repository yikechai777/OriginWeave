import { EditionMotion } from "@/components/EditionMotion";
import { LifecycleDemo } from "@/components/LifecycleDemo";
import { SiteLayout } from "@/components/SiteLayout";
import { WorkflowGraphic } from "@/components/WorkflowGraphic";
import { digitalLinkPath, fetchCredentials, fetchDPP } from "@/lib/api";
import { SAMPLE_PRODUCTS } from "@/lib/sample-products";
import { siteLocale } from "@/lib/site-locale";
import "./workflow.css";

export const metadata = { title: "How it works" };

export default async function HowItWorksPage() {
  const locale = await siteLocale();
  const zh = locale === "zh";
  const sample = SAMPLE_PRODUCTS[0];
  const record = await fetchDPP(sample.link).catch(() => null);
  const recordId = record?.["opendpp:recordId"];
  const credentials = recordId ? await fetchCredentials(recordId).catch(() => null) : [];

  return (
    <SiteLayout current="/how-it-works">
      <div className="workflow-page">
        <header className="workflow-hero">
          <div className="workflow-intro">
            <p className="brand-eyebrow">{zh ? "工作原理" : "How it works"}</p>
            <h1>{zh ? <><span>从实体产品</span><wbr /><span>到数字身份</span></> : "From physical products to digital identities."}</h1>
            <p>{zh ? "通过一个可扫码的数字身份，将产品与材料、来源和凭证记录关联起来。" : "One scannable identity connects a product to records about its materials, origin and evidence."}</p>
          </div>
          <div className="workflow-hero-art" aria-hidden="true"><WorkflowGraphic step={0} /></div>
        </header>
        <div className="workflow-motion"><EditionMotion /></div>
        <LifecycleDemo
          locale={locale}
          path={digitalLinkPath(sample.link)}
          name={record?.identification.productName ?? sample.name}
          image={sample.image}
          data={record && {
            materials: record.composition.materials,
            care: record.lifecycleGuidance.careInstructions,
            repair: record.lifecycleGuidance.repairGuidance,
            recovery: record.lifecycleGuidance.endOfLifeOptions,
            country: record.origin.countryOfManufacture,
            gtin: record.identification.gtin,
            schema: record.schemaVersion,
            operator: record.authority.economicOperator.name,
            credentials: credentials?.map(vc => vc.supplier.name) ?? null,
          }}
        />
      </div>
    </SiteLayout>
  );
}
