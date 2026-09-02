# Phase 1 roadmap

Chunk-level plan for Milestones 0–5. Derived from `PHASE1_SPEC.md`, but more granular:
the spec defines milestones and acceptance criteria, this defines the working units
inside them.

Diagrams for the flows described here live in
[`architecture-flows.html`](architecture-flows.html) — 1.1 ingestion and projections,
1.2 query and verification, 1.3 prediction and calibration, 1.4 the eval gate.

**Last revised:** 2026-08-25

## How much to trust this

- **Milestone 0 chunks are firm.** The terrain is known.
- **Milestone 1 chunks are probable.**
- **Milestones 2–5 will be revised.** Not hedging — the golden sets that define M2 and
  M3 cannot be written until real data exists in Postgres, and what is answerable at
  all depends on what M1 finds in the Kaggle CSV. A precise chunk list for M3 written
  before opening the data would be fiction.

When a milestone's chunks change, amend them here and add a line to the revision log
at the bottom. Visible drift beats a plan that quietly stopped matching reality.

---

## Milestone 0 — Skeleton and eval harness

Build the ruler before the thing it measures.

| Chunk | What | Status |
|---|---|---|
| 1a | Repo skeleton, uv + lockfile, ruff / mypy strict / pytest, smoke test | ✅ done |
| 1b | `docker-compose.yml` (Postgres + pgvector, healthchecked), `Makefile`, `config.py`, `.env.example`, `.gitattributes` — `make up` works | ✅ done |
| 2 | The agent contract, then the always-refuse dumb baseline | ✅ done |
| 3 | Golden set JSON format + M0 stub set + metrics module (accuracy, coverage, refusal precision / recall) with hand-computed unit tests | next |
| 4 | Eval runner + markdown report + `schema.sql` containing one table (`eval_run`) | |
| 5 | FastAPI `/health` + test, GitHub Actions CI, run the full acceptance | |

**Acceptance (from spec §6):** `make up && make eval` end to end on a clean machine;
the dumb baseline scores its floor; CI green.

**Amended acceptance:** the spec says "0% accuracy and 100% refusal rate." That is
true but weak — a 100% refusal rate cannot catch an arithmetic bug in the harness.
We also report **refusal precision**, which for an always-refuse agent must equal the
unanswerable share of the golden set exactly. If the stub set is 30% unanswerable and
the harness prints 0.30, the scoring math is provably correct.

**Services in compose after M0:** Postgres only.

---

## Milestone 1 — Data pipeline

The biggest and least glamorous milestone. Budget more time than feels right.

| Chunk | What |
|---|---|
| 1 | Pull the Kaggle dataset and actually look at it — null rates, encodings, what the ~80 columns really contain. Write findings down before designing anything. |
| 2 | The real Postgres canonical schema (`season`, `episode`, `shark`, `startup`, `pitch`, `pitch_shark_participation`, `source_record`, `field_conflict`, `kb_chunk`), designed *after* chunk 1 |
| 3 | Normalizer: currency to lakhs, parse "₹1 crore" strings, split combined equity + debt + royalty structures, standardize shark and sector names |
| 4 | Wikipedia scraper + reconciler: field-by-field comparison, populate `field_conflict`, apply committed resolutions from `data/reference/` |
| 5 | Idempotent Postgres loader — row hashing and upsert semantics so a re-run produces identical state |
| 6 | Three projection builders (FalkorDB graph, pgvector embeddings, feature table) + the test that drops and rebuilds all three and asserts identical results |
| 7 | Data quality report: totals vs published figures with documented tolerances, every deviation explained |

**Services added:** FalkorDB.

**Decision that lands here:** the embedding model. This sets the `vector(N)` dimension
in the schema — BGE-M3 is 1024, and a smaller model that fits the RAM budget changes
that number. Getting it wrong means a migration.

---

## Milestone 2 — Retrieval paths

| Chunk | What |
|---|---|
| 1 | **The guard layer, first.** Read-only Postgres role, statement timeout, table allowlist, forced `LIMIT`, DDL/DML rejection — built and tested before any LLM is allowed to generate a query |
| 2 | SQL path: text-to-SQL against restricted views + 30-question eval set (exact match on numerics) |
| 3 | Graph path: 8–10 parameterized Cypher templates, template matching, free-form fallback that marks itself in the trace + eval set reporting template hit rate |
| 4 | Vector path: pgvector similarity + reranker + eval set with recall@5 and nDCG@5 against labeled chunks |
| 5 | Injection suite: 30+ adversarial prompts, all refused at the guard layer rather than by the model |

Chunk 1 comes first deliberately. Build the guard before the generator, or you will at
some point run an ungated generated query.

**Decision that lands here:** reranker model, constrained by 4 GB VRAM.

---

## Milestone 3 — Router and verifier

| Chunk | What |
|---|---|
| 1 | Router: small model, 4-way classification, structured output returning a *distribution* not a label + `router.json` (100+), macro-F1 and confusion matrix |
| 2 | LangGraph assembly: `classify → route → retrieve → draft → verify → decide` |
| 3 | Trust boundary: retrieved content and user text delimited and passed as data; the query-generating node never sees raw retrieved text |
| 4 | Verifier: extract numeric claims, re-derive each with an independent SQL query, compare, one bounded retry on mismatch |
| 5 | Decide node: combine verifier result and retrieval scores into answer-or-refuse |
| 6 | Tracing, `end_to_end.json`, `unanswerable.json` — **hallucinated-number rate reported for the first time** |

**Decisions that land here:** the router model (a 3B local model vs a hosted endpoint
that returns logprobs), and the tracing backend deferred from M0.

---

## Milestone 4 — Prediction and calibration

| Chunk | What |
|---|---|
| 1 | Feature engineering + **the leakage test** — a unit test asserting no post-deal column can reach the feature set |
| 2 | LightGBM baseline on Seasons 1–4 |
| 3 | LLM predictor using retrieved comparable pitches |
| 4 | Calibrator: isotonic or Platt over retrieval margin, top1−top2 gap, rerank score, logprobs, self-consistency over n=5 |
| 5 | Metrics: ECE, Brier, reliability diagram, risk-coverage curve |
| 6 | **The single Season 5 run.** Head-to-head table, stated operating point |

Chunk 1 comes first so the leakage test exists before the model does, and cannot be
quietly relaxed later when the numbers disappoint. Chunk 6 happens exactly once —
everything before it uses cross-validation within Seasons 1–4.

---

## Milestone 5 — Surfaces and hardening

| Chunk | What |
|---|---|
| 1 | FastAPI: `/ask` (SSE streaming), `/predict`, `/eval/latest` |
| 2 | Streamlit dashboard: query console showing chosen path, generated SQL / Cypher, verification result, confidence + eval trend page |
| 3 | Redis caching on retrieval with documented hit rate |
| 4 | Chaos tests: FalkorDB down, Postgres timeout, malformed LLM JSON, embeddings unavailable — each degrades gracefully, never a 500 |
| 5 | Cost and p50 / p95 latency instrumentation |
| 6 | Final README: architecture, metrics table, reliability diagram, risk-coverage curve, baseline-vs-agent comparison, honest limitations |

**Services added:** Redis.

---

## Cross-cutting decisions

### Services join compose just-in-time

| Service | Joins at | Why not earlier |
|---|---|---|
| Postgres + pgvector | M0 | needed immediately |
| FalkorDB | M1 | nothing to project into it before then |
| Tracing (Phoenix or Langfuse Cloud) | M3 | M0–M2 make no LLM calls worth tracing |
| Redis | M5 | caching has nothing to cache until the paths are stable |

On a 7.8 GB machine (see `dev-machine-constraints`) there is never a good reason to
run all of them at once, and every service that is not there yet is one fewer way for
`make up` to fail.

### Deviations from the spec, and why

1. **Tracing deferred from M0 to M3.** Self-hosted Langfuse is ClickHouse + MinIO +
   Redis + Postgres + web + worker. M0 makes zero LLM calls. Six containers to trace
   nothing, on a machine that cannot spare the RAM.
2. **Compose holds only what the current milestone exercises.** The spec front-loads
   five services into M0. Reliability of the M0 gate wins over writing the file once.
3. **`schema.sql` at M0 contains only `eval_run`.** Designing the `pitch` table before
   opening the Kaggle CSV guarantees rework.
4. **The CI regression baseline lives in a committed JSON file, not Postgres.** The
   spec gates merges on "the previous run on main," but CI's Postgres is a fresh
   empty container every run and has no history. A committed baseline works offline
   and — the real reason — makes a regression show up *as a diff in the pull request*.
   `eval_run` in Postgres still backs the M5 dashboard trend view.
5. **Ollama runs natively, not containerized.** Containerized Ollama needs WSL2 GPU
   passthrough plus the NVIDIA container toolkit for strictly worse performance.
   Containers reach the host at `host.docker.internal:11434`.
6. **The 8B local model is off the table.** 4 GB VRAM. A 3B model handles 4-way
   routing well and still exposes the logprobs the calibrator needs, which is the
   constraint the spec actually cares about.

### "One milestone per session"

This means not jumping ahead, not finishing in one sitting. M1 has seven chunks and is
realistically several sessions. The rule that binds is that no M2 code gets written
while M1's acceptance criteria are unmet.

---

## Revision log

| Date | Change |
|---|---|
| 2026-08-25 | Initial roadmap. M0 chunk 1a complete. |
| 2026-08-27 | M0 chunk 1b complete. `.gitattributes` added to 1b's scope (LF pinned before the Makefile arrived). Measured: cold `make up` ~55s (image pull), warm ~7s, healthy at ~5.5s after container start. |
| 2026-08-27 | M0 chunk 2 complete. **Deviation from spec M3:** numeric claims are *declared* by the drafting model, not extracted from the draft by the verifier — see `LEARNING_NOTES.md` M0.7. `undeclared_numbers()` guards the hole this opens. Contract lives at `src/sti/contracts.py` (top level, not under `agent/`) because `eval/` and `api/` depend on it too. Open policy question for M3: whether season/episode numbers must be declared. Agent protocol is synchronous; async is an open M3 decision if the eval runner needs to fan out. |
