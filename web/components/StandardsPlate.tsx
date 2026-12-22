"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import type { DPPJsonLd } from "@/lib/api";
import { CopyButton } from "@/components/CopyButton";
import { useSiteLocale } from "@/components/SiteLanguage";

const topics = [
  [
    "GS1 Digital Link",
    "digital-link",
    "Identifies the product and its batch in a web address.",
    "通过网址标识产品及所属批次。",
    "Identity layer",
    "身份层",
  ],
  ["JSON-LD", "json-ld", "Makes passport data readable by software.", "以可供系统读取的格式发布护照数据。", "Structured data layer", "结构化数据层"],
  [
    "Verifiable Credentials",
    "credentials",
    "Connects declared claims to signed evidence.",
    "将产品声明关联到签名凭证。",
    "Trust layer",
    "信任层",
  ],
] as const;

export function StandardsPlate({
  path,
  url,
  identity,
  snippet,
  credential,
}: {
  path?: string;
  url?: string;
  identity?: DPPJsonLd["identification"];
  snippet: string;
  credential?: { id: string; subject: string; issuer: string; issuerName: string };
}) {
  const [active, select] = useState(0);
  const locale = useSiteLocale();
  const zh = locale === "zh";
  const [label, id] = topics[active];
  return (
    <section className="standards-plate" aria-labelledby="standards-heading">
      <header className="plate-heading">
        <h2 id="standards-heading">{zh ? "基于开放标准" : "Built on open standards."}</h2>
        <Link className="brand-text-link" href="/standards">
          {zh ? "查看技术标准" : "Read the standards"} <ArrowUpRight size={17} aria-hidden />
        </Link>
      </header>
      <div className="standards-layout">
        <ol className="standard-options">
          {topics.map(([name, id, description, descriptionZh, layer, layerZh], index) => (
            <li key={id} data-active={active === index}>
              <button type="button" aria-pressed={active === index} aria-controls="standard-preview" onClick={() => select(index)}>
                <svg className="standard-slab" viewBox="0 0 170 80" fill="none" aria-hidden="true">
                  <path className="slab-edge" d="M5 33l80 28 80-28v15L85 76 5 48zM85 61v15" />
                  <path className="slab-face" d="M5 33L85 5l80 28-80 28z" />
                  <path className="slab-grid" d="M25 26l80 28M45 19l80 28M65 12l80 28M25 40l80-28M45 47l80-28M65 54l80-28" />
                  {index === 0 && <path className="slab-mark" d="M45 33l20-7 20 7-20 7zm20 7 20-7 20 7-20 7zm20-21 20-7 20 7-20 7z" />}
                  {index === 1 && <path className="slab-mark" d="M45 26l20-7 20 7-20 7zm20 7 20-7 20 7-20 7zm20 7 20-7 20 7-20 7z" />}
                  {index === 2 && <path className="slab-mark" d="M45 33l40-14 40 14-40 14zm23 0 17 6 26-9-8-3-18 6-9-3z" fillRule="evenodd" />}
                </svg>
                <span className="standard-layer-label">
                  <small className="brand-eyebrow">0{index + 1} / {zh ? layerZh : layer}</small>
                  <strong>{name}</strong>
                  <span>{zh ? descriptionZh : description}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
        <div id="standard-preview" className="standard-preview" role="region" aria-label={label}>
            <div key={id} className="standard-content">
              {active === 2 ? (
                <>
                  {credential ? (
                    <>
                      <dl className="id-parts">
                        <div><dt>{zh ? "签发者" : "Issuer"}</dt><dd>{credential.issuerName}</dd></div>
                      </dl>
                      <details>
                        <summary>{zh ? "凭证标识符" : "Credential identifiers"}</summary>
                        <dl className="credential-fields">
                          <dt>{zh ? "签发者标识符" : "Issuer identifier"}</dt><dd><code>{credential.issuer}</code></dd>
                          <dt>{zh ? "凭证 ID" : "Credential ID"}</dt><dd><code>{credential.id}</code></dd>
                          <dt>{zh ? "关联主体" : "Subject"}</dt><dd><code>{credential.subject}</code></dd>
                        </dl>
                      </details>
                    </>
                  ) : <p>{zh ? "此样例暂无可访问的凭证。" : "No credential is currently available for this example."}</p>}
                  {path && credential && (
                    <Link href={path + "?view=regulator#evidence"}>
                      {zh ? "查看和验证凭证" : "Inspect and verify credential"} <ArrowUpRight size={14} aria-hidden />
                    </Link>
                  )}
                </>
              ) : path && identity ? (
                active === 0 ? (
                  <>
                    <dl className="id-parts">
                      <div>
                        <dt>01 / GTIN</dt>
                        <dd>{identity.gtin}</dd>
                      </div>
                      {identity.lot && (
                        <div>
                          <dt>10 / {zh ? "批次" : "Batch"}</dt>
                          <dd>{identity.lot}</dd>
                        </div>
                      )}
                      {identity.serial && (
                        <div>
                          <dt>21 / {zh ? "序列号" : "Serial"}</dt>
                          <dd>{identity.serial}</dd>
                        </div>
                      )}
                    </dl>
                    <div className="standard-actions">
                      <CopyButton value={url ?? path} lang={locale} label={zh ? "复制 Digital Link" : "Copy Digital Link"} />
                      <Link href={path}>{zh ? "打开护照" : "Open passport"} <ArrowUpRight size={14} aria-hidden /></Link>
                    </div>
                  </>
                ) : (
                  <>
                    <pre tabIndex={0} aria-label={zh ? "JSON-LD 摘录" : "JSON-LD excerpt"}>
                      {snippet}
                    </pre>
                    <div className="standard-actions">
                      <CopyButton value={snippet} lang={locale} label={zh ? "复制 JSON-LD" : "Copy JSON-LD"} />
                      <Link href={path + "?view=regulator#source"}>
                        {zh ? "查看完整 JSON-LD" : "Open full JSON-LD"} <ArrowUpRight size={14} aria-hidden />
                      </Link>
                    </div>
                  </>
                )
              ) : (
                <p>{zh ? "公开样例护照暂时无法访问。" : "Public sample preview unavailable."}</p>
              )}
              <Link className="standard-reference" href={"/standards#" + id}>
                {zh ? "阅读标准说明" : "Read standard documentation"} <ArrowUpRight size={14} aria-hidden />
              </Link>
            </div>
        </div>
      </div>
    </section>
  );
}
