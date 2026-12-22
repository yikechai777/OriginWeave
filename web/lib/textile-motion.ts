// Stop the clock between visible intervals so a resumed fabric never jumps.
export const breathPeriod = 12000;
export const motionChange = "originweave-motion-change";
export function motionPaused() {
  return document.documentElement.dataset.motion === "paused";
}
export function ambientLoop(el: Element, draw: (step: number) => void) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const coarse = matchMedia("(pointer: coarse)");
  let visible = false,
    frame = 0,
    last = 0;
  function tick(now: number) {
    const delta = last ? now - last : 40;
    if (!last || delta >= (coarse.matches ? 74 : 32)) {
      last = now;
      draw(Math.min(delta, 80));
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    last = 0;
    if (visible && !document.hidden && !reduced.matches && !motionPaused())
      frame = requestAnimationFrame(tick);
  }
  const io = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  io.observe(el);
  document.addEventListener("visibilitychange", sync);
  reduced.addEventListener("change", sync);
  window.addEventListener(motionChange, sync);
  return () => {
    io.disconnect();
    cancelAnimationFrame(frame);
    document.removeEventListener("visibilitychange", sync);
    reduced.removeEventListener("change", sync);
    window.removeEventListener(motionChange, sync);
  };
}
