"use client";

import { useEffect, useState } from "react";
import { Pause, Play } from "lucide-react";
import { useSiteLocale } from "@/components/SiteLanguage";
import { motionChange, motionPaused } from "@/lib/textile-motion";
import type { Lang } from "@/lib/api";

const preferenceKey = "originweave-motion";

export function EditionMotion({ lang }: { lang?: Lang } = {}) {
  const locale = useSiteLocale();
  const zh = (lang ?? locale) === "zh";
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    try {
      if (sessionStorage.getItem(preferenceKey) === "paused") {
        document.documentElement.dataset.motion = "paused";
      }
    } catch {}
    setPaused(motionPaused());
    window.dispatchEvent(new Event(motionChange));

    const preference = matchMedia("(prefers-reduced-motion: reduce)");
    const syncPreference = () => setReduced(preference.matches);
    syncPreference();
    preference.addEventListener("change", syncPreference);

    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add("in-view");
        observer.unobserve(entry.target);
      }
    }, { threshold: .12 });
    document.querySelectorAll(".home .pixel-reveal, .home-start").forEach((element) => observer.observe(element));
    return () => {
      observer.disconnect();
      preference.removeEventListener("change", syncPreference);
    };
  }, []);

  function toggle() {
    const next = !motionPaused();
    document.documentElement.dataset.motion = next ? "paused" : "playing";
    try {
      sessionStorage.setItem(preferenceKey, next ? "paused" : "playing");
    } catch {}
    setPaused(next);
    window.dispatchEvent(new Event(motionChange));
  }

  return (
    <button
      type="button"
      className="motion-control"
      aria-label={zh ? "暂停动态效果" : "Pause motion"}
      aria-pressed={paused || reduced}
      disabled={reduced}
      onClick={toggle}
    >
      {paused || reduced ? <Play size={14} aria-hidden /> : <Pause size={14} aria-hidden />}
      {reduced ? (zh ? "已减少动态效果" : "Reduced motion")
        : paused ? (zh ? "恢复动效" : "Resume motion") : (zh ? "暂停动效" : "Pause motion")}
    </button>
  );
}
