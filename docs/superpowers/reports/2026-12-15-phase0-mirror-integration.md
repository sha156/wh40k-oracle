# Phase 0 mirror integration checks

December 15, 2026

The offline rehearsal combined the approved pricing, retrieval, chat and Chinese card changes with the staged Custodes and Ork records. The checks use copies. Release acceptance still requires a clean run on the merged revision, a complete wiki and search index, fresh answer grading and the website probe.

## Integration findings

The first combined wiki lookup returned an old price from a page with per-field attribution. The reproduced fixture had 99 in its wiki, 265 in its stored projection and 280 in the current ledger. Both exact lookup and search now refresh the composition and tier evidence before returning the page. The rule body keeps its own sources. A repeated source note can be omitted from a long model message when the page already contains the entire note.

The existing roster import used the earlier Prosecutors and Vigilators identities. Once the new cards were present, a competing-name check suppressed three independently priced roster entries. The retained ten-unit export fell from 2,000 to 1,850. The roster adapter now accepts the two existing mappings only when the staged identities, bilingual heading evidence and ledger pass their checks. It leaves the imported IDs intact. The 5-, 4- and 5-model entries returned to 50, 45 and 55 points. Bearer eligibility for the three upgrades remains unverified.

The preview evidence filter now distinguishes a question about buying fewer units from a request for a defensive save. It evaluates the words following “save on” within the same clause, treats explicit roll thresholds such as “2+ or 3+”, “2+ rolls” and “a two plus even in cover” as defensive requests, and keeps bare quantities such as “two” in savings questions price-only. The mixed response keeps both the price and the requested preview evidence. The price-only response keeps its official price sources.

The first combined review found two gaps. The model could receive an empty exact wiki result even when the tool returned the full page. Both exact lookup paths now group the same field citations and retain the full text and price schedule. A unique Chinese enhancement title also takes precedence over spelling suggestions in search. Exact unit identities and reviewed ambiguities retain priority. The defensive roll filter now recognizes spelled-out thresholds and distinguishes “save on a 2+” from “save on 2+ units.”

## Offline evidence

| Check | Result |
|---|---|
| Combined fast tests with retained R7 and November price inputs | 2,446 passed, zero skipped |
| Bilingual price and staged-card integration | 190 passed on the combined copy |
| Price and profile question replay before integration | 492 checks passed across two tools and two staged databases |
| Revised chat replay | 298 checks each on the combined copy, F5 and F6, plus 220 on the price-only predecessor |
| Roster regression | Passed on F5, F6, the earlier staging copy, the price-only copy and the combined database |
| Full wiki message check | Both `get_entity` and `search_wiki` preserved 40 staged bodies and all 13 unit price schedules |
| API to rendered and restored cards | 26 views of 13 units, 134 source records |
| Direct simulation | Both sides' sources visible on success and on an incomplete selection |
| December ledger | 3,699 point rows, 335 detachment entries and 1,010 current unit schedules |
| Bilingual card scan | 881 cards with Chinese ability text, 129 with English originals, matching stats and prices |
| Chinese text capture | 877 accepted source records, 21 exclusions and 1,913 staged ability entries |
| Defensive-save scope regression | 57 focused tests, 190 localized integration tests and 1,114 staged replay controls passed |

Run `tests/test_current_price_consistency.py` and `tests/test_roster_black_library.py` for the pricing regressions. The separate `tests/integration/custodes_localized_prices.py` needs `CUSTODES_CAPTURE_DIR`, `CUSTODES_PRICE_DB` and the staged wiki under `CUSTODES_STAGED_WIKI` for its full coverage. Use the price-only predecessor without the wiki to exercise the earlier schema.

The December 13 ledger lists Trajann Valoris at 280 and Roboute Guilliman at 430. The previous 415 for Guilliman belongs to the earlier capture. Keep the frozen answer benchmark and its dates unchanged when reporting any discrepancy.
