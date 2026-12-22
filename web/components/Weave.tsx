"use client";
import { ambientLoop, breathPeriod, motionPaused } from "@/lib/textile-motion";
import { useEffect, useRef } from "react";

export function Weave() {
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const el = svg.current!;

    const coarse = matchMedia("(pointer: coarse)");
    const lines = Array.from(el.querySelectorAll("path"));
    let phase = 0,
      strength = 0,
      target = 0,
      x = 50,
      y = 60,
      pointerX = 50,
      pointerY = 60;
    let dragId: number | null = null,
      anchorX = 0,
      anchorY = 0,
      dx = 0,
      dy = 0,
      vx = 0,
      vy = 0,
      impulse = 0,
      stamp = 0;
    const stop = ambientLoop(el, (delta) => {
      const dt = Math.min(delta / 1000, 0.04),
        dragging = dragId !== null;
      const targetX = dragging
          ? Math.max(-27, Math.min(27, pointerX - anchorX))
          : 0,
        targetY = dragging
          ? Math.max(-32, Math.min(32, pointerY - anchorY))
          : 0;
      vx += (140 * (targetX - dx) - 16 * vx) * dt;
      vy += (140 * (targetY - dy) - 16 * vy) * dt;
      dx += vx * dt;
      dy += vy * dt;
      impulse *= 0.92;
      phase += (delta * 2 * Math.PI) / breathPeriod;
      x += (pointerX - x) * 0.22;
      y += (pointerY - y) * 0.22;
      strength += (target - strength) * 0.14;
      lines.forEach((line, i) => {
        const vertical = i < 6;
        const points = Array.from({ length: 21 }, (_, j) => {
          const t = j / 20;
          const a = vertical
            ? 10 + i * 16 - 9 * Math.sin(Math.PI * t)
            : 6 + t * 88;
          const b = vertical
            ? 6 + t * 108
            : 12 + (i - 6) * 18 - 8 * Math.sin(Math.PI * t);
          const radius = Math.hypot(
            a - (dragging ? anchorX : x),
            b - (dragging ? anchorY : y),
          );
          const weight = Math.exp((-radius * radius) / 520);
          const warp =
            weight *
            (strength * 6 + impulse * Math.sin(radius * 0.14 - phase * 4));
          return (
            (j ? "L" : "M") +
            (a + dx * weight + warp + 2 * Math.sin(phase + t * 3)) +
            " " +
            (b + dy * weight + warp + 1.8 * Math.cos(phase + t * 3))
          );
        });
        line.setAttribute("d", points.join(" "));
      });
    });
    function move(e: PointerEvent) {
      if (coarse.matches) return;
      const matrix = el.getScreenCTM();
      if (!matrix) return;
      const point = new DOMPoint(e.clientX, e.clientY).matrixTransform(
        matrix.inverse(),
      );
      impulse = Math.min(
        12,
        impulse +
          (Math.hypot(point.x - pointerX, point.y - pointerY) /
            Math.max(8, e.timeStamp - stamp)) *
            12,
      );
      stamp = e.timeStamp;
      pointerX = point.x;
      pointerY = point.y;
      target = 1;
    }
    function leave() {
      if (dragId === null) target = 0;
    }
    function down(e: PointerEvent) {
      if (
        e.pointerType === "touch" ||
        e.button !== 0 ||
        motionPaused() ||
        matchMedia("(prefers-reduced-motion: reduce)").matches
      )
        return;
      move(e);
      anchorX = pointerX;
      anchorY = pointerY;
      dragId = e.pointerId;
      el.setPointerCapture(e.pointerId);
      el.dataset.dragging = "true";
    }
    function up() {
      dragId = null;
      target = 0;
      el.removeAttribute("data-dragging");
    }
    el.addEventListener("pointerdown", down);
    el.addEventListener("pointerup", up);
    el.addEventListener("lostpointercapture", up);
    el.addEventListener("pointercancel", up);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerleave", leave);
    return () => {
      stop();
      el.removeEventListener("pointerdown", down);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("lostpointercapture", up);
      el.removeEventListener("pointercancel", up);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerleave", leave);
    };
  }, []);
  return (
    <svg
      ref={svg}
      className="woven"
      viewBox="0 0 100 120"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.25"
    >
      {Array.from({ length: 12 }, (_, i) => (
        <path
          key={i}
          d={
            i < 6
              ? `M${10 + i * 16} 6 q-17 54 0 108`
              : `M6 ${12 + (i - 6) * 18} q44 -16 88 0`
          }
        />
      ))}
    </svg>
  );
}
