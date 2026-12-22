"use client";

import { useEffect, useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";

export function CopyButton({ value, lang, label, feedback = false }: { value: string; lang?: Lang; label?: string; feedback?: boolean }) {
  const [state, setState] = useState<"idle" | "copying" | "copied" | "error">("idle");

  useEffect(() => {
    if (state !== "copied" && state !== "error") return;
    const timer = window.setTimeout(() => setState("idle"), 2000);
    return () => window.clearTimeout(timer);
  }, [state]);

  async function copy() {
    setState("copying");
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("error");
    }
  }

  const button = <Button type="button" variant="ghost" size="sm" onClick={copy} disabled={state === "copying"} aria-label={label ?? t(lang, "actions.copy")} className="h-7 gap-1 px-2 text-xs">
    {state === "copied" ? <Check aria-hidden size={13} /> : <Copy aria-hidden size={13} />}
    {state === "copied" ? t(lang, "actions.copied") : t(lang, "actions.copy")}
  </Button>;
  return feedback ? <div className="passport-copy-feedback">
    {button}
    <span role="status" className={state === "error" ? "passport-copy-error" : "sr-only"}>
      {state === "copied" ? t(lang, "actions.copied") : state === "error" ? t(lang, "source.copyFail") : ""}
    </span>
  </div> : button;
}
