import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { CapabilityGraphic } from "@/components/CapabilityGraphic";
import { DPPQrCode } from "@/components/DPPQrCode";
import { CredentialStatus } from "@/components/CredentialStatus";
import { EditionMotion } from "@/components/EditionMotion";
import { LifecyclePlate } from "@/components/LifecyclePlate";
import { ModularBlockPattern } from "@/components/ModularBlockPattern";
import { PassportLayers } from "@/components/PassportLayers";
import { PassportStatus } from "@/components/PassportStatus";
import { readSampleEntries, SampleEntries } from "@/components/SampleProductGrid";
import { SiteLayout } from "@/components/SiteLayout";
import { StandardsPlate } from "@/components/StandardsPlate";
import { Button } from "@/components/ui/button";
import { digitalLinkPath, fetchAnchorProofs, fetchCredentials } from "@/lib/api";
import { credentialStateLabel } from "@/lib/credential-label";
import { credentialState } from "@/lib/credential-state";
import { photoSources } from "@/lib/photography";
import { SAMPLE_PRODUCTS } from "@/lib/sample-products";
import { siteLocale } from "@/lib/site-locale";
import "./home.css";

const capabilities = [
  ["identity", "Digital product identity", "产品数字身份", "Identify products, batches and individual items.", "为产品、生产批次和单件商品建立数字身份。"],
  ["traceability", "Supply chain traceability", "供应链溯源", "Record materials, origin and manufacturing.", "记录材料、来源和生产信息。"],
  ["evidence", "Verifiable data", "可验证数据", "Connect structured passport data to signed credentials.", "将结构化护照数据与签名凭证关联。"],
  ["circular", "Circular lifecycle", "循环生命周期", "Publish care, repair and recovery guidance.", "提供养护、维修和回收指引。"],
] as const;

export default async function Home() {
  const locale = await siteLocale();
  const zh = locale === "zh";
  const entries = await readSampleEntries(SAMPLE_PRODUCTS);
  const example = entries.find((entry) => entry.record);
  const record = example?.record;
  const identity = record?.identification;
  const path = example && digitalLinkPath(example.product.link);
  const url = path && new URL(path, process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3030").href;
  const recordId = record?.["opendpp:recordId"];
  const [credentials, proofs] = recordId ? await Promise.all([
    fetchCredentials(recordId).catch(() => []),
    fetchAnchorProofs(recordId).catch(() => []),
  ]) : [[], []];
  const credential = credentials[0];
  const proof = proofs[0];
  const heading = zh
    ? ["数字产品护照", "基础设施"]
    : ["The Digital", "Product Passport", "Infrastructure"];

  return (
    <SiteLayout brandFooter>
      <div className="home">
        <section className="home-hero" aria-labelledby="home-title">
          <div className="hero-steps" aria-hidden="true" />
          <ModularBlockPattern variant="hero" className="hero-matrix" interactive />
          <div className="hero-message">
            <h1 id="home-title">{heading.map((line) => <span key={line}>{line}</span>)}</h1>
            <div className="brand-actions">
              <Button asChild size="lg">
                <Link href="/workspace">{zh ? "开始使用" : "Get started"}<ArrowRight aria-hidden /></Link>
              </Button>
              <Link className="brand-text-link hero-explore" href="/products">
                <span>{zh ? "浏览护照" : "Explore passports"}</span><ArrowUpRight size={15} aria-hidden />
              </Link>
            </div>
          </div>
          <p className="hero-note">
            {zh ? "用数字产品身份与可验证记录，支持产品溯源、合规和循环利用。" : "A blockchain-powered foundation for product traceability, compliance, and circular value."}
          </p>
        </section>

        <div className="home-motion-bar"><EditionMotion /></div>

        <section className="home-section home-capabilities" aria-labelledby="capabilities-title">
          <h2 id="capabilities-title">{zh ? "平台能力" : "Platform capabilities."}</h2>
          <ul className="capability-grid">
            {capabilities.map(([variant, name, translatedName, description, translatedDescription]) => (
              <li key={variant} className={`capability-${variant}`}>
                <CapabilityGraphic variant={variant} />
                <div>
                  <h3>{zh ? translatedName : name}</h3>
                  <p>{zh ? translatedDescription : description}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="home-section home-passport" aria-labelledby="preview-title">
          <div>
            <h2 id="preview-title">{zh ? "数字产品护照" : "Digital product passport."}</h2>
            <p>{zh ? "通过二维码或 GS1 Digital Link，把实体产品关联到数字记录。" : "Connect physical products to digital records with a QR code or GS1 Digital Link."}</p>
          </div>
          {example && record && identity && path && url ? (
            <PassportLayers
              photo={
                <div className="home-proof-photo pixel-reveal">
                  <img
                    src={example.product.image}
                    {...photoSources(example.product.image, "(max-width:740px) 92vw, 49vw")}
                    alt={identity.productName}
                    loading="lazy"
                  />
                </div>
              }
              physical={<>
                <PassportStatus status={example.status} label={zh ? "已发布" : "Published"} />
                <h3>{identity.productName}</h3>
                <p>{record.composition.materials.map((material) => material.percentage + "% " + material.name).join(" · ")}</p>
                <Link className="brand-text-link" href={path}>{zh ? "查看护照" : "Open passport"}<ArrowUpRight size={15} aria-hidden /></Link>
              </>}
              identity={<>
                <dl className="home-proof-identifiers">
                  <dt>GTIN</dt><dd>{identity.gtin}</dd>
                  {identity.lot && <><dt>{zh ? "批次" : "Batch"}</dt><dd>{identity.lot}</dd></>}
                  {identity.serial && <><dt>{zh ? "序列号" : "Serial"}</dt><dd>{identity.serial}</dd></>}
                </dl>
                <div className="home-proof-actions">
                  <Link className="brand-text-link" href={path}>GS1 Digital Link<ArrowUpRight size={15} aria-hidden /></Link>
                  <details>
                    <summary>{zh ? "显示二维码" : "Show QR"}</summary>
                    <div className="home-proof-qr">
                      <DPPQrCode
                        url={url}
                        size={104}
                        alt={identity.productName}
                      />
                    </div>
                  </details>
                </div>
              </>}
              evidence={<>
                {(record["opendpp:version"] !== undefined || credential) && (
                  <dl>
                    {record["opendpp:version"] !== undefined && <><dt>{zh ? "记录版本" : "Record version"}</dt><dd>{record["opendpp:version"]}</dd></>}
                    {credential && <>
                      <dt>{zh ? "签发者" : "Issuer"}</dt><dd>{credential.supplier.name}</dd>
                      <dt>{zh ? "凭证状态" : "Credential status"}</dt><dd>{credentialStateLabel(credentialState(credential), locale)}</dd>
                    </>}
                  </dl>
                )}
                {credential && (
                  <details className="home-proof-evidence">
                    <summary>{zh ? "查看样例凭证" : "Inspect sample credential"}</summary>
                    <CredentialStatus vc={credential} lang={locale} />
                  </details>
                )}
                {!credential && <p className="home-proof-evidence">{zh ? "此样例暂无可访问的凭证。" : "No credential is currently available for this example."}</p>}
                {proof && (
                  <Link className="brand-text-link home-proof-evidence" href={path + "?view=regulator#on-chain-proof"}>
                    {zh ? "查看链上存证" : "View on-chain proof"} · {proof.chain}<ArrowUpRight size={15} aria-hidden />
                  </Link>
                )}
                <Link className="brand-text-link home-proof-evidence" href={path + "?view=regulator#source"}>
                  {zh ? "查看记录详情" : "View record details"}<ArrowUpRight size={15} aria-hidden />
                </Link>
              </>}
            />
          ) : (
            <div className="home-proof-unavailable">
              <p>{zh ? "公开样例护照暂时无法访问。" : "Public sample preview unavailable."}</p>
              <Link className="brand-text-link" href="/products">{zh ? "浏览目录" : "Browse directory"}<ArrowUpRight size={15} aria-hidden /></Link>
            </div>
          )}
        </section>

        <section className="home-section home-directory" aria-labelledby="directory-title">
          <header className="home-section-heading">
            <h2 id="directory-title">{zh ? "产品护照目录" : "Passport directory."}</h2>
            <Link className="brand-text-link" href="/products">{zh ? "浏览目录" : "Browse directory"}<ArrowUpRight size={17} aria-hidden /></Link>
          </header>
          <SampleEntries entries={entries} showDetails editorial />
        </section>

        <LifecyclePlate />
        <StandardsPlate
          path={path}
          url={url}
          identity={identity}
          credential={credential && {
            id: credential.id,
            subject: credential.subject_id,
            issuer: credential.body.issuer,
            issuerName: credential.supplier.name,
          }}
          snippet={record ? JSON.stringify({
            "@type": record["@type"],
            identification: {
              gtin: identity?.gtin,
              lot: identity?.lot,
              serial: identity?.serial,
              productName: identity?.productName,
            },
          }, null, 2) : ""}
        />

        <section className="home-section home-start" aria-labelledby="start-title">
          <div>
            <h2 id="start-title">{zh ? "给每件产品一个数字身份" : "Give every product a digital identity."}</h2>
            <div className="brand-actions">
              <Button asChild size="lg">
                <Link href="/create">{zh ? "创建护照" : "Create a passport"}<ArrowRight aria-hidden /></Link>
              </Button>
            </div>
          </div>
          <ModularBlockPattern variant="cta" interactive />
        </section>
      </div>
    </SiteLayout>
  );
}
