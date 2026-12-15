# Chinese card text from 黑图书馆

The Codex and chat cards use the Chinese wording supplied by 黑图书馆. The website no longer generates translations for missing abilities. In Chinese mode, the reader can expand the original rules and switch the full card to English. Community entries have their own source label and capture date when available. The English card, numerical profiles and points still come from the structured database.

## Source and display

The previous import missed two kinds of evidence. A cached `能力` array could be empty even when the detail endpoint returned `powerDTOS`. A title comparison also discarded most Chinese entries because their names differed from the English titles. Across the installed copy, only 17 of 1,971 candidate Chinese entries survived that comparison.

The separate `blacklibrary` field carries an ordered community list. The normal ability array retains the original rows when this list is present. Reviewed bilingual projections, revised English-only rules and historical decisions remain separate. A failed or inconsistent capture cannot recover an older community ability or label through the same card. Generic Space Marines material cannot populate a chapter-specific card. An explicit points suffix in a community ability heading is omitted from display. A rule's numerical conditions and remarks stay intact.

The Chinese and English lists can describe different revisions. For example, Adrax has two Chinese entries from source 27, and Broadside has two from source 944. The Broadside original includes a third ability, `One Shot`. Readers can inspect all three. The capture date describes when the source was read. It does not establish when rules took effect.

## Coverage on December 15, 2026

The scan called the normal unit and faction APIs in both languages on a copy of the installed database and on each of the F5 and F6 staging databases. All three used the same language file. The F5 and F6 card inventories agreed on every ID, source and entry count. The figures for those two candidates apply to each separately.

| Evidence | Installed copy, cards | Installed copy, entries | F5 or F6, cards | F5 or F6, entries |
|---|---:|---:|---:|---:|
| Fresh 黑图书馆 detail responses | 864 | 1,893 | 877 | 1,913 |
| Existing same-faction Chinese detail | 2 | 5 | 2 | 5 |
| Reviewed Chinese projections | 2 | 8 | 2 | 8 |
| Any Chinese ability body | 868 | 1,906 | 881 | 1,926 |
| English originals only | 129 | | 129 | |
| Total cards and English rows | 997 | 2,200 | 1,010 | 2,254 |

The Chinese count measures cards with at least one body. English and Chinese ability lists may differ in length. No card displayed two community versions. The same 129 cards kept their English originals in all three scans. The first applicable reason was a different faction for 65 cards, missing detail for 31, review or revision controls for 20, chapter mismatch for nine, and no verified text for four. Prices, stats, invulnerable saves and numerical equipment profiles agreed across languages.

The first 862 source IDs came from existing database bindings. A further 36 listings yielded 18 independently verified bindings, including all 13 new Custodes and Ork cards. `REVIEWED_CARDS` binds each of the 18 to its own unit ID, faction, source ID and raw capture digest. English heading and chapter checks still apply. These bindings supply display text only.

Of 898 distinct source IDs, 877 passed. Seventeen lacked a verified response, two had empty detail and two had inconsistent ability identities. The rejected set includes `122` and `293` with entries from another faction, and `961` whose response belonged to another card. Nine pairs of Space Marines cards shared a source ID. The chapter check admitted only the generic member of each pair.

## Release procedure

1. For a repeatable build, use the retained combined game 2 snapshot and verify its manifest digest. For a new capture, use `scripts.fetch_blacklibrary_snapshot.Snapshot`. Select unique IDs bound to eligible current units and review supplemental listings separately against their exact English name, source faction, chapter and response ID. Exclude quarantined and revised English-only identities. Keep existing reviewed projections. Save `units.json` using `Snapshot.output`, call `fetch_details`, save `details.json` and checkpoint the manifest. Keep the sanitized `raw/unit-details` captures and failed request records. A new raw response digest needs a new review before updating `REVIEWED_CARDS`.
2. Run the offline command from the repository root with the repository interpreter. `$capture` is the completed capture directory and `$candidate` contains the candidate `wh40k.sqlite`.

```powershell
& .\.venv\Scripts\python.exe -m scripts.stage_blacklibrary_cards --snapshot $capture --output "$candidate\wh40k.blacklibrary.json"
```

3. Check the selected inventory, exclusions and output hash. Any recapture requires a new review of the exclusions and totals. After review, update `SNAPSHOT_SHA256`, `EXCLUDED_SOURCES` and the two `REVIEWED_CACHE` exceptions in `db_compile/blacklibrary_cards.py` as needed. The runtime checks the file bytes against the independent digest. An unreadable, altered or malformed file suppresses unverified community abilities and labels. Excluded source IDs remain blocked even when the file is absent. The chat tool and Codex select labels from the same version.

| Input or artifact | SHA-256 |
|---|---|
| Installed SQLite copy | `7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c` |
| Staged F5 SQLite | `b369f3fd7d978ab0673c47862cad7ceb7fe8ef4d6aac081e6080322bf741de93` |
| Staged F6 SQLite | `e46680556756eaedc4641631a952a2e56e5c727c5dd62f459e420efc6963e0d7` |
| Combined capture manifest | `d40e12a2e83a6876d1e16613fa94dc38e106709ccaa9dfb3b207639f0361062b` |
| `wh40k.blacklibrary.json` | `df7a09ca502ee1abe158ed9d61337bae03b1599b975e4c98dc90b5617529c7a0` |

4. Include the JSON digest and the paired database digest in the release manifest. Package the JSON beside the SQLite file in the read-only database mount. Back up and roll back the pair together. Without the JSON file the app can show vetted cached text, and coverage will differ. Keep the data files and captures outside Git.
5. Verify the real API in both language modes against the candidate. Check `000002100`, `000000433`, reviewed Guilliman `000000138`, both Enginseers, the 18 supplemental bindings, the 21 exclusions and the nine chapter pairs. Confirm that English abilities, prices and numerical profiles remain available and that source-only text has a visible community label. Recheck the same cases after deployment.

These checks describe a candidate. Release approval and live coverage are separate.
