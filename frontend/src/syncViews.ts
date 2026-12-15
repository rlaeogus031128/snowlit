import type { PdfHandle } from "./PdfView";

/** Keeps two PDF views at the same place. One leads (the one last scrolled, clicked or sent somewhere) and the
 * other follows it, also when the follower's own layout changes: a page drawn at its real height, a new zoom, its
 * file loaded again. The follower never moves the leader, so the two can't push each other around. */
export function syncViews(a: PdfHandle, b: PdfHandle) {
  let lead = a;
  const align = () => {
    const p = lead.place();  // none while its file is loading
    if (p) (lead === a ? b : a).follow(p);
  };
  const ro = new ResizeObserver(align);
  const undo = [a, b].map((v) => {
    const el = v.box()!, take = () => { lead = v; };
    const takes = ["wheel", "pointerdown", "touchstart"];
    takes.forEach((e) => el.addEventListener(e, take, { passive: true, capture: true }));
    el.addEventListener("scroll", align, { passive: true });
    ro.observe(el);
    if (el.firstElementChild) ro.observe(el.firstElementChild);
    return () => { takes.forEach((e) => el.removeEventListener(e, take, { capture: true })); el.removeEventListener("scroll", align); };
  });
  return { lead: (v: PdfHandle) => { lead = v; }, stop: () => { ro.disconnect(); undo.forEach((f) => f()); } };
}
