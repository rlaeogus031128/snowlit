import { useEffect, useRef } from "react";
import { MessageSquareText, Trash2, X } from "lucide-react";
import type { Highlight } from "./api";
import { t } from "./i18n";
import { colorOfKey, HL_COLORS, isComment } from "./marks";

/** The five highlight colours with their keys. `on`: the colour in use. */
export function Swatches({ on, onPick }: { on?: string; onPick: (color: string) => void }) {
  return <span className="swatches">{HL_COLORS.map((c, i) => (
    <button key={c} type="button" className={"swatch sw-" + c + (on === c ? " on" : "")} aria-pressed={on === undefined ? undefined : on === c}
      title={t("reader.highlightWith", { n: i + 1 })} aria-label={t("reader.highlightWith", { n: i + 1 })}
      onClick={() => onPick(c)}>{i + 1}</button>))}</span>;
}

/** What a click on marked text opens: the highlights and comments on those words, to recolour, write or delete.
 * Keys: 1-5 recolour, C comments, R (or Delete) removes the highlight, never a written comment, Esc closes. */
export default function MarkCard({ items, at, onColor, onNote, onComment, onDelete, onClose }: {
  items: Highlight[]; at: DOMRect; onColor: (h: Highlight, color: string) => void; onNote: (h: Highlight, text: string) => void;
  onComment: (h: Highlight) => void; onDelete: (h: Highlight) => void; onClose: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const fills = items.filter((h) => !isComment(h)), comments = items.filter(isComment);
  const mine = fills.filter((h) => h.mine), last = fills[fills.length - 1];
  const key = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
    const el = e.target as HTMLElement;
    if (e.metaKey || e.ctrlKey || e.altKey || el?.closest?.("input, textarea, select, [contenteditable]")) return;
    const color = colorOfKey(e);
    if (color && mine.length) { e.preventDefault(); onColor(mine[mine.length - 1], color); }
    else if (e.code === "KeyC" && !comments.length && last) { e.preventDefault(); onComment(last); }
    else if ((e.code === "KeyR" || e.key === "Delete" || e.key === "Backspace") && last && !e.repeat) { e.preventDefault(); onDelete(last); }
  };
  const now = useRef({ key, onClose });
  now.current = { key, onClose };
  useEffect(() => {
    const k = (e: KeyboardEvent) => now.current.key(e);
    const down = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) now.current.onClose(); };
    addEventListener("keydown", k); addEventListener("pointerdown", down, true);
    return () => { removeEventListener("keydown", k); removeEventListener("pointerdown", down, true); };
  }, []);
  const height = 20 + fills.length * 38 + comments.length * 130;  // roughly: above the words when there is no room below
  const top = at.bottom + 8 + height > innerHeight ? Math.max(8, at.top - height - 8) : at.bottom + 8;
  const close = <button type="button" className="icon" title={t("common.close")} aria-label={t("common.close")} onClick={onClose}><X size={16} /></button>;
  return (
    <div ref={box} className="mark-card" role="dialog" aria-label={t("reader.markActions")}
      style={{ left: Math.max(8, Math.min(innerWidth - 308, at.left)), top }}>
      {fills.map((h, i) => <div key={h.id} className="row between">
        {h.mine ? <Swatches on={h.color || "yellow"} onPick={(c) => onColor(h, c)} /> : <span className="muted">{t("reader.aiHighlights")}</span>}
        <span className="acts">
          {!comments.length && h === last && <button type="button" className="icon" title={t("reader.comment") + " (C)"} aria-label={t("reader.comment")}
            onClick={() => onComment(h)}><MessageSquareText size={16} /></button>}
          <button type="button" className="icon" title={t("reader.highlightDelete") + " (R)"} aria-label={t("reader.highlightDelete")}
            onClick={() => onDelete(h)}><Trash2 size={16} /></button>
          {i === 0 && close}
        </span></div>)}
      {comments.map((h, i) => <div key={h.id}>
        <textarea autoFocus={i === 0 && !h.note /* a new one: otherwise the keys act on the marks */} rows={3} value={h.note || ""} placeholder={t("reader.commentPlaceholder")} aria-label={t("reader.comment")}
          onChange={(e) => onNote(h, e.target.value)} />
        <div className="row between"><span className="hint">{t("reader.commentSaved")}</span><span className="acts">
          <button type="button" className="icon" title={t("reader.commentDelete")} aria-label={t("reader.commentDelete")}
            onClick={() => onDelete(h)}><Trash2 size={16} /></button>
          {!fills.length && i === 0 && close}
        </span></div></div>)}
    </div>
  );
}
