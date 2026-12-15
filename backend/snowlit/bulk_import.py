"""`snowlit import`: put many papers into the library at once, from what another reader exported.

Takes PDF files, folders and ZIP files (such as a library export with one PDF per paper), `.bib` files, and
`.txt` lists with one paper per line: an arXiv id or URL, a DOI, a PDF URL, or just the title (titles are looked
up like `.bib` entries, and arXiv PDFs are fetched for the ones found).
Every PDF goes through the normal upload import (identifiers read from the PDF, the bibliography looked up
by the resolver), so records still come only from dblp, Crossref and arXiv. Folders inside a ZIP or a folder
become Snowlit folders under the chosen one. A `.bib` goes through the `.bib` import after the PDFs, so its
entries match the papers just added and their citation keys are kept.

Like `snowlit mcp`, it is a thin client of the running Snowlit server, which owns the library and its locks.
Papers already in the library are recognised by the server (DOI, arXiv id, title), so running it again after
an interruption only adds what is missing. Nothing is extracted to disk: ZIP members are read in memory.
"""
from __future__ import annotations

import json
import re
import os
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

import httpx

from . import config, i18n
from .bib.resolver import find_arxiv_id, find_doi
from .i18n import t as tr

MAX_PDF_BYTES = 200 * 1024 * 1024  # the same order as an upload; a bigger member is skipped, not read
MAX_BIB_BYTES = 20 * 1024 * 1024


@dataclass
class Item:
    """One PDF or .bib found in the inputs. `folders` is its folder path inside the input (outermost first)."""
    kind: str               # "pdf" | "bib" | "list"
    name: str               # what the user sees: the file name, or zip name + member
    folders: tuple[str, ...]
    size: int
    read: Callable[[], bytes]


@dataclass
class Report:
    added: list[dict] = field(default_factory=list)
    duplicate: list[dict] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    bib: list[dict] = field(default_factory=list)
    titles: int = 0         # lines of a list that were only a title (looked up through the .bib import)
    unmatched: list[str] = field(default_factory=list)  # titles with no sure record: not added, listed for the user


def _hidden(parts: Iterable[str]) -> bool:
    """Files a ZIP or a copy picks up that are not the user's papers: macOS resource forks and dot files."""
    return any(p == "__MACOSX" or p.startswith(".") for p in parts)


def _kind(name: str) -> str | None:
    s = name.lower()
    return "pdf" if s.endswith(".pdf") else "bib" if s.endswith(".bib") else None


def _from_zip(path: Path) -> list[Item]:
    items: list[Item] = []
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        names = [PurePosixPath(i.filename.replace("\\", "/")) for i in infos]
        kept = [(i, n) for i, n in zip(infos, names) if not _hidden(n.parts)]
        infos, names = [i for i, _ in kept], [n for _, n in kept]
        # one folder holding everything (an export named after the library) is not a folder of the user's
        tops = {n.parts[0] for n in names if len(n.parts) > 1}
        strip = 1 if len(tops) == 1 and all(len(n.parts) > 1 for n in names) else 0
        for info, name in zip(infos, names):
            kind = _kind(name.name)
            if not kind or _hidden(name.parts) or ".." in name.parts:
                continue
            folders = tuple(name.parts[strip:-1])

            def read(info=info) -> bytes:
                with zipfile.ZipFile(path) as zz:
                    return zz.read(info)
            items.append(Item(kind, f"{path.name}/{name.as_posix()}", folders, info.file_size, read))
    return items


def _from_dir(path: Path) -> list[Item]:
    items: list[Item] = []
    for f in sorted(path.rglob("*")):
        rel = f.relative_to(path)
        if not f.is_file() or _hidden(rel.parts):
            continue
        kind = _kind(f.name)
        if kind:
            items.append(Item(kind, rel.as_posix(), tuple(rel.parts[:-1]), f.stat().st_size, f.read_bytes))
        elif f.suffix.lower() == ".zip":
            items += [Item(i.kind, f"{rel.as_posix()}/{i.name.split('/', 1)[1]}", tuple(rel.parts[:-1]) + i.folders,
                           i.size, i.read) for i in _from_zip(f)]
    return items


def collect(paths: Iterable[str | Path]) -> tuple[list[Item], list[dict]]:
    """Every PDF and .bib in the inputs, in a stable order, and the inputs that could not be used."""
    items: list[Item] = []
    problems: list[dict] = []
    for raw in paths:
        p = Path(raw).expanduser()
        try:
            if p.is_dir():
                items += _from_dir(p)
            elif p.suffix.lower() == ".zip":
                items += _from_zip(p)
            elif (kind := _kind(p.name) or ("list" if p.suffix.lower() == ".txt" else None)) and p.is_file():
                # a .txt list counts only when named itself: one inside a folder or ZIP is likely a readme
                items.append(Item(kind, p.name, (), p.stat().st_size, p.read_bytes))
            else:
                problems.append({"name": str(raw), "message": tr("bulkImport.notInput")})
        except (OSError, zipfile.BadZipFile) as e:
            problems.append({"name": str(raw), "message": str(e) or type(e).__name__})
    return items, problems


class Server:
    """The running Snowlit server's HTTP API, as this command uses it."""

    def __init__(self, client: httpx.AsyncClient):
        self.c = client
        self._folders: list[dict] | None = None

    async def _check(self, r: httpx.Response) -> httpx.Response:
        if r.status_code in (401, 403):
            raise RuntimeError(tr("bulkImport.token"))
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except Exception:
                detail = r.text[:300]
            raise RuntimeError(str(detail or r.status_code))
        return r

    async def request(self, method: str, path: str, **kw) -> httpx.Response:
        try:
            r = await self.c.request(method, path, **kw)
        except httpx.ConnectError:
            raise SystemExit(tr("bulkImport.notRunning", url=str(self.c.base_url))) from None
        return await self._check(r)

    async def folder(self, name: str, parent: str | None) -> str:
        """The id of the folder `name` under `parent`, made if there is none (same name, case kept)."""
        if self._folders is None:
            self._folders = (await self.request("GET", "/api/folders")).json()
        for f in self._folders:
            if f["name"] == name and (f.get("parent") or None) == parent:
                return f["id"]
        f = (await self.request("POST", "/api/folders", json={"name": name, "parent": parent})).json()
        self._folders.append(f)
        return f["id"]

    async def upload(self, name: str, data: bytes, folder: str | None) -> dict:
        files = {"file": (Path(name).name, data, "application/pdf")}
        return (await self.request("POST", "/api/import/upload", files=files,
                                   data={"folder": folder} if folder else {})).json()

    async def ndjson(self, path: str, body: dict, on_status: Callable[[str], None]) -> dict:
        """Run a streaming endpoint; status lines go to `on_status`; the final result is returned."""
        try:
            async with self.c.stream("POST", path, json=body) as r:
                if r.status_code >= 400:
                    await r.aread()
                    await self._check(r)
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    ev = json.loads(line)
                    if ev.get("t") == "status":
                        on_status(ev.get("text", ""))
                    elif ev.get("t") == "done":
                        return ev.get("result") or {}
                    elif ev.get("t") == "error":
                        raise RuntimeError(ev.get("message") or "")
        except httpx.ConnectError:
            raise SystemExit(tr("bulkImport.notRunning", url=str(self.c.base_url))) from None
        raise RuntimeError(tr("bulkImport.noResult"))

    async def tag(self, ids: list[str], tag: str) -> None:
        for n in range(0, len(ids), 200):
            await self.request("POST", "/api/papers/batch", json={"action": "add_tag", "ids": ids[n:n + 200],
                                                                  "tag": tag})


def read_list(text: str) -> tuple[list[str], list[str]]:
    """A list's lines as import queries (arXiv id, DOI or URL, as the server's import takes them) and titles.
    Empty lines and lines starting with # are left out; a line seen twice counts once."""
    queries: list[str] = []
    titles: list[str] = []
    for line in dict.fromkeys(" ".join(x.replace("\ufeff", "").split()).lstrip("-*\u2022 ")
                              for x in text.splitlines()):
        if not line or line.startswith("#"):
            continue
        arx = find_arxiv_id(line)  # as the server's import reads one: said to be arXiv, or the bare id
        if arx and ("arxiv" in line.lower() or re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", line)):
            queries.append(f"arXiv:{arx}")
        elif find_doi(line):
            queries.append(find_doi(line))
        elif line.lower().startswith(("http://", "https://")):
            queries.append(line)
        else:
            titles.append(line)
    return queries, titles


def titles_bib(titles: list[str]) -> str:
    """Titles as a .bib the .bib import can look up (braces and backslashes taken out, so each stays one field)."""
    clean = lambda t: t.replace("\\", " ").replace("{", "").replace("}", "")
    return "".join(f"@misc{{snowlitlist{n},\n  title = {{{clean(t)}}}\n}}\n\n" for n, t in enumerate(titles, 1))


async def run_import(srv: Server, items: list[Item], *, folder: str = "", flat: bool = False, tag: str = "",
                     keep_keys: bool = True, say: Callable[[str], None] = print) -> Report:
    rep = Report()
    root = await srv.folder(folder, None) if folder else None
    pdfs = [i for i in items if i.kind == "pdf"]
    bibs = [i for i in items if i.kind == "bib"]
    queries: list[tuple[str, Item]] = []
    titles: list[str] = []
    for it in (i for i in items if i.kind == "list"):
        q, tt = read_list(it.read().decode("utf-8-sig", errors="replace"))
        queries += [(x, it) for x in q]
        titles += tt
    for n, it in enumerate(pdfs, 1):
        row = {"name": it.name}
        try:
            if it.size > MAX_PDF_BYTES:
                rep.skipped.append(row | {"message": tr("bulkImport.tooBig")})
                say(tr("bulkImport.lineSkipped", n=n, total=len(pdfs), name=it.name, reason=tr("bulkImport.tooBig")))
                continue
            data = it.read()
            if data[:4] != b"%PDF":
                rep.skipped.append(row | {"message": tr("bulkImport.notPdf")})
                say(tr("bulkImport.lineSkipped", n=n, total=len(pdfs), name=it.name, reason=tr("bulkImport.notPdf")))
                continue
            target = root
            if not flat:
                for part in it.folders:
                    target = await srv.folder(part, target)
            meta = await srv.upload(it.name, data, target)
        except SystemExit:
            raise
        except Exception as e:  # one file's failure doesn't stop the others
            rep.failed.append(row | {"message": str(e) or type(e).__name__})
            say(tr("bulkImport.lineFailed", n=n, total=len(pdfs), name=it.name, error=str(e) or type(e).__name__))
            continue
        row |= {"id": meta.get("id"), "title": meta.get("title") or it.name}
        dup = bool(meta.get("duplicate"))
        (rep.duplicate if dup else rep.added).append(row)
        say(tr("bulkImport.lineDuplicate" if dup else "bulkImport.lineAdded", n=n, total=len(pdfs),
               title=row["title"]))
    for n, (q, it) in enumerate(queries, 1):
        row = {"name": q}
        target = root
        if not flat:
            for part in it.folders:
                target = await srv.folder(part, target)
        try:
            meta = (await srv.request("POST", "/api/import", json={"query": q, "folder": target})).json()
        except SystemExit:
            raise
        except Exception as e:
            rep.failed.append(row | {"message": str(e) or type(e).__name__})
            say(tr("bulkImport.lineFailed", n=n, total=len(queries), name=q, error=str(e) or type(e).__name__))
            continue
        row |= {"id": meta.get("id"), "title": meta.get("title") or q}
        dup = bool(meta.get("duplicate"))
        (rep.duplicate if dup else rep.added).append(row)
        say(tr("bulkImport.lineDuplicate" if dup else "bulkImport.lineAdded", n=n, total=len(queries),
               title=row["title"]))
    if titles:
        rep.titles = len(titles)
        bibs = bibs + [Item("titles", tr("bulkImport.titlesName", count=len(titles)), (), 0,
                            lambda: titles_bib(titles).encode())]
    ids = [r["id"] for r in rep.added + rep.duplicate if r.get("id")]
    if tag and ids:
        await srv.tag(ids, tag)
    for it in bibs:
        if it.size > MAX_BIB_BYTES:
            rep.bib.append({"name": it.name, "message": tr("bulkImport.tooBig")})
            continue
        try:
            text = it.read().decode("utf-8-sig", errors="replace")
            say(tr("bulkImport.bibStart", name=it.name))
            plan = await srv.ndjson("/api/bib/import/preview", {"text": text, "name": Path(it.name).name},
                                    lambda s: say("  " + s))
            listed = it.kind == "titles"
            choices = {}
            if listed:
                # a bare title is added only when a record matched it surely: a near miss or a line that was not
                # a title (copied from a page) would otherwise become a paper of its own. Those are listed instead.
                for row in plan.get("rows") or []:
                    if row.get("kind") == "new" and row.get("action") != "add":
                        choices[str(row["i"])] = {"action": "skip"}
                        rep.unmatched.append(row.get("title") or row.get("key") or "")
            # made-up keys are not kept; arXiv PDFs are fetched for the papers a title found
            res = await srv.ndjson("/api/bib/import/apply", {"id": plan["id"], "choices": choices,
                                                             "keep_keys": keep_keys and not listed,
                                                             "folder": root, "fetch_pdfs": listed}, lambda s: None)
            if listed and tag:
                ids = [x["id"] for k in ("added", "filed") for x in res.get(k) or [] if x.get("id")]
                if ids:
                    await srv.tag(ids, tag)
        except SystemExit:
            raise
        except Exception as e:
            rep.bib.append({"name": it.name, "message": str(e) or type(e).__name__})
            say(tr("bulkImport.bibFailed", name=it.name, error=str(e) or type(e).__name__))
            continue
        counts = {k: len(res.get(k) or []) for k in ("added", "pasted", "filed", "renamed", "skipped", "failed")}
        rep.bib.append({"name": it.name} | counts)
        say(tr("bulkImport.bibDone", name=it.name, **counts))
    if rep.unmatched:
        say(tr("bulkImport.unmatched", count=len(rep.unmatched)))
        for t in rep.unmatched:
            say("  - " + t)
    return rep


def _language() -> None:
    lang = (config.load().get("ui_language") or "auto").lower()
    if lang not in i18n.LANGUAGES:
        lang = i18n.pick(os.environ.get("LC_ALL") or os.environ.get("LANG") or "") or "ko"
    i18n.set_language(lang)


def main(argv: list[str] | None = None) -> int:
    import argparse
    import asyncio
    _language()
    ap = argparse.ArgumentParser(prog="snowlit import", description=tr("bulkImport.help"))
    ap.add_argument("paths", nargs="+", help=tr("bulkImport.helpPaths"))
    ap.add_argument("--folder", default="", help=tr("bulkImport.helpFolder"))
    ap.add_argument("--flat", action="store_true", help=tr("bulkImport.helpFlat"))
    ap.add_argument("--tag", default="", help=tr("bulkImport.helpTag"))
    ap.add_argument("--new-keys", action="store_true", help=tr("bulkImport.helpNewKeys"))
    ap.add_argument("--dry-run", action="store_true", help=tr("bulkImport.helpDryRun"))
    ap.add_argument("--url", help=tr("bulkImport.helpUrl"))
    ap.add_argument("--token", help=tr("bulkImport.helpToken"))
    a = ap.parse_args(argv)
    items, problems = collect(a.paths)
    for p in problems:
        print(tr("bulkImport.badInput", name=p["name"], error=p["message"]), file=sys.stderr)
    pdfs = sum(1 for i in items if i.kind == "pdf")
    bibs = sum(1 for i in items if i.kind == "bib")
    print(tr("bulkImport.found", pdfs=pdfs, bibs=bibs, lists=sum(i.kind == "list" for i in items)))
    if a.dry_run:
        for i in items:
            where = "/".join(((a.folder,) if a.folder else ()) + (() if a.flat else i.folders)) or "-"
            print(f"  {i.kind}  {where}  {i.name}")
        return 0
    if not items:
        return 1
    url, token = config.server_address(a.url, a.token)
    headers = {"x-snowlit-lang": i18n.current()} | ({"x-snowlit-token": token} if token else {})
    import logging
    logging.getLogger("httpx").setLevel(logging.WARNING)

    async def go() -> Report:
        async with httpx.AsyncClient(base_url=url, headers=headers,
                                     timeout=httpx.Timeout(600, connect=5)) as c:
            return await run_import(Server(c), items, folder=a.folder.strip(), flat=a.flat, tag=a.tag.strip(),
                                    keep_keys=not a.new_keys)
    rep = asyncio.run(go())
    print(tr("bulkImport.summary", added=len(rep.added), duplicate=len(rep.duplicate), failed=len(rep.failed),
             skipped=len(rep.skipped)))
    for r in rep.failed + rep.skipped:
        print(f"  - {r['name']}: {r['message']}")
    return 1 if rep.failed else 0
