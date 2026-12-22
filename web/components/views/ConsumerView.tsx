import type { ReactNode } from "react";
import { Recycle, Shirt, Wrench } from "lucide-react";
import { AnchorStatusCard } from "@/components/AnchorStatusCard";
import { PassportIdentity } from "@/components/PassportIdentity";
import { PassportImpact } from "@/components/PassportImpact";
import { SupplyChain } from "@/components/SupplyChain";
import { CredentialStatus } from "@/components/CredentialStatus";
import { DataProvenance } from "@/components/DataProvenance";
import { InformationSources } from "@/components/InformationSources";
import { MaterialComposition } from "@/components/MaterialComposition";
import { PassportSource } from "@/components/PassportSource";
import { PublicAttachments } from "@/components/PublicAttachments";
import { findCredentialsFor } from "@/components/VerifiedBadge";
import { credentialState } from "@/lib/credential-state";
import {
  attachmentFileUrl, digitalLinkPath, type AnchorProof, type DPPJsonLd, type Lang,
  type PassportAttachment, type VerifiableCredential,
} from "@/lib/api";
import { formatDate } from "@/lib/format";
import { endOfLifeLabel, t } from "@/lib/i18n";
import { sampleProductImage } from "@/lib/sample-products";

function Card({ id, title, children, className = "" }: {
  id: string;
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return <section id={id} aria-labelledby={`${id}-title`} className={`passport-section scroll-mt-28 ${className}`}>
    <h2 id={`${id}-title`} className="passport-section-title">{title}</h2>
    <div className="mt-4 space-y-4">{children}</div>
  </section>;
}

export function ConsumerView({ dpp, credentials = [], attachments = [], json, preview = false, lang, anchorProofs = [] }: {
  dpp: DPPJsonLd;
  credentials?: VerifiableCredential[];
  json: string;
  attachments?: PassportAttachment[];
  preview?: boolean;
  lang?: Lang;
  anchorProofs?: AnchorProof[] | null;
}) {
  const { identification, composition, origin, compliance, lifecycleGuidance, manufacturing, authority } = dpp;
  const publicImages = attachments.filter(item => item.kind === "product_image" && item.visibility === "public" && item.content_type.startsWith("image/"));
  const cover = publicImages.find(item => item.is_cover) ?? publicImages[0];
  const image = cover ? attachmentFileUrl(cover.id) : sampleProductImage(identification.gtin, "consumer");
  const supplyChain = origin.supplyChain ?? [];
  const certifications = compliance.certifications ?? [];
  return <article className="passport-content">
    {preview && <PassportIdentity dpp={dpp} image={image} digitalLink={digitalLinkPath(identification)} lang={lang} preview protectedImage={Boolean(cover)} />}
    {dpp["opendpp:changeSummary"] && <section id="change" aria-labelledby="change-title" className="passport-section">
      <h2 id="change-title" className="text-xl">{t(lang, "consumer.changeTitle")}</h2>
      <p className="mt-2 whitespace-pre-line text-sm">{dpp["opendpp:changeSummary"]}</p>
      <p className="mt-1 text-[11px] text-muted-foreground">{t(lang, "consumer.changeNote")}</p>
    </section>}

    <Card id="materials" title={t(lang, "consumer.materials")}>
      <MaterialComposition materials={composition.materials} lang={lang} />
      <div className="border-t pt-4">
        <h3 className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">{t(lang, "consumer.productFacts")}</h3>
        <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-muted-foreground">{t(lang, "consumer.manufactured")}</dt><dd className="mt-0.5 tabular-nums">{formatDate(manufacturing.manufacturingDate)} · {origin.countryOfManufacture}</dd></div>
          <div><dt className="text-xs text-muted-foreground">{t(lang, "consumer.operator")}</dt><dd className="mt-0.5 wrap-anywhere">{authority.economicOperator.name} · {authority.economicOperator.country}</dd></div>
        </dl>
      </div>
      <DataProvenance attachments={attachments} path="/composition" lang={lang} />
    </Card>

    <Card id="environment" title={t(lang, "consumer.environment")}>
      <PassportImpact dpp={dpp} lang={lang} />
      <DataProvenance attachments={attachments} path="/environmental" lang={lang} />
    </Card>

    <Card id="traceability" title={t(lang, "consumer.traceability")}>
      <SupplyChain steps={supplyChain} lang={lang} showIdentifiers />
      <DataProvenance attachments={attachments} path="/origin" lang={lang} />

    </Card>

    <Card id="certifications" title={t(lang, "consumer.certificationsCredentials")}>
        {certifications.length ? <ul className="mt-3 space-y-3">
          {certifications.map((certificate, index) => {
            const matches = findCredentialsFor(credentials, certificate.scheme, certificate.identifier);
            const today = new Date().toISOString().slice(0, 10);
            const expired = certificate.validUntil && certificate.validUntil < today;
            const future = certificate.issuedOn && certificate.issuedOn > today;
            const states = matches.map(vc => credentialState(vc));
            const revoked = states.includes("revoked");
            const allSigned = states.length > 0 && states.every(state => state === "signed");
            return <li key={`${certificate.scheme}:${certificate.identifier}:${index}`} className="passport-evidence-card">
              <div className="flex flex-wrap items-center gap-2"><span className="rounded bg-muted px-2 py-0.5 text-xs font-semibold text-primary">{certificate.scheme}</span><bdi dir="ltr" className="wrap-anywhere font-mono text-xs tabular-nums">{certificate.identifier}</bdi></div>
              <p className={`text-xs ${expired || future ? "text-amber-900" : "text-muted-foreground"}`}>{expired ? t(lang, "consumer.certExpired") : future ? t(lang, "consumer.certFuture") : t(lang, "consumer.certDeclared")}{certificate.issuedOn && ` · ${t(lang, "consumer.certIssued", { date: formatDate(certificate.issuedOn) })}`}{certificate.validUntil ? ` · ${t(lang, "consumer.certValidUntil", { date: formatDate(certificate.validUntil) })}` : ` · ${t(lang, "consumer.certNoExpiry")}`}</p>
              {matches.length > 0 && <p className={`text-xs font-semibold ${revoked ? "text-red-900" : allSigned ? "text-primary" : "text-amber-900"}`}>{revoked ? t(lang, "consumer.credRevoked") : states.includes("expired") ? t(lang, "consumer.credExpired") : states.includes("not_yet_valid") ? t(lang, "consumer.credNotYet") : allSigned ? t(lang, "consumer.credSigned") : t(lang, "consumer.credCheck")}</p>}
              {matches.map(vc => <div key={vc.id} className="space-y-2 border-t pt-2.5"><CredentialStatus vc={vc} lang={lang} /></div>)}
              {!matches.length && <p className="text-xs text-muted-foreground">{preview ? t(lang, "consumer.credNoneDraft") : t(lang, "consumer.credNone")}</p>}
              <DataProvenance attachments={attachments} path={`/compliance/certifications/${index}`} lang={lang} />
            </li>;
          })}
        </ul> : <p className="mt-2 text-sm text-muted-foreground">{t(lang, "consumer.noCertifications")}</p>}
        {!certifications.length && credentials.length > 0 && <ul className="mt-3 space-y-3">{credentials.map(vc => <li key={vc.id} className="rounded-lg border bg-background p-4"><CredentialStatus vc={vc} lang={lang} /></li>)}</ul>}
    </Card>

    <Card id="care" title={t(lang, "consumer.care")}>
      <div className="passport-care">
        {lifecycleGuidance.careInstructions.length > 0 && <div>
          <Shirt aria-hidden size={20} />
          <ul>{lifecycleGuidance.careInstructions.map(instruction => <li key={instruction}>{instruction}</li>)}</ul>
        </div>}
        {lifecycleGuidance.repairGuidance && <div>
          <Wrench aria-hidden size={20} />
          <div><h3>{t(lang, "consumer.repairTitle")}</h3><p>{lifecycleGuidance.repairGuidance}</p></div>
        </div>}
        {lifecycleGuidance.endOfLifeOptions.length > 0 && <div>
          <Recycle aria-hidden size={20} />
          <p>{t(lang, "consumer.endOfLife", { options: lifecycleGuidance.endOfLifeOptions.map(option => endOfLifeLabel(lang, option)).join(", ") })}</p>
        </div>}
      </div>
      <DataProvenance attachments={attachments} path="/lifecycleGuidance" lang={lang} />
    </Card>

    <Card id="files" title={t(lang, "attachments.title")}>
      <p className="text-xs leading-relaxed text-muted-foreground">{t(lang, "attachments.intro")}</p>
      <PublicAttachments attachments={attachments} lang={lang} />
    </Card>
    <AnchorStatusCard proofs={anchorProofs} lang={lang} />
    <InformationSources lang={lang} />
    <PassportSource json={json} gtin={preview ? undefined : identification.gtin} lang={lang} />
  </article>;
}
