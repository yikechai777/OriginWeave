"use client";

import { useEffect, useRef, useState } from "react";

export type Chapter = { id: string; label: string };

export function PassportChapters({ chapters, label }: { chapters: Chapter[]; label: string }) {
  const nav = useRef<HTMLElement>(null);
  const [active, setActive] = useState(chapters[0]?.id);

  useEffect(() => {
    const sections = chapters.map(({ id }) => document.getElementById(id)).filter(section => section !== null);
    let frame = 0;

    function track() {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const top = nav.current?.getBoundingClientRect().top ?? 0;
        const mobile = nav.current && getComputedStyle(nav.current).getPropertyValue("--chapters-inline").trim() === "1";
        const offset = mobile ? nav.current!.offsetHeight + 20 : Math.max(100, Math.min(top, 160));
        const atEnd = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
        const current = atEnd ? sections.at(-1) : sections.filter(section => section.getBoundingClientRect().top <= offset).at(-1) ?? sections[0];
        if (current) setActive(current.id);
      });
    }

    const layout = new ResizeObserver(track);
    sections.forEach(section => layout.observe(section));
    window.addEventListener("scroll", track, { passive: true });
    track();
    return () => {
      cancelAnimationFrame(frame);
      layout.disconnect();
      window.removeEventListener("scroll", track);
    };
  }, [chapters]);

  useEffect(() => {
    const bar = nav.current?.querySelector("ul");
    const link = bar?.querySelector('[aria-current="location"]');
    if (!bar || !link || bar.scrollWidth <= bar.clientWidth) return;
    const item = link.getBoundingClientRect();
    const area = bar.getBoundingClientRect();
    if (item.left < area.left || item.right > area.right) {
      bar.scrollLeft += (item.left + item.right - area.left - area.right) / 2;
    }
  }, [active]);

  return (
    <nav ref={nav} className="passport-chapters no-print" aria-label={label}>
      <p>{label}</p>
      <ul>{chapters.map(({ id, label: title }) => (
        <li key={id}><a href={`#${id}`} aria-current={active === id ? "location" : undefined} onClick={() => setActive(id)}>{title}</a></li>
      ))}</ul>
    </nav>
  );
}
