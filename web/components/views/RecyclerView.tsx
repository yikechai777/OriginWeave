import { DataProvenance } from "@/components/DataProvenance";
import { PassportImpact } from "@/components/PassportImpact";
import { SupplyChain } from "@/components/SupplyChain";
import { AnchorStatusCard } from "@/components/AnchorStatusCard";
import { PassportSource } from "@/components/PassportSource";
import { MaterialComposition } from "@/components/MaterialComposition";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatDate } from "@/lib/format";
import { endOfLifeLabel, t } from "@/lib/i18n";
import type { AnchorProof, DPPJsonLd, Lang } from "@/lib/api";

export function RecyclerView({ dpp, lang, json, anchorProofs = [] }: {
  dpp: DPPJsonLd; lang: Lang; json: string; anchorProofs?: AnchorProof[] | null;
}) {
  const { identification, composition, origin, manufacturing, compliance, lifecycleGuidance } = dpp;
  const identity = [
    [t(lang, "regulator.model"), identification.model], [t(lang, "regulator.sku"), identification.sku],
    [t(lang, "regulator.lot"), identification.lot !== manufacturing.batchNumber ? identification.lot : undefined],
    [t(lang, "consumer.batchLabel"), identification.lot !== manufacturing.batchNumber ? manufacturing.batchNumber : undefined],
    [t(lang, "consumer.manufactured"), formatDate(manufacturing.manufacturingDate)],
    [t(lang, "regulator.dataVersion"), dpp.schemaVersion],
  ];

  return (
    <article className="passport-content">
      <section id="facts" className="passport-section">
        <h2 className="passport-section-title">{t(lang, "recycler.technicalInfo")}</h2>
        <dl className="passport-facts">{identity.map(([label, value]) => value && (
          <div key={label}><dt>{label}</dt><dd><bdi dir="ltr">{value}</bdi></dd></div>
        ))}</dl>
      </section>
      <section id="materials" className="passport-section space-y-3">
        <h2 className="passport-section-title">{t(lang, "recycler.materialComponents")}</h2>
        <MaterialComposition materials={composition.materials} lang={lang} />
        <DataProvenance lang={lang} />
        <div className="rounded border bg-card">
          <Table>
            <TableHeader className="bg-muted"><TableRow>
              <TableHead>{t(lang, "recycler.material")}</TableHead><TableHead>{t(lang, "recycler.weight")}</TableHead>
              <TableHead>{t(lang, "recycler.recycled")}</TableHead><TableHead>{t(lang, "recycler.bioBased")}</TableHead>
            </TableRow></TableHeader>
            <TableBody>{composition.materials.map((material) => (
              <TableRow key={material.name}>
                <TableCell className="font-semibold">{material.name}</TableCell><TableCell>{material.percentage}%</TableCell>
                <TableCell>{percent(material.recycledContentPercentage)}</TableCell>
                <TableCell>{percent(material.biobasedContentPercentage)}</TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </div>
        {composition.recycledContentOverallPercentage !== undefined &&
          <p className="text-sm text-muted-foreground">{t(lang, "recycler.overallRecycled")} · {composition.recycledContentOverallPercentage}%</p>}
      </section>
      <section id="treatment" className="passport-section space-y-2">
        <h2 className="passport-section-title">{t(lang, "recycler.treatmentGuidance")}</h2>
        <ol className="list-decimal space-y-1 ps-5 capitalize">
          {lifecycleGuidance.endOfLifeOptions.map((option) => <li key={option}>{endOfLifeLabel(lang, option)}</li>)}
        </ol>
        {lifecycleGuidance.recyclabilityScore !== undefined &&
          <p>{t(lang, "recycler.recyclability")} · {Math.round(lifecycleGuidance.recyclabilityScore * 100)}/100</p>}
        {lifecycleGuidance.repairGuidance && <p className="text-sm text-muted-foreground">{lifecycleGuidance.repairGuidance}</p>}
      </section>
      <section id="substances" className="passport-section space-y-2">
        <h2 className="passport-section-title">{t(lang, "recycler.substances")}</h2>
        {compliance.substancesOfConcern?.length ? (
          <ul className="space-y-2 text-sm">{compliance.substancesOfConcern.map((item) => (
            <li key={item.name}>{item.name} {item.casNumber && `· CAS ${item.casNumber}`}
              {item.concentrationPpm !== undefined && ` · ${item.concentrationPpm} ppm`}</li>
          ))}</ul>
        ) : <p className="text-sm text-muted-foreground">{t(lang, "recycler.noneDeclared")}</p>}
      </section>
      <section id="environment" className="passport-section space-y-3">
        <h2 className="passport-section-title">{t(lang, "consumer.environment")}</h2>
        <PassportImpact dpp={dpp} lang={lang} />
        <DataProvenance lang={lang} />
      </section>
      <section id="traceability" className="passport-section space-y-3">
        <h2 className="passport-section-title">{t(lang, "recycler.traceabilityRecord")}</h2>
        <SupplyChain steps={origin.supplyChain ?? []} lang={lang} />
        <DataProvenance lang={lang} />
      </section>
      <AnchorStatusCard proofs={anchorProofs} lang={lang} />
      <PassportSource json={json} gtin={identification.gtin} lang={lang} />
    </article>
  );
}

function percent(value?: number) {
  return value === undefined ? "—" : `${value}%`;
}
