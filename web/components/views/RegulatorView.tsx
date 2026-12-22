import { DataProvenance } from "@/components/DataProvenance";
import { PassportImpact } from "@/components/PassportImpact";
import { SupplyChain } from "@/components/SupplyChain";
import type { ReactNode } from "react";
import { AnchorStatusCard } from "@/components/AnchorStatusCard";
import { MaterialComposition } from "@/components/MaterialComposition";
import { PassportSource } from "@/components/PassportSource";
import { CredentialStatus } from "@/components/CredentialStatus";
import { findCredentialFor } from "@/components/VerifiedBadge";
import { credentialState } from "@/lib/credential-state";
import { credentialStateLabel } from "@/lib/credential-label";
import { formatDate } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { AnchorProof, DPPJsonLd, Lang, VerifiableCredential } from "@/lib/api";

export function RegulatorView({ dpp, credentials = [], anchorProofs = [], lang, json }: {
  dpp: DPPJsonLd;
  credentials?: VerifiableCredential[];
  anchorProofs?: AnchorProof[] | null;
  lang: Lang;
  json: string;
}) {
  const { identification, composition, origin, manufacturing, compliance, authority, environmental, lifecycleGuidance } = dpp;
  const operator = authority.economicOperator;
  const footprint = environmental?.carbonFootprint;
  const identity: [string, string | undefined][] = [
    [t(lang, "consumer.batchLabel"), identification.lot !== manufacturing.batchNumber ? manufacturing.batchNumber : undefined],
    [t(lang, "regulator.lot"), identification.lot !== manufacturing.batchNumber ? identification.lot : undefined],
    [t(lang, "regulator.model"), identification.model], [t(lang, "regulator.sku"), identification.sku],
    [t(lang, "regulator.productionCountry"), origin.countryOfManufacture], [t(lang, "consumer.manufactured"), formatDate(manufacturing.manufacturingDate)],
  ];

  return (
    <article className="passport-content">
      <Panel title={t(lang, "regulator.complianceReview")} id="facts">
        <dl>{identity.map(([label, value]) => value && <Field key={label} label={label} value={value} technical />)}</dl>
      </Panel>
      <Panel title={t(lang, "consumer.materials")} id="materials">
        <MaterialComposition materials={composition.materials} lang={lang} />
        <DataProvenance lang={lang} />
      </Panel>
      {(footprint || environmental?.waterUsageLiters !== undefined) && (
        <Panel title={t(lang, "consumer.environment")} id="environment">
          <PassportImpact dpp={dpp} lang={lang} />
          <DataProvenance lang={lang} />
        </Panel>
      )}
      <Panel title={t(lang, "regulator.supplyChainEvents")} id="supply-chain">
        <SupplyChain steps={origin.supplyChain ?? []} lang={lang} showIdentifiers />
        <DataProvenance lang={lang} />
        {manufacturing.facilityId && <dl className="mt-4"><Field label={t(lang, "regulator.facility")} value={manufacturing.facilityId} technical /></dl>}
      </Panel>
      <Panel title={t(lang, "regulator.verificationStatus")} id="evidence">
        <dl>
          <Field label={t(lang, "consumer.identity")} value={t(lang, "regulator.declared")} />
          <Field label={t(lang, "consumer.materials")} value={t(lang, "regulator.declared")} />
          {footprint && <Field label={t(lang, "consumer.environment")} value={t(lang, "regulator.declared")} />}
          {compliance.certifications.map((certificate) => {
            const vc = findCredentialFor(credentials, certificate.scheme, certificate.identifier);
            return <Field key={certificate.identifier} label={certificate.scheme} value={vc ? credentialStateLabel(credentialState(vc), lang) : t(lang, "regulator.declared")} />;
          })}
        </dl>
      </Panel>
      <Panel title={t(lang, "consumer.certifications")} id="certifications">
        {compliance.certifications.length ? compliance.certifications.map((certificate) => (
          <dl key={certificate.identifier} className="mb-3 last:mb-0">
            <Field label={t(lang, "regulator.scheme")} value={certificate.scheme} />
            <Field label={t(lang, "regulator.certNo")} value={certificate.identifier} technical />
            <Field label={t(lang, "regulator.dataProvenance")} value={t(lang, "consumer.badgePublisher")} />
            {certificate.issuedOn && <Field label={t(lang, "regulator.issued")} value={formatDate(certificate.issuedOn)} />}
            {certificate.validUntil && <Field label={t(lang, "regulator.validUntil")} value={formatDate(certificate.validUntil)} />}
          </dl>
        )) : <p className="text-sm text-muted-foreground">{t(lang, "recycler.noneDeclared")}</p>}
      </Panel>
      <Panel title={t(lang, "regulator.dataProvenance")} id="provenance">
        <dl>
          <Field label={t(lang, "consumer.operator")} value={operator.name} />
          <Field label={t(lang, "regulator.country")} value={operator.country} />
          {operator.registrationNumber && <Field label={t(lang, "regulator.registration")} value={operator.registrationNumber} technical />}
          {operator.address && <Field label={t(lang, "regulator.address")} value={operator.address} />}
          {authority.dataCarrier && <Field label={t(lang, "regulator.dataCarrier")} value={authority.dataCarrier} />}
          <Field label={t(lang, "regulator.dataVersion")} value={dpp.schemaVersion} technical />
        </dl>
      </Panel>
      {credentials.length > 0 && (
        <Panel title={t(lang, "consumer.credentials")} id="credentials">
          {credentials.map((vc) => (
            <div key={vc.id} className="space-y-2 border-b py-3 last:border-b-0">
              <strong>{vc.attestation_type === "CertificationStatement" ? t(lang, "credential.certificationStatement") : vc.attestation_type} · {vc.supplier.name}</strong>
              <CredentialStatus vc={vc} lang={lang} />
              <p className="break-all font-mono text-xs text-muted-foreground"><bdi dir="ltr">{vc.supplier.did}</bdi></p>
              <details><summary className="cursor-pointer text-sm">{t(lang, "regulator.showJwt")}</summary><pre dir="ltr" className="max-h-40 overflow-auto whitespace-pre-wrap break-all text-xs">{vc.jwt}</pre></details>
              <details><summary className="cursor-pointer text-sm">{t(lang, "regulator.showBody")}</summary><pre dir="ltr" className="max-h-48 overflow-auto text-xs">{JSON.stringify(vc.body, null, 2)}</pre></details>
            </div>
          ))}
        </Panel>
      )}
      <Panel title={t(lang, "regulator.lifecycle")} id="treatment">
        <p className="text-sm">{t(lang, "regulator.endOfLife")} · {lifecycleGuidance.endOfLifeOptions.join(", ")}</p>
        {lifecycleGuidance.recyclabilityScore !== undefined &&
          <p className="text-sm">{t(lang, "regulator.recyclability")} · {Math.round(lifecycleGuidance.recyclabilityScore * 100)}/100</p>}
      </Panel>
      <AnchorStatusCard proofs={anchorProofs} lang={lang} />
      <PassportSource json={json} gtin={identification.gtin} lang={lang} expanded />
    </article>
  );
}

function Panel({ title, id, children }: { title: string; id?: string; children: ReactNode }) {
  return (
    <section id={id} className="passport-section min-w-0">
      <h2 className="passport-section-title mb-3">{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, value, technical = false }: { label: string; value: string; technical?: boolean }) {
  return (
    <div className="passport-data-row grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3 border-b py-1.5 text-sm last:border-b-0">
      <dt className="text-muted-foreground">{label}</dt><dd className="wrap-anywhere">{technical ? <bdi dir="ltr">{value}</bdi> : value}</dd>
    </div>
  );
}
