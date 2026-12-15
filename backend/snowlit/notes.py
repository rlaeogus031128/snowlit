"""The reader's own annotations on a paper, gathered in one place: its tags, its Markdown notes (notes.md) and the
highlights and comments the reader made (annotations.json: a comment is an item of kind "note"). AI output (summaries, AI highlights,
explanations, translation notes) is not part of this: it lives under ai/ and is read through the AI endpoints.

Used by the notes export (one Markdown file per paper) and by the annotation endpoints that `snowlit mcp` reads.
"""
from __future__ import annotations

from .i18n import t as tr
from .storage import Library


def marks(L: Library, pid: str) -> tuple[list[dict], list[dict]]:
    """The reader's highlights and comments, each in reading order (page, then place on it when known, then when
    made), without AI ones. A highlight made by an older version may carry a note of its own."""
    items = (L.read_blob(pid, "annotations", {"items": []}) or {}).get("items") or []
    out = []
    for i, h in enumerate(items):
        if not isinstance(h, dict) or not (h.get("text") or "").strip():
            continue
        out.append({"id": h.get("id", ""), "page": h.get("page") if isinstance(h.get("page"), int) else None,
                    "color": h.get("color") or "yellow", "text": h["text"].strip(), "note": (h.get("note") or "").strip(),
                    "at": h.get("at"), "_i": i, "_c": h.get("kind") == "note",
                    "_p": h["pos"] if isinstance(h.get("pos"), int) else None})
    out.sort(key=lambda h: (h["page"] is None, h["page"] or 0, h["_p"] is None, h["_p"] or 0, h["_i"]))
    hl, comments = [], []
    for h in out:
        del h["_i"], h["_p"]
        if h.pop("_c"):
            del h["color"]
            if h["note"]:
                comments.append(h)
        else:
            hl.append(h)
    return hl, comments


def of_paper(L: Library, pid: str) -> dict:
    """Everything the reader added to one paper (raises KeyError for an unknown paper)."""
    meta = L.get(pid)
    note = L.read_note(pid)
    hl, comments = marks(L, pid)
    return {"id": pid, "title": meta.get("title", ""), "bib_key": (meta.get("bib") or {}).get("key", ""),
            "tags": meta.get("tags", []), "note": note["text"], "note_updated_at": note["updated_at"],
            "highlights": hl, "comments": comments}


def markdown(a: dict) -> str:
    """One paper's tags, notes, highlights and comments as a Markdown file (headings in the request's language)."""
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
    if a["comments"]:
        out += ["", "## " + tr("notes.exportComments"), ""]
    for c in a["comments"]:
        where = tr("notes.exportPage", page=c["page"]) + " · " if c["page"] else ""
        out.append(f"- {where}“{' '.join(c['text'].split())}”")
        out += [f"  - {line}" if i == 0 else f"    {line}" for i, line in enumerate(c["note"].splitlines())]
    return "\n".join(out).rstrip() + "\n"
