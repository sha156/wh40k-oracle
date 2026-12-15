# Plan: the best answer to every 40K question

**Date:** 2026-12-15. **Status:** proposal for the owner's approval.
**Inputs:** five reviews in `D:/Project/f-scratch/review-20261215/`:
- `01-answer-engine.md`
- `02-data-layer.md`
- `03-evaluation.md`
- `04-product-ops.md`
- `05-live-probe.md`, with 20 live questions and their JSON captures.

**Owner's goal:** players get the best possible answer to any Warhammer 40K question, in Chinese, by whatever method works. A "correct process" matters less than a right, useful answer.

## 1. Where we are

### Measured on the live site

These are the 20 real questions put to http://117.72.200.170:8100 on 15 Dec.

| Result | Count |
|---|---:|
| Correct | 8 (only 4 without a warning banner) |
| Partial | 5 |
| Refused / "not found" | 7 |
| Wrong | 0 |

- **Latency:** median 42 s, maximum 143 s. Nothing appears on screen until the whole answer is finished.
- **The data was available for every refusal.** Each of the 7 refusals concerned facts that are in our own data:
  - the 7 T'au and 8 Imperial Knights detachments, in the official MFM catalogue;
  - the charge rules, in core rules §11;
  - the Sonic blaster profile, under 音爆战士 rather than the 噪音战士 the user typed;
  - the three Crisis XV8 cards;
  - Necron points for a roster.

**The main problem is not missing knowledge. The system gives up, or reaches the wrong record, when the answer is there.**

### Root causes

1. **A lookup miss ends the turn.** `agent/loop.py` (`_EMPTY_CHECKS`, `_fallback`) replaces the agent's work with a plain document search, which throws away results it already had (01 §1). This caused the XV8, T'au, Knights and Necron-roster failures.
2. **Names resolve differently in each tool.** Model codes (XV8) and short forms (基利曼, 噪音战士, 死灵) miss. The alias table can map a spelling to only one unit (01 §4, 02 aliases).
3. **No tool answers list questions:** detachments, stratagems by phase or CP, FAQ and errata, rule sections by number (01 §2, 02 "How knowledge reaches chat").
4. **A second model rewrites every answer.** It failed in 4 of 20 cases (raw Markdown plus a banner) and can change numbers that were already checked (01 §5, 04 #1).
5. **The data is stale and inconsistent.**
   - The weekly capture broke on 13 Dec because two rules pages were treated as price pages.
   - 743 of 3,555 prices have changed since our snapshot.
   - Trajann Valoris shows 135, 265 or 280 points depending on the tool.
   - 74 removed stratagems and enhancements are still searchable (02 findings 1–3).
6. **Chinese rule text is missing.** 996 of 997 units have Chinese names, but no ability text in the database is in Chinese. 1,784 reference translations are ready on a branch (02 "Chinese coverage").
7. **We measure the wrong thing.**
   - The benchmark scores a different path from the website: 25 of 115 answers were rescued by a re-answer the site never shows.
   - 78 of 115 questions are stat lookups.
   - The grader is the same model family as the answerer.
   - Dated-source rules turned a factual 100/8/7 into 87/21/7 (03 findings 1–4).
8. **No real streaming, no feedback, almost no traffic:** about 7 users in 2 days, so there's no usage data to learn from (04, 03 "Continuous live measurement").

## 2. What "best answer" means

The primary measure is **useful, correct resolutions per question**. An answer counts when:
- every essential claim is correct;
- no number is invented;
- usefulness scores at least 3 out of 4;
- it is natural Chinese, or the user's language (03 "Proposed scorecard").

| Measure | Today | Target before switching engines |
|---|---|---|
| Live 20 questions correct and useful | 8, only 4 clean | ≥ 17, no banners |
| Invented numbers | none seen | 0 (any one is a hard fail) |
| Refusals when the data exists | 7 of 20 | ≤ 1 of 20 |
| First visible text | at the end (median 42 s) | ≤ 3 s |
| Complete answer | median 42 s, max 143 s | median ≤ 25 s, p95 ≤ 60 s |
| Age of current prices | 16+ days, capture broken | ≤ 7 days, with an alert on failure |
| Card ability text in Chinese | about 0% | ≥ 90%, labelled as reference translation, original one tap away |

When the 240-task evaluation exists (§4.3), its hidden-set score becomes the headline number.

## 3. Principles

These replace the accumulated rules.

1. **Answer first.** A miss is information, not an exit.
   - Try another spelling, another tool, then a web search.
   - Only then ask one precise question with choices, or give the partial answer and say exactly what is missing.
2. **Facts come from evidence.** Every number, cost, characteristic, range and rule wording must come from a tool result or a page fetched in this turn, checked automatically. Explanations, tactics and lore may come from the model, labelled 「推断」 (see D1).
3. **One version of each fact.** Database, wiki, search index and translations ship together under one release ID. Current questions read current data; history is used only when asked for.
4. **Labels, not blockers.** Claims are marked 官方, 官方预览, 社区镜像, 网络 or 推断. Conflicts are shown with dates rather than hidden.
5. **Measure what users see.** Evaluate through the same API path as the website.
6. **Small, reversible steps.** Use a feature flag, paired A/B tests and one-command rollback.

## 4. Target design

### 4.1 Answer engine v2

**One agent writes the answer.** Astra 6.3 receives the question, session history and context.

**Tools return typed outcomes** (`matched`, `ambiguous` with candidates, `not_found`, `unavailable`). Everything found goes into one evidence store for the turn, and nothing is discarded. There's no forced fallback. The turn has a budget of about 10 tool calls and 60 s, then answers with whatever is verified. Independent lookups run in parallel.

**Tools:**

| Tool | Status |
|---|---|
| `resolve`: one resolver every tool shares. Order: exact name, then reviewed alias (model codes, nicknames, Chinese short forms), then candidates with faction. Exact identity is still required before a number is attributed. | Change |
| Unit card, weapons, abilities, keyword definitions | Keep |
| Points: current MFM ledger only, with history on request | Change |
| `faction_catalogue` (list and detail): detachments, stratagems, enhancements, filtered by faction, phase, CP and target. Backed by `official_mfm_detachments`, so T'au gives 7 detachments and the wider inventory is labelled separately. | New |
| `rules_lookup`: core-rule section by number or topic, plus FAQ and errata from the Core Rules and Update Log pages (parser from 5.0.1) | New |
| `rag_search`: deliberate corpus search, with a removed-rule filter | Keep |
| `web_search`: Sub2API built-in search, cited and labelled, for unknown names, new releases and missing rule bodies. Never overrides current official data. Start from branch `feat/agent-web-search`. It runs as its own nested `/responses` request (tested working on 15 Dec), so the agent loop doesn't need the gateway to mix local function tools and built-in search in one call. | New |
| Simulator, roster calculate/validate: accept candidate IDs and return their reports as evidence | Change |

**The agent writes the final answer once:** a short answer first, then details, then sources, with evidence IDs beside claims. A deterministic renderer builds cards, tables and links. The second model pass (`web_api/structurer.py`) leaves the default path.

**Grounding check.** Each number in the answer must match a number in the evidence for the same entity. On a mismatch the agent gets one repair turn; after that, the claim is marked 「未核实」.

**Reasoning effort.** Keep low for direct lookups. Use medium for multi-step planning and synthesis if the A/B test in step 5.2.6 shows a gain.

**Real streaming.** Show an acknowledgement at once, then stage progress (「正在查询 XV8…」), then the final text as it streams. Enforce a deadline, and stop paid calls when the user disconnects.

### 4.2 Data

- **Capture.** Route the Core Rules and Update Log pages to a rules importer, and keep the strict checks for the 30 price pages. Apply the December prices. Raise an alert whenever the weekly run fails.
- **Release bundle.** Database, wiki, FAISS index, translations and a manifest share one release ID. Every tool reads current fields from the price ledger. Wiki prices are generated from the same release.
- **Removed rules** are filtered out when read, not just when navigating.
- **Aliases become many-to-many**, each with its source and validity.
  - Model codes come from card names (`XV8` gives three cards; `XV85`, `XV86` and `XV88` stay separate).
  - Add reviewed nicknames and Chinese short forms.
  - Never hard-code a benchmark's own spellings.
- **Chinese.** One translation table keyed by ID and source-text hash, using the 1,784 translations. Official GW Chinese wins over a reference translation, and the original is one tap away. A changed source text falls back to English until it's re-translated.
- **Finish the pending imports:** F3 source adoption (#123) and the Custodes/Ork mirror import (#124, with 「社区镜像，非官方」 labels).

### 4.3 Measurement

- **Evaluation v4.** 240 tasks in 12 categories (03 §"A 240-task evaluation"). Start with a 60-task development set built from:
  - the 20 live-probe questions;
  - the 30 starter tasks in 03;
  - every confirmed live failure.

  Each reference answer lists its essential claims.
- **Runner** goes through `/chat/sync`, the same path as the website. It saves the exact visible answer, latency and cost.
- **Grading:**
  - deterministic checks for numbers, sets and totals;
  - an independent semantic grader (see D2);
  - a 40-answer calibration set (see D6).
- **Old benchmark.** The 115-question set stays as a historical series, not the headline. Dated-source checks become a separate audit.
- **Tests.**
  - A fast tier (03 "Two tiers": 2,226 tests, 2–4 minutes) runs on every change.
  - The full suite runs nightly and before each release, one at a time.
  - Tests that require the old exits (`tests/test_agent_loop.py:346,510,555`, `tests/test_agent_tools.py:509,632`) are rewritten as behaviour tests.

### 4.4 Product and operations

- **Feedback.** Every answer gets 「有帮助」/「没帮助」 buttons, optional reason chips and an answer ID.
  - Outcome counters are always recorded, without question text.
  - Question text is kept only when the user chooses to share it (see D4).
  - Add a private review queue.
- **Chinese throughout.** Chinese UI labels and Chinese error messages. The simulator handoff carries both units and the phase.
- **Release.** Build on the server, then smoke-test a real lookup, a card, a simulation, a roster total and the stream. Switch in a short window, keep a one-command rollback, and have readiness report the release ID (04 "Proposed release path").

## 5. Roadmap

### Phase 0: fix what's broken today (about 2–3 days, ends with live release R1)

1. Fix the MFM capture and build the December prices (743 changes) on a copy. Check that Trajann shows 280 through every tool and browser view, and that Pallas tiers are right at each army quantity.
2. Filter removed rules. Produce one release manifest so the wiki, database and index agree.
3. Finish and merge #123 (F3 index) and #124 (mirror import). The review fixes are on branch `save/f4-f6-mirror-staging-rebased-20261215`; it needs a fresh re-review.
4. Merge the Chinese ability translations and UI labels (`feat/zh-codex-and-detachments`).
5. Quick engine fixes that don't wait for v2:
   - expose the detachment list from `official_mfm_detachments`;
   - add model-code and short-form aliases;
   - make an identity miss stop discarding the other results.

   These target 5 of the 7 refusals.
6. Build on the server, smoke-test, install (the 15 Dec approval covers this once all gates pass), and keep rollback ready.

**What R1 contains:**
- the installed F6 database and detail pair;
- the F5 overlays;
- #123 and #124 from steps 3 and 4;
- the 13 Dec prices.

Build it in one pass with the normal `db_compile build` from `main` on a copy, and regenerate the wiki and index from that same build. Keep the owner rulings in memory (Periapt, Aquila, the mirror labels).

**Exit:** the live 20-question probe scores ≥ 14 correct, prices are current and Trajann is consistent everywhere.

### Phase 1: the yardstick (about 2 days, overlaps Phase 0)

1. Build the evaluation v4 development set (60 tasks) and the `/chat/sync` runner, recording answers, latency and cost.
   - A worker drafts each reference answer from local evidence and official pages, citing the source span.
   - A second worker derives the same answer independently.
   - Disagreements go to the owner, or are marked unresolved.
   - Engine output never serves as its own reference.
2. Add the deterministic checkers, the independent grader and the 40-answer calibration.
3. Take a baseline of production after R1.
4. Run the fast test tier in CI.

### Phase 2: engine v2 behind a flag (about 5–7 days)

1. Typed tool outcomes and a shared evidence store. Remove the `_EMPTY_CHECKS` exits.
2. One resolver shared by all tools, many-to-many aliases, and candidates shown to the user.
3. New tools: `faction_catalogue`, `rules_lookup` (with the FAQ/Update Log importer from step 0.1) and `web_search`.
4. One author, a deterministic renderer and the grounding check. Retire the structurer from the default path.
5. Real streaming, deadlines, and cancellation on disconnect.
6. A/B test reasoning effort (low vs medium) on the development set.

**Gate for every step:** the fast tier passes and the development-set score doesn't drop.

### Phase 3: prove it and switch (about 1–2 days)

1. Freeze both engines. Run 120 hidden paired tasks. Promote v2 only if (03 "Paired experiment"):
   - its success gain has a positive lower bound;
   - it introduces no new invented numbers;
   - p95 latency and cost per success stay within +20%.
2. Make v2 the live default behind the flag. Keep v1 for one release as the rollback.
3. After a stable week, delete the dead paths: classic fallback, structurer, old-exit tests. Trim the `CLAUDE.md` history (F8).

### Phase 4: keep it the best (ongoing)

- **Weekly data:** staged capture, a diff report, alert on failure, then publish the reviewed release.
- **Weekly scorecard.** Every confirmed failure becomes a regression task. Run the hidden set monthly.

**Timeline:** roughly two weeks with parallel workers. Users see the first improvement after Phase 0, in about 2–3 days.

## 6. What we stop doing

- Counting dated-provenance checks as answer quality. They stay as a separate audit.
- Adding special-case rules to the old loop.
- Running several full test suites in parallel on this PC (they exhaust 31 GB of RAM).
- Refusing exact-only matches and keeping one-to-one aliases in user-facing paths. Exact identity stays internal, for attributing numbers.

## 7. Decisions for the owner

| # | Decision | My recommendation | Alternatives |
|---|---|---|---|
| D1 | Where may the model's own knowledge be used? | Numbers, costs and rule wording only from evidence. Explanations, tactics and lore may use model knowledge, labelled 「推断」. | Tools only: more refusals. Memory everywhere: risk of 10th-edition numbers stated with confidence. |
| D2 | Independent grader | Gemini via magpie `group/gemini` for semantic grading, plus deterministic checks. Astra only for diagnosis. | Claude Sonnet (uses Claude quota), or Astra alone (not independent). |
| D3 | Speed vs depth | Medium reasoning only where the A/B test shows a gain. Target median ≤ 25 s, p95 ≤ 60 s. | Always medium (slower, costlier), or always low. |
| D4 | Logging | Outcome counters always, with no text. Question text only when the user opts in via feedback, kept 14 days. | No logging (no learning loop), or full logging (privacy risk). |
| D5 | Ship Phase 0 as R1 before v2 | Yes, because today's prices are wrong. | Wait and ship everything together with v2. |
| D6 | Calibration | You grade 40 answers once (about an hour), which gives the grader a trustworthy anchor. | I and a reviewer worker grade them. Less independent. |

## 8. Risks

- **Sub2API budget and limits.** More reasoning plus search costs more, and the balance is unknown. Mitigate with per-turn budgets, a 24-hour search cache and per-stage usage logs.
- **Server capacity.** 4 vCPU and about 16 GB, shared with other projects. Allow one web-search turn at a time and build images sequentially.
- **Web content quality.** Mirrors and stale pages get labels and dates and never override current official data. Page text is treated as data, not instructions.
- **Rewrite regressions.** Mitigated by the feature flag, paired evaluation and rollback.
- **This PC.** Running heavy jobs in parallel crashes workers. Use the `heavy.lock` rule and the fast tier.

## 9. How the work gets done

- Sub2API Astra workers build each step: one PR per step, with a fresh reviewer for each PR. I review and merge. One heavy job runs at a time.
- Each phase ends with the scorecard and a short report to the owner.
- After this plan is approved, each phase gets a step-by-step implementation plan before workers start.
