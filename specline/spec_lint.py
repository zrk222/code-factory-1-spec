"""specline validate — EARS/Gherkin/leak lint. A spec that fails here never
reaches an agent, so ambiguity dies before it costs tokens."""
from __future__ import annotations
from .paths import read_text
import re
from pathlib import Path

EARS = re.compile(r"^\s*-\s+(The system shall|When\b|While\b|If\b|Where\b)", re.M)
REQ_LINE = re.compile(r"^\s*-\s+\S", re.M)
OUTCOME_PENDING_REVIEW = "Status: draft (outcome pending review)"


def validate_spec(path: Path) -> list[str]:
    text = read_text(path)
    errors = []
    if OUTCOME_PENDING_REVIEW in text.splitlines():
        errors.append("E_OUTCOME_DRAFT: review the requested outcome and update the draft status")
    if "## MUST" not in text:
        errors.append("E_NO_MUST: missing '## MUST — Functional core' section")
    must = text.split("## SHOULD")[0]
    reqs_section = must.split("### Requirements")[-1] if "### Requirements" in must else ""
    req_lines = [l for l in REQ_LINE.findall(reqs_section)]
    ears_hits = EARS.findall(reqs_section)
    if not ears_hits:
        errors.append("E_NO_EARS: no requirement uses an EARS keyword (shall/When/While/If/Where)")
    non_ears = max(len(req_lines) - len(ears_hits), 0)
    if req_lines and non_ears > len(req_lines) // 2:
        errors.append(f"E_EARS_RATIO: {non_ears}/{len(req_lines)} requirement lines lack EARS keywords")
    if "```gherkin" not in text:
        errors.append("E_NO_GHERKIN: no acceptance criteria scenario found")
    elif not re.search(r"Given .+", text) or not re.search(r"Then .+", text):
        errors.append("E_GHERKIN_INCOMPLETE: scenario missing Given/Then")
    fence_langs = re.findall(r"```(\w+)", must)
    if any(lang != "gherkin" for lang in fence_langs):
        errors.append("E_IMPL_LEAK: implementation code fence inside MUST section (belongs in plan)")
    if leak := re.search(r"## MUST.*?\b(def |class |function\(|=>)", must, re.S):
        line = must.count("\n", 0, leak.start(1)) + 1
        errors.append(f"E_IMPL_LEAK: code-level detail in MUST section (line {line}: {leak.group(1).strip()!r})")
    if "Status: approved" in text and errors:
        errors.append("E_APPROVED_BUT_INVALID: spec marked approved while failing lint")
    return errors

def decision_rows(path: Path, *, text: str | None = None) -> list[dict]:
    """Parse the 'Decision logic (factory candidates)' table -> rules."""
    if text is None:
        text = read_text(path)
    if "## Decision logic" not in text:
        return []
    section = text.split("## Decision logic")[1]
    rows = []
    for line in section.splitlines():
        m = re.match(r"\s*\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$", line)
        if m:
            rows.append({"n": int(m.group(1)), "if": m.group(2), "then": m.group(3)})
    return rows


def outline_examples(text: str):
    """Yield a scenario title, its step offset and explicit Examples tables."""
    fence = r"(?ms)^\x60{3}gherkin[ \t]*\n(.*?)^\x60{3}[ \t]*$"
    outline = r"(?ms)^[ \t]*Scenario Outline:[ \t]*([^\n]+)\n(.*?)(?=^[ \t]*Scenario(?: Outline)?:|\Z)"
    examples = r"(?m)^[ \t]*Examples:[^\n]*\n((?:[ \t]*\|[^\n]*\|[ \t]*(?:\n|$))*)"
    for block in re.finditer(fence, text):
        for scenario in re.finditer(outline, block[1]):
            body = scenario[2]
            tables = [[[cell.strip() for cell in row.strip()[1:-1].split("|")] for row in table.splitlines()]
                      for table in re.findall(examples, body)]
            step_line = 1 + text.count("\n", 0, block.start(1) + scenario.start(2))
            steps = re.split(r"(?m)^[ \t]*Examples:", body, maxsplit=1)[0]
            yield scenario[1].strip(), step_line, steps, tables
