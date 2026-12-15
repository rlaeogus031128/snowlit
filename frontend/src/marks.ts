import type { Highlight } from "./api";

/** The reader's highlight colours, in the order of keys 1-5. The AI uses the first four for its categories. */
export const HL_COLORS = ["purple", "yellow", "green", "cyan", "red"] as const;
export const isComment = (h: Highlight) => h.kind === "note";

/** The colour a digit key stands for (by the physical key, so any input source works), top row or number pad. */
export const colorOfKey = (e: KeyboardEvent): string | undefined => {
  const m = /^(?:Digit|Numpad)([1-5])$/.exec(e.code);
  return m && !e.shiftKey ? HL_COLORS[+m[1] - 1] : undefined;
};

/** Older versions kept a note on the highlight itself: it becomes a comment of its own on the same words. */
export const splitNotes = (items: Highlight[]): Highlight[] => items.flatMap((h) => {
  if (isComment(h) || !h.note?.trim()) return [h];
  const { note, color, ...rest } = h;
  return [{ ...rest, color }, { ...rest, id: h.id + "_n", kind: "note" as const, note }];
});

export const inReadingOrder = (a: Highlight, b: Highlight) =>
  a.page - b.page || (a.pos ?? 1e9) - (b.pos ?? 1e9) || (a.at ?? 0) - (b.at ?? 0);
