"use client";
import { useEffect, useRef } from "react";
import { ambientLoop } from "@/lib/textile-motion";
const word = "ORIGINWEAVE";
export function KineticWordmark() {
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const el = svg.current!,
      original = el.querySelector("text")!,
      letters = Array.from(el.querySelectorAll<SVGGElement>(".letter-force"));
    const centers: number[] = [],
      offsets = letters.map(() => 0),
      speeds = letters.map(() => 0);
    let live = true,
      x = -999,
      speed = 0,
      last = 0,
      inside = false,
      settled = true;
    function layout() {
      if (!live) return;
      letters.forEach((g, i) => {
        const start = original.getStartPositionOfChar(i).x,
          end =
            i + 1 < word.length
              ? original.getStartPositionOfChar(i + 1).x
              : 1000;
        const t = g.querySelector("text")!;
        t.setAttribute("x", String(start));
        t.setAttribute("textLength", String(end - start));
        centers[i] = (start + end) / 2;
      });
      el.dataset.ready = "true";
    }
    layout();
    document.fonts.ready.then(layout);
    function move(e: PointerEvent) {
      if (e.pointerType === "touch") return;
      const r = el.getBoundingClientRect(),
        next = ((e.clientX - r.left) * 1000) / r.width;
      speed = inside
        ? Math.min(1, Math.abs(next - x) / Math.max(8, e.timeStamp - last) / 2)
        : 0;
      x = next;
      last = e.timeStamp;
      inside = true;
      settled = false;
    }
    function leave() {
      inside = false;
    }
    const stop = ambientLoop(el, (ms) => {
      if (settled) return;
      const dt = Math.min(ms / 1000, 0.042);
      speed *= 0.84;
      letters.forEach((g, i) => {
        const target = inside
          ? Math.exp(-((centers[i] - x) ** 2) / 10000) * (8 + 8 * speed)
          : 0;
        speeds[i] += (125 * (target - offsets[i]) - 19 * speeds[i]) * dt;
        offsets[i] += speeds[i] * dt;
        const a = offsets[i];
        g.style.transform =
          "translateY(" +
          (-a).toFixed(2) +
          "px) scaleY(" +
          (1 + a * 0.008).toFixed(3) +
          ")";
      });
      if (
        !inside &&
        offsets.every((v, i) => Math.abs(v) + Math.abs(speeds[i]) < 0.05)
      ) {
        letters.forEach((g) => g.style.removeProperty("transform"));
        settled = true;
      }
    });
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerleave", leave);
    return () => {
      live = false;
      stop();
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerleave", leave);
    };
  }, []);
  return (
    <h1 className="masthead">
      <svg
        ref={svg}
        className="kinetic-word"
        role="img"
        aria-label="OriginWeave"
        viewBox="0 0 1000 112"
        preserveAspectRatio="none"
      >
        <text
          className="word-original"
          x="0"
          y="96"
          textLength="1000"
          lengthAdjust="spacingAndGlyphs"
        >
          {word}
        </text>
        {Array.from(word, (c, i) => (
          <g
            key={i}
            className="letter-enter"
            style={{ animationDelay: i * 35 + "ms" }}
          >
            <g className="letter-force">
              <text y="96" lengthAdjust="spacingAndGlyphs">
                {c}
              </text>
            </g>
          </g>
        ))}
      </svg>
    </h1>
  );
}
