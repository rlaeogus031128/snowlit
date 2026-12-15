"""The reader's own annotations on a paper, gathered in one place: its tags, its Markdown notes (notes.md) and the
highlights the reader made (annotations.json, with a note on each). AI output (summaries, AI highlights,
explanations, translation notes) is not part of this: it lives under ai/ and is read through the AI endpoints.

Used by the notes export (one Markdown file per paper) and by the annotation endpoints that `snowlit mcp` reads.
"""
from __future__ import annotations

from .i18n import t as tr
from .storage import Library


def highlights(L: Library, pid: str) -> list[dict]:
    """The reader's highlights in reading order (page, then where they were made), without AI ones."""
    items = (L.read_blob(pid, "annotations", {"items": []}) or {}).get("items") or []
    out = []
    for i, h in enumerate(items):
        if not isinstance(h, dict) or not (h.get("text") or "").strip():
            continue
        out.append({"id": h.get("id", ""), "page": h.get("page") if isinstance(h.get("page"), int) else None,
                    "color": h.get("color") or "yellow", "text": h["text"].strip(), "note": (h.get("note") or "").strip(),
                    "at": h.get("at"), "_i": i})
    out.sort(key=lambda h: (h["page"] is None, h["page"] or 0, h["_i"]))
    for h in out:
        del h["_i"]
    return out


def of_paper(L: Library, pid: str) -> dict:
    """Everything the reader added to one paper (raises KeyError for an unknown paper)."""
    meta = L.get(pid)
    note = L.read_note(pid)
    return {"id": pid, "title": meta.get("title", ""), "bib_key": (meta.get("bib") or {}).get("key", ""),
            "tags": meta.get("tags", []), "note": note["text"], "note_updated_at": note["updated_at"],
            "highlights": highlights(L, pid)}


def markdown(a: dict) -> str:
    """One paper's tags, notes and highlights as a Markdown file (headings in the request's language)."""
    none = "_" + tr("notes.exportNone") + "_"
    out = ["# " + (a["title"] or tr("notes.untitled")), ""]
    if a.get("bib_key"):
        out += [f"`{a['bib_key']}`", ""]
    if a.get("tags"):
        out += [tr("notes.exportTags", tags=", ".join(f"#{x}" for x in a["tags"])), ""]
    out += ["## " + tr("notes.exportNotes"), "", a["note"].strip() or none, ""]
    out += ["## " + tr("notes.exportHighlights"), ""]
    if not a["highlights"]:
        out += [none, ""]
    for h in a["highlights"]:
        where = tr("notes.exportPage", page=h["page"]) if h["page"] else ""
        quote = " ".join(h["text"].split())
        out.append(f"- {where + ' · ' if where else ''}({h['color']}) “{quote}”")
        if h["note"]:
            out += [f"  - {line}" if i == 0 else f"    {line}" for i, line in enumerate(h["note"].splitlines())]
    return "\n".join(out).rstrip() + "\n"
