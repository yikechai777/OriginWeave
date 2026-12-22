"use client";

import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useSiteLocale } from "@/components/SiteLanguage";

const labels = [
  ["Physical product", "实体产品"],
  ["Digital identity", "数字身份"],
  ["Verifiable record", "可验证记录"],
] as const;

export function PassportLayers({ photo, physical, identity, evidence }: {
  photo: ReactNode;
  physical: ReactNode;
  identity: ReactNode;
  evidence: ReactNode;
}) {
  const zh = useSiteLocale() === "zh";
  const [active, select] = useState(0);
  const id = useId();
  const controls = useRef<HTMLDivElement>(null);
  const panels = useRef<HTMLDivElement>(null);
  const count = labels.length;

  function moveFocus(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const targets: Record<string, number> = {
      ArrowLeft: (index + count - 1) % count,
      ArrowRight: (index + 1) % count,
      Home: 0,
      End: count - 1,
    };
    const target = targets[event.key];
    if (target === undefined || !controls.current) return;
    event.preventDefault();
    select(target);
    controls.current.querySelectorAll("button")[target]?.focus();
  }

  return (
    <article className="home-proof" data-layer={active} aria-label={zh ? "公开样例护照" : "Public sample passport"}>
      <div className="home-proof-visual">
        {photo}
        <span className="proof-registration" aria-hidden="true" />
      </div>
      <div className="home-proof-console">
        <div className="home-proof-tabs" role="tablist" ref={controls} aria-label={zh ? "护照层级" : "Passport layers"}>
          {labels.map(([english, chinese], index) => (
            <button key={english} type="button" role="tab" id={id + "-tab-" + index}
              aria-selected={active === index} aria-controls={id + "-panel-" + index}
              tabIndex={active === index ? 0 : -1}
              onKeyDown={(event) => moveFocus(event, index)}
              onClick={() => select(index)}
              onPointerEnter={(event) => {
                if (event.pointerType !== "mouse" || panels.current?.contains(document.activeElement)) return;
                if (controls.current?.querySelector(":focus-visible")) return;
                select(index);
              }}>
              <span className="proof-tab-mark" aria-hidden="true" />
              {zh ? chinese : english}
            </button>
          ))}
        </div>
        <div ref={panels} className="home-proof-panels">
          {[physical, identity, evidence].map((content, index) => (
            <div className="home-proof-panel" key={labels[index][0]} role="tabpanel" id={id + "-panel-" + index}
              aria-labelledby={id + "-tab-" + index} tabIndex={0} hidden={active !== index}>
              {content}
            </div>
          ))}
        </div>
      </div>
    </article>
  );
}
