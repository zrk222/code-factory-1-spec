"""specline CLI — the production line, end to end:
init -> new -> (write spec) -> validate -> gate spec -> (write plan) ->
tasks -> gate plan -> loop next/done ... -> gate code -> handoff -> status
"""
from __future__ import annotations
from .paths import read_text
import argparse, json, shlex, sys
from pathlib import Path


def _emit_version(as_json: bool) -> None:
    from .provenance import provenance
    payload = provenance()
    print(json.dumps(payload, indent=2, sort_keys=True) if as_json else f"specline {payload['version']}")

def _run_version(args):
    _emit_version(args.json)

def _run_evidence(args):
    from .acceptance import catalogue, draft_evidence, export_acceptance_envelope
    root = Path(args.root)
    if args.init:
        result = draft_evidence(root, args.feature, args.profile)
    else:
        result = (catalogue(root, args.feature) if args.catalog else
                  export_acceptance_envelope(root, args.feature, args.contract, args.observations))
    print(json.dumps(result, indent=2, ensure_ascii=False))

def _report(a, payload: dict, lines: list[str], failure: str | None, ok: str):
    """--json keeps stdout one JSON document (lines go in `findings`, the verdict to stderr)."""
    if a.json:
        print(json.dumps(payload | {"findings": lines}, indent=2))
        if failure:
            raise SystemExit(failure.strip())
        return
    for line in lines:
        print(line)
    if failure:
        raise SystemExit(failure)
    print(ok)


def _hint(filename: str | None) -> str:
    name = str(filename or "").replace("\\", "/")
    if "/specs/" in f"/{name}" or "/plans/" in f"/{name}":
        return "Run `specline new <feature>` to create the spec and plan."
    if name.endswith("AGENTS.md") or "/context/" in f"/{name}":
        return "Run `specline init` in the project root first."
    return "Check the path and the --root option."


def main(argv=None):
    """Entry point with one error boundary: ordinary mistakes print an E_ code, never a traceback."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    try:
        return _main(argv)
    except FileNotFoundError as exc:
        raise SystemExit(f"E_NOT_FOUND: {exc.filename or exc}. {_hint(exc.filename)}") from None
    except FileExistsError as exc:
        raise SystemExit(f"E_EXISTS: {exc.filename or exc} already exists; edit it or choose another feature name") from None
    except IsADirectoryError as exc:
        raise SystemExit(f"E_NOT_A_FILE: {exc.filename or exc}") from None
    except BrokenPipeError:  # `specline ... | head` closed stdout early
        sys.stderr.close()
        raise SystemExit(1) from None


def _main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--version":
        if "--json" in argv:
            _emit_version(True)
        else:
            from . import __version__
            print(f"specline {__version__}")
        return
    p = argparse.ArgumentParser(prog="specline", description="Spec-driven production line for AI coding agents")
    sub = p.add_subparsers(required=True, dest="cmd")

    s = sub.add_parser("init", help="scaffold constitution + six-file context system")
    s.add_argument("--root", default=".")

    s = sub.add_parser("new", help="create spec+plan skeleton for a feature")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--outcome", help="seed the editable specification with a requested outcome")

    s = sub.add_parser("validate", help="lint a spec (EARS/Gherkin/leaks)")
    s.add_argument("feature"); s.add_argument("--root", default=".")

    s = sub.add_parser("strict", help="STRICT semantic input contract — reject ambiguity before the coder")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--warn", action="store_true", help="also show WARN-level smells")
    s.add_argument("--json", action="store_true", help="emit machine-readable attribution")

    s = sub.add_parser("verify-validators", help="mutate requirements and prove strict validators catch drift")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--json", action="store_true", help="emit machine-readable attribution")

    s = sub.add_parser("challenge", help="write a standard proof-by-sabotage validator receipt")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--out", default=None)

    s = sub.add_parser("audit", help="post-code drift audit (invented params / scope escape / stubs)")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--files", nargs="+", default=None, help="changed files to audit (default: the plan's task files)")
    s.add_argument("--slice", default=None,
                   help="authorized slice prefix (default with no --files: the plan's slice when all tasks share one)")
    s.add_argument("--base-commit", default=None,
                   help="full 40-character Git commit used to limit parameter checks to changed lines")
    s.add_argument("--json", action="store_true", help="emit machine-readable attribution")

    s = sub.add_parser("tasks", help="lint plan task atomicity")
    s.add_argument("feature"); s.add_argument("--root", default=".")

    s = sub.add_parser("next", help="current state of a feature and the one command that moves it forward")
    s.add_argument("feature"); s.add_argument("--root", default="."); s.add_argument("--json", action="store_true")

    s = sub.add_parser("gate", help="record a human gate signoff (spec|plan|code)")
    s.add_argument("phase", choices=["spec", "plan", "code"]); s.add_argument("feature")
    s.add_argument("--approver", default=None,
                   help="who signs off (default: keep the current approver, else 'human')")
    s.add_argument("--root", default=".")
    s.add_argument("--reissue", action="store_true", help="plan: seal a new approval even if the current one matches")

    s = sub.add_parser("loop", help="Ralph Wiggum loop: next | done")
    s.add_argument("action", choices=["next", "done"]); s.add_argument("feature")
    s.add_argument("task_id", nargs="?"); s.add_argument("--no-verify", action="store_true")
    s.add_argument("--root", default=".")

    s = sub.add_parser("handoff", help="emit HSF workflow spec from decision table")
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--draft", action="store_true", help="emit even without a current spec gate")
    s.add_argument("--goldens", action="store_true", help="export reviewed Scenario Outline examples as HSF golden cases")

    s = sub.add_parser("evidence", help="export current declared acceptance evidence for CF/ForgeLine")
    s.set_defaults(handler=_run_evidence)
    s.add_argument("feature"); s.add_argument("--root", default=".")
    s.add_argument("--catalog", action="store_true", help="show exact required check IDs/text without writing")
    s.add_argument("--init", action="store_true", help="write *.draft.json contract/observations to fill in")
    s.add_argument("--profile", default="local-python", help="profile name for drafted checks (with --init)")
    s.add_argument("--contract", default=".factory/workflow-audit-contract.json")
    s.add_argument("--observations", default=".factory/workflow-audit-observations.json")

    s = sub.add_parser("agent", help="wire into an agent harness (claude|codex|<name>)")
    s.add_argument("name"); s.add_argument("--root", default=".")

    s = sub.add_parser("specfactor", help="spec/code ratio gauge")
    s.add_argument("--root", default=".")

    s = sub.add_parser("status", help="progress + token-savings receipt")
    s.add_argument("--root", default=".")

    s = sub.add_parser("optimize-prd", help="score a PRD before implementation")
    s.add_argument("path", help="feature name (reads specs/<feature>.md) or a PRD/spec markdown path")
    s.add_argument("--root", default=".")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("version", help="show package provenance")
    s.set_defaults(handler=_run_version)
    s.add_argument("--json", action="store_true")

    a = p.parse_args(argv)
    root = Path(getattr(a, "root", "."))

    if getattr(a, "handler", None):
        a.handler(a)
    elif a.cmd == "init":
        from .scaffold import init_project
        created = init_project(root)
        print("created:\n  " + "\n  ".join(str(c) for c in created))
        print("next: specline new <feature>")
    elif a.cmd == "new":
        from .scaffold import new_feature
        try:
            spec, plan = new_feature(root, a.feature, outcome=a.outcome)
        except ValueError as exc:
            raise SystemExit(f"E_DRAFT_INPUT: {exc}") from None
        print(f"spec: {spec}\nplan: {plan}\nnext: fill the spec, then `specline validate {a.feature}`")
    elif a.cmd == "validate":
        from .spec_lint import validate_spec
        errs = validate_spec(root/"specs"/f"{a.feature}.md")
        if errs: raise SystemExit("INVALID:\n" + "\n".join(errs))
        print("spec OK — next: specline strict " + a.feature)
    elif a.cmd == "strict":
        from .spec_lint import validate_spec
        from .strict_lint import strict_validate
        spec_path = root/"specs"/f"{a.feature}.md"
        rep = strict_validate(spec_path)
        lint = validate_spec(spec_path)  # the spec gate runs both; strict must not pass what the gate fails
        blocking = len(rep.blocks) + len(lint)
        _report(a, {"passed": rep.ok and not lint,
                    "attribution": rep.attribution(read_text(spec_path)).to_dict()},
                lint + [str(f) for f in (rep.findings if a.warn else rep.blocks)],
                blocking and f"\nSTRICT FAILED: {blocking} blocking problem(s) — "
                             f"the coder would guess these. Fix before gating.",
                f"STRICT OK — spec is unambiguous ({len(rep.warns)} warns). next: specline gate spec {a.feature}")
    elif a.cmd == "verify-validators":
        from .validator_mutation import verify_validators
        spec_path = root/"specs"/f"{a.feature}.md"
        rep = verify_validators(spec_path)
        failure = None
        if rep.blocks and not rep.requirements and getattr(rep, "base_findings", None):
            failure = f"\nSTRICT FAILED FIRST: fix these before mutation can run (`specline strict {a.feature}`)."
        elif rep.blocks:
            failure = f"\nVALIDATOR MUTATION FAILED: {len(rep.blocks)} hollow validator(s) detected."
        _report(a, {"passed": rep.ok, "attribution": rep.attribution().to_dict()},
                [str(f) for f in rep.blocks], failure,
                f"VALIDATORS OK - all {len(rep.requirements)} requirement mutation(s) were killed.")
    elif a.cmd == "challenge":
        from .validator_mutation import verify_validators
        rep = verify_validators(root / "specs" / f"{a.feature}.md")
        attr = rep.attribution().to_dict()
        payload = {
            "schema": "factory.challenge.v1",
            "brick": "specline",
            "feature": a.feature,
            "stage": "validator_mutation",
            "passed": rep.ok and attr["n_checked"] > 0,
            "mutants_total": attr["n_checked"],
            "mutants_killed": attr["n_passed"],
            "attribution": attr,
        }
        from . import gates  # module lookup keeps the receipt writer swappable in tests
        out = Path(a.out) if a.out else root / ".specline" / a.feature / "challenge.json"
        gates.atomic_text(out, json.dumps(payload, indent=2, sort_keys=True))
        print(json.dumps(payload | {"receipt_path": str(out)}, indent=2))
        if not payload["passed"]:
            raise SystemExit(1)
    elif a.cmd == "audit":
        from .drift_audit import audit_code_against_spec, audit_report_lines, load_git_baselines
        if a.files is None:
            from .plan_lint import parse_tasks
            tasks = parse_tasks(root / "plans" / f"{a.feature}.md")
            slices = {t["slice"] for t in tasks}
            a.files = list(dict.fromkeys(str(root / f) for t in tasks for f in t["files"]
                                                    if not f.replace("\\", "/").startswith("tests/")))
            a.slice = a.slice or (slices.pop() if len(slices) == 1 else None)
        code_files = [Path(f) for f in a.files]
        baseline_files = None
        if a.base_commit:
            try:
                workspace_root = root.resolve()
                code_files = [p if p.is_absolute() else workspace_root / p for p in code_files]
                baseline_files = load_git_baselines(workspace_root, code_files, a.base_commit)
            except ValueError as exc:
                raise SystemExit(f"INVALID BASELINE: {exc}") from exc
        try:
            rep = audit_code_against_spec(root/"specs"/f"{a.feature}.md",
                                          code_files, slice_prefix=a.slice,
                                          baseline_files=baseline_files)
        except ValueError as exc:
            raise SystemExit(f"INVALID BASELINE OR SOURCE: {exc}") from exc
        _report(a, {"passed": rep.ok, "attribution": rep.attribution(code_files).to_dict()},
                list(audit_report_lines(rep)),
                rep.blocks and f"\nAUDIT FAILED: {len(rep.blocks)} drift(s) detected.",
                f"AUDIT OK — no drift ({len(rep.warns)} warns).")
    elif a.cmd == "tasks":
        from .plan_lint import lint_plan
        tasks, errs = lint_plan(root/"plans"/f"{a.feature}.md")
        if errs: raise SystemExit("PLAN INVALID:\n" + "\n".join(errs))
        print(f"{len(tasks)} atomic tasks OK — next: specline gate plan " + a.feature)
    elif a.cmd == "next":
        from .next_step import next_step
        step = next_step(root, a.feature)
        if step["next_argv"] and a.root != ".":
            step["next_argv"] += ["--root", a.root]; step["next"] += " --root " + shlex.quote(a.root)
        if a.json:
            print(json.dumps(step))
        else:
            command = " ".join(step["next_argv"]) if step["next_argv"] else "nothing: feature is done"
            print(f"state: {step['state']}\nnext:  {command}" + (f"\nwhy:   {step['blocker']}" if step["blocker"] else "")
                  + "".join(f"\nthen:  {line}" for line in step.get("then", [])))
    elif a.cmd == "gate":
        from .gates import gate
        print(json.dumps(gate(root, a.phase, a.feature, a.approver, reissue=a.reissue)))
    elif a.cmd == "loop":
        from .loop import next_task, mark_done
        if a.action == "next":
            print(json.dumps(next_task(root, a.feature), indent=2))
        else:
            if not a.task_id: raise SystemExit("task_id required for done")
            print(json.dumps(mark_done(root, a.feature, a.task_id, run_verify=not a.no_verify)))
    elif a.cmd == "handoff":
        from .handoff import handoff_to_hsf, next_steps
        out = handoff_to_hsf(root, a.feature, draft=a.draft, goldens=a.goldens)
        print(next_steps(out, goldens=a.goldens))
    elif a.cmd == "agent":
        from .adapters import wire_agent
        created = wire_agent(root, a.name)
        print("wired:\n  " + "\n  ".join(str(c) for c in created))
    elif a.cmd == "specfactor":
        from .specfactor import specfactor
        print(json.dumps(specfactor(root), indent=2))
    elif a.cmd == "status":
        from .ledger import summarize
        s = summarize(root)
        print(json.dumps(s, indent=2))
        if s["sessions"]:
            print(f"packet estimate: {s['packet_tokens']:,} tokens; modeled baseline: "
                  f"{s['naive_tokens']:,}; modeled difference: {s['saved_pct']}%", file=sys.stderr)
    elif a.cmd == "optimize-prd":
        from .prd_optimizer import optimize_prd, render_prd_score
        rep = optimize_prd(_prd_path(root, a.path))
        print(json.dumps(rep.to_dict(), indent=2) if a.json else render_prd_score(rep))
        if not rep.passed:
            raise SystemExit(1)

def _prd_path(root: Path, value: str) -> Path:
    """`optimize-prd refunds` reads specs/refunds.md like every other command; a path still works."""
    candidate = Path(value)
    if candidate.suffix == ".md" or candidate.is_absolute() or len(candidate.parts) > 1:
        return candidate if candidate.is_absolute() else root / candidate
    return root / "specs" / f"{value}.md"


if __name__ == "__main__":
    main()
