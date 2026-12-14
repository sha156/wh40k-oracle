"""Exercise the December 13 review against a clean, offline alias projection."""
import json
import sqlite3
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from db_compile.blacklibrary_identity import quarantined_detail
from db_compile.retired_aliases import apply_retired_identity_projection
from db_compile.schema import ALL_DDL


FIXTURES = Path(__file__).parent / "fixtures"
REGISTER = FIXTURES / "2026-12-13-f6-source-review.json"
REVIEW = json.loads(REGISTER.read_bytes())
PUBLISHER = json.loads((FIXTURES / "2026-12-13-f6-publisher-review.json").read_bytes())
OPEN = REVIEW["open_cases"]


def test_dated_review_counts_listing_exclusions_separately():
    assert {group: len(items) for group, items in OPEN.items()} == {
        "Historical spelling": 22, "Black Library quarantine": 4,
        "Captain on Bike": 2, "Ork released rule": 30,
    }
    assert Counter(row["status"] for items in OPEN.values() for row in items.values()) == {
        "Still unproven": 53, "Contradicted": 5,
    }
    assert set(REVIEW["separate_listing_exclusions"]) == {"2742", "2754"}
    assert set(OPEN["Black Library quarantine"]) == {"992", "1001", "1002", "1094"}
    assert set(OPEN["Captain on Bike"]) == {"000002702_w4", "000002702_w9"}
    assert {key for key in OPEN["Ork released rule"] if " / " not in key} == {"Gunwagon", "Runtherd"}


def test_publisher_findings_preserve_the_pinned_case_decisions():
    assert sha256(REGISTER.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == PUBLISHER["register_sha256"]
    cases = {key: row["status"] for group in OPEN.values() for key, row in group.items()}
    assert PUBLISHER["changes"] == []
    assert PUBLISHER["holds"] == Counter(cases.values())
    assert PUBLISHER["groups"] == {name: len(group) for name, group in OPEN.items()}
    assert set(PUBLISHER["excluded_from_count"]) == REVIEW["separate_listing_exclusions"].keys()
    assert {key for key, status in cases.items() if status == "Contradicted"} == {
        "000001363", "992", "1001", "1002", "1094",
    }
    cited = {key for finding in PUBLISHER["findings"] for key in finding["keys"]}
    assert cited <= cases.keys()
    assert "Wreckas / Supa-snazz Dakka" in cited
    assert OPEN["Black Library quarantine"].keys() | OPEN["Captain on Bike"].keys() <= cited


def test_visual_review_covers_every_recorded_textless_page():
    visual = PUBLISHER["visual_review"]
    assert visual["supported_cases"] == []
    assert visual["finding"] == "Artwork only"
    assert sum(key.startswith("pdf-") for key in REVIEW["receipts_sha256"]) == visual["registered_pdfs"] == 42
    assert set(visual["registered_textless"]) == {"pdf-english-19", "pdf-chinese-12"}
    for key, record in visual["registered_textless"].items():
        assert record["page"] == 13
        assert record["sha256"] == REVIEW["source_sha256"][key]
        assert record["receipt_sha256"] == REVIEW["receipts_sha256"][key]

    scan = PUBLISHER["additional_scan"]
    pdfs = {key: row for key, row in PUBLISHER["publisher_checks"].items() if "pages" in row}
    assert len(pdfs) == scan["older_catalogue_pdfs"] == 20
    assert sum(row["pages"] for row in pdfs.values()) == scan["pages"] == 315
    assert all(row["status"] == 200 and not row["hits"] for row in pdfs.values())
    textless = {key: row["textless"] for key, row in pdfs.items() if row["textless"]}
    assert textless == scan["textless_pages_by_scan_key"] == {"english-16": [3, 59, 75], "chinese-10": [3, 59, 75]}
    assert {key: sorted(map(int, pages)) for key, pages in visual["additional_png_sha256"].items()} == textless


def test_rebuild_preserves_only_supported_pairs_from_all_47_spellings(tmp_path):
    approved = REVIEW["approved_historical_aliases"]
    withheld = OPEN["Historical spelling"]
    assert len(approved) == 25 and approved.keys().isdisjoint(withheld)
    source = Path(__file__).parents[1] / "db_compile/f6_reviewed_historical_spellings.json"
    reviewed = json.loads(source.read_bytes())["aliases"]
    identities = [(row["canonical_id"], row["name_en"], row["faction_id"]) for row in reviewed]
    identities.append(("000000402", "Commander In Coldstar Battlesuit", "TAU"))
    assert {key for key, _, _ in identities} == set(approved)
    identities.extend((key, row["english"], row["faction"]) for key, row in withheld.items())
    path = tmp_path / "review.sqlite"
    with closing(sqlite3.connect(path)) as database, database:
        for ddl in ALL_DDL:
            database.executescript(ddl)
        database.executemany("INSERT INTO units (id, name_en, faction_id) VALUES (?, ?, ?)", identities)
        database.executemany("INSERT INTO aliases (canonical_id, alias, source, lang) VALUES (?, ?, ?, ?)", [
            (key, row["historical_chinese"], "retired_identity:" + key, "zh") for key, row in withheld.items()
        ])
    first = apply_retired_identity_projection(path)
    assert first["deleted"] == len(withheld)
    replay = apply_retired_identity_projection(path)
    assert replay["deleted"] == replay["inserted"] == 0
    with closing(sqlite3.connect(path)) as database:
        actual = set(database.execute("SELECT canonical_id,alias FROM aliases WHERE lang='zh'"))
    assert set(approved.items()) <= actual
    assert actual.isdisjoint((key, row["historical_chinese"]) for key, row in withheld.items())


def test_wrong_faction_responses_do_not_authorize_retained_bodies():
    for key, row in OPEN["Black Library quarantine"].items():
        assert row["returned_id"] != int(key) and row["requested_faction"] != row["returned_faction"]
        assert quarantined_detail({
            "id": int(key), "name_en": row["english"], "faction_zh": row["requested_faction"],
            "provenance": {"status": "retained_previous_cache", "reason": "failed"},
        })
