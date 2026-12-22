"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { motionChange, motionPaused } from "@/lib/textile-motion";

export function ViewportReveal({ className, children }: { className: string; children: ReactNode }) {
  const target = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = target.current;
    if (!element) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const stop = () => {
      if (motionPaused() || reduced.matches) delete element.dataset.revealed;
    };
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      if (!motionPaused() && !reduced.matches) element.dataset.revealed = "true";
      observer.disconnect();
    }, { threshold: .16 });
    observer.observe(element);
    window.addEventListener(motionChange, stop);
    reduced.addEventListener("change", stop);
    return () => {
      observer.disconnect();
      window.removeEventListener(motionChange, stop);
      reduced.removeEventListener("change", stop);
    };
  }, []);

  return <div className={className} ref={target}>{children}</div>;
}
