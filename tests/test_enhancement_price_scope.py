from contextlib import closing
import sqlite3

import pytest

from db_compile.enhancements import list_for_detachment
from db_compile.mfm_source import write_ledger
from db_compile.schema import ALL_DDL
from web_api import wiki_browse
from wiki_engine.build_outputs import build_all_outputs
from wiki_engine.entity_pages import generate_all
from wiki_engine.models import WikiPage


@pytest.fixture
def priced_db(tmp_path):
    path = tmp_path / "copy.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        for statement in ALL_DDL:
            conn.execute(statement)
        conn.executescript("""
            INSERT INTO factions (id,name) VALUES ('AC','Adeptus Custodes'),('AS','Adepta Sororitas');
            INSERT INTO enhancements (id,faction_id,detachment_id,detachment_name,name,cost,description)
            VALUES ('old','AC','100','Shield Host','From the Hall of Armouries',25,'Earlier entry.'),
                   ('new','AC','200','Emperor’s Chosen','From the Hall of Armouries',15,'New entry.'),
                   ('free','AC','200','Emperor’s Chosen','Free Choice',0,'No cost.'),
                   ('fp11e-sororitas-chorus-e2','AS','300','Chorus of Condemnation',
                    'Symphonic Payload Upgrade',10,'Reviewed spelling.');
        """)
        def row(owner, name, cost):
            return dict(kind="enhancement", section="DETACHMENTS", unit=owner,
                        tier="ENHANCEMENTS", models=name, cost=cost)

        pages = {
            "adeptus-custodes": [
                row("EMPEROR'S CHOSEN", "From the Hall of Armouries (Upgrade)", 15),
                row("EMPEROR'S CHOSEN", "Free Choice", 0),
            ],
            "adepta-sororitas": [row("CHORUS OF CONDEMNATION", "Symphonic Payload", 10)],
        }
        write_ledger(conn, {
            "fetched_at": "2026-12-10T12:33:09+00:00",
            "pages": {slug: dict(rows=rows, sha256="a" * 64,
                                 url=f"https://40k-rules.warhammer-community.com/en/{slug}")
                      for slug, rows in pages.items()},
        })
    return path


def test_price_requires_own_detachment_and_preserves_stored_history(priced_db):
    assert list_for_detachment(priced_db, "100")[0]["cost"] is None
    assert [row["cost"] for row in list_for_detachment(priced_db, "200")] == [0, 15]
    assert list_for_detachment(priced_db, "300")[0]["cost"] == 10
    with closing(sqlite3.connect(priced_db)) as conn:
        assert conn.execute("SELECT cost FROM enhancements WHERE id='old'").fetchone() == (25,)


@pytest.mark.parametrize("mutation", [
    "DELETE FROM official_mfm_points",
    "UPDATE official_mfm_points SET cost=20",
    "UPDATE official_mfm_points SET section='UNITS'",
    "UPDATE official_mfm_points SET tier='YOUR UNIT COSTS'",
    "UPDATE official_mfm_points SET source_url='https://example.org'",
    "UPDATE official_mfm_points SET source_sha256='broken'",
    "UPDATE official_mfm_points SET fetched_at='2026-02-30'",
    "UPDATE official_mfm_points SET fetched_at='2026-10-01' WHERE ordinal=1",
    "UPDATE enhancements SET faction_id='AS' WHERE id='new'",
    "UPDATE enhancements SET detachment_name='Shield Host' WHERE id='new'",
    "UPDATE enhancements SET name='Different' WHERE id='new'",
    "INSERT INTO enhancements(id,faction_id,detachment_id,detachment_name,name,cost) "
    "SELECT 'duplicate',faction_id,'400',detachment_name,name,cost FROM enhancements WHERE id='new'",
    "INSERT INTO official_mfm_points SELECT faction_slug,2,kind,section,unit_name,tier,models,20,"
    "source_url,source_sha256,fetched_at FROM official_mfm_points "
    "WHERE faction_slug='adeptus-custodes' AND ordinal=0",
])
def test_missing_ambiguous_or_conflicting_evidence_withholds_price(priced_db, mutation):
    with closing(sqlite3.connect(priced_db)) as conn, conn:
        conn.execute(mutation)
    options = {row["id"]: row["cost"] for row in list_for_detachment(priced_db, "200")}
    assert options["new"] is None


def test_alias_requires_the_reviewed_target(priced_db):
    with closing(sqlite3.connect(priced_db)) as conn, conn:
        conn.execute("UPDATE enhancements SET name='Different' WHERE detachment_id='300'")
    assert list_for_detachment(priced_db, "300")[0]["cost"] is None
    assert list_for_detachment(priced_db, "200")[1]["cost"] == 15


def test_no_ledger_and_incomplete_ledger_are_different(priced_db):
    with closing(sqlite3.connect(priced_db)) as conn, conn:
        conn.execute("DROP TABLE official_mfm_points")
    assert list_for_detachment(priced_db, "100")[0]["cost"] == 25
    with closing(sqlite3.connect(priced_db)) as conn, conn:
        conn.execute("CREATE TABLE official_mfm_points (cost INTEGER)")
    assert list_for_detachment(priced_db, "100")[0]["cost"] is None


def test_generated_wiki_and_detachment_api_withhold_unverified_price(priced_db, tmp_path, monkeypatch):
    wiki = tmp_path / "wiki"
    monkeypatch.setattr(wiki_browse, "WIKI_ROOT", wiki)
    generate_all(priced_db, wiki)
    pages = {page.fm.id: page for path in wiki.glob("factions/*/enhancements/*.md")
             if (page := WikiPage.from_markdown(path.read_text(encoding="utf8")))}
    assert pages["old"].fm.cost is None
    assert "分数未知" in pages["old"].body and "25 分" not in pages["old"].body
    assert "Earlier entry." in pages["old"].body
    assert pages["free"].fm.cost == 0 and pages["new"].fm.cost == 15
    assert pages["fp11e-sororitas-chorus-e2"].fm.cost == 10
    page = next(wiki.glob("factions/*/enhancements/*-shield-host.md"))
    entry = wiki_browse._enhancement(wiki_browse._parse_doc(page), page.stem)
    assert entry.cost is None and "25 分" not in str(entry.sections)


def test_removed_upgrade_keeps_its_page_outside_current_indexes(priced_db, tmp_path, monkeypatch):
    with closing(sqlite3.connect(priced_db)) as conn, conn:
        conn.execute("UPDATE enhancements SET fp_status='removed_11e' WHERE id='new'")
    wiki = tmp_path / "wiki"
    monkeypatch.setattr(wiki_browse, "WIKI_ROOT", wiki)
    generate_all(priced_db, wiki)
    build_all_outputs(wiki)
    path = next(wiki.glob("factions/*/enhancements/*-emperor*-chosen.md"))
    historical = WikiPage.from_markdown(path.read_text(encoding="utf8"))
    assert historical.fm.current_play is False and historical.fm.cost is None
    assert "历史资料" in historical.body and "New entry." in historical.body
    owner = next(wiki.glob("factions/*/detachments/emperor*-chosen.md"))
    for index in (wiki / "index.md", owner, owner.parents[1] / "index.md"):
        assert path.stem not in index.read_text(encoding="utf8")
    assert [entry.id for entry in wiki_browse.detachment_detail("AC", owner.stem).enhancements] == ["free"]
