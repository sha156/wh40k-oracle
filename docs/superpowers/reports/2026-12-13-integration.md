# December 13 integration and release limits

PRs #118–#121 merged. Of the first fifteen follow-ups, eleven meet their agreed scope. F3, F4, F5 and F6 still require source evidence or a release decision. Code publication, the website hotfix and the release of generated data have separate checks. The website retains its previously installed database, wiki and index.

## Verification scope

The chat and citation tree `5f2b87a99a9e53c1fc881fd266da85f0faacd65d` passed all 6,714 collected native tests. The retrieval revision adds 25 tests. Its three direct-subject cases first failed on the preceding code. The revised module passed all 35 checks, including stale source identities and conflicts outside the retrieval pool.

The final code and test tree `5a905a8be58d06ead0fb4aa7b94dbfed668222f1` passed all 6,739 native tests without failures, errors or skips. The five disjoint batches covered 2,402 focused tests, 4,269 remaining tests, 22 authority pipeline tests, 41 CLI tests and five wiki handoff tests. Their recorded IDs exactly matched the full collection. The only subsequent changes were to this report and the release plan.

Separately collected checks passed 19 dated-source tests and 35 adoption tests. The same 29 localized pricing tests passed against each of the warm and cold copies. All 10,017 retained input files and the source inventory matched after verification. An earlier attempt without checkout-local PDFs skipped 81 tests and is excluded from these counts.

## Website

The public site accepts Black Library roster exports. It preserves the submitted total and shows the recomputed total against the installed points ledger. A redacted ten-unit example matched all 19 equipment lines and 21 components. Unmatched components now prevent a clean validation result. A price does not establish that every effect can be simulated.

Chat creates both opaque IDs before taking the request slot. It preserves a draft on setup failure and permits immediate retry on HTTP. The site uses its configured Sub2API route exclusively and suppresses provider and model names in the composer and retrieval-disabled response. A public chat request completed with six citations and no degradation. All 34 public endpoint hashes matched the staged responses.

The integrated frontend passed TypeScript, production export, 24 unit tests and 26 desktop/mobile browser cases. These browser cases used controlled chat streams and a copied database. Lint had one existing navigation warning in the Codex page. The public hotfix predates the new citation labels and the opt-in F10 integration.

## F3 search and answer quality

The Black Library refresh retained 1,125 vectors and regenerated two from corrected source identities. The undated `2904` record remains available to structured history only. The copied search store contained 3,403 entries before withholding 680 identities tied to eight historical PDFs. That left 2,723 entries. Removing nine retired identities and substituting the two approved language versions of Universal Rules Updates yielded 2,714 entries. A further 1,438 chunks need source review. The 1,276-entry diagnostic store excludes them all.

An in-process store swap used to return 14 withheld hits in the first 20 results. BM25 now includes document identity, metadata and text in its cache key. The same probe returned zero withheld hits after the swap. Both dense and sparse retrieval apply scope before ranking. Of the 754 [staged documents](f3-f4-pdf-adoption.md), only the two general documents qualify for ordinary search. The remaining material requires explicit scope and provenance review.

The December 10 Unicode benchmark used unchanged v3.7 gold. It recorded 95 correct, 15 partial and five wrong answers, 26 degraded responses and eight qualifying dated-source contracts out of 21. Rechecking all 115 saved observations and the 21 contracts did not produce a new benchmark score. Several dated card bodies are missing. An older price followed by an unmatched check does not establish deletion. Retain both dates and identify the original evidence.

On a restored copy of the public site's 3,404-entry index, the new code selected 2,722 eligible entries. All 115 queries ran with recorded query vectors and the normal hybrid ranking. None of the 920 results came from the eight excluded PDFs. Forty-seven queries still returned 81 results from sources awaiting review. The same queries ran against both December builds with the reduced diagnostic index and returned identical ordered results.

The first title experiment promoted a different faction's card because a title appeared unique inside the retrieved candidates. The revised search checks the original subject against names and aliases across the database. A second name in parentheses must agree. Source ID, both faction fields, both English names, the Chinese title and current membership must match. It moves a single existing Black Library card within positions already held by that source. PDF passages keep their positions. Explicit book filters, section requests and external rerankers keep their own ordering.

Of 115 questions, 96 specify a target ID and 91 of those have a record in the candidate indexes. The following counts measure whether search returned the target. The answer generator did not run.

| Index | Target in first eight before | After | Target first before | After | Results under review |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,714 entries | 71 | 74 | 36 | 54 | 82 across 48 questions |
| 1,276 entries | 68 | 72 | 28 | 49 | 0 |

No measured target moved down within either index. All 450 ambiguous spellings on each database were refused by the title check. All 115 ordered results on the older restored index stayed unchanged. Removing the 1,438 pending chunks still changed 100 lists, including 52 with no directly removed hit. After the correction, 22 first results changed between the two index sizes, down from 29. Questions 20 and 74 still lost their intended records from the first eight. The short name `仲裁者` fits multiple entries and the reviewed Tyranids heading is `巨噬兽`. The benchmark wording alone does not authorize `吞噬兽` as an alias.

The [source review](f3-f4-pdf-adoption.md#december-13-review) distinguishes overlapping pages, superseded excerpts and general search permission. Adding 465 English pages under a restricted review scope left all 920 diagnostic results unchanged. The [wiki handoff](../../operations/f3-wiki-handoff.md) describes the copied baseline. Answer-quality acceptance and coordinated publication of an approved search index and wiki remain open.

## Historical evidence

The archived tenth-edition mirror records an update on June 13, 2026. Reconstruct both manifests from the retained export, including `manifest.json` and the original CSVs. Each command checks the input receipts and output hash. Neither writes a file by default.

```powershell
& $Py -B -X utf8 -m scripts.rebuild_mirror_profiles $Archive
& $Py -B -X utf8 -m scripts.rebuild_mirror_profiles $Archive --abilities
```

Each manifest contains 1,711 identities. Of the 1,721 database identities on each corrected copy, 1,654 match the English model and equipment fingerprint, including the original faction and source link. Of those, 1,596 also match the ordered ability rows, supporting 928 parameter links. A historical citation identifies the subject by faction and ID. A generic wiki bibliography cannot supply the profile date. The date applies only to the verified historical fields. It gives no publication date for a Codex, translation, price or later amendment.

The offline checks measure different parts of the answer path.

- **Known identity or keyword.** The 47 search cases and 21 dated contracts overlap in six places. All 62 distinct questions produced cited evidence through the chat stream with synthesis forced to fail. Comparing the wire payloads, rendered text, citations, CSVs and SQLite rows supplied 73 content checks per copy. Both copies returned byte-identical observations.
- **Literal names.** For all 20 previously partial or wrong answers, a scripted first tool call used the name in the question without injecting a canonical ID. Eight returned the expected identity, two returned the named glossary page and one listed prices for four factions. Four needed a choice among candidates and five remained unresolved. The fallback now preserves those nine lookup outcomes. It keeps spelling guesses separate from verified results.
- **Lookup followed by search.** On both December copies, the nine unresolved or ambiguous lookups preserved their warnings before the retrieved passages. All 72 passage positions per copy matched the earlier retrieval run. A successful lookup of another unit used to hide the unresolved name. In 14 mixed comparisons and nine searches, all 23 streams now preserve the warning before and after formatting. The suggestion-only case never presents a guess as an identity.
- **All 115 questions.** Scripted first actions and a forced synthesis failure produced cited tool evidence on 114 questions per copy. The faction inventory answer preserves the local count, records on the current page, two separately dated points lists and the shared-card rule. The other 114 streams stayed byte-identical after this repair. For question 119, the invented name remained unresolved with no structured citation. A separate fallback using actual retrieval kept the unresolved-name warning and identified three passage references without attributing a card to the invented name.

The final ranking revision reproduced all 115 structured streams and all 23 mixed streams on each December database. The tests supply the tool choice and, in many cases, an ID. They cannot measure unassisted answer accuracy or change the paid benchmark score.

## F4 and F6 source boundaries

The December ledger supplies 28 price rows for eleven Custodes titles without complete current cards. The eleven verified Chinese headings match their English schedules on both copies. An older ledger, a changed schedule or a conflicting local name prevents the localized lookup. Only Custodian Guard Sodality has a verified public preview among them. Price-only requests exclude the preview. Mixed questions may cite it separately. The [two printed corrections](f4-custodes-printed-errata.md) lack verified current records to attach to.

[`scripts.stage_f3_f4_prices`](../../../scripts/stage_f3_f4_prices.py) keeps November evidence under history. The December copy has Superior Creation at 35, Guard at 230/260 and Aquila at 110/210. Gyrfalcon's higher tier starts at the third unit. The optional [v3.8 supplement](../../../benchmarks/v3_edition11/qa_gold_v3.8_custodes_supplement.json) contains twelve questions to check the price schedules and preview limits. Keep the original v3.7 comparison set unchanged.

The F6 recheck covered 42 updated PDFs and 1,516 pages. Two pages yielded no extracted text. Of the 58 unresolved cases in the [dated source register](../../../tests/fixtures/2026-12-13-f6-source-review.json), 53 lack evidence and five are contradicted. The [offline replay](../../../tests/test_f6_source_review.py) checks all 47 historical spellings, including the 25 accepted aliases, plus four wrong-faction responses. The importer binds source `214` to AM `000001396` and `598` to AdM `000000840` in either order. It keeps the reviewed names and uses English for unverified abilities. A date or faction mismatch must never promote historical material into a current result.

## F5 reproduction and rollback

The final opt-in December v1 reproduction verified 1,744 input bindings, 14 restoration stages, 3,699 ledger rows and 1,271 comparisons. All 26 tables and 29,988 logical rows matched the retained warm copy. Physical SQLite hashes differ. The archive profile reproduces the earlier alias and lifecycle state. Both corrected copies retain the additional alias, nine F4 lifecycle decisions and corrected identities. They agree on 29,998 logical rows.

The scoped overlay includes nine approved fields across seven Agents rows. Exhibition of Slaughter has no verified current Periapt price. Its earlier 20 remains historical. Spectacle of Spite remains 25. Aquila retains a warning about its unverified current body.

Both the F6 and December copies produced 4,980 wiki files each, including generation records and reports. The second pass matched the first byte for byte in both cases. Checking all 997 current unit pages per snapshot against the ledgers accounted for 1,884 F6 price rows and 1,904 December rows, including 528 repeat-unit prices and 109 equipment charges in December. The separate migration removed five incorrect links on each copy. Lint reported zero errors, one alias warning covering 596 groups and 905 entities, and 724 informational findings. The December copy's generated reports were refreshed before the recovery drill.

The final December wiki inventories agree on 4,980 files and 4,929 indexed pages. The audit covered all 363 overlapping paths under review and 25 December-only paths. It also identified source HTML on 32 pages. Both API copies returned clean bilingual card payloads for those records and Aquila. Editorial acceptance remains separate from the automated comparison.

The website's packaging rules exclude six internal files. The resulting 4,974-file wiki retains every one of the 4,973 previously packaged paths and adds the Dreadherder page. Compared with the restored website, 147 files match byte for byte, 4,126 Markdown files differ only in frontmatter after newline normalization, 699 differ in body text and one JSON index changed. These counts use the restored website as the baseline. The 388-path editorial review used the earlier paired renders.

With both search files included, the split-path rehearsal recovered from 42 interruption cases, rejected 54 drift or corruption probes and completed 19,938 file comparisons and four SQLite checks. Three double-lock cases verified intermediate recovery states. A restored backup matched all 4,976 mounted public assets.

The network-disabled local Docker rehearsal used read-only mounts and a local dependency image. All 20 predecessor responses matched after rollback. The two December copies agreed on all 31 candidate responses. Repeating all five stages with only the website's 4,974 packaged wiki files produced identical results. The example roster retained ten units, 26 models, 19 equipment lines and 21 components. It recalculated to 1,955 against the restored data and 2,000 on both December copies. One `upgrade_bearer_unverified` warning remains. Retrieval and external inference were disabled in Docker. The separate search replay used the full local retrieval stack.

The December 10 decision withheld live installation. A December 13 read-only check confirmed the existing API and web images, four read-only mounts, the backup inventory and five public response hashes. No other running container had a writable mount at the checked paths. At release time, check the target again, quiesce all writers, verify the candidate production image and recovery on the production layout, and approve a compatible index and wiki. The local checks did not change the public deployment.

## F8 and F10

The [project-local launcher](../../operations/f8-drift-archive.md) pins GNHF 0.1.53. Online and offline setup produced the same CLI and passed 18 tests each. The global installation was unchanged.

The semantic specialist stays off by default. In the independent bilingual set it selected all twelve eligible questions and deferred all twelve exclusions. Review verified sixteen decisions and 38 inline citations against seven distinct passages. The model classified the question only. Local retrieval, evidence checks and the chat stream produced the answers.

The initial classifier separately missed three of the four original multipart questions. The updated prompt clarifies the game's identity only when the user names the current edition and Core Rules. All four original questions then selected both requested decisions. Six additional exclusion controls all deferred. These ten follow-up probes are development checks. The independent set used identical input messages before and after this change.

On the corrected search copy, replaying the recorded decisions through the actual classifier and `/chat` reproduced all 24 independent outcomes. Each of the four originals produced two paragraphs and five inline references. For §05.04 the PDF displays page 19 and the index stores page 18. Display and export distinguish those locations without modifying the stored evidence. The specialist has not been enabled on the public site.
