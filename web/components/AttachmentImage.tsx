"use client";

import { useEffect, useState } from "react";

export function AttachmentImage({ src, alt, className, preview = false }: {
  src: string;
  alt: string;
  className?: string;
  preview?: boolean;
}) {
  const [objectUrl, setObjectUrl] = useState<string>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!preview) return;
    const controller = new AbortController();
    let nextUrl: string | undefined;
    setObjectUrl(undefined);
    setFailed(false);
    fetch(src, { credentials: "include", cache: "no-store", signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("The preview image could not be loaded.");
        return response.blob();
      })
      .then(blob => {
        nextUrl = URL.createObjectURL(blob);
        setObjectUrl(nextUrl);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => {
      controller.abort();
      if (nextUrl) URL.revokeObjectURL(nextUrl);
    };
  }, [preview, src]);

  if (preview && failed) {
    return <div className="flex aspect-[1.5] items-center justify-center rounded-lg border border-dashed bg-background p-5 text-sm text-muted-foreground">Preview image unavailable.</div>;
  }
  return <img src={preview ? objectUrl : src} alt={alt} className={className} loading="lazy" />;
}
