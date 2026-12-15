"""Replay retained publisher pages and exercise the isolated capture worker."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from db_compile import downloads, mfm, mfm_source, mfm_sync, staged_update
from db_compile.__main__ import main
from tests.test_mfm_sync import card, source_card
from tests.test_staged_cli import arguments, inputs, source


@pytest.mark.parametrize("display,expected", [
    ("2DP<!-- --> ▼", 2), ("1DP ▲", 1), ("3DP", 3), ("2DP pending", None),
])
def test_detachment_points_allow_publisher_change_arrows(display, expected):
    html = source_card(
        f'<span class="text-xl">EXAMPLE</span><span>{display}</span>'
        '<div>ENHANCEMENTS</div><li><span>Upgrade</span><span>15 pts</span></li>'
    )
    entry, = mfm_source.parse_source_page(html)["detachments"]
    assert entry["dp"] == expected


def test_rules_and_faction_integrity(tmp_path, monkeypatch):
    pages = {
        "en": '<a href="/en/core-rules"></a><a href="/en/orks"></a>',
        "core-rules": "<h1>Core Rules</h1>\r\n",
        "orks": source_card(card("GRETCHIN", 45)),
    }
    monkeypatch.setattr(mfm, "_fetch", lambda url: pages[url.split("/")[-1]])
    assert list(mfm_sync.fetch_snapshot(tmp_path)["pages"]) == ["orks"]
    root, = tmp_path.iterdir()
    rules = root / "rules_pages/core-rules.html"
    assert rules.read_bytes() == pages["core-rules"].encode()
    rules.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Source hash mismatch: core-rules"):
        mfm_source.load_snapshot(root)
    pages["orks"] = "<h1>Orks</h1>"
    with pytest.raises(mfm.MfmParseBroken, match="no independently verified prices"):
        mfm_sync.fetch_snapshot(tmp_path)


def test_replay_dec13_capture_parses_30_factions(tmp_path, monkeypatch):
    fixture = os.environ.get("MFM_DEC13_SNAPSHOT")
    if not fixture:
        pytest.skip("Set MFM_DEC13_SNAPSHOT to a copy of the 13 December capture")
    raw = shutil.copytree(Path(fixture), tmp_path / "retained")
    manifest = json.loads((raw / "manifest.json").read_bytes())
    assert len(manifest["pages"]) == 32
    snapshot = mfm_source.load_snapshot(raw)
    assert len(snapshot["pages"]) == 30
    assert sum(len(page["rows"]) for page in snapshot["pages"].values()) == 3699
    detachments = [entry for page in snapshot["pages"].values() for entry in page["detachments"]]
    assert len(detachments) == 335
    assert all(entry["dp"] in {1, 2, 3} for entry in detachments)
    knights = snapshot["pages"]["imperial-knights"]["detachments"]
    assert len(knights) == 8
    assert {"name": "QUESTORIS COMPANIONS", "dp": 2, "disposition": ["TAKE AND HOLD"]} in knights

    home = ''.join(f'<a href="/en/{slug}"></a>' for slug in manifest["pages"])
    assert mfm.list_faction_slugs(home) == list(snapshot["pages"])

    def replay(url):
        if url == mfm.MFM_BASE + "/en":
            return home
        return (raw / (url.split("/")[-1] + ".html")).read_bytes().decode()

    monkeypatch.setattr(mfm, "_fetch", replay)
    captured = mfm_sync.fetch_snapshot(tmp_path / "snapshots")
    assert captured["pages"] == snapshot["pages"]
    root, = (tmp_path / "snapshots").iterdir()
    for slug in ("core-rules", "update-log"):
        body = (raw / f"{slug}.html").read_bytes()
        assert mfm_source.classify_mfm_page(slug, body.decode()) == slug.replace("-", "_")
        assert (root / "rules_pages" / f"{slug}.html").read_bytes() == body


def test_unknown_mfm_page_is_quarantined_not_parsed(inputs, monkeypatch):
    root, cfg, raw, _ = inputs
    stage = root / "db_sources/staged-update-owned/unknown"
    before = cfg.mfm_json.read_bytes()
    faction = (raw / "space-marines.html").read_text(encoding="utf-8")
    home = ''.join(f'<a href="/en/{slug}"></a>' for slug in ["foo", *mfm.MFM_SLUG_TO_FACTION])
    monkeypatch.setattr(downloads, "render_category_html", lambda slug: b"<html/>")
    bootstrap = f'''    from db_compile import mfm
    def fetch(url):
        if url.endswith('/en'): return {home!r}
        if url.endswith('/foo'): return '<h1>New page</h1>'
        return {faction!r}
    mfm._fetch = fetch
'''
    worker = staged_update._CAPTURE_WORKER.replace(
        "    _capture_sources(stage)", bootstrap + "    _capture_sources(stage)")
    monkeypatch.setattr(staged_update, "_CAPTURE_WORKER", worker)
    monkeypatch.setattr(sys, "argv", ["db_compile", "update", "--stage-only",
                                     *arguments(inputs, stage, offline=False)])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 1
    status = json.loads((stage / "run-status.json").read_bytes())
    assert status["status"] == "needs_review"
    assert status["unknown_mfm_pages"] == ["foo"]
    assert status["parsed_factions"] == 30
    assert not status["promotable"] and not status["pipeline_run"]
    assert mfm_source.classify_mfm_page("foo", faction) == "unknown"
    assert mfm.list_faction_slugs(home) == list(mfm.MFM_SLUG_TO_FACTION)
    assert cfg.mfm_json.read_bytes() == before
    trial = stage / "trial/db_sources/mfm"
    assert (trial / "mfm_points.json").read_bytes() == before
    capture, = (trial / "snapshots").iterdir()
    assert (capture / "foo.html").read_bytes() == b"<h1>New page</h1>"
