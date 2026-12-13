# 战锤40K 规则书 RAG 问答系统

基于本地知识库的战锤40K规则问答：PDF 规则书 → 向量化入库 → 混合检索 → LLM 生成带引用的中文回答。

## Current status — 2026-12-13

Follow the [release plan](docs/superpowers/plans/2026-10-29-finish-release-and-followups.md#status) for dependencies and exit criteria. Read the [dated checkpoints](docs/superpowers/history/claude-md-checkpoints.md), [November status snapshot](docs/superpowers/history/claude-md-status-2026-11.md) and [July data notes](docs/superpowers/history/claude-md-july-data-notes.md) for historical evidence.

- R0–R9 shipped in PR #75. The F12 database pin for the October 3 inputs and reviewed Chinese projection is `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`.
- The [December integration report](docs/superpowers/reports/2026-12-13-integration.md) separates code verification, website deployment and data release. PRs #118–#121 merged. F3–F6 still have release or source requirements.
- F2's scheduled stage-only run succeeded on December 6. F3 installed the reviewed database and caches on December 3. F6 updated SQLite and the detail cache on December 10. Keep the candidate wiki, reduced search index and December F5 projection isolated.
- F3 filters historical evidence before ranking. Rebuild a trusted copy when an older index contains retired documents. Preserve the document and vector inventory, including reviewed exclusions. The last Unicode benchmark used unchanged v3.7 gold.
- F4 has prices for eleven missing Custodes cards. One preview and two printed corrections have limited scope. F6 has 25 verified historical spellings and 58 open source cases. Keep unsupported identities and rule bodies out of current results.
- F5 December v1 is a historical reproduction profile. Verify the complete source plan, logical database parity and recovery paths before any separately authorized deployment.
- Website chat uses the configured Sub2API client only. The F10 specialist is opt-in and requires exact local passages. The roster UI accepts Black Library exports and keeps exported totals separate from dated recalculations.
- F8 uses the [project-local GNHF launcher](docs/operations/f8-drift-archive.md). Keep the global installation unchanged. F7 verified reboot recovery. [Docker runbook](docs/operations/docker-restart.md)

## 运行方式

Use the project CPython 3.11 virtual environment. [Supported installation](README.md#supported-installation)

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
.\.venv\Scripts\python.exe -m wiki_engine lint --no-fix --no-report
.\run_streamlit.ps1
```

The packaged website uses FastAPI (`web_api/`) and Next.js (`web/`). Compose mounts `opt/`, `local_vector_store/`, `db/` and `wiki/` read-only. [Runtime commands](README.md)

`db_compile build` restores authority layers from reviewed local inputs, including cached Black Library details for `unit_zh_detail` and `units.name_zh`. Build and ingest write assets. Rehearse on an isolated copy. Use `update --stage-only` and the documented inputs for a staged update. [Staged update runbook](docs/operations/staged-update.md)

## 数据与约定

- The project uses 11th-edition Core Rules and Faction Pack overlays, official points and balance updates, and Codex base entries. `corpus_manifest.json` assigns layers. `corpus_policy.json` controls source retirement. Exclude retired fan PDFs and their derived inputs from rebuilds. Keep English where verified Chinese is unavailable. [Corpus manifest](corpus_manifest.json) · [Retirement policy](corpus_policy.json) · [Source authority and coverage](README.md#source-authority-and-coverage-limits)
- Current-unit policy lives in `db_compile/active_units.py`. Preserve source dates and identity evidence when applying corrections. SQLite, the FAISS index, models and raw caches are local assets. Use the normal generators for tracked wiki outputs and run wiki lint after wiki changes. Run tests against temporary copies when they write assets.
- Keep API keys in environment variables. Keep root `*.log`, `*.err`, `*.out` and `temp.pdf` out of commits. Refined page caches track prompt versions.
- GNHF/worker commit subjects must describe the change.
