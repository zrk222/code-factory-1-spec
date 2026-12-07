"""The HSF calibration bridge: decision tables in specs become Harness Software Factory workflow specs
(compiled once, gated, deterministic) instead of agent-improvised if-statements in tissue code.

The emitted YAML is checked against HSF's contract before it is written: a workflow id HSF accepts, fields
typed from the values they are compared with, a status enum built from the statuses the table uses, and,
when HSF is installed, a round-trip through `hsf.spec.loader.load_spec`.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import tempfile
from pathlib import Path

import yaml

from .paths import decode_text
from .plan_lint import contained_path
from .spec_lint import decision_rows, outline_examples

ELSE_WORDS = {"else", "otherwise", "*"}
_KEYWORDS = {"and", "or", "not", "true", "false", "True", "False", "null", "None"}


class HandoffError(SystemExit):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def workflow_id(feature: str) -> str:
    """HSF requires `[a-z][a-z0-9_]*`; SpecLine features may contain capitals, `-` and `.`."""
    slug = re.sub(r"[^a-z0-9_]", "_", feature.lower()).strip("_") or "feature"
    return (slug if slug[0].isalpha() else f"f_{slug}") + "_decisions"


def _python_condition(cond: str) -> str:
    return re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", cond))


def _field_types(cond: str, index: int) -> dict[str, str]:
    """Field name -> HSF type, from the constants each field is compared with."""
    try:
        tree = ast.parse(_python_condition(cond), mode="eval")
    except SyntaxError as exc:
        raise HandoffError("E_HANDOFF_EXPR", f"rule #{index}: cannot parse condition {cond!r} ({exc.msg})") from None
    types: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name):
            for comparator in node.comparators:
                if isinstance(comparator, ast.Constant):
                    value = comparator.value
                    kind = "boolean" if isinstance(value, bool) else "string" if isinstance(value, str) else "float"
                    types[node.left.id] = kind
        if isinstance(node, ast.Name) and node.id not in _KEYWORDS:
            if not re.fullmatch(r"[a-z_][a-z0-9_]*", node.id):
                raise HandoffError("E_HANDOFF_EXPR", f"rule #{index}: field {node.id!r} must be snake_case "
                                   "(HSF field names are lower-case)")
            types.setdefault(node.id, "float")
    return types


def _outcome(then: str) -> dict:
    match = re.match(r"([^\s:=]+)\s*[:=]\s*(.+)", then.strip())
    status, reason = (match.group(1).upper(), match.group(2).strip()) if match else ("APPROVED", then.strip())
    return {"status": status, "reason": reason}


def _hsf_has_inclusive_bounds() -> bool:
    try:
        from hsf.spec.models import FieldSpec
    except ImportError:
        return False
    return "min_inclusive" in getattr(FieldSpec, "model_fields", {})


def _schema(types: dict[str, str]) -> dict:
    """Numbers are bounded to [0, 1e6]. HSF bounds are exclusive unless `min_inclusive` exists, so older HSF
    gets a minimum just below zero; either way an amount of exactly 0 reaches the rules."""
    low = {"min": 0.0, "min_inclusive": True} if _hsf_has_inclusive_bounds() else {"min": -0.000001}
    out = {}
    for name in sorted(types):
        kind = types[name]
        out[name] = {"type": "float", **low, "max": 1000000.0} if kind == "float" else kind
    return out


def build_spec(rows: list[dict], feature: str, owner: str = "specline") -> dict:
    types: dict[str, str] = {}
    rules = []
    for index, row in enumerate(rows, 1):
        cond = row["if"].strip()
        outcome = _outcome(row["then"])
        if cond.lower() in ELSE_WORDS:
            rules.append({"else": outcome})
            continue
        types.update(_field_types(cond, index))
        rules.append({"if": cond, "then": outcome})
    if not any("else" in rule for rule in rules):
        rules.append({"else": {"status": "HUMAN_REVIEW", "reason": "No rule matched"}})
    # HUMAN_REVIEW and DENIED are what HSF's bounds guards return, so they are always declared.
    statuses = sorted({(rule.get("then") or rule.get("else"))["status"] for rule in rules} | {"HUMAN_REVIEW", "DENIED"})
    malformed = [status for status in statuses if not re.fullmatch(r"[A-Z][A-Z0-9_]*", status)]
    if malformed:
        raise HandoffError("E_HANDOFF_STATUS", f"statuses {malformed} must be UPPER_SNAKE identifiers")
    return {"workflow_spec": workflow_id(feature), "version": 1,
            "metadata": {"owner": owner, "compliance": []},
            "inputs": {"input_data": {"text": "string"}},
            "steps": [{"id": "extract_facts", "type": "bounded_invocation", "schema": _schema(types),
                       "on_out_of_bounds": "human_review"},
                      {"id": "decide", "type": "branch", "rules": rules}],
            "outputs": {"AuthResult": {"status": f"enum[{', '.join(statuses)}]", "reason": "string"}}}


def validate_with_hsf(text: str) -> str:
    """'validated', or 'not validated: install code-factory-3-compile'. Raises E_HANDOFF_INVALID on rejection."""
    try:
        from hsf.spec.loader import SpecError, load_spec
    except ImportError:
        return "not validated: install code-factory-3-compile"
    with tempfile.TemporaryDirectory() as staging:
        staged = Path(staging) / "handoff.yaml"
        staged.write_text(text, encoding="utf-8")
        try:
            load_spec(staged)
        except (SpecError, ValueError) as exc:
            raise HandoffError("E_HANDOFF_INVALID", str(exc)) from None
    return "validated"


def _require_spec_gate(root: Path, feature: str, *, snapshot: bytes | None = None) -> None:
    from .gates import spec_gate_current
    if not spec_gate_current(root, feature, snapshot=snapshot):
        raise HandoffError("E_HANDOFF_UNGATED", f"spec {feature!r} has no current spec gate; run "
                           f"`specline gate spec {feature}` (or pass --draft)")


def _example_fact(value: str, kind: str, field: str):
    if kind == "string" and value:
        return value
    try:
        parsed = json.loads(value)
        if kind == "boolean" and type(parsed) is bool:
            return parsed
        if kind == "float" and type(parsed) in {int, float} and math.isfinite(parsed):
            return parsed
    except (ValueError, OverflowError):
        pass
    raise HandoffError("E_HANDOFF_EXAMPLE", f"example field {field!r} requires a {kind} value")


def _reviewed_goldens(source: str, spec: dict) -> str:
    fields = spec["steps"][0]["schema"]
    statuses = set(spec["outputs"]["AuthResult"]["status"][5:-1].split(", "))
    expected_fields = set(fields) | {"expected_status", "expected_reason"}
    cases = []
    expectations = {}
    examples = ((title, table) for title, _, _, tables in outline_examples(source) for table in tables or [[]])
    for title, table in examples:
        head, *rows = table or [[]]
        if set(head) != expected_fields or len(head) != len(fields) + 2 or not rows:
            raise HandoffError("E_HANDOFF_EXAMPLE", "Examples must include every input fact, expected_status and expected_reason")
        for cells in rows:
            if len(cells) != len(head):
                raise HandoffError("E_HANDOFF_EXAMPLE", "Examples row has the wrong number of values")
            row = dict(zip(head, cells))
            expected = {"status": row["expected_status"], "reason": row["expected_reason"]}
            if expected["status"] not in statuses or not expected["reason"]:
                raise HandoffError("E_HANDOFF_EXAMPLE", "Examples need a declared status and a reason")
            facts = {field: _example_fact(row[field], schema["type"] if isinstance(schema, dict) else schema, field)
                     for field, schema in fields.items()}
            key = tuple(facts.values())
            if expectations.setdefault(key, expected) != expected:
                raise HandoffError("E_HANDOFF_EXAMPLE", "Identical input facts have conflicting expectations")
            cases.append(json.dumps({"case_id": f"spec-{len(cases) + 1}", "input_text": title,
                                     "extracted": facts, "expected": expected}))
    if not cases:
        raise HandoffError("E_HANDOFF_EXAMPLE", "Add a Scenario Outline with a reviewed Examples table")
    return "\n".join(cases) + "\n"


def _store_goldens(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
        staged = Path(temporary) / "cases.jsonl"
        staged.write_text(content, encoding="utf-8", newline="\n")
        try:
            os.link(staged, path)
        except FileExistsError:
            if path.read_bytes() != staged.read_bytes():
                raise HandoffError("E_HANDOFF_GOLDENS_EXIST", f"Keep reviewed cases at {path} or move them before exporting")


def handoff_to_hsf(root: Path, feature: str, owner: str = "specline", *, draft: bool = False,
                   goldens: bool = False) -> Path:
    root = Path(root)
    source_path = contained_path(root, f"specs/{feature}.md")
    if draft and goldens:
        raise HandoffError("E_HANDOFF_UNGATED", "Golden cases require a reviewed, gated specification")
    snapshot = source_path.read_bytes() if goldens else None
    source = decode_text(snapshot)[0].removeprefix("\ufeff") if snapshot is not None else None
    rows = decision_rows(source_path, text=source)
    if not rows:
        raise HandoffError("E_HANDOFF_NO_TABLE", "no decision table found in spec (## Decision logic section)")
    if not draft:
        _require_spec_gate(root, feature, snapshot=snapshot)
    spec = build_spec(rows, feature, owner)
    text = yaml.safe_dump(spec, sort_keys=False)
    status = validate_with_hsf(text)
    relative = f"handoff/{spec['workflow_spec']}.yaml"
    out = contained_path(root, relative)
    if goldens:
        content = _reviewed_goldens(source, spec)
        if source_path.read_bytes() != snapshot or status != "validated":
            raise HandoffError("E_HANDOFF_EXAMPLE", "Install HSF and recheck the current reviewed specification")
        golden = contained_path(root, f"goldens/{spec['workflow_spec']}/cases.jsonl")
        _store_goldens(golden, content)
    from .gates import atomic_text
    atomic_text(out, text)
    handoff_to_hsf.last_status = status  # type: ignore[attr-defined]
    return root / relative


def next_steps(out: Path, *, goldens: bool = False) -> str:
    spec_id = out.stem
    if goldens:
        return (f"HSF spec: {out} (validated)\n"
                f"Reviewed cases: goldens/{spec_id}/cases.jsonl\n"
                f'next: hsf compile "{out}" --root "{out.parent.parent}" --challenge')
    return (f"HSF spec: {out} ({getattr(handoff_to_hsf, 'last_status', 'validated')})\n"
            f"next: write reviewed golden cases to goldens/{spec_id}/cases.jsonl, one JSON object per line:\n"
            '  {"case_id": "c00", "input_text": "...", "extracted": {<fields>}, '
            '"expected": {"status": "...", "reason": "..."}}\n'
            f"  (`hsf goldens-draft {out}` drafts the inputs for review)\n"
            f"then: hsf compile {out}")
