"""The reader's own tags, notes (notes.md) and highlights: storage, the HTTP API and the Markdown export."""
import pytest
from fastapi.testclient import TestClient

from snowlit.storage import Library, clean_tags
from tests.test_core import make_pdf


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SNOWLIT_CONFIG", str(tmp_path / "cfg.json"))
    monkeypatch.setenv("SNOWLIT_LIBRARY", str(tmp_path / "lib"))
    from snowlit import server
    server._state.clear()
    c = TestClient(server.app, base_url="http://localhost", headers={"x-snowlit-lang": "en"})
    return c, server


def test_clean_tags_trims_folds_and_dedupes():
    assert clean_tags(["  medical  imaging ", "ViT", "vit", "", "  ", "x" * 80]) == ["medical imaging", "ViT", "x" * 60]
    assert len(clean_tags([f"t{i}" for i in range(80)])) == 50
    with pytest.raises(ValueError):
        clean_tags("vit")
    with pytest.raises(ValueError):
        clean_tags([1])


def test_note_is_a_plain_file_and_survives_a_new_pdf(tmp_path):
    L = Library(tmp_path)
    p = L.create_paper({"title": "Segment Anything"}, make_pdf())
    pid = p["id"]
    assert L.read_note(pid) == {"text": "", "updated_at": 0}
    saved = L.write_note(pid, "# Idea\r\nTry it on polyps.")
    assert saved["text"] == "# Idea\nTry it on polyps." and saved["updated_at"] > 0
    assert (L.pdir(pid) / "notes.md").read_text(encoding="utf-8") == "# Idea\nTry it on polyps."
    L.attach_pdf(pid, make_pdf())  # derived files are dropped with a new PDF; the reader's notes are not
    assert L.read_note(pid)["text"] == "# Idea\nTry it on polyps."
    L.write_note(pid, "  \n")  # blank notes leave no file behind
    assert not (L.pdir(pid) / "notes.md").exists()
    with pytest.raises(KeyError):
        L.read_note("p_000000000000")


def test_tags_are_cleaned_listed_and_filter_the_library(client):
    c, server = client
    a = server.lib().create_paper({"title": "Segment Anything"}, None)["id"]
    b = server.lib().create_paper({"title": "Attention Is All You Need"}, None)["id"]
    r = c.patch(f"/api/papers/{a}", json={"tags": [" ViT ", "segmentation", "vit"]})
    assert r.status_code == 200 and r.json()["tags"] == ["ViT", "segmentation"]
    c.patch(f"/api/papers/{b}", json={"tags": ["vit"]})
    assert c.patch(f"/api/papers/{b}", json={"tags": "vit"}).status_code == 400
    # one tag whatever the case, in the newest paper's spelling on a tie
    assert c.get("/api/tags").json() == [{"name": "vit", "count": 2}, {"name": "segmentation", "count": 1}]
    c3 = server.lib().create_paper({"title": "ViT"}, None)["id"]
    c.patch(f"/api/papers/{c3}", json={"tags": ["ViT"]})
    assert c.get("/api/tags").json()[0] == {"name": "ViT", "count": 3}  # the most used spelling
    assert [p["id"] for p in c.get("/api/papers", params={"tag": "segmentation"}).json()] == [a]
    assert {p["id"] for p in c.get("/api/papers", params={"tag": "VIT"}).json()} == {a, b, c3}
    assert c.get("/api/papers", params={"tag": "seg"}).json() == []  # a tag matches whole, not in part
    assert [p["id"] for p in c.get("/api/papers", params={"q": "segmentation"}).json()] == [a]  # search sees tags


def test_note_endpoints_and_markdown_export(client):
    c, server = client
    L = server.lib()
    pid = L.create_paper({"title": "Segment Anything"}, None)["id"]
    assert c.get(f"/api/papers/{pid}/note").json()["text"] == ""
    assert c.put(f"/api/papers/{pid}/note", json={"text": "Promptable masks.\n\n- try on polyps"}).json()["text"]
    assert c.put(f"/api/papers/{pid}/note", json={"text": 3}).status_code == 422
    assert c.get("/api/papers/p_000000000000/note").status_code == 404
    c.patch(f"/api/papers/{pid}", json={"tags": ["segmentation"]})
    c.put(f"/api/papers/{pid}/annotations", json={"items": [
        {"id": "m_2", "text": "a later one", "page": 3, "color": "green", "category": "mine", "mine": True},
        {"id": "m_1", "text": "  zero-shot\n transfer ", "page": 1, "color": "yellow", "note": "compare with\nMedSAM",
         "category": "mine", "mine": True},
        {"id": "m_3", "text": "", "page": 2}]})
    a = c.get(f"/api/papers/{pid}/reader-notes").json()
    assert a["tags"] == ["segmentation"] and a["note"].startswith("Promptable")
    # reading order; the empty one is left out
    assert [(h["id"], h["page"], h["note"]) for h in a["highlights"]] == [("m_1", 1, "compare with\nMedSAM"),
                                                                         ("m_2", 3, "")]
    md = c.get(f"/api/papers/{pid}/notes.md").text
    assert md.startswith("# Segment Anything\n") and "Tags: #segmentation" in md and "## Notes\n\nPromptable masks." in md
    assert "- p. 1 · (yellow) “zero-shot transfer”\n  - compare with\n    MedSAM\n- p. 3 · (green) “a later one”" in md
    r = c.get(f"/api/papers/{pid}/notes.md", params={"download": True})
    assert r.headers["content-disposition"] == f'attachment; filename="{pid}-notes.md"'
    ko = c.get(f"/api/papers/{pid}/notes.md", headers={"x-snowlit-lang": "ko"}).text
    assert "## 노트" in ko and "- 1쪽 · (yellow)" in ko


def test_comments_are_kept_apart_from_highlights(client):
    c, server = client
    pid = server.lib().create_paper({"title": "Segment Anything"}, None)["id"]
    c.put(f"/api/papers/{pid}/annotations", json={"items": [
        {"id": "m_1", "text": "loss", "page": 2, "pos": 900, "color": "cyan", "mine": True},
        {"id": "m_2", "text": "multiple", "page": 2, "pos": 40, "color": "green", "mine": True},
        {"id": "m_3", "text": "loss", "page": 2, "pos": 900, "kind": "note", "note": "which one?\nsee eq. 3", "mine": True},
        {"id": "m_4", "text": "never written", "page": 1, "kind": "note", "note": " ", "mine": True}]})
    a = c.get(f"/api/papers/{pid}/reader-notes").json()
    assert [h["id"] for h in a["highlights"]] == ["m_2", "m_1"]  # by place on the page
    assert [(x["id"], x["note"]) for x in a["comments"]] == [("m_3", "which one?\nsee eq. 3")]
    md = c.get(f"/api/papers/{pid}/notes.md").text
    assert "## My comments\n\n- p. 2 · “loss”\n  - which one?\n    see eq. 3" in md
    only = server.lib().create_paper({"title": "Commented"}, None)["id"]
    c.put(f"/api/papers/{only}/annotations", json={"items": [{"id": "m_5", "text": "x", "page": 1, "kind": "note", "note": "y"}]})
    assert only in {r["id"] for r in c.get("/api/reader-notes").json()}


def test_one_ai_highlight_can_be_deleted(client):
    c, server = client
    L = server.lib()
    pid = L.create_paper({"title": "Segment Anything"}, None)["id"]
    assert c.delete(f"/api/papers/{pid}/ai-highlights/h_1").status_code == 200  # none yet
    L.write_blob(pid, "ai/highlights", {"items": [{"id": "h_1", "text": "a"}, {"id": "h_2", "text": "b"}], "provider": "x"})
    c.delete(f"/api/papers/{pid}/ai-highlights/h_1")
    left = L.read_blob(pid, "ai/highlights")
    assert [h["id"] for h in left["items"]] == ["h_2"] and left["provider"] == "x"
    assert c.delete("/api/papers/p_000000000000/ai-highlights/h_1").status_code == 404


def test_library_annotations_list_only_papers_with_notes_or_highlights(client):
    c, server = client
    L = server.lib()
    plain = L.create_paper({"title": "Nothing here"}, None)["id"]
    noted = L.create_paper({"title": "Noted"}, None)["id"]
    lit = L.create_paper({"title": "Highlighted"}, None)["id"]
    L.write_note(noted, "remember this")
    c.put(f"/api/papers/{lit}/annotations", json={"items": [{"id": "m_1", "text": "key result", "page": 4}]})
    c.patch(f"/api/papers/{lit}", json={"tags": ["read"]})
    rows = c.get("/api/reader-notes").json()
    assert [r["id"] for r in rows] == [lit, noted] and plain not in {r["id"] for r in rows}
    assert [r["id"] for r in c.get("/api/reader-notes", params={"tag": "read"}).json()] == [lit]
    assert len(c.get("/api/reader-notes", params={"limit": 1}).json()) == 1


def test_batch_adds_and_removes_a_tag(client):
    c, server = client
    L = server.lib()
    a = L.create_paper({"title": "A"}, None)["id"]
    b = L.create_paper({"title": "B"}, None)["id"]
    c.patch(f"/api/papers/{a}", json={"tags": ["ViT"]})
    r = c.post("/api/papers/batch", json={"action": "add_tag", "ids": [a, b, "p_000000000000"], "tag": " vit "}).json()
    assert r["ok"] == [a, b] and r["skipped"] == ["p_000000000000"]
    assert L.get(a)["tags"] == ["ViT"] and L.get(b)["tags"] == ["vit"]  # no second spelling on a
    c.post("/api/papers/batch", json={"action": "remove_tag", "ids": [a, b], "tag": "VIT"})
    assert L.get(a)["tags"] == [] and L.get(b)["tags"] == []
    assert c.post("/api/papers/batch", json={"action": "add_tag", "ids": [a], "tag": "  "}).status_code == 400
