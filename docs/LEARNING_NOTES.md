# Learning notes

Running log of what we built, the concept behind it, why it beat the alternatives,
and the one-line version for an interview. Written for me, not for the repo.

---

## M0.1 — Dependency management with uv

**What we built.** `pyproject.toml` declaring four runtime deps and four dev deps,
plus a `uv.lock` pinning every transitive dependency with hashes.

**The concept.** There are two different questions a project has to answer, and old
tooling conflated them. *What did I choose?* — a short, human-curated list. *What did
I actually get?* — the full resolved tree, dozens of packages deep, whose exact
versions determine whether the code runs. `pyproject.toml` holds intent; `uv.lock`
holds resolved reality with SHA256 hashes. You edit the first and commit the second.

**Why here.** This project's entire claim is that its numbers are trustworthy. An ECE
of 0.03 reported from an unpinned environment isn't reproducible, and a number that
can't be reproduced isn't evidence. The lockfile is load-bearing for the thesis, not
hygiene.

**Alternatives considered.** pip + requirements.txt (no direct/transitive separation,
no hashes without hand-managing pip-compile). Poetry (genuinely fine — slower, and
predates the PEP 621 standard). conda (wins for non-Python binaries like CUDA, but
our ML stack all ships PyPI wheels, and its CI story is clunkier). uv won on speed,
PEP 621 nativeness, hashed lockfile by default, and the fact that it manages the
Python interpreter itself — so "clean machine" genuinely means clean.

**How it fails.** Installing with `pip install X` instead of `uv add X` — works
locally, missing from the lock, CI dies on import. That "works here, fails there on
an ImportError" signature is almost always this.

**Interview line.** "pyproject declares intent, the lockfile pins reality with hashes
— without that, a reproducibility claim about your metrics is just a vibe."

---

## M0.2 — mypy strict from day one

**What we built.** `strict = true` on an empty repo.

**The concept.** Strict mode turns on ~15 flags, the load-bearing one being
`no_implicit_optional`: `float | None` must be handled as possibly-None everywhere it
is read. The type checker refuses to let you write `if confidence > 0.8`.

**Why here.** The spec's Principle 4 says no hardcoded confidence constants — if a
number can't be traced to a fitted calibrator or a retrieval score, it doesn't exist.
Typing confidence as `float | None` converts that principle from something I have to
remember into something the compiler enforces at every call site.

**Alternatives considered.** Add types later (nobody ever does — retrofitting means
fixing hundreds of errors at once). Non-strict mypy (catches the easy cases but lets
untyped functions through silently, which is most of the value gone). Pyright is a
reasonable swap; mypy has the better ecosystem fit here.

**How it fails.** Escape hatches. One `# type: ignore` on a hot path, or a function
annotated `-> Any`, and the guarantee silently stops applying downstream. Worth
grepping for both before trusting the check.

**Interview line.** "I typed confidence as Optional so the type checker enforces the
no-fabricated-confidence rule instead of relying on code review to catch it."
