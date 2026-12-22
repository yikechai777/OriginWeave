"use client";
import { useEffect, useRef } from "react";
import { ambientLoop, breathPeriod, motionPaused } from "@/lib/textile-motion";
const curves = 8;
function thread(
  i: number,
  phase: number,
  x: number,
  pull: number,
  direction: number,
) {
  let d = "";
  for (let j = 0; j <= 80; j++) {
    const a = j * 12.5;
    const local =
      Math.exp(-((a - x) ** 2) / 21000) *
      pull *
      Math.sin((a - x) * 0.018 * direction - phase * 3 + i * 0.23);
    const y =
      32 +
      Math.sin(a * 0.009 + phase + i * 0.55) * (9 + i * 0.8) +
      Math.sin(a * 0.018 - phase * 0.7 + i * 0.2) * 4 +
      local;
    d += (j ? "L" : "M") + a + " " + y.toFixed(2);
  }
  return d;
}
export function FooterThreads() {
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const el = svg.current!,
      footer = el.closest("footer")!,
      paths = Array.from(el.querySelectorAll("path"));
    let phase = 0,
      x = 500,
      aim = 500,
      pull = 0,
      target = 0,
      dir = 1;
    function move(e: PointerEvent) {
      if (e.pointerType === "touch") return;
      const r = footer.getBoundingClientRect(),
        next = ((e.clientX - r.left) * 1000) / r.width;
      dir = next >= aim ? 1 : -1;
      aim = next;
      target = 13;
    }
    function leave() {
      target = 0;
    }
    const stop = ambientLoop(footer, (ms) => {
      phase += (2 * Math.PI * ms) / breathPeriod;
      x += (aim - x) * 0.17;
      pull += (target - pull) * 0.15;
      paths.forEach((p, i) =>
        p.setAttribute("d", thread(i, phase, x, pull, dir)),
      );
    });
    footer.addEventListener("pointermove", move);
    footer.addEventListener("pointerleave", leave);
    return () => {
      stop();
      footer.removeEventListener("pointermove", move);
      footer.removeEventListener("pointerleave", leave);
    };
  }, []);
  return (
    <>
      <svg
        ref={svg}
        className="footer-selvedge"
        viewBox="0 0 1000 64"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {Array.from({ length: curves }, (_, i) => (
          <path key={i} pathLength="1" d={thread(i, 0, 0, 0, 1)} />
        ))}
      </svg>
      <a
        className="back-top"
        href="#page-start"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("page-start")?.focus({ preventScroll: true });
          window.scrollTo({
            top: 0,
            behavior:
              motionPaused() ||
              matchMedia("(prefers-reduced-motion: reduce)").matches
                ? "instant"
                : "smooth",
          });
        }}
      >
        Back to top ↑
      </a>
    </>
  );
}
