import { useId, useState } from "react";
import { X } from "lucide-react";
import { t } from "./i18n";

/** "  medical   imaging " -> "medical imaging"; the server trims and dedupes the same way. */
export const tidyTag = (s: string) => s.replace(/\s+/g, " ").trim().slice(0, 60);

/** A tag the library already has, in its spelling there (so "vit" typed next to "ViT" stays one tag). */
const spelled = (tag: string, known: string[]) => known.find((k) => k.toLowerCase() === tag.toLowerCase()) || tag;

/** A paper's tags as chips: type a tag and press Enter (or a comma) to add it, × to remove one. Tags the library
 * already uses are offered as you type. */
export default function TagEditor({ tags, known, onChange }: { tags: string[]; known: string[]; onChange: (tags: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const list = useId();
  const add = (raw: string) => {
    const tag = spelled(tidyTag(raw), known);
    setDraft("");
    if (tag && !tags.some((x) => x.toLowerCase() === tag.toLowerCase())) onChange([...tags, tag]);
  };
  return (
    <div className="tag-editor">
      {tags.map((tag) => (
        <span key={tag} className="badge tag-b">#{tag}
          <button className="icon" title={t("tags.remove", { tag })} aria-label={t("tags.remove", { tag })}
            onClick={() => onChange(tags.filter((x) => x !== tag))}><X size={12} /></button>
        </span>
      ))}
      <input value={draft} list={list} placeholder={t("tags.add")} aria-label={t("tags.add")}
        onChange={(e) => { const v = e.target.value; if (v.endsWith(",")) add(v.slice(0, -1)); else setDraft(v); }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.nativeEvent.isComposing) { e.preventDefault(); add(draft); }
          else if (e.key === "Backspace" && !draft && tags.length) onChange(tags.slice(0, -1));
        }}
        onBlur={() => draft.trim() && add(draft)} />
      <datalist id={list}>{known.filter((k) => !tags.some((x) => x.toLowerCase() === k.toLowerCase())).map((k) => <option key={k} value={k} />)}</datalist>
    </div>
  );
}
