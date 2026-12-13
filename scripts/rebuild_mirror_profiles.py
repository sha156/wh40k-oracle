"""Reconstruct the pinned historical profile manifest from a retained export."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import sqlite3

from db_compile import build, schema
from db_compile.mirror_profiles import _PROFILE_SHA256, ability_fingerprint, profile_fingerprint


RECEIPT_SHA256 = "fe499373aa8bf51f027366231417327e244bbb79f0b9f3eb8406397a11d764ce"
EXPORT_URL = "https://wahapedia.ru/wh40k10ed/"


def verified_inputs(archive: Path) -> dict:
    receipt = (archive / "manifest.json").read_bytes()
    if hashlib.sha256(receipt).hexdigest() != RECEIPT_SHA256:
        raise ValueError("Unexpected historical export receipt")
    records = {row["file"]: row for row in json.loads(receipt)}
    names = set(build.EXPECTED_CSV).difference(build.KNOWN_MISSING) | {"Enhancements.csv", "Last_update.csv"}
    hashes = {}
    for name in sorted(names):
        record = records[name]
        data = (archive / name).read_bytes()
        hashes[name] = hashlib.sha256(data).hexdigest()
        if not (record["status"] == 200 and record["content_type"] == "text/csv"
                and record["url"] == record["final_url"] == EXPORT_URL + name
                and record["size"] == len(data) and hashes[name] == record["sha256"]):
            raise ValueError(f"Historical export does not match the receipt for {name}")
    heading, timestamp = (archive / "Last_update.csv").read_text("utf-8-sig").splitlines()
    updated = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S|").date()
    if heading != "last_update|" or any(
        parsedate_to_datetime(records[name]["last_modified"]).date() != updated for name in names
    ):
        raise ValueError("Historical export dates disagree")
    return dict(edition="10", export_updated=updated.isoformat(), receipt_sha256=RECEIPT_SHA256,
                input_sha256=hashes)


def reconstruct(archive: Path) -> bytes:
    manifest = verified_inputs(archive)
    report = build.BuildReport()
    with closing(sqlite3.connect(":memory:")) as conn:
        for ddl in schema.ALL_DDL:
            conn.execute(ddl)
        cursor = conn.cursor()
        identities = build._insert_datasheets(cursor, build._read_csv(archive / "Datasheets.csv", report), {})
        models = build._insert_models(cursor, build._read_csv(archive / "Datasheets_models.csv", report))
        equipment = build._insert_weapons(cursor, build._read_csv(archive / "Datasheets_wargear.csv", report))
        if (identities, models, equipment) != ((1712, 0), 1817, 9307) or report.unreconciled():
            raise ValueError("Unexpected historical import counts")
        conn.execute("CREATE INDEX models_by_unit ON models(unit_id)")
        conn.execute("CREATE INDEX equipment_by_unit ON weapons(unit_id, id)")
        manifest["profiles"] = {
            unit_id: fingerprint for unit_id, in conn.execute("SELECT id FROM datasheets")
            if (fingerprint := profile_fingerprint(conn, unit_id))
        }
    data = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if hashlib.sha256(data).hexdigest() != _PROFILE_SHA256:
        raise ValueError("Reconstructed profiles differ from the reviewed snapshot")
    return data


def reconstruct_abilities(archive: Path) -> bytes:
    """Keep linked core parameters separate from the named per-unit rule text."""
    verified_inputs(archive)
    names = {row["id"]: row["name"] for row in build._read_csv(archive / "Abilities.csv")}
    bodies = defaultdict(list)
    parameters = defaultdict(list)
    for row in build._read_csv(archive / "Datasheets_abilities.csv"):
        identity = row["datasheet_id"]
        name = row["name"].strip()
        if name:
            bodies[identity].append({"name_en": name, "text": row["description"]})
        elif row["type"] == "Core" and row["parameter"]:
            if row["model"] or row["description"]:
                raise ValueError("Cannot discard a core ability restriction")
            parameters[identity].append([names[row["ability_id"]], row["parameter"]])
    if (len(bodies), len(parameters), sum(map(len, parameters.values()))) != (1709, 900, 1016):
        raise ValueError("Unexpected historical ability counts")
    rows = {identity: [ability_fingerprint(bodies.get(identity, [])), parameters.get(identity, [])]
            for identity in bodies.keys() | parameters.keys()}
    entries = [f"  {json.dumps(identity)}: {json.dumps(rows[identity])}" for identity in sorted(rows)]
    return ("{\n" + ",\n".join(entries) + "\n}\n").encode("utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--abilities", action="store_true", help="Check the separate historical ability links")
    parser.add_argument("--output", type=Path, help="Write to a new file after verifying the pinned digest")
    args = parser.parse_args()
    if args.abilities:
        from db_compile.mirror_profiles import _ABILITY_SHA256

        data = reconstruct_abilities(args.archive)
        if hashlib.sha256(data).hexdigest() != _ABILITY_SHA256:
            raise ValueError("Historical ability links differ from the reviewed snapshot")
    else:
        data = reconstruct(args.archive)
    if args.output:
        with args.output.open("xb") as stream:
            stream.write(data)
    records = json.loads(data)
    count = len(records) if args.abilities else len(records["profiles"])
    print(f"Verified {count} historical records, SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
