"""Build a price-only query overlay for the frozen F3/F4 packet, without publishing cards."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unicodedata

from db_compile.mfm_source import parse_source_page, verify_ledger
from scripts.stage_f3_f4_source_adoption import CORPUS, MANIFEST, digest, json_bytes, verified_bytes


PACKET_SHA = "51b1b14db11fd8993335012aebad1fecc28fd673d959b81e9c9561c189350f46"
PINS = {
    "history": ("target", "5ba6df9b5291c8fe2064e43eb3d94ee7aeb94b011fa44a8fda10276bf5712ef1",
                "7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c"),
    "points": ("december-warm", "8ca734923eadb1db2aa58b5ea8194acb7fb81cf74084800316a2c697868bbfba",
               "c1fd211ddf2368434d08c69aa4cdf234816bf1855eeb99742f6ca0d13988c572"),
}
FACTIONS = {"01": "adeptus-custodes", "26": "imperial-agents"}
IDENTITY = ("kind", "section", "unit", "models", "tier")


def inventory(bundle):
    base = json.loads(verified_bytes(bundle / MANIFEST, PACKET_SHA))
    lines = verified_bytes(bundle / CORPUS, base["corpus_sha256"]).splitlines()
    prices = []
    retained = []
    for index, line in enumerate(lines):
        doc = json.loads(line)
        meta = doc["metadata"]
        text = unicodedata.normalize("NFKC", doc["page_content"])
        if meta["scope"] == "points":
            prices.append((index, doc))
        elif re.search(r"\d\s*(?:points?|pts?)\b|\d{2,}\s*点", text, re.I):
            retained.append({"index": index, **meta})
    if len(prices) != 3 or [(row["scope"], row["listing_id"], row["page"]) for row in retained] != [
        ("history", "31", 66)
    ]:
        raise ValueError("unreviewed price inventory")
    return prices, {"parent_manifest_sha256": PACKET_SHA, "parent_corpus_sha256": base["corpus_sha256"],
                    "documents_scanned": len(lines), "historical_pdf_prices_not_projected": retained,
                    "blocked_carriers": base["facts"]["custodes"]["blocked_carriers"]}


def snapshot(root, bundle, scope):
    folder, cache_sha, db_sha = PINS[scope]
    pair = root / "finish-20261212/continue-f5-set/run-integrated-01" / folder
    source = json.loads(verified_bytes(pair / "mfm_points.json", cache_sha))["source_snapshot"]
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.deserialize(verified_bytes(pair / "wh40k.sqlite", db_sha))
        connection.execute("PRAGMA query_only=ON")
        ledger = verify_ledger(None, source, connection=connection)
        if not ledger["equal"]:
            raise ValueError("ledger differs from pinned snapshot")
    pages = {}
    for slug in (*FACTIONS.values(), "orks"):
        page = source["pages"][slug]
        path = root / "f5-december-20261210/points" / f"{slug}.html"
        if scope == "history":
            path = (root / "f3/answer-quality-20261210/mfm-nov29/orks.html" if slug == "orks"
                    else bundle / "archive" / f"{slug}-mfm.html")
        raw = verified_bytes(path, page["sha256"])
        parsed = parse_source_page(raw.decode("utf-8"))
        if any(page[key] != value for key, value in parsed.items()):
            raise ValueError(f"unreconciled source: {slug}")
        pages[slug] = {"source": page["url"], "sha256": page["sha256"], "fetched_at": source["fetched_at"],
                       "captured_at": page.get("captured_at"), "effective_date": None, "source_row_count": len(page["rows"])}
    return source["pages"], {"db_sha256": db_sha, "cache_sha256": cache_sha, "ledger": ledger, "pages": pages}


def bind(rows, original):
    matches = [dict(row, ordinal=index) for index, row in enumerate(rows)
               if all(row[key] == original[key] for key in IDENTITY)]
    if len(matches) != 1:
        raise ValueError(f"expected one exact price for {original['unit']}: {original['models']}, {original['tier']}")
    return matches[0]


def project(index, doc, old, selected, provenance, scope):
    meta = doc["metadata"]
    slug = FACTIONS[meta["listing_id"]]
    previous = old[slug]
    if (meta["source"], meta["sha256"]) != (previous["url"], previous["sha256"]):
        raise ValueError("unbound November document")
    originals = [previous["rows"][ordinal] for ordinal in meta["ordinal"]]
    bound = [bind(selected[slug]["rows"], original) for original in originals]
    pattern = re.compile(r"(\d+) points\b")
    if list(map(int, pattern.findall(doc["page_content"]))) != [row["cost"] for row in originals]:
        raise ValueError("price text differs from November source")
    amounts = iter(row["cost"] for row in bound)
    text = pattern.sub(lambda match: f"{next(amounts)} points", doc["page_content"])
    subject = originals[0]["unit"]
    limitation = {"AURIC CHAMPIONS": "current enhancement carrier pending",
                  "CUSTODIAN GUARD SODALITY": "public preview only; final card unverified",
                  "AQUILA KILL TEAM": "current rule body unverified"}[subject]
    return {"page_content": text, "metadata": {**meta, **provenance[slug], "scope": scope,
            "status": "historical" if scope == "history" else "current", "mode": "matched_play",
            "parent_document_index": index, "ordinal": [row["ordinal"] for row in bound],
            "price_rows": bound, "limitation": limitation}}


def controls(pages):
    custodes = pages["adeptus-custodes"]["rows"]
    return {
        "custodes": [dict(row, ordinal=index) for index, row in enumerate(custodes)
                     if row["unit"] == "GYRFALCON JETBIKE SODALITY" or row["models"] == "per Praesidium Shield"],
        "aquila": [dict(row, ordinal=index) for index, row in enumerate(pages["imperial-agents"]["rows"])
                   if row["unit"] == "AQUILA KILL TEAM"],
        "orks": [dict(row, ordinal=index) for index, row in enumerate(pages["orks"]["rows"])
                 if row["unit"] in ("GUNWAGON", "RUNTHERD") or row["models"] in (
                     "Targetin’ Gizmos (Upgrade)", "Kaptin's Hat", "Dreadherder")],
    }


def verify_f6(root, december):
    receipts = root / "finish-20261212/complete-f6/receipts"
    receipt = json.loads(verified_bytes(receipts / "en-orks.json",
                         "85fedc4457bee1b54b9000996a33191d80d01a7fa1094089d6d1e5bde4d0985d"))
    raw = verified_bytes(receipts / "en-orks.body", receipt["sha256"])
    parsed = parse_source_page(raw.decode("utf-8"))
    if receipt["redirect"] != december["url"] or any(december[key] != value for key, value in parsed.items()):
        raise ValueError("F6 Orks capture differs from December source")
    return {**receipt, "matching_rows": len(parsed["rows"]), "released_rules_verified": False}


def build(root, output):
    if output.exists():
        raise FileExistsError(output)
    bundle = root / "f4/source-adoption-20261210/approved-stage-v1"
    prices, audit = inventory(bundle)
    old, history = snapshot(root, bundle, "history")
    current, points = snapshot(root, bundle, "points")
    docs = []
    for scope, pages, evidence in (("points", current, points), ("history", old, history)):
        docs.extend(project(index, doc, old, pages, evidence["pages"], scope) for index, doc in prices)
        audit[scope] = {**evidence, "controls_not_indexed": controls(pages)}
    corpus = b"".join((json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n").encode() for doc in docs)
    manifest = {**audit, "version": 1, "corpus_sha256": digest(corpus), "price_only": True,
                "current_cards_inserted": 0, "f6_orks": verify_f6(root, current["orks"])}
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / "prices"
        staged.mkdir()
        (staged / CORPUS).write_bytes(corpus)
        (staged / MANIFEST).write_bytes(json_bytes(manifest))
        staged.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.scratch, args.output)["corpus_sha256"])
