# SpecLine 🏭

**A spec-driven production line for AI coding agents.** PRD → spec → plan →
atomic task packets → gated code → production, with token-lean context
hygiene enforced by tooling instead of discipline, and a compiled-decision
handoff to [Harness Software Factory](https://github.com/zrk222/code-factory-3-compile) for the logic that
should never be improvised twice.

Works with **Claude Code, Codex, and any agent harness** — one command wires it in.

## Code Factory target handoff

SpecLine is the intent gate for Code Factory's four target compiler. Run
`specline optimize-prd`, strict validation, and validator mutation before
generation; then pass the reviewed PRD to:

```bash
factory create --prd PRD.md --target worker|web|mobile|agent-ui --out <directory>
```

The generated target begins blocked and carries an SSAT, smoke hook, governance
manifest, Mermaid map, and source-bound receipt. SpecLine proves the input
contract is enforceable; it does not certify the generated product or grant
deploy, publish, connector, credential, signing, or external-message authority.

```mermaid
flowchart LR
    A["Intent"] --> B["Build and gate"]
    B --> C["Compile and verify"]
    C --> D["Signed receipts and human-owned ship"]
```

```
PRD ──> Spec (EARS+Gherkin) ──> Gate ──> Plan (atomic tasks) ──> Gate
                                                        │
              ┌─────────────────────────────────────────┘
              ▼
   ┌── Ralph Wiggum Loop ──┐        Decision tables in the spec
   │ specline loop next    │        ──> specline handoff
   │  → token-budgeted     │        ──> HSF compiles them ONCE into
   │    TASK PACKET        │            gated, deterministic code
   │ agent does ONE task   │            (zero tokens per decision, forever)
   │ specline loop done    │
   │  → verify + seal      │
   └──── context reset ────┘ ──> Gate ──> ship
```

## Why

Vibe coding hits the wall around four files: context pollution, intent
drift, API hallucinations. The fixes are known — specs as source of truth,
constitutions, vertical slices, context resets — but they live in blog
posts as *discipline*. SpecLine turns them into *tooling*: linted, gated,
hash-sealed, and receipt-audited, so the discipline holds at 2am too.

## Quickstart (5 minutes, no API keys)

```bash
pip install -e ".[dev]"            # from a clone; `python -m specline` works too
specline init                      # constitution + six-file context system
specline new refunds               # spec + plan skeletons
# To seed an editable draft, add --outcome "Help buyers see whether a refund is available".
# ... you + your agent fill specs/refunds.md and plans/refunds.md (worked example: examples/refund-portal/) ...
specline next refunds              # where the feature stands and the one command to run; repeat until done
```

`specline next` walks the shortest path that passes every gate: `gate plan` (it reruns the spec lints),
then `loop next` / `loop done` per task, then evidence. When SpecLine's part is done it names
`gate code`, the HSF `handoff` and `forge new <feature>` for ForgeLine. Add `--json` to drive it from a script.

Every command `next` can print, in order:

```bash
specline validate refunds          # EARS/Gherkin/leak lint — ambiguity dies here
specline strict refunds            # the ambiguity checks the gates enforce
specline verify-validators refunds # mutate requirements; catch hollow validators
specline optimize-prd refunds      # score PRD clarity before implementation
specline gate spec refunds         # hash-sealed human signoff
specline tasks refunds             # atomicity lint: ≤4 files, one slice, verify cmd
specline gate plan refunds         # binds approval to this repository, spec and plan
specline loop next refunds         # emits a token-budgeted TASK PACKET
# ... agent session does exactly one packet ...
specline loop done refunds T1      # runs verify command, seals receipt, advances
specline handoff refunds           # decision table -> HSF workflow spec (validated by HSF's loader)
specline challenge refunds         # adversarial mutation receipt
specline agent claude              # wires CLAUDE.md + /next-task command
specline status                    # token-savings receipt
pytest -q                          # local tests
```

`bash examples/refund-portal/walkthrough.sh` runs every step above on the worked example; CI runs it on each push.

## Approval and completion receipts

Plan approval binds the exact repository, feature, specification and task definitions.
Re-run `specline gate plan <feature>` after editing governing text or verification
commands, including when upgrading a project with legacy progress-only approvals.

`specline loop done <feature> <task>` runs verification before recording completion.
`--no-verify` returns `NOT_RUN` and leaves the task unfinished. A valid completion
receipt can recover an interrupted checkbox update without repeating verification.
Changed task files require explicit verification again; corrupt receipts block.

Receipts provide local integrity, not authenticated approval or release authority.
Their source binding covers declared task files; it does not establish unchanged
external services, dependencies or toolchains. Verification has a 300-second timeout.

## PRD optimizer

Run `specline optimize-prd <PRD.md>` before handing a feature to an agent. It
scores the document for outcome clarity, executable requirements, acceptance
criteria, proof, non-goals, risk language, and ambiguity. A weak PRD exits
nonzero and prints the exact edits that would make the work reviewable.

This complements `specline strict` and `specline verify-validators`: the
optimizer makes the PRD stronger for humans, strict lint removes ambiguity for
agents, and validator mutation proves the checks are not hollow.

## The mechanisms (what's actually enforced)

| Blog-post advice | SpecLine enforcement |
|---|---|
| "Write clear specs" | EARS keyword lint, Gherkin required, implementation-leak detection (`E_IMPL_LEAK`) |
| "Keep tasks small" | Atomicity linter: ≤4 files, one vertical slice, explicit verify command, no skeleton edits |
| "Reset agent context" | One self-contained task packet per session, capped at a 2,200-token character-based estimate |
| "Minimize context" | Exact file scope and complete governing spec; oversized packets stop with split guidance |
| "Prevent intent drift" | Plan gate seals the spec hash; if the spec changes, the loop **refuses** (`E_INTENT_DRIFT`) until re-gated |
| "Human review gates" | `specline gate spec|plan|code` writes hash-sealed signoff receipts to the progress tracker |
| "Don't let agents improvise business rules" | Decision tables compile through HSF: one-time generation, four gates, zero tokens per decision |
| "Measure the process" | SpecFactor gauge (Goldilocks 0.75–2.5) + a **context ledger**: packet tokens vs naive baseline, % saved |

## Agent integration

- **Claude Code:** `specline agent claude` → writes `CLAUDE.md` (constitution +
  protocol) and `.claude/commands/next-task.md`. The whole loop is one slash command.
- **Codex:** `specline agent codex` → appends the protocol to `AGENTS.md`
  (Codex reads it natively).
- **Anything else:** `specline agent <name>` → portable constitution file.
  The protocol is plain text; any harness that can read a file can follow it.

## The factory calibration (the part that saves real money)

Most business logic in AI-built apps is *decision-shaped*: ordered rules over
extracted facts. Letting agents re-implement those rules inline is how you get
inconsistent behavior and burned tokens. SpecLine specs carry a
`## Decision logic` table; `specline handoff` converts it to a Harness
Software Factory spec, and HSF compiles it once into deterministic, gated,
signed code — verified end-to-end in this repo's test suite against a real
HSF install. App code flows through the line; decisions flow through the
factory; nothing is improvised twice.

## Receipts culture

Every gate signoff, packet emission, and task completion writes a hash-sealed
line to `context/PROGRESS.md`, and the context ledger accumulates the token
economics (`specline status`). Provider-reported usage is measured when supplied;
the UTF-8 character-count comparison baseline is explicitly modeled, and
tokenization is labeled estimated when the optional tokenizer is absent. Claims
trace to receipts, never to vibes. That's the whole point.

MIT OR Apache-2.0 licensed.

---

## v0.2 — Strict Input Contract & Drift Audit

The base linter checks that a spec *looks* right (EARS keywords present, valid task
format). That's necessary but not sufficient: it lets **ambiguity** through, and the
AI coder then *invents* the missing parameters — which is drift. v0.2 closes that gap
with two new stages that bracket the coder.

### `specline strict <feature>` — reject ambiguity *before* the coder runs

Treats the spec as a **contract the coder must execute with zero invention**. Every
finding is a BLOCK with an exact line and fix. It catches the five drift sources:

1. **Incomplete requirements** — an EARS keyword isn't enough. Each requirement must
   have a concrete outcome verb (`return`/`reject`/`store`/…), not `handle`/`support`/
   `manage`. `The system shall handle it appropriately` is rejected.
2. **Surviving placeholders** — `<trigger>`, `<N>`, `TBD` can't reach an approved spec.
3. **Unquantified bounds** — a requirement that implies a timeout/limit/retry/size must
   state a number+unit.
4. **Untraceable acceptance** — every value in a Given/When/Then must be defined in a
   requirement or the data model. A Gherkin step can't introduce a fact the coder would
   have to invent.
5. **Non-deterministic decisions** — each rule's `if` references a declared fact and its
   `then` is exactly one outcome. No `maybe`/`or`/`etc`; no duplicate conditions.
   (`else`/`default` catch-all rows are allowed.)

An `approved` spec that still fails strict raises `S_APPROVED_BUT_AMBIGUOUS` — approval
is a lie until the blocks are resolved.

Strict is **on by default** in `specline gate spec|plan`. Pass `strict=False` to the
gate API only for legacy specs.

### Run the reviewed acceptance cases

Use a Gherkin Scenario Outline with an Examples table. Declare the decision inputs,
expected_status, and expected_reason in every row. The refund example includes the
exact boundary where an approval becomes a human review.

```sh
specline gate spec refunds
specline handoff refunds --goldens
hsf compile handoff/refunds_decisions.yaml --challenge
```

The handoff writes the decision specification and the HSF golden cases. Expected
outcomes come from the reviewed Examples table. SpecLine refuses a stale gate or
a conflicting golden file. The HSF challenge runs the cases against changed decisions.

### `specline verify-validators <feature>` - prove strict is not hollow

Strict lint checks the original spec. Validator mutation checks the instrument:
it deletes or inverts one requirement at a time and requires strict lint to
notice. If a mutant still passes, that requirement reports `HOLLOW_VALIDATOR`.

This is reverse-classical validation for specs. A hollow test passes against an
empty implementation; a hollow validator passes against a mutilated spec.

`specline challenge <feature>` writes this evidence as a standard
`factory.challenge.v1` receipt for inclusion in a Factory Passport.

### `specline audit <feature> --files … --slice …` — catch drift *after* the coder runs

Compares what shipped against what the contract authorized:

- **`A_INVENTED_PARAM`** — a config value (`TIMEOUT = 45`) whose number the spec never
  authorized for that parameter. Numeric values in unrelated requirements or acceptance
  text do not authorize it. Declare intentional numeric parameters under an exact
  `### Authorized parameters` heading as `- TIMEOUT = 45`; older specs that relied on any
  number anywhere in the document must add these explicit parameter facts before passing
  drift audit. Destructured assignments are paired by position; dynamic or mismatched
  shapes are reported as unknown. Baseline reads are limited to 256 files, 1 MB per file,
  16 MB total, a 30-second aggregate Git deadline, and a 4096-byte path. Python parameter
  comparisons use counted semantic candidates; other file comparisons use counted lines so
  repetitive input does not trigger quadratic diff work.
- **`A_SCOPE_ESCAPE`** — a file outside the task's authorized slice.
- **`A_UNAUTHORIZED_FILE`** — a file not in the packet's list.
- **`A_STUB_LEFT`** — a `TODO`/`NotImplementedError` left behind.

### Complete task packets

Each packet includes the complete governing specification, including nested
requirements and acceptance scenarios. Requirements are never shortened to fit.
If the packet exceeds the 2,200-token estimate (characters divided by four,
rounded up), `E_PACKET_BUDGET` asks you to split the feature/spec and re-approve
its plan. This is a size estimate, not a model tokenizer count.

Task files must resolve inside the declared repository slice or `tests/`.
Repository-wide slices, traversal, prefix lookalikes and escaping symbolic links
are rejected. Packet outputs cannot redirect through symbolic links. Rejected
inputs leave the previous packet unchanged.

### Flow

```
new → write spec → validate → strict → gate spec → write plan → tasks → gate plan
    → loop (build) → audit → gate code → handoff
```

Deterministic by design: same spec text → same findings, every run. No LLM, no clock.
Validator mutation runs between `strict` and `gate spec` in the hardened flow.

## Failure attribution

SpecLine 0.3.1 reports strict-lint results per requirement and drift-audit results
per Python function. Failed units include a stable class such as
`ambiguous_requirement`, `untyped_input`, `invented_param`, or `scope_escape`,
plus the offending source phrase or code location. Existing pass/fail rules do
not change.

For machine-readable output:

```bash
specline strict my_feature --json
specline audit my_feature --files slices/my_feature/logic.py --json
```

[![CI](https://github.com/zrk222/code-factory-1-spec/actions/workflows/ci.yaml/badge.svg)](https://github.com/zrk222/code-factory-1-spec/actions/workflows/ci.yaml)
[![PyPI](https://img.shields.io/pypi/v/code-factory-1-spec.svg)](https://pypi.org/project/code-factory-1-spec/)


## Declared acceptance evidence across CF and ForgeLine

After approving a plan, use `specline evidence <feature> --catalog` to obtain the
exact check IDs and requirement/scenario text. Record each check/profile in the
existing CF workflow-audit contract and observations, linking its current task
completion receipt. Verify all planned tasks and include their files plus the
specification and plan in the workflow candidate.

`specline evidence <feature>` validates those records and writes the local
`envelopes/<feature>.json`. Optional `--contract` and `--observations` arguments
select contained workflow files. ForgeLine and CF consume the same read-only
validator and reject stale, copied, incomplete or resealed mismatched evidence.
Absent CF support is reported as unsupported; ordinary SpecLine commands still
work without CF. No command is rerun during evidence validation.

This establishes explicit declared acceptance links and current record hashes.
It does not independently observe the results, prove semantic correctness,
certify software, or authorize delivery. File-based receipts assume a trusted
local runtime; a hostile process with write access is outside this guarantee.
