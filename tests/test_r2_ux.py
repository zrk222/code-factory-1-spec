"""R2 review fixes: no silent task drops, no clobbered agent files, `next` never names a failing command,
a fillable template, strict agrees with the gate, honest PRD scores, approver reuse, JSON-clean stdout."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from specline.cli import main
from specline.gates import gate, receipt_path, read_receipt
from specline.loop import mark_done
from specline.next_step import next_step
from specline.paths import templates_dir
from specline.plan_lint import lint_plan
from specline.scaffold import init_project, new_feature

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "refund-portal"


def _example(root: Path) -> Path:
    init_project(root)
    new_feature(root, "refunds")
    for kind in ("specs", "plans"):
        shutil.copyfile(EXAMPLE / kind / "refunds.md", root / kind / "refunds.md")
    return root


def test_mistyped_task_line_fails_the_plan_lint(tmp_path):
    root = _example(tmp_path)
    plan = root / "plans" / "refunds.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("| verify=`", "| verify:`", 1), encoding="utf-8")
    tasks, errors = lint_plan(plan)
    assert any(e.startswith("E_TASK_UNPARSED: line ") for e in errors), errors
    with pytest.raises(SystemExit, match="E_TASK_UNPARSED"):
        gate(root, "plan", "refunds")


def test_untouched_example_plan_still_lints_clean(tmp_path):
    root = _example(tmp_path)
    tasks, errors = lint_plan(root / "plans" / "refunds.md")
    assert errors == [] and len(tasks) == 2


def test_agent_wiring_appends_and_is_idempotent(project):
    from specline.adapters import wire_agent
    (project / "CLAUDE.md").write_text("# My project rules\nNever deploy on Fridays.\n", encoding="utf-8")
    wire_agent(project, "claude")
    wire_agent(project, "claude")
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Never deploy on Fridays." in text
    assert text.count("## SpecLine protocol") == 1


def test_next_reverifies_a_task_edited_after_its_receipt(tmp_path):
    root = _example(tmp_path)
    gate(root, "spec", "refunds"); gate(root, "plan", "refunds")
    mark_done(root, "refunds", "T1")
    from specline.plan_lint import parse_tasks
    task_file = root / parse_tasks(root / "plans" / "refunds.md")[0]["files"][0]
    task_file.parent.mkdir(parents=True, exist_ok=True)
    task_file.write_text("changed = True\n", encoding="utf-8")
    step = next_step(root, "refunds")
    assert step["next_argv"] == ["specline", "loop", "done", "refunds", "T1"], step
    assert step["next"] == "specline loop done refunds T1"


def test_next_reports_human_gate_and_keeps_root(tmp_path, capsys):
    root = _example(tmp_path)
    main(["next", "refunds", "--root", str(root), "--json"])
    step = json.loads(capsys.readouterr().out)
    assert step["state"] == "spec_ungated" and step["human_gate"] is True
    assert step["next_argv"][-2:] == ["--root", str(root)]


def test_next_names_the_rest_of_the_chain_when_done(tmp_path, monkeypatch):
    import specline.next_step as ns
    monkeypatch.setattr(ns, "_evidence_state", lambda *args: None)  # evidence is covered by its own tests
    root = _example(tmp_path)
    gate(root, "spec", "refunds"); gate(root, "plan", "refunds")
    mark_done(root, "refunds", "T1"); mark_done(root, "refunds", "T2")
    step = next_step(root, "refunds")
    assert step["state"] == "done"
    assert step["next_argv"] is None
    assert step["then"] == ["specline gate code refunds", "specline handoff refunds", "forge new refunds"]
    gate(root, "code", "refunds")
    assert next_step(root, "refunds")["then"][0] == "specline handoff refunds"


def _fill(text: str) -> str:
    names: dict[str, str] = {}
    parts = re.split(r"(<!--.*?-->)", text, flags=re.S)
    return "".join(p if p.startswith("<!--") else
                   re.sub(r"<[^<>\n]+>", lambda m: names.setdefault(m.group(0), f"value{len(names)}"), p)
                   for p in parts)


def test_filling_only_the_template_placeholders_passes_every_spec_check(tmp_path):
    from specline.spec_lint import validate_spec
    from specline.strict_lint import strict_validate_text
    from specline.validator_mutation import verify_validators
    raw = (templates_dir() / "SPEC_TEMPLATE.md").read_text(encoding="utf-8").replace("{name}", "feat")
    assert any(f.code == "S_PLACEHOLDER" for f in strict_validate_text(raw).blocks)
    spec = tmp_path / "feat.md"
    spec.write_text(_fill(raw), encoding="utf-8")
    assert validate_spec(spec) == []
    assert strict_validate_text(spec.read_text(encoding="utf-8")).blocks == []
    assert verify_validators(spec).ok


def test_new_feature_prefers_the_project_template(tmp_path):
    init_project(tmp_path)
    (tmp_path / "templates" / "SPEC_TEMPLATE.md").write_text("# Spec: {name}\nlocal template\n", encoding="utf-8")
    spec, _ = new_feature(tmp_path, "x")
    assert "local template" in spec.read_text(encoding="utf-8")


def test_strict_reports_what_the_spec_gate_reports(tmp_path, capsys):
    root = _example(tmp_path)
    spec = root / "specs" / "refunds.md"
    text = spec.read_text(encoding="utf-8")
    spec.write_text(text.replace("the system shall return `Damaged Item`.",
                                 "the system shall return the refund class `Damaged Item`.", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="spec gate FAILED"):
        gate(root, "spec", "refunds")
    with pytest.raises(SystemExit, match="STRICT FAILED"):
        main(["strict", "refunds", "--root", str(root)])
    assert re.search(r"E_IMPL_LEAK: .*\(line \d+: 'class'\)", capsys.readouterr().out)


def test_optimize_prd_fails_an_untouched_template(tmp_path, capsys):
    init_project(tmp_path)
    new_feature(tmp_path, "x")
    with pytest.raises(SystemExit):
        main(["optimize-prd", "x", "--root", str(tmp_path)])
    root = _example(tmp_path / "ex")
    main(["optimize-prd", "refunds", "--root", str(root)])


def test_default_plan_gate_keeps_a_named_approver(tmp_path):
    root = _example(tmp_path)
    first = gate(root, "plan", "refunds", "alice")
    again = gate(root, "plan", "refunds", None)
    assert again.get("reused") is True and again["approval_seal"] == first["approval_seal"]
    assert read_receipt(receipt_path(root, "refunds"))["approver"] == "alice"
    other = gate(root, "plan", "refunds", "bob")
    assert other["approval_seal"] != first["approval_seal"] and not other.get("reused")


def _stdout(root: Path, *argv: str) -> str:
    done = subprocess.run([sys.executable, "-m", "specline", *argv, "--root", str(root)], cwd=root,
                          capture_output=True, text=True, env={"PYTHONPATH": str(ROOT), "PATH": ""})
    return done.stdout


@pytest.mark.parametrize("argv", [("strict", "refunds", "--json"), ("verify-validators", "refunds", "--json"),
                                  ("audit", "refunds", "--json"), ("status",), ("specfactor",)])
def test_json_commands_print_one_json_document(tmp_path, argv):
    root = _example(tmp_path)
    out = _stdout(root, *argv)

    def reject(value):
        raise ValueError(value)
    json.loads(out, parse_constant=reject)


def test_python_dash_m_specline_runs(tmp_path):
    done = subprocess.run([sys.executable, "-m", "specline", "--version"], capture_output=True, text=True,
                          env={"PYTHONPATH": str(ROOT), "PATH": ""})
    from specline import __version__
    assert done.returncode == 0 and done.stdout.strip() == f"specline {__version__}"


def test_vague_term_guard_keeps_the_same_findings():
    from specline import strict_lint
    text = (EXAMPLE / "specs" / "refunds.md").read_text(encoding="utf-8")
    vague = text.replace("the system shall return `Damaged Item`.",
                         "the system shall quickly and properly return `Damaged Item`.", 1)
    found = [str(f) for f in strict_lint.strict_validate_text(vague).blocks]
    assert any("vague term 'properly'" in f for f in found), found
    for term in sorted(strict_lint._VAGUE_TERMS):
        assert strict_lint._ANY_VAGUE.search(f"the system shall {term} now")
