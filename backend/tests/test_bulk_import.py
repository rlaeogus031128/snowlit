"""`snowlit import`: many PDFs, folders, ZIPs and .bib files through the running server's HTTP API (ASGITransport)."""
import asyncio
import io
import zipfile

import httpx
import pymupdf
import pytest

from snowlit import bulk_import as B
from tests.test_core import make_pdf


def plain_pdf(title: str) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 90), title, fontsize=20)
    return doc.tobytes()


def make_zip(path, members: dict[str, bytes]):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return path


@pytest.fixture
def snowlit(tmp_path, monkeypatch):
    monkeypatch.setenv("SNOWLIT_CONFIG", str(tmp_path / "cfg.json"))
    monkeypatch.setenv("SNOWLIT_LIBRARY", str(tmp_path / "lib"))
    from snowlit import server, service
    server._state.clear()
    # every bibliographic source is down: imports still keep the papers, marked "couldn't ask"
    monkeypatch.setattr(service, "_client", lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(503, text="down"))))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://localhost")
    return B.Server(client), server


def run(coro):
    return asyncio.run(coro)


def test_collect_reads_zips_and_folders(tmp_path):
    z = make_zip(tmp_path / "export.zip", {
        "My Library/Vision/Seg/a.pdf": b"%PDF-a", "My Library/b.PDF": b"%PDF-b", "My Library/refs.bib": b"@misc{x,}",
        "__MACOSX/My Library/._a.pdf": b"junk", "My Library/.DS_Store": b"junk", "My Library/readme.txt": b"hi"})
    items, problems = B.collect([z])
    assert problems == []
    got = {(i.kind, i.folders, i.name.rsplit("/", 1)[1]) for i in items}
    # the one folder around everything is not one of the user's folders
    assert got == {("pdf", ("Vision", "Seg"), "a.pdf"), ("pdf", (), "b.PDF"), ("bib", (), "refs.bib")}
    assert next(i for i in items if i.name.endswith("a.pdf")).read() == b"%PDF-a"

    d = tmp_path / "dir"
    (d / "Physics").mkdir(parents=True)
    (d / "Physics" / "c.pdf").write_bytes(b"%PDF-c")
    make_zip(d / "Physics" / "more.zip", {"x/d.pdf": b"%PDF-d", "e.pdf": b"%PDF-e"})
    items, problems = B.collect([d, tmp_path / "missing.pdf"])
    assert {(i.folders, i.name.rsplit("/", 1)[1]) for i in items} == {
        (("Physics",), "c.pdf"), (("Physics", "x"), "d.pdf"), (("Physics",), "e.pdf")}
    assert [p["name"] for p in problems] == [str(tmp_path / "missing.pdf")]


def test_import_files_folders_tags_and_runs_again(snowlit, tmp_path):
    srv, server = snowlit
    z = make_zip(tmp_path / "export.zip", {
        "Moonlight/Vision/sam.pdf": make_pdf(), "Moonlight/other.pdf": plain_pdf("A Different Paper Title Here"),
        "Moonlight/broken.pdf": b"not a pdf"})
    items, _ = B.collect([z])
    lines = []
    rep = run(B.run_import(srv, items, folder="From Moonlight", tag="moonlight", say=lines.append))
    assert len(rep.added) == 2 and rep.duplicate == [] and rep.failed == []
    assert [s["name"] for s in rep.skipped] == ["export.zip/Moonlight/broken.pdf"]
    L = server.lib()
    folders = {f["name"]: f for f in L.folders()}
    assert set(folders) == {"From Moonlight", "Vision"} and folders["Vision"]["parent"] == folders["From Moonlight"]["id"]
    papers = {p["id"]: p for p in L.papers()}
    sam = papers[next(r["id"] for r in rep.added if r["name"].endswith("sam.pdf"))]
    other = papers[next(r["id"] for r in rep.added if r["name"].endswith("other.pdf"))]
    assert sam["folders"] == [folders["Vision"]["id"]] and other["folders"] == [folders["From Moonlight"]["id"]]
    assert sam["arxiv_id"].startswith("2304.02643") and sam["tags"] == ["moonlight"] == other["tags"]
    assert any("2/3" in x for x in lines)

    # after an interruption: the same export again adds nothing and makes no second folder
    again = run(B.run_import(srv, items, folder="From Moonlight", say=lambda s: None))
    assert again.added == [] and len(again.duplicate) == 2
    assert len(L.papers()) == 2 and len(L.folders()) == 2


def test_flat_puts_everything_in_one_folder(snowlit, tmp_path):
    srv, server = snowlit
    z = make_zip(tmp_path / "e.zip", {"a/b/sam.pdf": make_pdf(), "c.pdf": plain_pdf("Another Paper About Things")})
    rep = run(B.run_import(srv, B.collect([z])[0], folder="M", flat=True, say=lambda s: None))
    assert len(rep.added) == 2
    fid = server.lib().folders()[0]["id"]
    assert [f["name"] for f in server.lib().folders()] == ["M"]
    assert all(p["folders"] == [fid] for p in server.lib().papers())


def test_bib_after_pdfs_matches_the_imported_paper(snowlit, tmp_path):
    srv, server = snowlit
    bib = b"@article{kirillov2023sam,\n  title={Segment Anything},\n  author={Kirillov, Alexander},\n" \
          b"  year={2023},\n  eprint={2304.02643},\n  archivePrefix={arXiv}\n}\n"
    z = make_zip(tmp_path / "e.zip", {"sam.pdf": make_pdf(), "library.bib": bib})
    rep = run(B.run_import(srv, B.collect([z])[0], folder="M", say=lambda s: None))
    assert len(rep.added) == 1 and len(server.lib().papers()) == 1  # the entry is the same paper, not a new one
    assert rep.bib and "message" not in rep.bib[0] and rep.bib[0]["added"] == 0


def test_server_not_running_is_said_plainly(tmp_path):
    srv = B.Server(httpx.AsyncClient(base_url="http://127.0.0.1:9"))
    items, _ = B.collect([make_zip(tmp_path / "e.zip", {"a.pdf": make_pdf()})])
    with pytest.raises(SystemExit, match="Snowlit"):
        run(B.run_import(srv, items, say=lambda s: None))


def test_cli_dry_run_lists_without_a_server(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SNOWLIT_CONFIG", str(tmp_path / "cfg.json"))
    z = make_zip(tmp_path / "e.zip", {"top/Vision/a.pdf": b"%PDF", "top/b.pdf": b"%PDF"})
    assert B.main([str(z), "--folder", "Moonlight", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Moonlight/Vision" in out and "e.zip/top/b.pdf" in out
