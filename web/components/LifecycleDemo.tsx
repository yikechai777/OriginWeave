"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { MaterialBar } from "@/components/MaterialBar";
import { WorkflowGraphic } from "@/components/WorkflowGraphic";
import { photoSources } from "@/lib/photography";
import type { DPPJsonLd, Lang } from "@/lib/api";
import { endOfLifeLabel, t } from "@/lib/i18n";
import { VIEW_TYPES, viewLabel, type ViewType } from "@/lib/views";

const stages = [
  ["Identify", "标识", "Assign an identity to a product, batch or individual item.", "为产品、批次或单件商品建立数字身份。"],
  ["Record", "记录", "Record materials, origin and manufacturing information.", "记录材料、来源和生产信息。"],
  ["Publish", "发布", "Publish the record as a digital product passport.", "将记录发布为数字产品护照。"],
  ["Access", "访问", "Open the record through its QR code or GS1 Digital Link.", "使用二维码或 GS1 Digital Link 打开护照。"],
  ["Verify", "验证", "Check the signature when a credential is attached to the record.", "护照附有凭证时，可检查其签名。"],
];

type Preview = {
  materials: DPPJsonLd["composition"]["materials"];
  care: string[];
  repair?: string;
  recovery: string[];
  country: string;
  gtin: string;
  schema: string;
  operator: string;
  credentials: string[] | null;
};

export function LifecycleDemo({ locale, path, name, image, data }: {
  locale: Lang; path: string; name: string; image: string; data: Preview | null;
}) {
  const zh = locale === "zh";
  const [step, setStep] = useState(0);
  const [view, setView] = useState<ViewType>("consumer");
  const country = data?.country ? new Intl.DisplayNames(locale, { type: "region", fallback: "code" }).of(data.country) : undefined;

  return (
    <>
      <section className="workflow-demo" aria-labelledby="workflow-title">
        <h2 id="workflow-title">{zh ? "产品护照如何运作" : "How a passport works."}</h2>
        <div className="workflow-console">
          <ol className="workflow-stages">
            {stages.map(([title, translated], i) => (
              <li key={title}>
                <button type="button" aria-pressed={step === i} aria-controls="workflow-step" onClick={() => setStep(i)}>
                  <span aria-hidden>{String(i + 1).padStart(2, "0")}</span>
                  {zh ? translated : title}
                  <ArrowUpRight size={17} aria-hidden />
                </button>
              </li>
            ))}
          </ol>
          <div id="workflow-step" className="workflow-stage">
            <div className="workflow-stage-art"><WorkflowGraphic step={step} /></div>
            <div className="workflow-stage-copy" aria-live="polite">
              <strong>{stages[step][zh ? 1 : 0]}</strong>
              <p>{stages[step][zh ? 3 : 2]}</p>
              {step === 4 && <small>{zh ? "原理示意。实际结果请在产品护照内检查。" : "Concept diagram. Run the actual check in a product passport."}</small>}
            </div>
          </div>
        </div>
      </section>
      <section className="workflow-perspectives" aria-labelledby="workflow-perspectives-title">
        <h2 id="workflow-perspectives-title">{zh ? "一份护照，三种视图" : "One passport. Three perspectives."}</h2>
        <div className="workflow-preview">
          <figure><img src={image} {...photoSources(image, "(max-width:760px) 100vw, 42vw")} alt={name} loading="lazy" /></figure>
          <div className="workflow-passport">
            <div className="workflow-roles" role="group" aria-label={t(locale, "view.audience")}>
              {VIEW_TYPES.map(role => <button key={role} type="button" aria-pressed={view === role} aria-controls="workflow-role" onClick={() => setView(role)}>{viewLabel(locale, role)}</button>)}
            </div>
            <div className="workflow-preview-content">
              <h3>{name}</h3>
              <div id="workflow-role" className="workflow-role-data" aria-live="polite">
                {data ? <div key={view} className="workflow-swapped">
                  {view !== "regulator" && <MaterialBar materials={data.materials} lang={locale} />}
                  {view === "consumer" && <dl className="workflow-fields">
                    {country && <div><dt>{t(locale, "regulator.productionCountry")}</dt><dd>{country}</dd></div>}
                    {data.care.length > 0 && <div><dt>{t(locale, "consumer.care")}</dt><dd>{data.care.join(" · ")}</dd></div>}
                  </dl>}
                  {view === "recycler" && <div className="workflow-recovery">
                    {data.repair && <p>{data.repair}</p>}
                    {data.recovery.length > 0 && <p>{t(locale, "consumer.endOfLife", { options: data.recovery.map(option => endOfLifeLabel(locale, option)).join(", ") })}</p>}
                  </div>}
                  {view === "regulator" && <dl className="workflow-fields">
                    <div><dt>GTIN</dt><dd><bdi className="font-mono">{data.gtin}</bdi></dd></div>
                    <div><dt>{t(locale, "regulator.dataVersion")}</dt><dd><bdi className="font-mono">{data.schema}</bdi></dd></div>
                    <div><dt>{t(locale, "consumer.operator")}</dt><dd>{data.operator}</dd></div>
                    <div><dt>{t(locale, "consumer.credentials")}</dt><dd>{data.credentials === null ? (zh ? "暂时无法读取凭证。" : "Credential records are temporarily unavailable.") : data.credentials.length ? data.credentials.join(" · ") : t(locale, "consumer.noCredentials")}</dd></div>
                  </dl>}
                </div> : <p>{zh ? "样例记录暂时无法访问。" : "The sample record is temporarily unavailable."}</p>}
              </div>
              <Link className="brand-text-link" href={`${path}?view=${view}&lang=${locale}`}>
                {zh ? "打开" + viewLabel(locale, view) + "视图" : "Open " + viewLabel(locale, view) + " view"}
                <ArrowUpRight size={17} aria-hidden />
              </Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
