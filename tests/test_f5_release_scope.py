"""December v1 has a fixed community input and no F4 lifecycle projection."""
from contextlib import closing
import sqlite3

import pytest

from db_compile import community_aliases, f4_custodes_history, f5_release, update
from db_compile.schema import ALL_DDL


@pytest.fixture
def scoped_db(tmp_path, monkeypatch):
    stages = {update.stage_aliases_community, update.stage_f4_custodes_history}
    monkeypatch.setattr(update, "_RESTORE_STAGES", [item for item in update._RESTORE_STAGES if item[1] in stages])
    cfg = update.UpdateConfig(db=tmp_path / "test.sqlite", offline=True, fetch_mfm=False, check_downloads=False)
    with closing(sqlite3.connect(cfg.db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions(id,name) VALUES ('AC','Adeptus Custodes')")
        identities = f4_custodes_history.LEGENDS | f4_custodes_history.UNPROVEN
        conn.executemany("INSERT INTO units(id,faction_id,name_en) VALUES (?,'AC',?)", identities.items())
        targets = sorted(set(community_aliases.NICKNAMES.values()))
        for index, target in enumerate(targets):
            uid = target if target.isdigit() else f"test-{index}"
            if target == "Khârn The Betrayer":
                uid = "000002622"
            conn.execute("INSERT INTO units(id,name_en) VALUES (?,?)", (uid, target))
    return cfg


def test_v1_selects_inputs_without_changing_next_default_restore(scoped_db):
    plan = {"release_profile": {"name": "f5-december-20261210-v1"}}
    report = f5_release._restore_v1(scoped_db, plan)
    assert report.ok
    assert [stage.detail for stage in report.stages] == [
        {"total": 19, "matched": 19, "unmatched": 0}, {"validated": 9, "decisions": 0}]
    with closing(sqlite3.connect(scoped_db.db)) as conn:
        aliases = set(conn.execute("SELECT * FROM aliases"))
        assert len(aliases) == 19 and all(row[0] != "卡恩" for row in aliases)
        assert conn.execute("SELECT * FROM entity_lifecycle").fetchall() == []
    assert update.restore_authority_layers(scoped_db).ok
    with closing(sqlite3.connect(scoped_db.db)) as conn:
        assert set(conn.execute("SELECT * FROM aliases")) == aliases | {("卡恩", "000002622", "zh", "community")}
        assert conn.execute("SELECT status,count(*) FROM entity_lifecycle GROUP BY status").fetchall() == [("retired", 9)]


@pytest.mark.parametrize("nickname", ["卡恩", "基里曼", "extra"])
def test_v1_refuses_mapping_drift_even_for_unmatched_additions(monkeypatch, nickname):
    monkeypatch.setitem(community_aliases.NICKNAMES, nickname, "unexpected")
    with pytest.raises(ValueError, match="alias input drift"):
        f5_release._community_v1()


def test_v1_validates_custodes_even_without_projecting_history(scoped_db):
    with closing(sqlite3.connect(scoped_db.db)) as conn, conn:
        conn.execute("UPDATE units SET name_en='unreviewed' WHERE id='000001560'")
    report = f5_release._restore_v1(scoped_db, {"release_profile": {"name": f5_release._PROFILE}})
    assert not report.ok and report.aborted_at == "history"
    assert "000001560" in report.stages[-1].summary


def test_v1_rejects_any_lifecycle_row_without_removing_it(scoped_db):
    with closing(sqlite3.connect(scoped_db.db)) as conn, conn:
        conn.execute("INSERT INTO enhancements(id,cost) VALUES ('fp11e-dru-exhibition-e1',NULL)")
        conn.execute("""INSERT INTO entity_lifecycle VALUES
                     ('AC','boarding_actions','unit','other','retired','source','revision','reason',NULL)""")
        with pytest.raises(ValueError, match="lifecycle drift"):
            f5_release._verify_projection(conn, {})
        assert conn.execute("SELECT entity_id FROM entity_lifecycle").fetchall() == [("other",)]


@pytest.mark.parametrize("drift", ["predecessor", "rebuilt", None])
def test_only_exact_archived_overlay_can_be_replayed(tmp_path, monkeypatch, drift):
    from db_compile import authority_rebuild, blacklibrary_identity

    def fixture(path, sid):
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE blacklibrary_detail_identity(canonical_id PRIMARY KEY,source_id,a,b,c,d)")
            conn.execute("CREATE TABLE unit_zh_detail(canonical_id PRIMARY KEY,name,a,b,c,d,e,f,g)")
            conn.execute("INSERT INTO blacklibrary_detail_identity VALUES ('000001396',?,1,2,3,4)", (sid,))
            conn.execute("INSERT INTO unit_zh_detail VALUES ('000001396',?,1,2,3,4,5,6,7)", (sid,))
            return authority_rebuild._sha([conn.execute(f"SELECT * FROM {table}").fetchall()
                                           for table in ("blacklibrary_detail_identity", "unit_zh_detail")])

    prior = tmp_path / "prior.sqlite"
    fresh = tmp_path / "cold.sqlite"
    monkeypatch.setattr(f5_release, "_LEGACY_AM", fixture(prior, "598"))
    monkeypatch.setattr(f5_release, "_CORRECTED_AM", fixture(fresh, "214"))
    monkeypatch.setattr(blacklibrary_identity, "detail_identity_allowed", lambda conn, uid: False)
    if drift:
        with closing(sqlite3.connect(prior if drift == "predecessor" else fresh)) as conn, conn:
            conn.execute("UPDATE unit_zh_detail SET name='unknown'")
    with closing(sqlite3.connect(fresh)) as conn, conn:
        if drift:
            with pytest.raises(ValueError, match="identity drift"):
                f5_release._retain_v1_overlay(conn, prior)
        else:
            f5_release._retain_v1_overlay(conn, prior)
        assert conn.execute("SELECT source_id FROM blacklibrary_detail_identity").fetchone() == (
            "214" if drift else "598",)
