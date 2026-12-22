"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import { motionChange, motionPaused } from "@/lib/textile-motion";

type Tile = "base" | "fill" | "signal";
type PointerSample = { x: number; y: number; time: number };

const layouts = {
  hero: ["......", "...#@#", "..x@##", "...+#@", ".++++#", "..++++", "...x.x"],
  identity: ["..##", ".###", "##+#", "##.."],
  traceability: ["##..", ".#+.", ".+##", "..##"],
  evidence: [".##.", "####", "#++#", ".##."],
  circular: ["###.", "#.+#", "#..#", ".###"],
  cta: [".....###", "...#####", "...##++#", ".####.+#", ".##.++##", "####+##.", "#######.", "###....."],
  footer: [".................#......x#..", ".....x...#+.....##.....###..", "..##....###...+.###..+####..", "####.######.#####.#######+##"],
} as const;

export function ModularBlockPattern({
  variant,
  className = "",
  interactive = false,
}: {
  variant: keyof typeof layouts;
  className?: string;
  interactive?: boolean;
}) {
  const rows = layouts[variant];
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const current = grid.current;
    if (!interactive || !current?.parentElement) return;
    const element = current;
    const surface = current.parentElement;

    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const tiles = Array.from(element.querySelectorAll<HTMLElement>("[data-tile]"));
    const animations = new Set<Animation>();
    let active = false;
    let inView = false;
    let frame = 0;
    let previousTile = -1;
    let previousIntensity = 0;
    let point: PointerSample | null = null;
    let lastPoint: PointerSample | null = null;
    const columns = rows[0].length;

    function clearHover() {
      cancelAnimationFrame(frame);
      frame = 0;
      previousTile = -1;
      previousIntensity = 0;
      point = null;
      lastPoint = null;
      for (const tile of tiles) {
        tile.style.removeProperty("--tile-response-delay");
        tile.style.removeProperty("--tile-wave");
        tile.style.removeProperty("--tile-drift");
      }
    }

    function sync() {
      active = inView && !document.hidden && !reduced.matches && !motionPaused();
      element.toggleAttribute("data-animating", active);
      if (active) return;
      clearHover();
      for (const animation of animations) animation.cancel();
      animations.clear();
    }

    function indexAt(x: number, y: number, box: DOMRect) {
      if (x < box.left || x >= box.right || y < box.top || y >= box.bottom) return -1;
      return Math.floor((x - box.left) * columns / box.width)
        + columns * Math.floor((y - box.top) * rows.length / box.height);
    }

    function distance(from: number, to: number) {
      return Math.abs(from % columns - to % columns)
        + Math.abs(Math.floor(from / columns) - Math.floor(to / columns));
    }

    function move(event: PointerEvent) {
      if (!active || event.pointerType === "touch") return;
      point = { x: event.clientX, y: event.clientY, time: event.timeStamp };
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (!point) return;
        const box = element.getBoundingClientRect();
        const index = indexAt(point.x, point.y, box);
        if (index < 0) {
          if (previousTile !== -1) clearHover();
          return;
        }
        const moveX = lastPoint ? point.x - lastPoint.x : 0;
        const moveY = lastPoint ? point.y - lastPoint.y : 0;
        const elapsed = lastPoint ? Math.max(point.time - lastPoint.time, 8) : 8;
        const speed = Math.hypot(moveX, moveY) / elapsed;
        const intensity = Math.min(3, Math.floor(speed * 2));
        lastPoint = point;
        if (index === previousTile && intensity === previousIntensity) return;
        previousTile = index;
        previousIntensity = intensity;
        const dx = moveX / box.width * columns;
        const dy = moveY / box.height * rows.length;
        const travel = Math.hypot(dx, dy);
        tiles.forEach((tile, position) => {
          const x = position % columns - index % columns;
          const y = Math.floor(position / columns) - Math.floor(index / columns);
          const direction = travel ? (x * dx + y * dy) / travel : 0;
          const offset = Math.max(0, distance(index, position) - Math.max(0, direction) * intensity * .17);
          const strength = Math.min(1, Math.max(0, .68 + intensity * .12 - .30 * offset));
          if (!strength && !tile.style.getPropertyValue("--tile-wave")) return;
          if (!strength) {
            tile.style.removeProperty("--tile-response-delay");
            tile.style.removeProperty("--tile-wave");
            tile.style.removeProperty("--tile-drift");
            return;
          }
          const delay = position === index ? 0 : Math.max(22, 49 * distance(index, position) - 9 * direction * intensity);
          tile.style.setProperty("--tile-response-delay", delay + "ms");
          tile.style.setProperty("--tile-wave", String(strength));
          tile.style.setProperty("--tile-drift", String(travel ? 8 * strength * dx / travel * (intensity / 3) : 0) + "px");
        });
      });
    }

    function burst(event: MouseEvent) {
      if (!active || !(event.target instanceof Element) ||
        event.target.closest("a, button, summary, input, select, textarea, h1, p")) return;
      const index = indexAt(event.clientX, event.clientY, element.getBoundingClientRect());
      if (index < 0) return;
      for (const animation of animations) animation.cancel();
      animations.clear();
      tiles.forEach((tile, position) => {
        const offset = distance(index, position);
        if (offset > 3) return;
        const animation = tile.animate(
          [{}, { backgroundColor: "var(--pattern-wave, var(--brand-signal))", transform: "scale(.89)", offset: .24 }, {}],
          { duration: 540, delay: offset * 66, easing: "ease-out" },
        );
        animations.add(animation);
        animation.onfinish = () => animations.delete(animation);
      });
    }

    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      sync();
    });
    observer.observe(element);
    surface.addEventListener("pointermove", move);
    surface.addEventListener("pointerleave", clearHover);
    surface.addEventListener("click", burst);
    reduced.addEventListener("change", sync);
    window.addEventListener(motionChange, sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      inView = false;
      sync();
      observer.disconnect();
      surface.removeEventListener("pointermove", move);
      surface.removeEventListener("pointerleave", clearHover);
      surface.removeEventListener("click", burst);
      reduced.removeEventListener("change", sync);
      window.removeEventListener(motionChange, sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [interactive, rows]);

  return (
    <div
      ref={grid}
      className={("modular-pattern " + className).trim()}
      aria-hidden="true"
      style={{ "--pattern-columns": rows[0].length, "--pattern-rows": rows.length } as CSSProperties}
    >
      {rows.flatMap((row, y) => Array.from(row, (char, x) => {
        const tile: Tile = char === "#" || char === "@" ? "fill" : char === "+" ? "signal" : "base";
        return (
          <span
            data-tile={tile}
            data-depth={char === "@" ? "" : undefined}
            data-assembly={char === "x" || char === "+" ? "" : undefined}
            data-column={x}
            data-row={y}
            key={x + ":" + y}
            style={{ "--tile-order": x + y } as CSSProperties}
          />
        );
      }))}
    </div>
  );
}
