"use client";
import { useRef, useState } from "react";
import { Scan, X } from "lucide-react";
import { photoSources } from "@/lib/photography";
import { motionPaused } from "@/lib/textile-motion";

const source = "/products/material-origin.webp";
export function MaterialViewer() {
  const dialog = useRef<HTMLDialogElement>(null),
    frame = useRef<HTMLDivElement>(null),
    trigger = useRef<HTMLButtonElement>(null);
  const [loaded, load] = useState(false);
  return (
    <figure className="cover-photo">
      <div
        className="cover-frame"
        ref={frame}
        onPointerMove={(e) => {
          if (
            e.pointerType === "touch" ||
            motionPaused() ||
            matchMedia("(prefers-reduced-motion: reduce)").matches
          )
            return;
          const el = e.currentTarget,
            r = el.getBoundingClientRect(),
            image = el.querySelector("img")!.getBoundingClientRect();
          const scale = Math.max(image.width / 2121, image.height / 1414),
            w = 2121 * scale,
            h = 1414 * scale;
          const x = e.clientX - r.left,
            y = e.clientY - r.top;
          el.style.setProperty("--lens-x", x + "px");
          el.style.setProperty("--lens-y", y + "px");
          el.style.setProperty("--detail-width", w * 1.85 + "px");
          el.style.setProperty(
            "--detail-x",
            x - (e.clientX - image.left + (w - image.width) / 2) * 1.85 + "px",
          );
          el.style.setProperty(
            "--detail-y",
            y - (e.clientY - image.top + (h - image.height) / 2) * 1.85 + "px",
          );
        }}
      >
        <img
          src={source}
          {...photoSources(source, "(max-width:680px) 105vw, max(39vw, 90vh)")}
          alt="Dark brown linen gathered into folds"
          fetchPriority="high"
        />
        <div className="material-lens" aria-hidden="true" />
        <span className="lens-label">Material / detail</span>
      </div>
      <figcaption>
        Fig. 01 — Material origin
        <button
          type="button"
          ref={trigger}
          aria-label="Expand material photograph"
          onClick={() => {
            load(true);
            dialog.current?.showModal();
          }}
        >
          <Scan size={18} />
        </button>
      </figcaption>
      <dialog
        ref={dialog}
        aria-label="Material origin photograph"
        onClose={() => trigger.current?.focus()}
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current.close();
        }}
      >
        <button
          type="button"
          autoFocus
          aria-label="Close photograph"
          onClick={() => dialog.current?.close()}
        >
          <X />
        </button>
        {loaded && (
          <img
            src={source}
            width={2121}
            height={1414}
            alt="Full photograph of the folded brown linen"
          />
        )}
      </dialog>
    </figure>
  );
}
