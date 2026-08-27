# Shark Tank India Deal Intelligence

Grounded question-answering and calibrated outcome prediction over every Shark Tank
India pitch, Seasons 1–5.

Every numeric claim in an answer is re-derived by an independent SQL query before the
answer is shown. Confidence is fitted against real outcomes, never asserted by a model.
Refusal is a tracked, measurable outcome rather than a failure.

**Status:** Milestone 0 — skeleton and evaluation harness. Nothing works yet by design;
the eval harness is built before the system it measures.

## Documentation

| Document | What it holds |
|---|---|
| [`docs/architecture-flows.html`](docs/architecture-flows.html) | The seven architecture diagrams — ingestion and projections, query and verification, prediction and calibration, the eval gate, and the Phase 2 designs. Open it in a browser. |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Chunk-level plan for Milestones 0–5, the agreed deviations from the spec, and a revision log |
| [`docs/LEARNING_NOTES.md`](docs/LEARNING_NOTES.md) | Per-component notes: the concept, why it beat the alternatives, how it fails |
