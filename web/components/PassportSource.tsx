"use client";

import { useState } from "react";
import { Code, Copy, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

export function downloadPassportSource(json: string, gtin: string) {
  const url = URL.createObjectURL(new Blob([json], { type: "application/ld+json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `passport-${gtin}.jsonld`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const tokenPattern = /("(?:[^"\\]|\\.)*"(?:\s*(?=:))?|\b(?:true|false|null)\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g;

function JsonLine({ line }: { line: string }) {
  const parts = line.split(tokenPattern);
  return parts.map((token, index) => {
    if (index % 2 === 0) return token;
    const type = token.startsWith('"') ? (parts[index + 1].trimStart().startsWith(":") ? "key" : "string") : "literal";
    return <span data-token={type} key={index}>{token}</span>;
  });
}

export function PassportSource({ json, gtin, lang, expanded = false }: {
  json: string; gtin?: string; lang?: Lang; expanded?: boolean;
}) {
  const [message, setMessage] = useState("");
  const [open, setOpen] = useState(expanded);

  async function copy() {
    try {
      await navigator.clipboard.writeText(json);
      setMessage(t(lang, "source.copied"));
    } catch {
      setMessage(t(lang, "source.copyFail"));
    }
  }

  return (
    <section id="source" className="passport-source">
      <details open={open} onToggle={event => setOpen(event.currentTarget.open)}>
        <summary><Code size={18} aria-hidden />{t(lang, "source.title")}</summary>
        <div className="passport-source-actions no-print">
          <Button size="sm" variant="outline" type="button" onClick={copy}><Copy /> {t(lang, "source.copy")}</Button>
          {gtin && <Button size="sm" variant="outline" type="button" onClick={() => { downloadPassportSource(json, gtin); setMessage(t(lang, "source.exportStarted")); }}><Download />{t(lang, "source.export")}</Button>}
          <span role="status">{message}</span>
        </div>
        {open && <pre dir="ltr" tabIndex={0} aria-label="JSON-LD"><code>{json.split("\n").map((line, index) =>
          <span className="passport-json-line" key={index}><span className="passport-line-number" aria-hidden>{index + 1}</span><span><JsonLine line={line} /></span>{"\n"}</span>,
        )}</code></pre>}
      </details>
    </section>
  );
}
