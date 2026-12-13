"""Prepare a pinned, offline BUILD plan for the reviewed December F5 release."""

import argparse
from dataclasses import replace
from pathlib import Path

from db_compile import authority_rebuild as authority, source_reconcile
from db_compile.f5_december import _HISTORICAL_LEGENDS, _POINTS_MANIFEST, _sha256
from db_compile.f5_stage import _encode, _load
from db_compile.mfm_source import load_snapshot


_PREDECESSOR = "7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c"
_DETAILS = "5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd"
_DETAILS_MTIME_NS = 1790401785350573900
_BUNDLE = {
    "source-reconcile.json": "f8207629d13322ac53ccbaf15cb0788432176e5f832b956173b56a8be4c184a4",
    "coverage-delta.json": "ae78bffd89be1c93cabfef7d8f2cf6fdca4b07db3cc1dbe93674ce3e9408d582",
    "mfm_points.json": "8ca734923eadb1db2aa58b5ea8194acb7fb81cf74084800316a2c697868bbfba",
}


_NOVEMBER_MANIFEST = "ef7408309d586e0ab218f408b91189a09d74e5e6b84c446f2e6d5a4d7081d561"
_DECEMBER_UPDATE = "6c3a7d2d4b321f6f7bf1d2721e18b5786b49e1374fdb7eb85e2f09a742060a43"
_EXHIBITION = ("fp11e-dru-exhibition-e1", "DRU", "fp11e-dru-exhibition",
               "Exhibition of Slaughter", "Periapt of Torments")
_SPECTACLE = ("000010580004", "DRU", "000001113", "Spectacle of Spite", "Periapt of Torments")


def _exhibition_sources(november, december, updates):
    pins = {november / "manifest.json": _NOVEMBER_MANIFEST,
            december / "manifest.json": _POINTS_MANIFEST, updates: _DECEMBER_UPDATE}
    for path, pin in pins.items():
        if _sha256(path) != pin:
            raise ValueError(f"Exhibition price source drift: {path}")
    captures = [load_snapshot(november), load_snapshot(december)]
    captures = [(snapshot["fetched_at"], snapshot["pages"]["drukhari"]) for snapshot in captures]
    context = _EXHIBITION[3].upper()
    _, _, _, _, old = _EXHIBITION
    replacement = "Prelude Performer"
    spectacle = (_SPECTACLE[3].upper(), old, 25)
    for (fetched_at, page), expected in zip(captures, (old, replacement), strict=True):
        relevant = [(row["unit"], row["models"], row["cost"]) for row in page["rows"]
                    if row["kind"] == "enhancement" and row["models"] in (old, replacement)]
        if sorted(relevant) != sorted([(context, expected, 20), spectacle]):
            raise ValueError("Exhibition or Spectacle source rows differ from reviewed identities")
    fetched_at, page = captures[0]
    return pins, captures[1], {"identity": _EXHIBITION[0], "current_cost": None,
                             "historical": {"detachment": _EXHIBITION[3], "name": old, "cost": 20,
                                            "fetched_at": fetched_at, "url": page["url"], "sha256": page["sha256"]},
                             "replacement_evidence": {"name": replacement, "update_sha256": _DECEMBER_UPDATE,
                                                      "points_sha256": captures[1][1]["sha256"]}}


def normalize_exhibition_price(conn, *, november, december, updates):
    """Remove only the approved stale price from a December rehearsal copy.

    The returned dated evidence stays outside the current DB. No current rule,
    alias, ledger entry or price is inferred from the December replacement.
    """
    _, (fetched_at, page), evidence = _exhibition_sources(november, december, updates)
    conn.execute("SAVEPOINT f5_exhibition_price")
    try:
        parent = conn.execute("SELECT faction,name_en FROM detachments WHERE id=?", (_EXHIBITION[2],)).fetchall()
        if parent != [("DRU", "Exacting Cruelty")]:
            raise ValueError("Exhibition parent drift")
        rows = conn.execute("""SELECT id,faction_id,detachment_id,detachment_name,name,cost FROM enhancements
                               WHERE id IN (?,?) OR (faction_id=? AND name COLLATE NOCASE IN (?,?))""",
                            (_EXHIBITION[0], _SPECTACLE[0], "DRU", _EXHIBITION[4],
                             evidence["replacement_evidence"]["name"])).fetchall()
        if sorted(rows) not in [sorted([(*_EXHIBITION, cost), (*_SPECTACLE, 25)]) for cost in (20, None)]:
            raise ValueError("Exhibition or Spectacle enhancement identity/cost drift")
        actual = conn.execute("""SELECT kind,section,unit_name,tier,models,cost,source_url,source_sha256,fetched_at
                                 FROM official_mfm_points WHERE faction_slug=?""", ("drukhari",)).fetchall()
        expected = [(r["kind"], r["section"], r["unit"], r["tier"], r["models"], r["cost"],
                     page["url"], page["sha256"], fetched_at) for r in page["rows"]]
        if sorted(actual) != sorted(expected):
            raise ValueError("December Drukhari ledger drift")
        if (*_EXHIBITION, 20) in rows:
            conn.execute("UPDATE enhancements SET cost=NULL WHERE id=? AND cost=20", (_EXHIBITION[0],))
    except BaseException:
        conn.execute("ROLLBACK TO f5_exhibition_price")
        raise
    finally:
        conn.execute("RELEASE f5_exhibition_price")
    return evidence


_PROFILE = "f5-december-20261210-v1"
# Canonical JSON digests from the reviewed F6 predecessor and paired rehearsal,
# independent of the caller's plan, paths and mutable witness digests.
_COVERAGE = "dccb87c58c652d1fbbfabf3b168413ffae1423ee14062260fe5544403835e115"
_TABLES = "21b983132abc7bf75dd766f7c5fa1ea76ea1ed680fb7cb0ec3119cb073ebcda5"
_PRICES = "4cd54237de6a6833fd47bd37878eb8b3bf570406296eee4c5cbbd367784cf499"
_ALIASES = "e684aee4dbd232f1c3095372e267b788814fd1ddde185a8f038a71789962a24d"
_COMMUNITY_V1 = "82dbc7d6d52d66ed6964a6d78261592b75f13ffd55a15b1db6f06fc8dff971cf"
_LEGACY_AM = "aeb466f486f34a23357acc5feedcf7991a29bbcc48a161aaa4ecb119af737275"
_CORRECTED_AM = "0f36ba4285d078ff178c8e2a4ae7f765abe8f96df5b6f4a82e1c4ef88809080d"
_WARM = "de7a738b7f62b50ba6bef29b9435f340efdd764fe307810f7c1767bfadf8f744"


def _check_destination(cfg):
    import os
    if any(os.path.lexists(str(cfg.db) + suffix) for suffix in ("", "-wal", "-shm", "-journal")):
        raise ValueError("F5 cold BUILD requires a new scratch destination")
    if cfg.blacklibrary_details.stat().st_mtime_ns != _DETAILS_MTIME_NS:
        raise ValueError("F5 release detail archive timestamp drift")


def _require_cold_null(conn):
    if conn.execute("SELECT cost FROM enhancements WHERE id=?", (_EXHIBITION[0],)).fetchall() != [(None,)]:
        raise ValueError("F5 cold Exhibition price must already be NULL")


def _sources(plan):
    profile = plan["release_profile"]
    return dict(november=Path(profile["november"]), december=Path(plan["current_snapshot"]),
                updates=Path(profile["updates"]))


def _check_release(cfg, plan):
    # Dispatch by actual reviewed inputs, not just a removable discriminator.
    snapshot = Path(plan["current_snapshot"])
    if "release_profile" not in plan:
        for path, pin in ((snapshot / "manifest.json", _POINTS_MANIFEST),
                          (cfg.mfm_json, _BUNDLE["mfm_points.json"]),
                          (cfg.source_reconcile_manifest, _BUNDLE["source-reconcile.json"])):
            if path and path.is_file() and _sha256(path) == pin:
                raise ValueError("F5 release profile required for reviewed December inputs")
        return
    profile = plan["release_profile"]
    if (not isinstance(profile, dict) or profile.get("name") != _PROFILE
            or set(profile) != {"name", "november", "updates", "details_mtime_ns"}
            or profile["details_mtime_ns"] != _DETAILS_MTIME_NS):
        raise ValueError("Invalid F5 release profile")
    _check_destination(cfg)
    retention = plan.get("retention") or {}
    if (not cfg.offline or cfg.fetch_mfm or cfg.check_downloads or not cfg.historical_mfm_snapshot
            or cfg.source_reconcile_bootstrap_manifest != source_reconcile.MANIFEST.resolve()
            or plan.get("retained_historical_price_ids") != list(_HISTORICAL_LEGENDS)
            or authority._sha(plan.get("coverage_delta")) != _COVERAGE
            or retention.get("prior_sha256") != _PREDECESSOR
            or authority._sha(retention.get("expected_tables")) != _TABLES
            or plan.get("bundle_sha256") != authority._sha(authority.rm.freeze_retained_metadata(retention))):
        raise ValueError("F5 reviewed coverage, configuration or retention drift")
    sources = _sources(plan)
    if not all(path.is_absolute() for path in sources.values()):
        raise ValueError("Absolute F5 evidence paths required")
    pins, _, _ = _exhibition_sources(**sources)
    bundle = cfg.mfm_json.parent
    pins.update({bundle / name: digest for name, digest in _BUNDLE.items()})
    pins.update({cfg.blacklibrary_details: _DETAILS, Path(retention["prior_path"]): _PREDECESSOR})
    if (cfg.mfm_json != bundle / "mfm_points.json" or cfg.source_reconcile_manifest != bundle / "source-reconcile.json"
            or any(plan["files"].get(str(path.resolve())) != digest for path, digest in pins.items())
            or any(src["sha256"] not in plan["files"].values()
                   for src in plan["coverage_delta"]["manifest"]["records"][0]["body"]["sources"])):
        raise ValueError("F5 reviewed input binding drift")


def _community_v1():
    """Recover the reviewed input, allowing only the known post-v1 addition."""
    from db_compile.community_aliases import NICKNAMES

    mapping = NICKNAMES.copy()
    if mapping.pop("卡恩", None) != "Khârn The Betrayer" or authority._sha(mapping) != _COMMUNITY_V1:
        raise ValueError("F5 community alias input drift")
    return mapping


def _am_overlay(conn, expected):
    rows = [conn.execute(f"SELECT * FROM {table} WHERE canonical_id='000001396'").fetchall()
            for table in ("blacklibrary_detail_identity", "unit_zh_detail")]
    if any(len(matches) != 1 for matches in rows) or authority._sha(rows) != expected:
        raise ValueError("F5 Enginseer detail or identity drift")
    return rows


def _retain_v1_overlay(conn, predecessor):
    """Replay the archived input only. Consumers quarantine this obsolete AM overlay."""
    from db_compile.blacklibrary_identity import detail_identity_allowed

    _am_overlay(conn, _CORRECTED_AM)
    identity, detail = authority._read(predecessor, lambda prior: _am_overlay(prior, _LEGACY_AM))
    conn.execute("INSERT OR REPLACE INTO blacklibrary_detail_identity VALUES (?,?,?,?,?,?)", identity[0])
    conn.execute("INSERT OR REPLACE INTO unit_zh_detail VALUES (?,?,?,?,?,?,?,?,?)", detail[0])
    _am_overlay(conn, _LEGACY_AM)
    if detail_identity_allowed(conn, "000001396"):
        raise ValueError("F5 historical AM overlay is visible")


def _restore_v1(cfg, plan):
    """Select historical policies after authority input validation, before restoration."""
    from db_compile import f4_custodes_history, update

    if (plan["release_profile"]["name"] != _PROFILE or not cfg.offline
            or cfg.fetch_mfm or cfg.check_downloads):
        raise ValueError("F5 v1 requires the reviewed offline profile")
    mapping = _community_v1()

    def community(private):
        result = update.stage_aliases_community(private, mapping=mapping)
        if result.detail["matched"] != len(mapping):
            raise ValueError("F5 community alias resolution drift")
        return result

    def history(private):
        count = f4_custodes_history.apply_history(private.db, validate_only=True)
        if count != 9:
            raise ValueError("F5 Custodes history identity drift")
        return update.StageResult("f4_custodes_history", True, "F5 v1: validated F4 identities only",
                                  detail={"validated": count, "decisions": 0})

    return update._restore_layers(cfg, community=community, history=history)


def _verify_projection(conn, plan):
    from db_compile import retained_metadata as rm, source_coverage
    _require_cold_null(conn)
    if conn.execute("SELECT 1 FROM entity_lifecycle LIMIT 1").fetchone() is not None:
        raise ValueError("F5 v1 lifecycle drift")
    _am_overlay(conn, _LEGACY_AM)
    evidence = normalize_exhibition_price(conn, **_sources(plan))
    prices = conn.execute("SELECT id,points_json FROM units WHERE id IN (?,?,?,?,?) ORDER BY id",
                          _HISTORICAL_LEGENDS).fetchall()
    aliases = conn.execute("SELECT * FROM aliases ORDER BY alias,lang,source").fetchall()
    rows = {t: rm._rows(rm._image(conn, t), t) for t in source_coverage.METADATA_DDL}
    if (authority._sha(prices) != _PRICES or authority._sha(aliases) != _ALIASES
            or plan["coverage_delta"]["manifest"]["records"][0] not in rm._coverage(rows)):
        raise ValueError("F5 historical prices, aliases or Aquila coverage drift")
    return evidence


def prepare_warm_copy(plan, *, source, destination):
    """Rehearse on a fresh exclusive copy only; never open the supplied source for writing."""
    import shutil
    import sqlite3
    from contextlib import closing
    cfg = authority.config_from_plan(plan)
    authority._check_inputs(cfg, plan)
    if "release_profile" not in plan or destination.resolve() == cfg.db.resolve():
        raise ValueError("Separate F5 warm copy required")
    warm = replace(cfg, db=destination)
    _check_destination(warm)
    authority.rm._quiescent(source)
    with source.open("rb") as src, destination.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if _sha256(destination) != _WARM:
        raise ValueError("F5 warm predecessor drift")
    authority.rm._quiescent(destination)
    with closing(sqlite3.connect(destination.resolve().as_uri() + "?mode=rw", uri=True)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        normalize_exhibition_price(conn, **_sources(plan))
        evidence = _verify_projection(conn, plan)
        authority._check_inputs(cfg, plan)
        conn.commit()
    return evidence


def make_release_plan(cfg, *, destination, predecessor, bundle, snapshot, agents_en, agents_zh,
                      november=None, updates=None):
    """Select the exact reviewed bundle from an explicit base input configuration."""
    _check_destination(replace(cfg, db=destination))
    destination = destination.resolve()
    if november is None or updates is None:
        raise ValueError("F5 release requires November receipts and December Drukhari update")
    evidence, _, _ = _exhibition_sources(november, snapshot, updates)
    if not cfg.offline or cfg.fetch_mfm or cfg.check_downloads:
        raise ValueError("F5 release requires offline inputs")
    if (not cfg.historical_mfm_snapshot or not cfg.csv_dir.is_dir() or not cfg.dsl_payloads.is_dir()
            or not cfg.refined.is_dir()):
        raise ValueError("F5 release requires explicit retained CSV, DSL, refined and historical inputs")
    pins = {predecessor: _PREDECESSOR, cfg.blacklibrary_details: _DETAILS,
            snapshot / "manifest.json": _POINTS_MANIFEST}
    pins.update({bundle / name: digest for name, digest in _BUNDLE.items()})
    for path, digest in pins.items():
        if _sha256(path) != digest:
            raise ValueError(f"F5 release input drift: {path.name}")
    if cfg.blacklibrary_details.stat().st_mtime_ns != _DETAILS_MTIME_NS:
        raise ValueError("F5 release detail archive timestamp drift")
    coverage = _load(bundle / "coverage-delta.json")
    record, = coverage["manifest"]["records"]
    for pdf, source in zip((agents_en, agents_zh), record["body"]["sources"], strict=True):
        if _sha256(pdf) != source["sha256"]:
            raise ValueError(f"F5 release PDF drift: {pdf.name}")
        pins[pdf] = source["sha256"]
    selected = replace(cfg, db=destination, mfm_json=bundle / "mfm_points.json",
                       source_reconcile_manifest=bundle / "source-reconcile.json",
                       source_reconcile_bootstrap_manifest=source_reconcile.MANIFEST)
    retention = authority.retention_from_local_prior(predecessor)
    if retention["prior_sha256"] != _PREDECESSOR:
        raise ValueError("F5 release predecessor changed while recording retention")
    pins.update(evidence)
    plan = authority.make_plan(selected, retention=retention, current_snapshot=snapshot,
                               extra_files={str(p.resolve()): h for p, h in pins.items()},
                               coverage_delta=coverage, retained_historical_price_ids=_HISTORICAL_LEGENDS)
    plan["release_profile"] = {"name": _PROFILE, "november": str(november.resolve()),
                               "updates": str(updates.resolve()), "details_mtime_ns": _DETAILS_MTIME_NS}
    authority._check_inputs(authority.config_from_plan(plan), plan)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_plan", type=Path, help="Existing offline authority plan for the retained inputs")
    parser.add_argument("plan", type=Path, help="New authority plan file")
    parser.add_argument("destination", type=Path, help="New scratch SQLite destination")
    parser.add_argument("predecessor", type=Path, help="Retained F6 DB copy")
    parser.add_argument("bundle", type=Path, help="Reviewed f5_december export")
    parser.add_argument("snapshot", type=Path, help="Reviewed raw December points snapshot")
    parser.add_argument("agents_en", type=Path)
    parser.add_argument("agents_zh", type=Path)
    parser.add_argument("--november", type=Path, required=True)
    parser.add_argument("--updates", type=Path, required=True)
    args = parser.parse_args()
    cfg = authority.config_from_plan(_load(args.base_plan))
    plan = make_release_plan(cfg, destination=args.destination, predecessor=args.predecessor,
                             bundle=args.bundle, snapshot=args.snapshot, agents_en=args.agents_en,
                             agents_zh=args.agents_zh, november=args.november, updates=args.updates)
    with args.plan.open("xb") as output:
        output.write(_encode(plan))


if __name__ == "__main__":
    main()
