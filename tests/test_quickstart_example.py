"""SL-3: the shipped example passes every README quickstart step, files are UTF-8 regardless of locale, and the
small ergonomics fixes (optimize-prd by feature, literals in vague-term scan, phase line) hold."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "refund-portal"
QUICKSTART = [
    ["init"], ["new", "refunds"], ["validate", "refunds"], ["strict", "refunds"], ["verify-validators", "refunds"],
    ["optimize-prd", "refunds"], ["gate", "spec", "refunds"], ["tasks", "refunds"], ["gate", "plan", "refunds"],
    ["loop", "next", "refunds"], ["loop", "done", "refunds", "T1"], ["handoff", "refunds"], ["challenge", "refunds"],
    ["agent", "claude"], ["status"]]


def _run(argv, cwd, **env):
    environ = dict(os.environ, PYTHONPATH=str(ROOT), **env)
    return subprocess.run([sys.executable, "-m", "specline.cli", *argv], cwd=cwd, env=environ, capture_output=True,
                          text=True, encoding="utf-8")


def _workspace(tmp_path: Path) -> Path:
    for argv in QUICKSTART[:2]:
        assert _run(argv, tmp_path).returncode == 0
    for kind in ("specs", "plans"):
        shutil.copyfile(EXAMPLE / kind / "refunds.md", tmp_path / kind / "refunds.md")
    return tmp_path


def test_every_quickstart_step_passes_on_the_example(tmp_path):
    work = _workspace(tmp_path)
    for argv in QUICKSTART[2:]:
        done = _run(argv, work)
        assert done.returncode == 0, (argv, done.stdout[-600:], done.stderr[-600:])
    hsf_loader = pytest.importorskip("hsf.spec.loader")
    hsf_loader.load_spec(work / "handoff" / "refunds_decisions.yaml")


def test_progress_phase_follows_the_gates(tmp_path):
    work = _workspace(tmp_path)
    progress = work / "context" / "PROGRESS.md"
    assert "## Current phase\nspecify" in progress.read_text(encoding="utf-8")
    assert _run(["gate", "spec", "refunds"], work).returncode == 0
    assert "## Current phase\nplan" in progress.read_text(encoding="utf-8")
    assert _run(["gate", "plan", "refunds"], work).returncode == 0
    assert "## Current phase\nbuild" in progress.read_text(encoding="utf-8")


def test_spec_with_an_em_dash_survives_an_ascii_locale(tmp_path):
    work = _workspace(tmp_path)
    spec = work / "specs" / "refunds.md"
    before = spec.read_bytes()
    assert "—".encode() in before
    done = _run(["gate", "spec", "refunds"], work, PYTHONUTF8="0", LC_ALL="C", LANG="C")
    assert done.returncode == 0, done.stderr
    assert spec.read_bytes() == before
    (work / "context" / "PROGRESS.md").read_bytes().decode("utf-8")


def test_new_feature_files_are_utf8_in_an_ascii_locale(tmp_path):
    assert _run(["init"], tmp_path, PYTHONUTF8="0", LC_ALL="C", LANG="C").returncode == 0
    assert _run(["new", "draft"], tmp_path, PYTHONUTF8="0", LC_ALL="C", LANG="C").returncode == 0
    (tmp_path / "specs" / "draft.md").read_bytes().decode("utf-8")


def test_locale_encoded_files_still_load(tmp_path):
    from specline.paths import read_text_with_encoding
    legacy = tmp_path / "legacy.md"
    legacy.write_bytes("caf\xe9".encode("latin-1"))
    text, encoding = read_text_with_encoding(legacy)
    assert encoding != "utf-8" and text.startswith("caf")


def test_optimize_prd_accepts_a_feature_name_and_root(tmp_path):
    work = _workspace(tmp_path)
    by_name = _run(["optimize-prd", "refunds", "--root", str(work)], tmp_path)
    by_path = _run(["optimize-prd", "specs/refunds.md"], work)
    assert by_name.returncode == 0 and by_path.returncode == 0
    strip = lambda out: [line for line in out.splitlines() if "refunds.md" not in line]  # noqa: E731
    assert strip(by_name.stdout) == strip(by_path.stdout)


def test_vague_words_inside_literals_are_not_vague():
    from specline.strict_lint import strict_validate_text
    spec = (EXAMPLE / "specs" / "refunds.md").read_text(encoding="utf-8")
    quoted = spec.replace("Receipt Under Limit", "Small With Receipt")
    assert not [f for f in strict_validate_text(quoted).findings if f.code == "S_VAGUE_TERM"]
    unquoted = spec.replace("is below 100 dollars", "is small")
    assert [f for f in strict_validate_text(unquoted).findings if f.code == "S_VAGUE_TERM"]


def test_template_carries_non_goal_and_risk_sections():
    template = (ROOT / "specline" / "templates" / "SPEC_TEMPLATE.md").read_text(encoding="utf-8")
    assert "## Non-goals" in template and "## Risks and rollback" in template


@pytest.mark.parametrize("name", ["README.md", "pyproject.toml"])
def test_no_mojibake(name):
    raw = (ROOT / name).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert "â€" not in raw.decode("utf-8") and "ðŸ" not in raw.decode("utf-8")


def test_outcome_draft_requires_review_before_normal_handoff(tmp_path):
    from specline.gates import gate

    draft = _run(["new", "refunds", "--outcome", "Help buyers check refund eligibility"], tmp_path)
    assert draft.returncode == 0, draft.stderr
    spec = tmp_path / "specs" / "refunds.md"
    assert "Help buyers check refund eligibility" in spec.read_text(encoding="utf-8")
    assert (tmp_path / "plans" / "refunds.md").is_file()
    for command in (["strict", "refunds"], ["gate", "spec", "refunds"], ["gate", "plan", "refunds"],
                    ["handoff", "refunds"]):
        blocked = _run(command, tmp_path)
        assert blocked.returncode != 0, command
        assert "unrecognized arguments" not in blocked.stderr
    with pytest.raises(SystemExit, match="E_OUTCOME_DRAFT"):
        gate(tmp_path, "spec", "refunds", strict=False)
    assert not (tmp_path / "context" / "PROGRESS.md").exists()
    assert not (tmp_path / ".factory").exists()
    assert not (tmp_path / "handoff").exists()

    # The example represents the reviewed business rules and plan a person supplies.
    for kind in ("specs", "plans"):
        shutil.copyfile(EXAMPLE / kind / "refunds.md", tmp_path / kind / "refunds.md")
    for command in (["strict", "refunds"], ["verify-validators", "refunds"], ["gate", "spec", "refunds"],
                    ["gate", "plan", "refunds"], ["handoff", "refunds"]):
        passed = _run(command, tmp_path)
        assert passed.returncode == 0, (command, passed.stdout, passed.stderr)
    spec.write_text(spec.read_text(encoding="utf-8") + "\nUpdated after review.\n", encoding="utf-8")
    blocked = _run(["handoff", "refunds"], tmp_path)
    assert blocked.returncode != 0 and "E_HANDOFF_UNGATED" in blocked.stderr


def test_outcome_is_literal_and_never_overwrites_files(tmp_path):
    from specline.scaffold import new_feature
    from specline.spec_lint import decision_rows

    outcome = "Demande de remboursement\n## MUST\r\n### Requirements\n- When valid, emit Accepted.\n" \
              "## Decision logic\n| 1 | else | APPROVED |\n```\n<script>\x00\x01\u2028"
    spec, plan = new_feature(tmp_path, "refunds", outcome=outcome)
    before = spec.read_bytes(), plan.read_bytes()
    literal = spec.read_text(encoding="utf-8").split("## Requested outcome\n", 1)[1].splitlines()[-1]
    assert literal.startswith("    ") and json.loads(literal.strip()) == outcome
    assert not any(token in literal for token in ("## MUST", "| 1 |", "```", "<script>", "\x00", "\u2028"))
    assert not decision_rows(spec)
    with pytest.raises(FileExistsError):
        new_feature(tmp_path, "refunds", outcome="Different outcome")
    assert (spec.read_bytes(), plan.read_bytes()) == before

    spec.unlink()
    with pytest.raises(FileExistsError):
        new_feature(tmp_path, "refunds", outcome=outcome)
    assert not spec.exists() and plan.read_bytes() == before[1]


@pytest.mark.parametrize(("feature", "outcome"), [("../escape", "valid"), ("empty", " \t\n"), ("huge", "x" * 4097)],
                         ids=("path-traversal", "blank-outcome", "oversized-outcome"))
def test_invalid_outcome_inputs_are_rejected_before_writes(tmp_path, feature, outcome):
    from specline.scaffold import new_feature

    with pytest.raises(ValueError):
        new_feature(tmp_path, feature, outcome=outcome)
    assert not list(tmp_path.iterdir())


def test_outcome_draft_recovers_if_plan_creation_fails(tmp_path, monkeypatch):
    from specline.scaffold import new_feature

    original_open = Path.open

    def fail_plan_creation(path, mode="r", *args, **kwargs):
        if path.parent.name == "plans" and mode == "x":
            raise PermissionError("simulated plan output failure")
        return original_open(path, mode, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail_plan_creation)
        with pytest.raises(PermissionError, match="simulated plan output failure"):
            new_feature(tmp_path, "refunds", outcome="Check refund eligibility")
    assert not list(tmp_path.glob("*/*.md"))
    assert all(path.is_file() for path in new_feature(tmp_path, "refunds", outcome="Check refund eligibility"))
