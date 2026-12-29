import tempfile
import unittest
from pathlib import Path

from tools.list_portals import portals


class PortalDiscovery(unittest.TestCase):
    def test_mixed_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(portals(root), [])
            skills = root / ".agents" / "skills"
            for name in ("workflow", "partial-search", "job-apply", "bad;name-search", "board-search"):
                folder = skills / name
                folder.mkdir(parents=True)
                (folder / "SKILL.md").touch()
                if name != "workflow":
                    (folder / "cli" / "src").mkdir(parents=True)
                    (folder / "cli" / "package.json").write_text("{}")
                    if name in ("job-apply", "bad;name-search"):
                        (folder / "cli" / "src" / "cli.ts").touch()
            self.assertEqual(portals(root), [])
            entry = skills / "board-search" / "cli" / "src" / "cli.ts"
            entry.touch()
            self.assertEqual(portals(root), ["board-search"])
            (skills / "board-search" / "SKILL.md").unlink()
            self.assertEqual(portals(root), [])

    def test_linked_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / ".agents" / "skills" / "linked-search"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").touch()
            (root / "src").mkdir()
            (root / "src" / "cli.ts").touch()
            (root / "package.json").touch()
            try:
                (skill / "cli").symlink_to(root, target_is_directory=True)
            except OSError:
                self.skipTest("symlink creation unavailable")
            self.assertEqual(portals(root), [])
