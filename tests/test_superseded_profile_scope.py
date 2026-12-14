import sqlite3
from contextlib import closing

import pytest

from agent import tools
from db_compile.coverage_notes import body_support, coverage_note
from db_compile.schema import ALL_DDL


UID = "000004134"


@pytest.fixture
def card(tmp_path):
    path = tmp_path / "card.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions (id, name) VALUES ('QT', 'Chaos Knights')")
        conn.executemany("INSERT INTO units (id, faction_id, name_en, name_zh) VALUES (?, 'QT', ?, ?)", [
            (UID, "Knight Ruinator", "毁灭者骑士"), ("other", "Other", None),
        ])
        conn.executemany("INSERT INTO weapons (id, unit_id, name_en, name_zh) VALUES (?, ?, ?, ?)", [
            (UID + "_w1", UID, "Darkflame lance", "黑炎光矛"),
            (UID + "_w2", UID, "Terrorpulse missiles", "恐惧脉冲导弹"),
        ])
    return path


@pytest.mark.parametrize("name", ["Darkflame Lance", "黑炎光矛"])
def test_hold_precedes_counts_and_preserves_other_carriers(card, name):
    result = tools.get_weapon_profile(name, db_path=card)
    assert not result["found"] and result["reason"] == "profile_pending_review"
    assert result["matches"] == [] and result["sources"] == []
    with closing(sqlite3.connect(card)) as conn, conn:
        assert result["note"] == coverage_note(conn, unit_id=UID)
        assert coverage_note(conn, unit_id="other") is None
        conn.execute("INSERT INTO weapons (id, unit_id, name_en, name_zh) "
                     "SELECT 'extra', 'other', name_en, name_zh FROM weapons WHERE id = ?", (UID + "_w1",))
    result = tools.get_weapon_profile(name, db_path=card)
    assert result["total"] == result["profile_count"] == 1
    assert result["matches"][0]["unit"]["unit_id"] == "other"
    assert result["next_offset"] is None and "2026-12-09" in result["source_note"]


def test_card_keeps_other_rows_and_dates(card, monkeypatch):
    localized = {"武器": {"射击武器": [{"name": "黑炎光矛"}, {"name": "恐惧脉冲导弹"}]}}
    monkeypatch.setattr("db_compile.blacklibrary.load_zh_detail", lambda *_: localized)
    result = tools.get_datasheet(UID, db_path=card)
    sheet = result["datasheet"]
    assert [row["name"] for row in sheet["weapons"]] == ["Terrorpulse missiles"]
    assert result["datasheet_zh"]["武器"]["射击武器"] == [{"name": "恐惧脉冲导弹"}]
    assert len(localized["武器"]["射击武器"]) == 2
    for date in ("2026-06-13", "2026-08-26", "2026-12-09"):
        assert date in sheet["source_note"]


@pytest.mark.parametrize("reverse", [False, True])
def test_simulation_blocks_only_when_weapon_fields_required(card, reverse):
    with closing(sqlite3.connect(card)) as conn:
        assert body_support(conn, unit_id=UID, required_fields={"models", "abilities"}).supported
        assert body_support(conn, unit_id="other", required_fields={"weapons"}).supported
    subject = {"canonical_id": UID, "name_en": "Knight Ruinator"}
    other = {"canonical_id": "other", "name_en": "Other"}
    attacker, defender = (other, subject) if reverse else (subject, other)
    result = tools.simulate_combat_resolved(attacker, defender, {"reverse": reverse}, card)
    assert result["reason"] == "body_unverified" and not result["modeled"]
    assert "Darkflame Lance" in result["note"]
