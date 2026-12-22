import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { EditionMotion } from "@/components/EditionMotion";
import { SiteLayout } from "@/components/SiteLayout";
import { AnchorStatusCard } from "@/components/AnchorStatusCard";
import { digitalLinkPath, fetchAnchorProofs, fetchCredentials, fetchDPP } from "@/lib/api";
import { SAMPLE_PRODUCTS } from "@/lib/sample-products";
import { siteLocale } from "@/lib/site-locale";
import { AnchoringDiagram, StandardsExplorer } from "./StandardsExplorer";
import "./standards.css";

export const metadata: Metadata = {
  title: "Standards",
  description: "See how OriginWeave uses GS1 Digital Link, JSON-LD and verifiable credentials in a textile passport.",
};

export default async function StandardsPage() {
  const locale = await siteLocale();
  const zh = locale === "zh";
  const example = SAMPLE_PRODUCTS.find(product => product.link.serial !== undefined);
  const record = example ? await fetchDPP(example.link).catch(() => null) : null;
  const recordId = record?.["opendpp:recordId"];
  const [credentials, proofs] = recordId ? await Promise.all([
    fetchCredentials(recordId, { reportUnavailable: true }).catch(() => null),
    fetchAnchorProofs(recordId, { reportUnavailable: true }).catch(() => null),
  ]) : [null, null];
  const credential = credentials?.[0];
  const path = example && digitalLinkPath(example.link);
  const regulatorHref = path && `${path}?view=regulator&lang=${locale}`;
  const snippet = record && JSON.stringify({
    "@context": record["@context"],
    "@type": record["@type"],
    "@id": record["@id"],
    schemaVersion: record.schemaVersion,
    identification: record.identification,
  }, null, 2);

  return (
    <SiteLayout current="/standards">
      <div className="standards-page">
        <StandardsExplorer
          locale={locale}
          motion={<EditionMotion lang={locale} />}
          sample={example && path ? { name: record?.identification.productName ?? example.name, path, link: example.link } : undefined}
          snippet={snippet}
          credential={credential ? { issuer: credential.supplier.name, did: credential.supplier.did, id: credential.id, subject: credential.subject_id } : null}
          credentialAvailable={credentials !== null}
        />
        <section id="anchoring" className="standards-anchoring" aria-labelledby="anchor-heading">
          <div className="standards-anchoring-heading">
            <div>
              <p className="brand-eyebrow">{zh ? "机制示意" : "Mechanism diagram"}</p>
              <h2 id="anchor-heading">{zh ? "链上存证" : "On-chain anchoring"}</h2>
            </div>
            <p>{zh
              ? "OriginWeave 可将已发布护照快照的哈希写入区块链。存证用于核对快照的数据完整性。产品声明的真实性仍需通过证据评估。"
              : "OriginWeave can anchor the hash of a published passport snapshot. The anchor supports integrity checks on that snapshot. The accuracy of product claims depends on their evidence."}</p>
          </div>
          <AnchoringDiagram locale={locale} />
          {regulatorHref && <div className="standards-anchor-example">
            <div>
              <p className="brand-eyebrow">{zh ? "样例护照状态" : "Sample passport status"}</p>
              <h3>{record?.identification.productName ?? example?.name}</h3>
              <Link className="brand-text-link" href={regulatorHref + "#on-chain-proof"}>
                {zh ? "在护照中查看存证" : "Open passport anchor details"}<ArrowUpRight size={15} aria-hidden />
              </Link>
            </div>
            <AnchorStatusCard proofs={proofs} lang={locale} showLearnLink={false} />
          </div>}
        </section>
      </div>
    </SiteLayout>
  );
}
