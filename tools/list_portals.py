"""List portal candidates without importing or executing any skill code."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def portals(root: Path = ROOT) -> list[str]:
    skills = root / ".agents" / "skills"
    if skills.parent.is_symlink() or skills.is_symlink() or not skills.is_dir():
        return []
    result = []
    for skill in sorted(skills.iterdir()):
        # /add-portal reserves kebab-case *-search names. Other skills may
        # also ship TypeScript CLIs. Never pass shell metacharacters through.
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-search", skill.name):
            continue
        cli = skill / "cli"
        files = (skill / "SKILL.md", cli / "package.json", cli / "src" / "cli.ts")
        if any(p.is_symlink() for p in (skill, cli, cli / "src", *files)):
            continue
        if all(p.is_file() for p in files):
            result.append(skill.name)
    return result


if __name__ == "__main__":
    print(json.dumps(portals()))
