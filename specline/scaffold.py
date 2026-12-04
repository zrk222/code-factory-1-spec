"""specline init — stand up the six-file context system + constitution."""
from __future__ import annotations
import json
import re
import shutil
from pathlib import Path
from .paths import templates_dir, project_dirs, read_text
from .plan_lint import contained_path
from .spec_lint import OUTCOME_PENDING_REVIEW

def init_project(root: Path) -> list[Path]:
    root = Path(root); created = []
    for d in project_dirs(root).values():
        d.mkdir(parents=True, exist_ok=True)
    t = templates_dir()
    for name in ["PROJECT_OVERVIEW.md","ARCHITECTURE.md","CODE_STANDARDS.md",
                 "AI_WORKFLOW_RULES.md","UI_CONTEXT.md","PROGRESS.md"]:
        dst = root/"context"/name
        if not dst.exists():
            shutil.copy(t/"context"/name, dst); created.append(dst)
    for src, dst in [(t/"AGENTS.md", root/"AGENTS.md")]:
        if not dst.exists():
            shutil.copy(src, dst); created.append(dst)
    pd = root/"templates"
    pd.mkdir(exist_ok=True)
    for name in ["SPEC_TEMPLATE.md","PLAN_TEMPLATE.md"]:
        if not (pd/name).exists():
            shutil.copy(t/name, pd/name); created.append(pd/name)
    per = root/"personas"; per.mkdir(exist_ok=True)
    for p in (t/"personas").glob("*.md"):
        if not (per/p.name).exists():
            shutil.copy(p, per/p.name); created.append(per/p.name)
    return created

def new_feature(root: Path, name: str, *, outcome: str | None = None) -> tuple[Path, Path]:
    root = Path(root)
    spec = root/"specs"/f"{name}.md"; plan = root/"plans"/f"{name}.md"
    if outcome is not None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name):
            raise ValueError("invalid feature identity")
        if not isinstance(outcome, str) or not outcome.strip() or len(outcome) > 4096:
            raise ValueError("outcome must contain text and be at most 4096 characters")
        contained_path(root, f"specs/{name}.md")
        contained_path(root, f"plans/{name}.md")
    for path in (spec, plan):
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
    local = root/"templates"
    if outcome is not None:
        for filename in ("SPEC_TEMPLATE.md", "PLAN_TEMPLATE.md"):
            contained_path(root, f"templates/{filename}")
    def t(n): return local/n if (local/n).exists() else templates_dir()/n
    spec_text = read_text(t("SPEC_TEMPLATE.md")).replace("{name}", name)
    plan_text = read_text(t("PLAN_TEMPLATE.md")).replace("{name}", name)
    if outcome is not None:
        # One literal line keeps pasted Markdown and control characters out of the spec syntax.
        literal = json.dumps(outcome, ensure_ascii=False)
        literal = re.sub(r"[#<>`|\x7f-\x9f\u2028\u2029\ud800-\udfff]",
                         lambda m: f"\\u{ord(m[0]):04x}", literal)
        spec_text, replaced = re.subn(r"^Status:[^\n]*", OUTCOME_PENDING_REVIEW,
                                      spec_text, count=1, flags=re.M)
        if not replaced:
            spec_text = f"{OUTCOME_PENDING_REVIEW}\n\n{spec_text}"
        spec_text = (spec_text.rstrip() +
                     "\n\n## Requested outcome\n"
                     "Review this input, fill the specification, and update the draft status.\n\n"
                     f"    {literal}\n")
    created = []
    try:
        for path, body in ((spec, spec_text), (plan, plan_text)):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                created.append(path)
                stream.write(body)
    except (OSError, UnicodeError):
        for path in created:
            path.unlink()
        raise
    return spec, plan
