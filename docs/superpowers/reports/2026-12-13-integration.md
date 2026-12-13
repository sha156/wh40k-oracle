# December 13 integration and release limits

PRs #118–#121 merged. Of the first fifteen follow-ups, eleven meet their agreed scope. F3, F4, F5 and F6 still require source evidence or a release decision. Code publication, the website hotfix and the release of generated data have separate checks. The website retains its previously installed database, wiki and index.

## Verification scope

The full native suite on tree `4e0499a2d38cbb6478073afca19abf01132c1aed` passed 6,606 tests. The separately collected `tests/acceptance/f3_dated_sources.py` passed 19. Neither run had failures, errors or skips. All 10,017 retained input files and the source inventory matched before and after the checks.

Two focused native runs passed 650 and 127 tests, including seven new book-context checks and three new F6 source checks. Matching the recorded test IDs to the final collection confirmed passes for all 6,616 distinct tests across the runs, plus the 19 separate dated checks. The focused counts overlap. A clean export without the local assets passed 639 checks and skipped eleven, all of which passed with the assets present.

## Website

The public site accepts Black Library roster exports. It preserves the submitted total and shows the recomputed total against the installed points ledger. A redacted ten-unit example matched all 19 equipment lines and 21 components. Unmatched components now prevent a clean validation result. A price does not establish that every effect can be simulated.

Chat creates both opaque IDs before taking the request slot. It preserves a draft on setup failure and permits immediate retry on HTTP. The site uses its configured Sub2API route exclusively and suppresses provider and model names in the composer and retrieval-disabled response. A public chat request completed with six citations and no degradation. All 34 public endpoint hashes matched the staged responses.

The integrated frontend passed TypeScript, production export, 24 unit tests and 26 desktop/mobile browser cases. These browser cases used controlled chat streams and a copied database. Lint had one existing navigation warning in the Codex page. The public hotfix predates the new citation labels and the opt-in F10 integration.

## F3 search and answer quality

The Black Library refresh retained 1,125 vectors and regenerated two from corrected source identities. The undated `2904` record remains available to structured history only. The copied search store contained 3,403 entries before withholding 680 identities tied to eight historical PDFs. The resulting 2,723 entries include 1,596 other records. The reduced store is for verification only.

An in-process store swap used to return 14 withheld hits in the first 20 results. BM25 now includes document identity, metadata and text in its cache key. The same probe returned zero withheld hits after the swap. Both dense and sparse retrieval apply scope before ranking. Of the 754 [staged documents](f3-f4-pdf-adoption.md), only the two general documents qualify for ordinary search. The remaining material requires explicit scope and provenance review.

The December 10 Unicode benchmark used unchanged v3.7 gold. It recorded 95 correct, 15 partial and five wrong answers, 26 degraded responses and eight qualifying dated-source contracts out of 21. Rechecking all 115 saved observations and the 21 contracts did not produce a new benchmark score. Several dated card bodies are missing. An older price followed by an unmatched check does not establish deletion. Retain both dates and identify the original evidence.

Answer-quality sign-off and a reviewed, consistent live wiki and index remain open. The [wiki handoff](../../operations/f3-wiki-handoff.md) describes the copied baseline.

## F4 and F6 source boundaries

The December ledger supplies 28 price rows for eleven Custodes titles without complete current cards. Only Custodian Guard Sodality has a verified public preview among them. The [two printed corrections](f4-custodes-printed-errata.md) lack verified current records to attach to. Neither a price nor a similar historical title supplies the missing text.

[`scripts.stage_f3_f4_prices`](../../../scripts/stage_f3_f4_prices.py) keeps November evidence under history. The December copy has Superior Creation at 35, Guard at 230/260 and Aquila at 110/210. Gyrfalcon's higher tier starts at the third unit. The optional [v3.8 supplement](../../../benchmarks/v3_edition11/qa_gold_v3.8_custodes_supplement.json) contains twelve questions to check the price schedules and preview limits. Keep the original v3.7 comparison set unchanged.

The F6 recheck covered 42 updated PDFs and 1,516 pages. Two pages yielded no extracted text. Of the 58 unresolved cases in the [dated source register](../../../tests/fixtures/2026-12-13-f6-source-review.json), 53 lack evidence and five are contradicted. The [offline replay](../../../tests/test_f6_source_review.py) checks all 47 historical spellings, including the 25 accepted aliases, plus four wrong-faction responses. The importer binds source `214` to AM `000001396` and `598` to AdM `000000840` in either order. It keeps the reviewed names and uses English for unverified abilities. A date or faction mismatch must never promote historical material into a current result.

## F5 reproduction and rollback

The opt-in December v1 reproduction verified 1,740 input bindings, 14 restoration stages, 3,699 ledger rows and 1,271 comparisons. All 26 tables and 29,988 logical rows matched the retained warm copy. Physical SQLite hashes differ. The archive profile reproduces the earlier alias and lifecycle state. Ordinary builds retain the additional alias, nine F4 lifecycle decisions and corrected identities.

The scoped overlay includes nine approved fields across seven Agents rows. Exhibition of Slaughter has no verified current Periapt price. Its earlier 20 remains historical. Spectacle of Spite remains 25. Aquila retains a warning about its unverified current body.

Both the F6 and December copies produced 4,980 public wiki files each. The second pass matched the first byte for byte in both cases. Checking all 997 current unit pages per snapshot against the ledgers accounted for 1,884 F6 price rows and 1,904 December rows, including 528 repeat-unit prices and 109 equipment charges in December. The separate migration removed five incorrect links on each copy. Lint reported zero errors, one alias warning covering 596 groups and 905 entities, and 724 informational findings. The December copy's generated reports were refreshed before the recovery drill.

The split-path rehearsal recovered from all 30 interruption cases, rejected 46 drift or corruption probes and compared 19,930 files across the forward and reverse checks. Four SQLite checks passed. A Windows file lock stopped the operation safely and recovery succeeded after the handle closed. Production mounts, writer shutdown, backup restoration, application rollback and compatibility with a final search index still need verification. The copied rehearsal does not authorize installation.

## F8 and F10

The [project-local launcher](../../operations/f8-drift-archive.md) pins GNHF 0.1.53. Online and offline setup produced the same CLI and passed 18 tests each. The global installation was unchanged.

The semantic specialist stays off by default. In the independent bilingual set it selected all twelve eligible questions and deferred all twelve exclusions. Review verified sixteen decisions and 38 inline citations against seven distinct passages. The model classified the question only. Local retrieval, evidence checks and the chat stream produced the answers.

The initial classifier separately missed three of the four original multipart questions. The updated prompt clarifies the game's identity only when the user names the current edition and Core Rules. All four original questions then selected both requested decisions. Six additional exclusion controls all deferred. These ten follow-up probes are development checks. The independent set used identical input messages before and after this change.

On the corrected search copy, replaying the recorded decisions through the actual classifier and `/chat` reproduced all 24 independent outcomes. Each of the four originals produced two paragraphs and five inline references. For §05.04 the PDF displays page 19 and the index stores page 18. Display and export distinguish those locations without modifying the stored evidence. The specialist has not been enabled on the public site.
