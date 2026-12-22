"use client";

import { useSiteCopy } from "@/components/SiteLanguage";
import { useEffect, useRef, useState } from "react";
import { photoSources } from "@/lib/photography";

export function CatalogPhoto({ src, name, sizes = "(max-width:680px) 90vw, 34vw" }: { src: string; name: string; sizes?: string }) {
  const ui = useSiteCopy();
  const [failed, setFailed] = useState(false);
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    // The native error event can fire before React hydrates server-rendered images.
    if (image.current?.complete && image.current.naturalWidth === 0) setFailed(true);
  }, []);
  return failed ? (
    <span role="status" className="technical p-3">{ui("Photo temporarily unavailable")} · {name}</span>
  ) : (
    <img ref={image} src={src} {...photoSources(src, sizes)}
      alt={name} loading="lazy" onError={() => setFailed(true)} />
  );
}
