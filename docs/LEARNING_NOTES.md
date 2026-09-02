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

---

## M0.3 — Line endings pinned with .gitattributes

**What we built.** `* text=auto eol=lf`, plus explicit `binary` declarations and CRLF
for `.bat`/`.cmd`/`.ps1`.

**The concept.** Unix ends lines with LF (`0x0A`), Windows with CRLF (`0x0D 0x0A`) —
a holdover from teletypes where carriage-return and line-feed were two separate
mechanical actions. Git for Windows defaults to `core.autocrlf=true`, translating
between them. `.gitattributes` overrides that per-path and, critically, is *committed*
— so it governs every clone rather than being per-machine config that collaborators
may have set differently.

**Why here.** The stack is Linux end to end. A Makefile with CRLF makes GNU Make try
to run `docker compose up -d\r`; a `.sh` with CRLF makes the kernel look for an
interpreter named `bash\r` and report `bad interpreter` on a path that plainly exists.
Both errors are invisible in the source because the offending byte doesn't render.

**Alternatives considered.** `core.autocrlf=false` or `=input` — both fix it for one
machine, then the next clone normalizes differently and you get a diff touching every
line of every file. Doing nothing works until the Makefile arrives.

**How it fails.** Added late, it costs a `git add --renormalize .` commit touching
everything. Worse: an undeclared binary. If git "normalizes" a PNG it flips CRLF bytes
inside the image data and corrupts it — hence the explicit `binary` lines.

**Interview line.** "Line-ending policy belongs in .gitattributes, not core.autocrlf —
one is a property of the repo, the other is a property of whoever happened to clone it."

---

## M0.4 — Container healthchecks and the started-vs-ready gap

**What we built.** Postgres 16 + pgvector via docker-compose, with a `pg_isready`
healthcheck and `up --wait` in front of it.

**The concept.** Docker has two distinct notions of "running": the *process* started
(milliseconds) and the *service inside* is ready to accept work (seconds). On a cold
boot Postgres runs `initdb` — builds the data directory, system catalogs, WAL, starts,
stops, restarts — while Docker has already reported `Up`. A healthcheck is a command
Docker runs *inside* the container answering "are you actually ready?", tracked as a
third state (`starting` → `healthy`/`unhealthy`). `docker compose up --wait` blocks
until every service with one reports healthy.

**Measured on this machine:** container started `07:58:40.378`, first successful probe
`07:58:45.872` — a **5.5 second** window in which the container is "Up" and every
connection attempt fails. The remaining ~50s of the first `make up` was a one-time
image pull, not startup.

**Why here.** Without it, `make up` returns in 200ms and the next command gets
"connection refused" — *intermittently*, depending on machine load. Warm start passes,
cold start fails, identical code. That's the worst bug class because the evidence
points at your code, and you'll rewrite something that was already correct.

**Alternatives considered.** `sleep 10` in the Makefile (a guess: too short on a cold
boot, ten wasted seconds every other run, and the right number differs on CI). A retry
loop in Python (correct, but only helps that one consumer — psql and migrations each
need their own copy). `wait-for-it.sh` / `dockerize` (the pre-healthcheck standard; now
an extra dependency doing what the platform does natively). The native check wins
because it's declared once where the service is defined and *every* consumer benefits.

**How it fails.** `start_period` too short → retries exhaust on a slow cold boot and a
perfectly good container is marked unhealthy. Checking the wrong thing → `pg_isready`
without `-d sti` goes green as soon as the *server* is up, even if our database
doesn't exist, sending you hunting in the wrong place. And `$$` vs `$` in the test
string fails silently: Compose substitutes an empty string on the host and the probe
tests something other than what you meant.

**Interview line.** "'Container started' and 'service ready' are seconds apart, and
every flaky integration test I've seen lives in that gap — a healthcheck plus
`up --wait` closes it declaratively instead of sleeping and hoping."

---

## M0.5 — The Makefile as the CI contract

**What we built.** Thirteen targets, an OS-conditional `SHELL`, and a `help` target
that generates itself from the `##` comments beside each rule.

**The concept.** Make (1976) was built as a dependency graph with timestamp caching —
declare a target, its prerequisites, and a recipe; rebuild only what changed. Modern
use is mostly the *other* thing: a catalog of phony targets that aren't files at all.
We use both. `check: lint typecheck test` is a real prerequisite chain with no recipe,
and the `.env` rule is a genuine file target that Make skips when the file exists.

**Why here.** The real reason is that the Makefile is the interface between local work
and CI. CI runs `make test`, not `uv run pytest -q --strict-markers`. Change how tests
run in one place and CI follows. Without that indirection the workflow file and local
habits drift, and CI silently stops testing what I test.

**Alternatives considered.** `just` is genuinely better designed — no tab rule, real
arguments, sane errors — and I'd pick it for a solo project. It loses because it's an
extra install before `git clone && make up` works, CI images ship make and not just,
and the spec's acceptance criteria are literally written as `make up && make eval`.
Shell scripts in `scripts/` lose the single entry point and need `.sh`/`.ps1` pairs on
Windows. Taskfile has the same extra-install objection as just.

**How it fails.** (1) Recipes must start with a literal TAB; spaces produce
`*** missing separator` which never mentions tabs. (2) Make picks the shell: `/bin/sh`
on Linux, **cmd.exe on Windows** — verified with a probe, where an unset SHELL failed
on `uname` with `CreateProcess(NULL, uname -s) failed`. Worse, `bash` on a typical
Windows PATH is `C:\Windows\System32\bash.exe`, the *WSL launcher* — using it would run
recipes inside the WSL VM against different binaries and a different filesystem. Git
Bash must be named explicitly. (3) A phony target colliding with a real filename makes
Make report "nothing to be done".

**Bug found while building it.** `help` printed "Makefile" for every target name. Cause:
`-include .env` appends `.env` to `$(MAKEFILE_LIST)`, so grep received two filenames and
prefixed every match with the filename, which shifted awk's field split. Fixed with
`$(firstword $(MAKEFILE_LIST))`. Good reminder that MAKEFILE_LIST means *every file Make
read*, not "the Makefile".

**Interview line.** "The Makefile is the contract between my laptop and CI — CI calls
`make test`, so the two can't drift apart, and pinning SHELL means my recipes run under
the same bash the runner uses."

---

## M0.6 — Typed settings with pydantic-settings

**What we built.** A `Settings(BaseSettings)` class with three required fields (no
defaults), two optional ones, a derived DSN, and a cached `get_settings()` factory.
Nine tests, one per failure mode.

**The concept.** Configuration is what changes between environments but not between
runs. pydantic-settings populates a typed model from environment variables and `.env`
files, validating once at startup. Two ideas carry the weight:

*Environment variables are always strings.* `os.environ["POSTGRES_PORT"]` is `"5432"`,
never `5432`. The classic disaster is booleans, because every non-empty string is
truthy in Python — `bool("False") is True` — so hand-rolled parsing turns `DEBUG=False`
into `True`. Pydantic reads the annotation and applies real parsing rules.

*Fail at startup, not three layers deep.* With a missing password, raw psycopg gives
`FATAL: password authentication failed for user "sti"` and you go debug Postgres.
Pydantic gives `postgres_password: Field required [type=missing]` and names the cause.

**Why here.** Everything downstream needs a connection — the eval runner, the M3
verifier, the M5 API. And CI has no `.env`; it injects real environment variables.
pydantic-settings reads both, env vars winning, so the same code works in both places
with no `if CI:` branch. The `SecretStr` habit also has to exist *before* the paid API
key arrives at M3.

**Alternatives considered.** Raw `os.environ` (no types, no validation, no inventory,
late failures). `python-dotenv` alone — already installed as a transitive dep — solves
loading but not typing, so the `bool("False")` trap is still yours. `environs` and
`dynaconf` are real libraries; dynaconf does layered environments we don't need.
A `config.yaml` needs a second mechanism for secrets. pydantic-settings won because
pydantic is already present via FastAPI and one object gives typing + validation +
`.env` + masking.

**How it fails.** A default on a required field converts "missing variable" into
"connected to the wrong thing" — hence no defaults on user/password/db. `extra="ignore"`
is necessary (the process environment holds hundreds of unrelated vars) but makes typos
in *optional* vars silent. And `@lru_cache` means a test changing an env var sees
nothing until `cache_clear()`.

**Friction worth remembering.** Strict mypy rejected `Settings()` with "Missing named
argument postgres_user". Cause: pydantic v2 marks its metaclass `@dataclass_transform`
(PEP 681), so mypy synthesizes `__init__` from the fields — correct for `BaseModel`,
wrong for `BaseSettings`, whose job is to fill those fields from the environment. Fixed
with one scoped `# type: ignore[call-arg]` in the factory plus one in a test helper,
rather than weakening strict mode or adding defaults.

**Interview line.** "Config is validated once at startup into a typed object, so a
missing variable is a startup error naming the field instead of an authentication
failure that sends you debugging the database."

---

## M0.7 — The agent contract: declaration over extraction

**What we built.** `Answer`, `NumericClaim`, `Citation`, `RefusalReason`, `Unit`, an
`Agent` Protocol, and `undeclared_numbers()`. Plus `AlwaysRefuseAgent`, the null model.

**The decision.** The model that *drafts* an answer declares its numeric claims as
structured data. Nothing downstream parses numbers out of prose. The spec's M3 has the
verifier extract them from the draft; we inverted it.

**Why.** The spec calls the hallucinated-number rate "an exact count, not a judgment
call" — true only if the numbers are data. Regexing them out of

    "In Season 3, 2 sharks invested Rs 1.5 crore for 5% equity, valuing it at Rs 30 crore."

means deciding whether `1.5` is one number or two, that `crore` is the `lakhs` column
times 100, and that `5%` is equity rather than a shark count. Every bug in that logic
silently corrupts the headline metric. Declaration makes it a comparison of two
Decimals instead.

**The cost, and the guard that pays it.** Declaration's hole: a model could state a
number in prose and not declare it, leaving it unverified but displayed.
`undeclared_numbers()` closes it — pull every digit-run from the text, pull every
digit-run from the declared `surface` strings, and the first set must be a subset.
Non-empty result means refuse.

The key property: that check only has to *notice a number exists*, not interpret it.
That is a job regex is genuinely good at, unlike the extraction job we rejected. The
trade in one line: **extraction makes the hard problem load-bearing; declaration makes
the easy problem load-bearing.**

`NumericClaim` therefore carries both `value` (normalised, 150 lakhs) and `surface`
(as written, "Rs 1.5 crore"). Matching on value alone could never connect the two.

**Alternatives considered.** Extraction (the spec's version) works with any model,
including one that ignores output-format instructions — declaration needs cooperation.
Our guard converts non-cooperation into a *refusal* rather than a wrong answer, which
is safe; if a model declares badly, coverage tanks and the eval numbers show it
immediately. Also rejected: pydantic models for these types. They are internal domain
objects, not a parse boundary, and M3's LLM output will need its own *lenient* parse
model anyway (malformed JSON is an M5 chaos test), so a strict internal type plus a
separate lenient parser is better than one model doing both jobs badly.

**Two supporting ideas.** `Protocol` not ABC — structural typing means the eval harness
knows the shape and nothing has to import the harness. And validation in `__post_init__`
makes illegal states unrepresentable: a refusal carrying claims, or a confidence of 1.4,
cannot be constructed, so no downstream code needs a defensive check.

**How it fails.** The open policy question, deferred to M3: is "Season 3" a claim that
must be declared, or context that should be exempt? Today the rule is strict — every
digit declared — because relaxing a rule later is easier than discovering you needed
one. If real answers turn out to be full of incidental numbers, refusal rate spikes and
we revisit with data in hand.

**Interview line.** "I had the drafting model declare its numbers as structured data
rather than parsing them back out of prose, then added a regex that only has to notice
an undeclared digit exists — so the hard problem stops being load-bearing on my headline
metric."
