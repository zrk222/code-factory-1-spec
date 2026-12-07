"""SL-2: every YAML `specline handoff` emits is one HSF accepts, or the hand-off fails with an E_HANDOFF_ code."""
from __future__ import annotations

import json

import pytest
import yaml

from specline.handoff import HandoffError, build_spec, handoff_to_hsf, workflow_id
from specline.paths import read_text, read_text_with_encoding


def _rows(*pairs):
    return [{"if": cond, "then": then} for cond, then in pairs]


def _load(spec: dict, tmp_path):
    hsf_loader = pytest.importorskip("hsf.spec.loader")
    path = tmp_path / "x.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return hsf_loader.load_spec(path)


def test_hyphenated_feature_gets_an_id_hsf_accepts(tmp_path):
    assert workflow_id("refund-portal") == "refund_portal_decisions"
    assert workflow_id("2fast") == "f_2fast_decisions"
    spec = build_spec(_rows(("item_damaged == true", "APPROVED: Damaged"), ("else", "DENIED: No")), "refund-portal")
    loaded, _ = _load(spec, tmp_path)
    assert loaded.workflow_spec == "refund_portal_decisions"


def test_string_comparisons_become_one_string_field(tmp_path):
    spec = build_spec(_rows(('tier == "gold"', "APPROVED: Gold"), ("else", "DENIED: No")), "tiers")
    schema = spec["steps"][0]["schema"]
    assert schema == {"tier": "string"}
    _load(spec, tmp_path)


def test_mixed_case_field_is_rejected_with_a_code():
    with pytest.raises(HandoffError, match="E_HANDOFF_EXPR"):
        build_spec(_rows(("Amount >= 100", "APPROVED: Big")), "f")


def test_unparseable_condition_is_rejected_with_a_code():
    with pytest.raises(HandoffError, match="E_HANDOFF_EXPR: rule #1"):
        build_spec(_rows(("amount >>= 1", "APPROVED: x")), "f")


def test_status_enum_comes_from_the_table(tmp_path):
    spec = build_spec(_rows(("score > 5", "ESCALATE: Senior review"), ("else", "APPROVED: Fine")), "esc")
    assert "ESCALATE" in spec["outputs"]["AuthResult"]["status"]
    _load(spec, tmp_path)
    with pytest.raises(HandoffError, match="E_HANDOFF_STATUS"):
        build_spec(_rows(("score > 5", "escalate-now: x"),), "esc")


def test_zero_amount_reaches_the_rules(tmp_path):
    spec = build_spec(_rows(("amount < 100", "APPROVED: Small"), ("else", "DENIED: Big")), "amounts")
    field = spec["steps"][0]["schema"]["amount"]
    assert field["min"] < 0 or field.get("min_inclusive") is True
    _load(spec, tmp_path)


def test_handoff_refuses_an_ungated_spec_unless_draft(project):
    with pytest.raises(HandoffError, match="E_HANDOFF_UNGATED"):
        handoff_to_hsf(project, "refunds")
    out = handoff_to_hsf(project, "refunds", draft=True)
    assert out.name == "refunds_decisions.yaml"


def test_every_emitted_spec_round_trips_through_hsf(project, tmp_path):
    hsf_loader = pytest.importorskip("hsf.spec.loader")
    from specline.gates import gate
    gate(project, "spec", "refunds")
    out = handoff_to_hsf(project, "refunds")
    hsf_loader.load_spec(out)

def _with_reviewed_examples(project):
    spec = project / "specs" / "refunds.md"
    outline = """Scenario Outline: screen the refund at the limit
  Given a request with <item_damaged>, <has_receipt>, and <amount>
  When the refund is screened
  Then the decision returns <expected_status> and <expected_reason>

  Examples:
    | item_damaged | has_receipt | amount | expected_status | expected_reason |
    | true | false | 50 | APPROVED | Damaged Item |
    | false | true | 99 | APPROVED | Small With Receipt |
    | false | true | 100 | HUMAN_REVIEW | Manual screen |
"""
    fence = chr(96) * 3
    content, encoding = read_text_with_encoding(spec)
    start = content.index(fence + "gherkin")
    end = content.index(fence, start + len(fence))
    spec.write_text(content[:end] + "\n" + outline + content[end:], encoding=encoding)
    return spec


def test_reviewed_examples_reject_a_compiled_threshold_regression(project):
    pytest.importorskip("hsf.spec.loader")
    from hsf.foundry.compiler import compile_spec
    from hsf.gates.g4_accuracy import run as accuracy
    from hsf.spec.loader import load_spec
    from specline.cli import main
    from specline.gates import gate

    _with_reviewed_examples(project)
    gate(project, "spec", "refunds", approver="fixture-review")
    main(["handoff", "refunds", "--root", str(project), "--goldens"])
    path = project / "goldens" / "refunds_decisions" / "cases.jsonl"
    first = path.read_bytes()
    cases = [json.loads(line) for line in first.splitlines()]
    assert len(cases) == 3
    assert cases[-1]["extracted"] == {"amount": 100, "has_receipt": True, "item_damaged": False}
    assert cases[-1]["expected"] == {"status": "HUMAN_REVIEW", "reason": "Manual screen"}

    generated = project / "handoff" / "refunds_decisions.yaml"
    program, _ = compile_spec(*load_spec(generated))
    assert accuracy(program, cases).passed
    revised = generated.read_text(encoding="utf-8").replace("amount < 100", "amount <= 100")
    assert revised != generated.read_text(encoding="utf-8")
    mutant = generated.with_name("mutant.yaml")
    mutant.write_text(revised, encoding="utf-8")
    changed, _ = compile_spec(*load_spec(mutant))
    failure = accuracy(changed, cases)
    assert not failure.passed and failure.evidence["first_divergence"]["case_id"] == "spec-3"
    handoff_to_hsf(project, "refunds", goldens=True)
    assert path.read_bytes() == first


def test_reviewed_examples_preserve_prior_cases_and_refuse_stale_review(project):
    pytest.importorskip("hsf.spec.loader")
    from specline.gates import gate

    spec = _with_reviewed_examples(project)
    with pytest.raises(HandoffError, match="E_HANDOFF_UNGATED"):
        handoff_to_hsf(project, "refunds", draft=True, goldens=True)
    gate(project, "spec", "refunds", approver="fixture-review")
    path = project / "goldens" / "refunds_decisions" / "cases.jsonl"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"existing reviewed cases\n")
    with pytest.raises(HandoffError, match="E_HANDOFF_GOLDENS_EXIST"):
        handoff_to_hsf(project, "refunds", goldens=True)
    assert path.read_bytes() == b"existing reviewed cases\n"
    spec.write_text(read_text(spec) + "\nUpdated after review.\n", encoding="utf-8")
    with pytest.raises(HandoffError, match="E_HANDOFF_UNGATED"):
        handoff_to_hsf(project, "refunds", goldens=True)


@pytest.mark.parametrize("edited", [
    ("| true | false | 50 |", "| true | maybe | 50 |"),
    ("| 100 | HUMAN_REVIEW |", "| 99.0 | HUMAN_REVIEW |"),
    ("| 100 | HUMAN_REVIEW | Manual screen |", "| 100 | HUMAN_REVIEW | Manual screen |\n  Scenario Outline: Incomplete table\n    Given a refund request\n    Then send it for review\n    Examples:"),
])
def test_reviewed_examples_reject_incomplete_or_conflicting_rows(project, edited):
    pytest.importorskip("hsf.spec.loader")
    from specline.gates import gate

    spec = _with_reviewed_examples(project)
    spec.write_text(read_text(spec).replace(*edited), encoding="utf-8")
    gate(project, "spec", "refunds", approver="fixture-review")
    with pytest.raises(HandoffError, match="E_HANDOFF_EXAMPLE"):
        handoff_to_hsf(project, "refunds", goldens=True)
    assert not (project / "goldens").exists()


def test_only_bound_outline_variables_pass_strict(project):
    from specline.gates import gate

    spec = _with_reviewed_examples(project)
    source = read_text(spec)
    spec.write_text(source.replace("| expected_reason |", "| ignored |"), encoding="utf-8")
    with pytest.raises(SystemExit, match="S_PLACEHOLDER.*expected_reason"):
        gate(project, "spec", "refunds", approver="fixture-review")
    spec.write_text(source + "\nUnreviewed <amount> outside the outline.\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="S_PLACEHOLDER.*amount"):
        gate(project, "spec", "refunds", approver="fixture-review")
