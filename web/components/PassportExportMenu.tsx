"use client";

import { ChevronDown, Download, Printer } from "lucide-react";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { downloadPassportSource } from "@/components/PassportSource";

export function PassportExportMenu({ json, gtin, lang }: { json: string; gtin: string; lang?: Lang }) {
  return (
    <details className="relative no-print">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-lg border bg-card px-2.5 py-1.5 text-xs font-semibold text-primary hover:bg-muted">
        {t(lang, "actions.export")} <ChevronDown aria-hidden size={13} />
      </summary>
      <div className="absolute start-0 z-40 mt-2 w-52 rounded-lg border bg-card p-1 shadow-lg sm:start-auto sm:end-0">
        <button type="button" onClick={() => downloadPassportSource(json, gtin)} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-start text-sm hover:bg-muted">
          <Download aria-hidden size={15} /> {t(lang, "actions.exportJson")}
        </button>
        <button type="button" onClick={() => window.print()} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-start text-sm hover:bg-muted">
          <Printer aria-hidden size={15} /> {t(lang, "actions.print")}
        </button>
      </div>
    </details>
  );
}
