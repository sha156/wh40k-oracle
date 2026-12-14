# F3 row 17 search quarantine, 13 December 2026

The localized Knight Ruinator card carries the superseded August Darkflame Lance profile. The December v1.3 replacements on EN page 27 and ZH page 9 remain under faction review. The candidate holds the entire localized card because its text and vector form one searchable document. Restoring eligible parts requires a reviewed replacement and a new inventory comparison.

`blacklibrary_searchable` excludes Black Library canonical ID `000004134`, source ID `1052` and legacy `毁灭者骑士` records missing the canonical ID. Ingestion, refresh, cached BM25 selection and FAISS search share this predicate. Explicit book selection also applies the hold. This decision grants zero new general items and makes no canonical correction.

The frozen `complete-f3-index/candidate.jsonl` entry at line 3190 records UUID `cefcf940-4418-4328-b68d-a46689b7ee4e`, text SHA-256 `2354c5319ebd8adabd64ba7f62aee79612ffb72a208c3d838b3680185e09615a` and vector digest `d274cf4a5d4a6cbb2be51f6f1d2c00d948886c099b6d8096db4458c68e554dbf`. Retain this entry and vector for audit when reconciling the next reduced index.

Both regression cases reproduced the original BM25 exposure. After the change, 12 tests passed in `tests/test_adoption_retrieval.py` with `-k 'row17 or quarantined or old_store or packet_filtered'`. The new cases inspect the sparse corpus and FAISS selection before ranking in general and explicit searches. Direct selection from `approved-stage-v1` returned one historical row 17 excerpt superseded on 9 December, one matched-play Storm excerpt, zero general row 17 excerpts and one general row 42 page per locale (EN and ZH).

## Structured and localized coverage

For canonical `000004134`, the coverage note distinguishes the June 13 mirror from the August 26 v1.2 summary superseded on December 9. Generated unit pages and entity responses use this note to label the retained row as historical. The v1.1 changelog keeps its own attribution. The replacement remains pending review.

Structured lookup removes the named row before counting and pagination. The agent card omits it from both languages. The calculation gate rejects requests requiring this unit's weapon fields, including reverse simulation. This gate operates at field level, so it also blocks calculations selecting other weapons on that unit. Defender-only requests without weapon fields retain their existing eligibility.

The focused run passed all 14 tests in `tests/test_superseded_profile_scope.py` and `tests/test_agent_weapon_lookup.py`. Both December renders and the packaged wiki show the historical warning. Ranking withheld the card on the restored, comparison and both reduced-index copies. Both local Docker rehearsals exercised the bilingual card on the warm and cold services. See the [integration report](2026-12-13-integration.md#f5-reproduction-and-rollback) for the deployment boundary.

The raw `load_zh_detail` loader and direct database readers still have the stored row. Verify any independent consumer before release. No replacement vector, current profile, unassisted model answer or production deployment was approved by these checks.
