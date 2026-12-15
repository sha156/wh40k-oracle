"""Fresh-build authority boundary and ordered checkpoint controls."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from db_compile import authority_rebuild as authority, retained_metadata as rm, source_reconcile as source
from db_compile.update import UpdateConfig


def test_explicit_bootstrap_is_pinned_before_parsing(tmp_path):
    path = tmp_path / "reviewed-bootstrap.json"
    changed = {"source_date": "2026-01-01", "patches": []}
    path.write_text(json.dumps(changed), encoding="utf-8")
    target = tmp_path / "envelope.json"
    target.write_text(json.dumps({"revisions": [changed, {"source_date": "2026-02-01", "patches": []}]}),
                      encoding="utf-8")
    cfg = UpdateConfig(source_reconcile_manifest=target, source_reconcile_bootstrap_manifest=path)
    with pytest.raises(ValueError, match="bootstrap fingerprint changed"):
        authority._manifests(cfg)


def test_bootstrap_matches_pinned_first_revision(tmp_path):
    target = tmp_path / "envelope.json"
    bootstrap = json.loads(source.MANIFEST.read_bytes())
    second = {"source_date": "2026-09-30", "patches": []}
    target.write_text(json.dumps({"revisions": [bootstrap, second]}), encoding="utf-8")
    cfg = UpdateConfig(source_reconcile_manifest=target, source_reconcile_bootstrap_manifest=source.MANIFEST)
    assert authority._manifests(cfg) == [bootstrap, second]
    bootstrap["patches"].pop()
    target.write_text(json.dumps({"revisions": [bootstrap, second]}), encoding="utf-8")
    with pytest.raises(ValueError, match="first reviewed revision"):
        authority._manifests(cfg)


def minimal_authority(tmp_path, manifest=None, *, csv_overrides=None):
    """Local fixture with real CSV import, raw MFM parsing and SQLite restoration."""
    import hashlib

    from db_compile.build import EXPECTED_CSV
    from db_compile.mfm_source import load_snapshot
    from tests.test_mfm_sync import card, source_card

    csv_dir = tmp_path / "csv"
    csv_dir.mkdir()
    files = dict.fromkeys(EXPECTED_CSV, "id|name|\n")
    files.update({
        "Factions.csv": "id|name|\nORK|Orks|\n",
        "Datasheets.csv": "id|name|faction_id|\none|Gorkanaut|ORK|\n",
        "Datasheets_models.csv": "datasheet_id|name|T|\none|Gorkanaut|4|\n",
        "Datasheets_keywords.csv": "datasheet_id|keyword|is_faction_keyword|\none|ORKS|true|\n",
        "Datasheets_models_cost.csv": "datasheet_id|description|cost|\none|1 model|300|\n",
    })
    files.update(csv_overrides or {})
    for name, contents in files.items():
        (csv_dir / name).write_text(contents, encoding="utf-8")
    raw_dir = tmp_path / "snapshots" / "current"
    raw_dir.mkdir(parents=True)
    raw = ("<h3>UNITS</h3>" + source_card(card("GORKANAUT", 325))).encode()
    (raw_dir / "orks.html").write_bytes(raw)
    (raw_dir / "manifest.json").write_bytes(rm.bundle_bytes({
        "fetched_at": "2026-10-03T19:00:56.192123+00:00",
        "pages": {"orks": {"url": "https://mfm.warhammer-community.com/en/orks",
                           "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}},
    }))
    cache = tmp_path / "mfm_points.json"
    cache.write_bytes(rm.bundle_bytes({"source_snapshot": load_snapshot(raw_dir)}))
    selected = tmp_path / "source.json"
    selected.write_bytes(rm.bundle_bytes(manifest or {"source_date": "2026-09-14", "patches": []}))
    cfg = UpdateConfig(
        db=tmp_path / "target.sqlite", csv_dir=csv_dir, mfm_json=cache,
        source_reconcile_manifest=selected,
        terms=tmp_path / "terms.json", fp_rules=tmp_path / "fp_rules.json",
        fp_errata=tmp_path / "fp_errata.json", official_zh_map=tmp_path / "official_zh.json",
        blacklibrary_cache=tmp_path / "units.json", blacklibrary_details=tmp_path / "details.json",
        historical_mfm_snapshot=tmp_path / "historical", dsl_payloads=tmp_path / "dsl",
        refined=tmp_path / "refined", offline=True, fetch_mfm=False, check_downloads=False,
    )
    cfg.blacklibrary_cache.write_bytes(rm.bundle_bytes([
        {"id": 1, "unitName": "搞哥战机", "unitEnglishName": "Gorkanaut"},
    ]))
    cfg.blacklibrary_details.write_bytes(rm.bundle_bytes([
        {"id": 1, "name_en": "Gorkanaut", "name_zh": "搞哥战机", "faction_zh": "兽人",
         "stats": [{"T": "4"}], "abilities": [], "weapons": [], "intro": []},
    ]))
    return cfg, raw_dir


def prior_plan(path):
    with closing(sqlite3.connect(path)) as conn:
        images = {table: rm._image(conn, table) for table in rm.TABLE_COLUMNS}
    return {"schema_version": 1, "prior_path": str(path.resolve()), "prior_sha256": rm.file_digest(path),
            "expected_tables": {name: None if image is None else rm.table_digest(image)
                                for name, image in images.items()}}


def test_plan_configuration_round_trips_and_rejects_relative_paths(tmp_path):
    cfg, raw = minimal_authority(tmp_path)
    plan = authority.make_plan(cfg, retention=None, current_snapshot=raw)
    loaded = authority.config_from_plan(plan)
    assert authority._config(loaded) == authority._config(cfg)
    plan["config"]["db"] = "relative.sqlite"
    with pytest.raises(ValueError, match="must be an absolute path"):
        authority.config_from_plan(plan)


@pytest.mark.parametrize("nested", [False, True], ids=["flat", "nested"])
@pytest.mark.parametrize("change", ["modify", "delete", "add"])
def test_final_check_binds_rule_receipts_and_membership(tmp_path, monkeypatch, nested, change):
    from db_compile import mfm, mfm_source, mfm_sync
    from tests.test_mfm_sync import card, source_card

    cfg, _ = minimal_authority(tmp_path)
    pages = {
        "en": '<a href="/en/orks"></a><a href="/en/core-rules"></a><a href="/en/update-log"></a>',
        "orks": source_card(card("GRETCHIN", 45)),
        "core-rules": "<h1>Core Rules</h1>",
        "update-log": "<h1>Update Log</h1>",
    }
    monkeypatch.setattr(mfm, "_fetch", lambda url: pages[url.rsplit("/", 1)[-1]])
    raw = tmp_path / "capture"
    snapshot = mfm_sync.fetch_snapshot(raw)
    root, = raw.iterdir()
    rules = root / "rules_pages"
    if not nested:
        for page in rules.iterdir():
            page.rename(root / page.name)
        rules.rmdir()
    cfg.mfm_json.write_bytes(rm.bundle_bytes({"source_snapshot": snapshot}))
    plan = authority.make_plan(cfg, retention=None, current_snapshot=root)
    authority._check_inputs(cfg, plan)
    assert mfm_source.load_snapshot(root) == snapshot
    if not nested:
        assert plan["trees"][str(root.resolve())]["pattern"] == "*"
    if change == "modify":
        mfm_source.page_path(root, "core-rules").write_bytes(b"changed")
    elif change == "delete":
        mfm_source.page_path(root, "update-log").unlink()
    else:
        rules.mkdir(exist_ok=True)
        (rules / "extra.html").write_bytes(b"new")
    with pytest.raises(ValueError, match="fingerprint changed|membership"):
        authority._check_inputs(cfg, plan)


def test_december_snapshot_cannot_run_as_generic_plan(tmp_path, monkeypatch):
    from db_compile import f5_release

    cfg, raw = minimal_authority(tmp_path)
    plan = authority.make_plan(cfg, retention=None, current_snapshot=raw)
    monkeypatch.setattr(f5_release, "_POINTS_MANIFEST", rm.file_digest(raw / "manifest.json"))
    with pytest.raises(ValueError, match="F5 release profile"):
        authority.rebuild_with_authorities(cfg, plan=plan)
    assert not cfg.db.exists()


@pytest.mark.parametrize("suffix", ["", "-journal", "-wal", "-shm", "mtime"])
def test_december_destination_gate_rechecks_after_planning(tmp_path, suffix):
    import os
    from db_compile import f5_release

    cfg, _ = minimal_authority(tmp_path)
    stamp = 1790401785350573900
    os.utime(cfg.blacklibrary_details, ns=(stamp, stamp))
    f5_release._check_destination(cfg)
    if suffix == "mtime":
        os.utime(cfg.blacklibrary_details, ns=(stamp, stamp + 100))
    else:
        occupied = Path(str(cfg.db) + suffix)
        occupied.write_bytes(b"other writer")
    with pytest.raises(ValueError, match="timestamp|destination"):
        f5_release._check_destination(cfg)
    if suffix != "mtime":
        assert occupied.read_bytes() == b"other writer"


def test_december_cold_rejects_stale_price_without_repair():
    from db_compile import f5_release

    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("CREATE TABLE enhancements (id TEXT, cost INTEGER)")
        conn.execute("INSERT INTO enhancements VALUES ('fp11e-dru-exhibition-e1',20)")
        with pytest.raises(ValueError, match="cold.*NULL"):
            f5_release._require_cold_null(conn)
        assert conn.execute("SELECT cost FROM enhancements").fetchall() == [(20,)]
        conn.execute("UPDATE enhancements SET cost=NULL")
        f5_release._require_cold_null(conn)


def test_default_plan_and_full_retention_replay(tmp_path):
    cfg, _ = minimal_authority(tmp_path)
    first = authority.rebuild_with_authorities(cfg, plan=authority.default_plan(cfg))
    assert first.published and first.verification["ledger"]["source_rows"] == 1
    second = authority.rebuild_with_authorities(cfg, plan=authority.default_plan(cfg))
    assert second.published and second.verification["adoption"] == {}
    with closing(sqlite3.connect(cfg.db)) as conn:
        price = json.loads(conn.execute("SELECT points_json FROM units WHERE id='one'").fetchone()[0])
        assert price["points"] == 325 and price["mfm"]["current"] is True


def test_cold_profile_keeps_pinned_dated_price_and_rejects_new_match(tmp_path):
    import hashlib
    from dataclasses import replace

    from db_compile.mfm_source import load_snapshot
    from tests.test_mfm_sync import card, source_card

    cfg, raw = minimal_authority(tmp_path, csv_overrides={
        "Datasheets.csv": "id|name|faction_id|\none|Gorkanaut|ORK|\nold|Old Unit|ORK|\n",
        "Datasheets_models_cost.csv": "datasheet_id|description|cost|\none|1 model|300|\nold|1 model|95|\n",
    })
    assert authority.rebuild_with_authorities(cfg, plan=authority.default_plan(cfg)).published
    with closing(sqlite3.connect(cfg.db)) as conn, conn:
        price = json.loads(conn.execute("SELECT points_json FROM units WHERE id='old'").fetchone()[0])
        price["mfm"]["checked_at"] = "2026-09-01"
        historical = json.dumps(price, separators=(",", ":"))
        conn.execute("UPDATE units SET points_json=? WHERE id='old'", (historical,))
    prior = prior_plan(cfg.db)
    cold = replace(cfg, db=tmp_path / "cold.sqlite")
    plan = authority.make_plan(cold, retention=prior, current_snapshot=raw,
                               retained_historical_price_ids=("old",))
    result = authority.rebuild_with_authorities(cold, plan=plan)
    assert result.published and result.verification["retained_historical_price_ids"] == ["old"]
    with closing(sqlite3.connect(cold.db)) as conn:
        assert conn.execute("SELECT points_json FROM units WHERE id='old'").fetchone() == (historical,)

    new_html = (raw / "orks.html").read_bytes() + source_card(card("OLD UNIT", 100)).encode()
    (raw / "orks.html").write_bytes(new_html)
    manifest = json.loads((raw / "manifest.json").read_bytes())
    manifest["pages"]["orks"].update(bytes=len(new_html), sha256=hashlib.sha256(new_html).hexdigest())
    (raw / "manifest.json").write_bytes(rm.bundle_bytes(manifest))
    cfg.mfm_json.write_bytes(rm.bundle_bytes({"source_snapshot": load_snapshot(raw)}))
    rejected = replace(cold, db=tmp_path / "refused.sqlite")
    plan = authority.make_plan(rejected, retention=prior, current_snapshot=raw,
                               retained_historical_price_ids=("old",))
    with pytest.raises(authority.MFMConvergenceError, match="Historical price changed.*old"):
        authority.rebuild_with_authorities(rejected, plan=plan)
    assert not rejected.db.exists()
    assert rm.file_digest(cfg.db) == prior["prior_sha256"]


def test_rebuild_preserves_absent_official_metadata_tables(tmp_path):
    cfg, raw = minimal_authority(tmp_path)
    assert authority.rebuild_with_authorities(cfg, plan=authority.default_plan(cfg)).published
    tables = ("official_rule_revisions", "official_unit_sources", "official_unit_source_revisions")
    with closing(sqlite3.connect(cfg.db)) as conn, conn:
        for table in tables:
            conn.execute(f"DROP TABLE {table}")
    plan = authority.make_plan(cfg, retention=prior_plan(cfg.db), current_snapshot=raw)

    assert authority.rebuild_with_authorities(cfg, plan=plan).published
    with closing(sqlite3.connect(cfg.db)) as conn:
        present = {name for name, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert present.isdisjoint(tables)


@pytest.mark.parametrize("failure", ["csv", "restoration"])
def test_failed_rebuild_removes_only_new_destination_directories(tmp_path, failure):
    from dataclasses import replace

    manifest = {"source_date": "2026-09-14", "patches": [], "invalidate_translation_for": ["missing"]}
    cfg, raw = minimal_authority(tmp_path, manifest)
    existing = tmp_path / "existing"
    existing.mkdir()
    cfg = replace(cfg, db=existing / "new" / "nested" / "target.sqlite")
    if failure == "csv":
        (cfg.csv_dir / "Factions.csv").unlink()
    plan = authority.make_plan(cfg, retention=None, current_snapshot=raw)

    if failure == "csv":
        with pytest.raises(ValueError, match="Fresh CSV accounting failed"):
            authority.rebuild_with_authorities(cfg, plan=plan)
    else:
        result = authority.rebuild_with_authorities(cfg, plan=plan)
        assert not result.published and result.restoration.aborted_at == "stage_source_reconcile"
    assert list(existing.iterdir()) == []


@pytest.mark.parametrize("failure", ["late", "build_cancel", "restore_cancel", "adoption_cancel", "close", "replace"])
def test_atomic_failure_after_private_build_preserves_destination(tmp_path, monkeypatch, failure):
    from db_compile import build, update

    cfg, raw = minimal_authority(tmp_path)
    assert authority.rebuild_with_authorities(cfg, plan=authority.default_plan(cfg)).published
    before = cfg.db.read_bytes()
    plan = authority.make_plan(cfg, retention=prior_plan(cfg.db), current_snapshot=raw)
    error = KeyboardInterrupt(failure) if failure.endswith("cancel") else OSError(failure)

    def fail(*args, **kwargs):
        raise error

    if failure == "build_cancel":
        original = build.build_database

        def build_then_cancel(*args, **kwargs):
            original(*args, **kwargs)
            raise error

        monkeypatch.setattr(build, "build_database", build_then_cancel)
    elif failure == "restore_cancel":
        original = update.restore_authority_layers

        def restore_then_cancel(*args, **kwargs):
            original(*args, **kwargs)
            raise error

        monkeypatch.setattr(update, "restore_authority_layers", restore_then_cancel)
    elif failure == "adoption_cancel":
        original = rm.restore_retained_metadata

        def adopt_then_cancel(*args, **kwargs):
            original(*args, **kwargs)
            raise error

        monkeypatch.setattr(rm, "restore_retained_metadata", adopt_then_cancel)
    elif failure == "close":
        original = rm._close
        candidate_connection = None
        verify = authority._verify_final

        def track(conn, *args, **kwargs):
            nonlocal candidate_connection
            candidate_connection = conn
            return verify(conn, *args, **kwargs)

        def close_then_fail(resource):
            original(resource)
            if resource is candidate_connection:
                raise error

        monkeypatch.setattr(authority, "_verify_final", track)
        monkeypatch.setattr(rm, "_close", close_then_fail)
    elif failure == "replace":
        monkeypatch.setattr(Path, "replace", fail)
    else:
        original = authority._verify_final
        pass_number = 0

        def verify_then_fail(*args, **kwargs):
            nonlocal pass_number
            result = original(*args, **kwargs)
            pass_number += 1
            if pass_number == 2:
                raise error
            return result

        monkeypatch.setattr(authority, "_verify_final", verify_then_fail)
    with pytest.raises(type(error)) as raised:
        authority.rebuild_with_authorities(cfg, plan=plan)
    assert raised.value is error
    assert cfg.db.read_bytes() == before
    assert not list(tmp_path.glob(".*.authority-*"))
    probe = cfg.db.rename(tmp_path / "handle-probe.sqlite")
    probe.rename(cfg.db)


@pytest.mark.parametrize("mismatch", [False, True])
def test_derived_projection_requires_equivalent_canonical_guard(tmp_path, mismatch):
    evidence = {"url": "https://example.invalid/test.pdf", "sha256": "a" * 64, "page": 1}
    projection = {"table": "abilities", "key": {"id": "det1"}, "source": evidence,
                  "from": {"text_zh": "old"}, "to": {"text_zh": "new"}}
    parent = {"table": "detachments", "key": {"id": "1"}, "source": evidence,
              "from": {"rule_text": "drift" if mismatch else "old"}, "to": {"rule_text": "new"}}
    entry = {"id": "det1", "effects": [], "materialize": {
        "from_table": "detachments", "from_id": "1", "from_column": "rule_text",
    }}
    (tmp_path / "dsl.json").write_bytes(rm.bundle_bytes({"entries": [entry]}))
    manifests = [{"source_date": "2026-09-30", "patches": [projection, parent]}]
    if mismatch:
        with pytest.raises(ValueError, match="identical canonical guard"):
            authority._projection_patches(manifests, tmp_path)
    else:
        effective, derived = authority._projection_patches(manifests, tmp_path)
        assert effective == [{"source_date": "2026-09-30", "patches": [parent]}]
        assert derived == {"det1": [("new",)]}
