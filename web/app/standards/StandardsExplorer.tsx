"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import type { DigitalLinkParams } from "@/lib/api";
import type { SiteLocale } from "@/lib/site-copy";

const standards = [
  {
    id: "digital-link", title: "GS1 Digital Link", layer: ["Identity", "身份"],
    copy: ["GS1 Digital Link represents product identifiers in a web address. Select an application identifier to see its role in the serialized passport.", "GS1 Digital Link 将产品标识写入网址。选择一个应用标识符，查看它在序列化护照中的作用。"],
    source: "https://ref.gs1.org/standards/digital-link/uri-syntax/", sourceLabel: "GS1 Digital Link URI Syntax",
  },
  {
    id: "json-ld", title: "JSON-LD", layer: ["Structured data", "结构化数据"],
    copy: ["JSON-LD adds context to structured data. The passport’s context maps fields such as GTIN and brand to terms in the GS1 Web Vocabulary.", "JSON-LD 为结构化数据提供语义上下文。护照将 GTIN、品牌等字段映射到 GS1 Web Vocabulary 中的术语。"],
    source: "https://www.w3.org/TR/json-ld11/", sourceLabel: "W3C JSON-LD 1.1",
  },
  {
    id: "credentials", title: "Verifiable credentials", layer: ["Evidence", "凭证"],
    copy: ["A verifiable credential carries claims made by an issuer. Check credential status in the Regulator view to see the signature and the platform’s current checks.", "可验证凭证承载签发方作出的声明。在监管方视图检查凭证状态，即可查看签名及平台当前核验结果。"],
    source: "https://www.w3.org/TR/vc-data-model-2.0/", sourceLabel: "W3C Verifiable Credentials Data Model",
  },
] as const;

const identifiers = [
  { field: "gtin", ai: "01", label: ["GTIN", "GTIN"], note: ["Identifies the trade item.", "标识商品。"] },
  { field: "lot", ai: "10", label: ["Batch or lot", "批次"], note: ["Identifies the product batch.", "标识该产品所属批次。"] },
  { field: "serial", ai: "21", label: ["Serial number", "序列号"], note: ["Identifies an individual item within that product identity.", "标识该产品身份下的单件商品。"] },
] as const;

type Sample = { name: string; path: string; link: DigitalLinkParams };
type Credential = { issuer: string; did: string; id: string; subject: string };

function LayerGraphic({ active }: { active: number }) {
  return (
    <svg className="standards-layer-drawing" viewBox="0 0 420 328" fill="none" aria-hidden="true">
      <path className="standards-layer-axis" d="M210 24v275M36 164h348" />
      {[3, 2, 1, 0].map(index => <g key={index} className="standards-layer" data-lit={active === index} data-optional={index === 3}
        style={{ "--layer-y": (42 + index * 58) + "px" } as CSSProperties}>
        <path className="standards-layer-edge" d="M72 42v11l138 38 138-38V42m-138 38v11" />
        <path className="standards-layer-face" d="M72 42 210 4l138 38-138 38z" />
        <path className="standards-layer-grid" d="m140 23 139 38m-70-57 139 38M140 61 279 23M112 53l139-38m-83 54 139-38" />
        {index === 0 && <path className="standards-layer-insignia" d="m160 42 27-8 27 8-27 8zm39-11 27-8 27 8-27 8zm4 24 27-8 27 8-27 8z" />}
        {index === 1 && <path className="standards-layer-insignia" d="m145 42 65-18 65 18-65 18zM172 42l38 10 38-10m-38-10 18 5-18 5-18-5z" />}
        {index === 2 && <path className="standards-layer-insignia" d="m162 42 48-13 48 13-48 13zm27 0 21 6 21-6-21-6z" />}
        {index === 3 && <path className="standards-layer-insignia" d="m178 41 32-9 32 9v8l-32 9-32-9zm0 0 32 9 32-9m-32 9v8" />}
      </g>)}
    </svg>
  );
}

export function StandardsExplorer({ locale, sample, snippet, credential, credentialAvailable, motion }: {
  locale: SiteLocale; sample?: Sample; snippet: string | null; credential: Credential | null; credentialAvailable: boolean; motion: ReactNode;
}) {
  const language = locale === "zh" ? 1 : 0;
  const [selected, setSelected] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const [identifier, setIdentifier] = useState(0);
  const [inspected, setInspected] = useState<number | null>(null);
  const shown = identifiers[inspected ?? identifier];
  const href = sample && `${sample.path}?view=regulator&lang=${locale}`;

  useEffect(() => {
    function readHash() {
      const index = standards.findIndex(standard => "#" + standard.id === window.location.hash);
      if (index >= 0) setSelected(index);
    }
    readHash();
    window.addEventListener("hashchange", readHash);
    return () => window.removeEventListener("hashchange", readHash);
  }, []);

  return (
    <>
      <header className="standards-hero">
        <div className="standards-intro">
          <p className="brand-eyebrow">{language ? "技术标准" : "Standards"}</p>
          <h1>{language ? "基于开放标准" : "Open by design."}</h1>
          <p>{language ? "查看护照如何标识产品、提供机器可读的数据，以及为产品声明呈现凭证。" : "See how a passport identifies a product, describes it in a format software can read, and presents evidence for specific claims."}</p>
          <div className="standards-motion">{motion}</div>
        </div>
        <div className="standards-architecture" aria-label={language ? "护照技术架构" : "Passport architecture"}>
          <LayerGraphic active={hovered ?? selected} />
          <ol className="standards-layer-legend">
            {standards.map((standard, index) => <li key={standard.id} data-lit={(hovered ?? selected) === index}
              onPointerEnter={event => { if (event.pointerType === "mouse") setHovered(index); }} onPointerLeave={() => setHovered(null)}>
              <a href={"#" + standard.id} onClick={() => setSelected(index)} onFocus={() => setHovered(index)} onBlur={() => setHovered(null)}>
                <span aria-hidden="true" />{standard.layer[language]}
              </a>
            </li>)}
            <li data-lit={hovered === 3} onPointerEnter={event => { if (event.pointerType === "mouse") setHovered(3); }} onPointerLeave={() => setHovered(null)}>
              <a href="#anchoring" onFocus={() => setHovered(3)} onBlur={() => setHovered(null)}><span aria-hidden="true" />{language ? "可选链上存证" : "Optional on-chain anchor"}</a>
            </li>
          </ol>
        </div>
      </header>

      <section className="standards-explorer" aria-labelledby="standards-explorer-heading">
        {standards.map(({ id }) => <span key={id} id={id} className="standards-hash-target" aria-hidden="true" />)}
        <h2 id="standards-explorer-heading">{language ? "查看护照数据结构" : "Inside a passport."}</h2>
        <div className="standards-switch" role="group" aria-label={language ? "技术标准" : "Technical standards"}>
          {standards.map(({ id, title, layer }, index) => <button key={id} type="button" aria-pressed={selected === index}
            aria-controls={id + "-panel"} onClick={() => setSelected(index)}>
            <small>{layer[language]}</small><strong>{title}</strong>
          </button>)}
        </div>
        <div className="standards-panels">
          {standards.map((standard, index) => (
              <section key={standard.id} className="standards-panel" id={standard.id + "-panel"} hidden={selected !== index} aria-label={standard.title}>
                <div className="standards-panel-copy">
                  <h3>{standard.title}</h3><p>{standard.copy[language]}</p>
                  <a href={standard.source} className="brand-text-link">{standard.sourceLabel}<ArrowUpRight size={15} aria-hidden /></a>
                </div>
                <div className="standards-example">
                  {index === 0 && sample && <>
                    <p className="standards-example-name">{sample.name}</p>
                    <div className="identifier-parts" role="group" aria-label="GS1 Digital Link" dir="ltr">
                      {identifiers.map((part, position) => {
                        const value = sample.link[part.field];
                        return value !== undefined && <button key={part.ai} type="button" data-lit={part === shown}
                          aria-pressed={identifier === position} aria-controls="identifier-explanation"
                          onClick={() => setIdentifier(position)} onFocus={() => setInspected(position)} onBlur={() => setInspected(null)}
                          onPointerEnter={event => { if (event.pointerType === "mouse") setInspected(position); }} onPointerLeave={() => setInspected(null)}>
                          <span>/{part.ai}/</span><code>{encodeURIComponent(value)}</code>
                        </button>;
                      })}
                    </div>
                    <dl id="identifier-explanation" className="identifier-explanation" aria-live="polite">
                      <dt>{shown.ai} · {shown.label[language]}</dt><dd>{shown.note[language]}</dd>
                    </dl>
                    <div className="standards-example-actions">
                      <CopyButton value={sample.path} lang={locale} label={language ? "复制 Digital Link 路径" : "Copy Digital Link path"} />
                      <Link href={`${sample.path}?lang=${locale}`} className="brand-text-link">{language ? "打开 Soraya 护照" : "Open Soraya passport"}<ArrowUpRight size={15} aria-hidden /></Link>
                      {href && <Link href={href + "#source"} className="brand-text-link">JSON-LD<ArrowUpRight size={15} aria-hidden /></Link>}
                    </div>
                  </>}
                  {index === 1 && (snippet && href ? <>
                    <p className="standards-example-name">{language ? "护照源数据摘录" : "Passport source excerpt"}</p>
                    <pre tabIndex={0} aria-label="JSON-LD" dir="ltr"><code>{snippet}</code></pre>
                    <div className="standards-example-actions">
                      <CopyButton value={snippet} lang={locale} label={language ? "复制 JSON-LD 摘录" : "Copy JSON-LD excerpt"} />
                      <Link href={href + "#source"} className="brand-text-link">{language ? "查看完整 JSON-LD" : "Inspect full JSON-LD"}<ArrowUpRight size={15} aria-hidden /></Link>
                    </div>
                  </> : <p>{language ? "暂时无法读取样例护照数据。" : "Sample passport data is currently unavailable."}</p>)}
                  {index === 2 && <>
                    <ol className="standards-evidence-flow" aria-label={language ? "凭证核验流程" : "Credential check flow"}>
                      <li>{language ? "签发者" : "Issuer"}<ArrowRight size={15} aria-hidden /></li>
                      <li>{language ? "签名凭证" : "Signed credential"}<ArrowRight size={15} aria-hidden /></li>
                      <li>{language ? "状态检查" : "Status check"}</li>
                    </ol>
                    {credential ? <>
                      <p className="standards-example-name">{credential.issuer}</p>
                      <details className="standards-credential-ids"><summary>{language ? "查看凭证标识符" : "Credential identifiers"}</summary>
                        <dl>
                          <dt>{language ? "签发者标识符" : "Issuer identifier"}</dt><dd><bdi dir="ltr">{credential.did}</bdi></dd>
                          <dt>{language ? "凭证 ID" : "Credential ID"}</dt><dd><bdi dir="ltr">{credential.id}</bdi></dd>
                          <dt>{language ? "关联主体" : "Subject"}</dt><dd><bdi dir="ltr">{credential.subject}</bdi></dd>
                        </dl>
                      </details>
                      {href && <Link className="brand-text-link" href={href + "#credentials"}>{language ? "前往护照核验凭证" : "Open passport credential check"}<ArrowUpRight size={15} aria-hidden /></Link>}
                    </> : <p>{credentialAvailable
                      ? (language ? "此护照没有公开凭证。" : "This passport has no public credentials.")
                      : (language ? "暂时无法读取凭证。" : "Credential records are currently unavailable.")}</p>}
                  </>}
                </div>
              </section>
          ))}
        </div>
      </section>
    </>
  );
}

const anchorSteps = [
  { title: ["Published snapshot", "已发布快照"], note: ["The published version fixes the source data used for the snapshot.", "已发布版本确定计算快照所用的源数据。"] },
  { title: ["Cryptographic hash", "加密哈希"], note: ["A digest provides a reference for checking whether the snapshot has changed.", "哈希摘要提供核对快照是否发生变更的依据。"] },
  { title: ["On-chain anchor", "链上存证"], note: ["If anchoring is enabled, a transaction records the digest on-chain.", "启用链上存证后，通过交易将摘要写入区块链。"] },
] as const;

function AnchorGlyph({ stage }: { stage: number }) {
  return <svg viewBox="0 0 150 76" fill="none" aria-hidden="true">
    {stage === 0 && <><path d="M36 12h78v50H36z" /><path className="anchor-part" d="M46 24h24v14H46zm31 0h26m-26 8h26M46 48h57m-57 6h43" /></>}
    {stage === 1 && <><path d="M27 37h21m54 0h21M48 16h54v42H48z" /><path className="anchor-part" d="M60 28h5v14h-5zm12 0h5v14h-5zm12 0h5v14h-5z" /></>}
    {stage === 2 && <><path d="M40 27v21l35 13 35-13V27M75 40v21M40 38l35 13 35-13" /><path className="anchor-part" d="m40 27 35-13 35 13-35 13z" /></>}
  </svg>;
}

export function AnchoringDiagram({ locale }: { locale: SiteLocale }) {
  const language = locale === "zh" ? 1 : 0;
  const [selected, setSelected] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const active = hovered ?? selected;
  return (
    <div className="anchor-mechanism">
      <ol className="anchor-mechanism-steps">
        {anchorSteps.map(({ title }, index) => <li key={title[0]} data-active={active === index}>
          <button type="button" aria-pressed={selected === index} aria-controls="anchor-stage-description"
            onClick={() => setSelected(index)} onFocus={() => setHovered(index)} onBlur={() => setHovered(null)}
            onPointerEnter={event => { if (event.pointerType === "mouse") setHovered(index); }} onPointerLeave={() => setHovered(null)}>
            <AnchorGlyph stage={index} /><strong>{title[language]}</strong>
          </button>
          {index < anchorSteps.length - 1 && <i aria-hidden="true"><ArrowRight size={17} /></i>}
        </li>)}
      </ol>
      <p id="anchor-stage-description" aria-live="polite">{anchorSteps[active].note[language]}</p>
    </div>
  );
}
