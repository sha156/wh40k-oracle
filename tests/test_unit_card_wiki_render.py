import sqlite3

import pytest

from web_api import entity_card, wiki_browse
from wiki_engine import from_db
from tests.test_wiki_from_db import _mkdb


def _page(root, faction, slug, uid, kind="unit"):
    path = root / "factions" / faction / "units" / (slug + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nid: '{uid}'\ntype: {kind}\nfaction: {faction}\n---\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_card_uses_exact_page_identity(tmp_path, monkeypatch, lang):
    monkeypatch.setattr(wiki_browse, "WIKI_ROOT", tmp_path)
    _page(tmp_path, "星界军", "tech-priest-enginseer", "000001396")
    _page(tmp_path, "机械修会", "tech-priest-enginseer", "000000841")
    _page(tmp_path, "机械修会", "tech-priest-enginseer-2", "000000840")
    data = {"unit_id": "000000840", "name_en": "Tech-Priest Enginseer", "faction": "Adeptus Mechanicus"}
    card = entity_card.build_entity_card({"found": True, "datasheet": data, "lang": lang})
    assert card.wiki == "factions/机械修会/units/tech-priest-enginseer-2"
    assert entity_card._wiki_path("840") == ""
    _page(tmp_path, "机械修会", "tech-priest-enginseer-2", "000000842")
    assert entity_card._wiki_path("000000840") == ""


def test_missing_duplicate_and_redirect_pages_are_omitted(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_browse, "WIKI_ROOT", tmp_path)
    assert entity_card._wiki_path("001") == ""
    _page(tmp_path, "星界军", "one", "001")
    _page(tmp_path, "星界军", "two", "001")
    _page(tmp_path, "机械修会", "old", "002", "redirect")
    assert entity_card._wiki_path("001") == ""
    assert entity_card._wiki_path("002") == ""


def test_rule_text_keeps_boundaries_and_rich_display(tmp_path):
    raw = ('<span class="kwbu">MONSTERS</span> &amp; VEHICLES once per turn.<br><br>'
           '<b>Designer’s Note:</b> <i>Keep this.</i><ul><li>First</li><li>Second</li></ul>End.')
    expected = "MONSTERS & VEHICLES once per turn.\n\nDesigner’s Note: Keep this.\n- First\n- Second\nEnd."
    ability = entity_card._ability(None, "Nuncio Aquila", raw)
    assert ability.text == expected
    assert "".join(span.s for span in ability.rich) == expected
    assert entity_card._ability(None, "Nuncio Aquila", None, raw).text == expected
    assert from_db.rule_text("A\nB<br/>C < 4 and D > 2") == "A\nB\nC < 4 and D > 2"
    db = _mkdb(tmp_path, with_zh=False)
    conn = sqlite3.connect(db)
    try:
        conn.execute("UPDATE abilities SET text_zh=?", (raw,))
        page, _ = from_db.render_unit(conn, "1", "兽人")
    finally:
        conn.close()
    assert "once per turn.\n\n  Designer’s Note: Keep this.\n  - First\n  - Second\n  End." in page.body
    assert "<" not in page.body
