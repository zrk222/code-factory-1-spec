"""Agent adapters — one command wires SpecLine into Claude Code, Codex, or
any agent harness. The constitution IS the agent config; packets are the
session protocol; slash commands make the loop one keystroke."""
from __future__ import annotations
from .paths import read_text
from pathlib import Path

CLAUDE_NEXT_CMD = """Read context/PROGRESS.md, then run `specline loop next <feature>`.
Open ONLY the packet file it prints and the files the packet lists.
Complete the packet's single task, run its verify command, then run
`specline loop done <feature> <task-id>` and STOP. Do not start another task.
"""

def _wire_protocol(dst: Path, constitution: str) -> Path:
    """Append the protocol to an existing file; never overwrite user content."""
    block = "\n\n## SpecLine protocol\n" + CLAUDE_NEXT_CMD
    if not dst.exists():
        dst.write_text(constitution + block, encoding="utf-8")
    elif "## SpecLine protocol" not in (existing := read_text(dst)):
        dst.write_text(existing.rstrip("\n") + block, encoding="utf-8")
    return dst


def wire_agent(root: Path, agent: str) -> list[Path]:
    root = Path(root)
    constitution = read_text(root/"AGENTS.md")
    if agent == "codex":  # Codex reads AGENTS.md natively
        return [_wire_protocol(root/"AGENTS.md", constitution)]
    if agent not in {"claude", "claude-code"}:
        return [_wire_protocol(root/f"{agent.upper()}_AGENT.md", constitution)]
    created = [_wire_protocol(root/"CLAUDE.md", constitution)]
    cmd_dir = root/".claude"/"commands"; cmd_dir.mkdir(parents=True, exist_ok=True)
    c = cmd_dir/"next-task.md"; c.write_text(CLAUDE_NEXT_CMD, encoding="utf-8"); created.append(c)
    return created
