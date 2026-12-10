"""Reverse-classical mutation checks for SpecLine validators.

Strict lint proves the original spec is well-shaped. This layer mutates one
requirement at a time and requires strict lint to notice. If deleting or
inverting a requirement still passes, that requirement has no observable
validator and the gate itself is hollow.
"""
from __future__ import annotations
from .paths import read_text

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
import os
import re

from .strict_lint import Finding, _requirement_lines, strict_validate_text

_RE_BACKTICK = re.compile(r"`([^`]+)`")
_RE_QUOTED = re.compile(r"(['\"])([^'\"]+)\1")
_RE_DIGITS = re.compile(r"\b(\d+)\b")
_RE_TRUE = re.compile(r"\btrue\b", re.I)
_RE_FALSE = re.compile(r"\bfalse\b", re.I)
_RE_SHALL_NOT = re.compile(r"\bshall\s+not\s+", re.I)
_RE_SHALL = re.compile(r"\bshall\s+(?=[a-z])", re.I)


_STRUCTURAL_ONLY_CODES = {"S_NO_REQS", "S_APPROVED_BUT_AMBIGUOUS"}


@dataclass(frozen=True)
class RequirementMutation:
    index: int
    line: int
    phrase: str
    passed: bool
    evidence: str


@dataclass
class ValidatorMutationReport:
    requirements: list[RequirementMutation] = field(default_factory=list)
    base_findings: list[Finding] = field(default_factory=list)

    @property
    def blocks(self) -> list[Finding]:
        findings = list(self.base_findings)
        for result in self.requirements:
            if not result.passed:
                findings.append(Finding(
                    "S_HOLLOW_VALIDATOR",
                    "BLOCK",
                    result.evidence,
                    result.line,
                ))
        return findings

    @property
    def ok(self) -> bool:
        return not self.blocks

    def attribution(self):
        from .attribution import Attribution, FailureClass, UnitResult

        units = [
            UnitResult(
                unit=f"R{result.index}",
                stage="validator_mutation",
                passed=result.passed,
                evidence=result.evidence,
                failure_class=None if result.passed else FailureClass.HOLLOW_VALIDATOR,
            )
            for result in self.requirements
        ]
        return Attribution("validator_mutation", len(units), sum(u.passed for u in units), units)


def _remove_line_from(lines: list[str], trailing_newline: bool, line_number: int) -> str:
    mutated = lines[: line_number - 1] + lines[line_number:]
    return "\n".join(mutated) + ("\n" if trailing_newline else "")


def _replace_line_from(
    lines: list[str], trailing_newline: bool, line_number: int, replacement: str
) -> str:
    mutated = list(lines)
    mutated[line_number - 1] = replacement
    return "\n".join(mutated) + ("\n" if trailing_newline else "")


def _remove_line(text: str, line_number: int) -> str:
    return _remove_line_from(text.splitlines(), text.endswith("\n"), line_number)


def _replace_line(text: str, line_number: int, replacement: str) -> str:
    return _replace_line_from(text.splitlines(), text.endswith("\n"), line_number, replacement)


def _invert_requirement(line: str) -> str | None:
    literal = _RE_BACKTICK.search(line)
    if literal:
        value = literal.group(1)
        mutated = str(int(value) + 1) if value.isdigit() else f"{value}_MUTANT"
        return line.replace(f"`{value}`", f"`{mutated}`")
    quoted = _RE_QUOTED.search(line)
    if quoted:
        value = quoted.group(2)
        mutated = str(int(value) + 1) if value.isdigit() else f"{value}_MUTANT"
        quote = quoted.group(1)
        return line.replace(f"{quote}{value}{quote}", f"{quote}{mutated}{quote}")
    match = _RE_DIGITS.search(line)
    if match:
        value = str(int(match.group(1)) + 1)
        return line[:match.start(1)] + value + line[match.end(1):]
    if _RE_TRUE.search(line):
        return _RE_TRUE.sub("false", line, count=1)
    if _RE_FALSE.search(line):
        return _RE_FALSE.sub("true", line, count=1)
    if _RE_SHALL_NOT.search(line):
        return _RE_SHALL_NOT.sub("shall ", line, count=1)
    if _RE_SHALL.search(line):
        return _RE_SHALL.sub("shall not ", line, count=1)
    return None


def _killed_by_validator(report) -> bool:
    return any(f.code not in _STRUCTURAL_ONLY_CODES for f in report.blocks)


def _summarize(report) -> str:
    codes = [f.code for f in report.blocks if f.code not in _STRUCTURAL_ONLY_CODES]
    return ", ".join(codes[:3]) if codes else "no validator-specific block"


def _evaluate_requirement_mutation(
    lines: list[str], trailing_newline: bool, index: int, line: int, phrase: str
) -> RequirementMutation:
    deletion_report = strict_validate_text(_remove_line_from(lines, trailing_newline, line))
    deletion_killed = _killed_by_validator(deletion_report)

    inverted = _invert_requirement(phrase)
    inversion_killed = True
    inversion_summary = "not invertible"
    if inverted is not None:
        inversion_report = strict_validate_text(
            _replace_line_from(lines, trailing_newline, line, inverted)
        )
        inversion_killed = _killed_by_validator(inversion_report)
        inversion_summary = _summarize(inversion_report)

    passed = deletion_killed and inversion_killed
    if passed:
        evidence = (
            f"deletion killed by {_summarize(deletion_report)}; "
            f"inversion killed by {inversion_summary}"
        )
    else:
        failures = []
        if not deletion_killed:
            failures.append("deletion mutant survived strict")
        if not inversion_killed:
            failures.append("inversion mutant survived strict")
        evidence = (
            f"{phrase.strip()} :: "
            + "; ".join(failures)
            + " (the requirement's terms are also declared elsewhere, often under SHOULD; "
              "keep requirement literals out of other sections)"
        )
    return RequirementMutation(index, line, phrase, passed, evidence)


def verify_validators(path: Path) -> ValidatorMutationReport:
    text = read_text(path)
    base = strict_validate_text(text)
    if base.blocks:
        return ValidatorMutationReport(base_findings=base.blocks)

    lines = text.splitlines()
    trailing_newline = text.endswith("\n")
    req_items = list(enumerate(_requirement_lines(text), 1))
    if len(req_items) >= 4:
        workers = min(len(req_items), max(2, os.cpu_count() or 2), 6)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(
                pool.map(
                    lambda item: _evaluate_requirement_mutation(
                        lines, trailing_newline, item[0], item[1][0], item[1][1]
                    ),
                    req_items,
                )
            )
    else:
        results = [
            _evaluate_requirement_mutation(lines, trailing_newline, idx, line, phrase)
            for idx, (line, phrase) in req_items
        ]
    return ValidatorMutationReport(results)
