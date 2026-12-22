"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { useSiteLocale } from "@/components/SiteLanguage";
import { ambientLoop } from "@/lib/textile-motion";

const stages = [
  ["Fiber", "纤维", "Record fiber composition and material origin.", "记录纤维成分与材料来源。"],
  ["Manufacturing", "生产", "Connect processing and production information with each batch.", "将加工及生产信息关联至对应批次。"],
  ["Passport", "护照", "Connect the product identifier to published records and evidence.", "关联产品标识符、公开记录与证据。"],
  ["Use", "使用", "Keep care and repair guidance accessible throughout use.", "在产品使用期间提供养护与维修指引。"],
  ["Recovery", "回收", "Use material and disassembly information to guide recovery.", "利用材料和拆解信息，为产品回收提供指引。"],
] as const;

const routes = [
  { from: 0, to: 1, shape: "M100 150H184L227 107V72L249 50H300" },
  { from: 1, to: 2, shape: "M300 50H410L450 90V124L476 150H500" },
  { from: 2, to: 3, shape: "M500 150H530L560 120V92L602 50H700" },
  { from: 3, to: 4, shape: "M700 50H751L773 72V107L816 150H900" },
  { from: 0, to: 2, shape: "M100 150V205L126 231H416L447 200H474L500 174V150" },
  { from: 2, to: 4, shape: "M500 150V174L526 200H553L584 231H874L900 205V150" },
  { from: 4, to: 0, shape: "M900 150H966V245L938 273H62L34 245V150H100" },
] as const;

export function LifecyclePlate() {
  const zh = useSiteLocale() === "zh";
  const [selected, select] = useState(2);
  const [highlighted, highlight] = useState<number | null>(null);
  const [focused, focus] = useState<number | null>(null);
  const active = focused ?? highlighted ?? selected;
  const board = useRef<HTMLDivElement>(null);
  const lines = useRef<SVGGElement>(null);
  const diagram = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const surface = board.current;
    const artwork = diagram.current;
    if (!surface || !lines.current || !artwork) return;
    const tracks = Array.from(lines.current.querySelectorAll("path"), (path) => ({
      path, length: path.getTotalLength(),
    }));
    const signals = Array.from(artwork.querySelectorAll("rect"));
    let elapsed = 0;
    const enter = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        surface.classList.add("in-view");
        enter.disconnect();
      }
    }, { threshold: .22 });
    enter.observe(surface);
    const stop = ambientLoop(surface, (step) => {
      elapsed += step;
      tracks.forEach(({ path, length }, index) => {
        if (path.dataset.active !== "true") return;
        const progress = ((elapsed / (5200 + index * 480)) + index * .19) % 1;
        const position = path.getPointAtLength(length * progress);
        signals[index].setAttribute("x", String(position.x - 4));
        signals[index].setAttribute("y", String(position.y - 4));
      });
    });
    return () => { enter.disconnect(); stop(); };
  }, []);

  const isConnected = ({ from, to }: (typeof routes)[number]) => from === active || to === active;

  return (
    <section className="life-plate" aria-labelledby="journey-heading">
      <header className="plate-heading">
        <h2 id="journey-heading">{zh ? "全链路产品生命周期" : "Connected lifecycle."}</h2>
        <Link className="brand-text-link" href="/how-it-works">
          {zh ? "了解运作方式" : "See how it works"} <ArrowUpRight size={17} aria-hidden />
        </Link>
      </header>
      <div className="lifecycle-board" ref={board}>
        <svg ref={diagram} className="lifecycle-routes" viewBox="0 0 1000 300" preserveAspectRatio="none" fill="none" aria-hidden="true">
          <g ref={lines}>
            {routes.map((route) => (
              <path key={route.shape} d={route.shape} vectorEffect="non-scaling-stroke" data-active={isConnected(route)} />
            ))}
          </g>
          {routes.map((route) => (
            <rect key={route.shape} x="-20" y="-20" width="8" height="8" data-active={isConnected(route)} />
          ))}
        </svg>
        <ol className="lifecycle-network">
          {stages.map(([label, labelZh], index) => (
            <li key={label} data-active={index === active}>
              <button type="button" aria-pressed={index === selected} aria-controls="lifecycle-detail"
                onPointerEnter={(event) => {
                  if (event.pointerType !== "touch") highlight(index);
                }}
                onPointerLeave={() => highlight(null)}
                onFocus={(event) => {
                  if (event.currentTarget.matches(":focus-visible")) focus(index);
                }}
                onBlur={() => focus(null)}
                onClick={() => select(index)}
              >
                <span className="lifecycle-node" aria-hidden="true"><i /><i /><i /><b>0{index + 1}</b></span>
                <span className="lifecycle-label">{zh ? labelZh : label}</span>
              </button>
            </li>
          ))}
        </ol>
      </div>
      <div className="lifecycle-details">
        <span className="brand-eyebrow">{zh ? "数据流向示意" : "Illustrative data flow"}</span>
        <p id="lifecycle-detail" aria-live="polite" aria-atomic="true"><strong>{stages[active][zh ? 1 : 0]}</strong>{stages[active][zh ? 3 : 2]}</p>
      </div>
    </section>
  );
}
