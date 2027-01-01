"""Herdr 版特有的行为：Reviewer 不提交，关单时补交各轮评审记录；安装后的技能完整可用。"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_close_ticket import REVIEWS, TICKET, CloseTicketCase

REPO = Path(__file__).resolve().parents[2]


class CloseWithoutReviewerCommitTest(CloseTicketCase):
    def finish_round(self, n, verdict):
        """只提交代码；提审、验收和证据都只落盘。"""
        self.write("app.py", f"x = 'round{n}'\n")
        self.git("commit", "-q", "-m", f"impl{n}", "--", "app.py")
        sha = self.git("rev-parse", "HEAD")
        self.write(f"{REVIEWS}/02-submission-round{n}.md", f"> **提审 commit**：`{sha}`  \n")
        self.acceptance(sha, n, verdict)

    def test_close_commits_reports_of_every_round(self):
        self.finish_round(1, "CHANGES_REQUIRED")
        self.finish_round(2, "ACCEPTED")
        r = self.run_script("--no-reviewer-commit", "--close")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(len(self.git("ls-files", "--", REVIEWS).splitlines()), 6)
        self.assertIn("**Status:** completed", (self.dir / TICKET).read_text(encoding="utf-8"))

    def test_spec_defect_does_not_close(self):
        self.finish_round(1, "SPEC_DEFECT")
        self.assert_rejected("SPEC_DEFECT", "--no-reviewer-commit")

    def test_spec_must_be_committed_before_submission(self):
        spec = ".scratch/demo/spec.md"
        self.write(spec, "修订\n")
        self.finish_round(1, "ACCEPTED")
        self.assert_rejected("spec.md", "--no-reviewer-commit")
        self.git("add", spec)
        self.git("commit", "-q", "-m", "spec")
        self.finish_round(2, "ACCEPTED")
        self.assertEqual(self.run_script("--no-reviewer-commit", "--close").returncode, 0)

    def test_ignored_reports_are_rejected(self):
        self.write(".gitignore", "*.json\n")
        self.git("add", ".gitignore")
        self.git("commit", "-q", "-m", "ignore")
        self.finish_round(1, "ACCEPTED")
        self.assert_rejected(".gitignore", "--no-reviewer-commit")
        self.git("add", "-f", f"{REVIEWS}/02-evidence-round1.json")
        r = self.run_script("--no-reviewer-commit", "--close")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.git("ls-files", "--", REVIEWS).splitlines()), 3)

    def test_force_added_ticket_in_ignored_directory(self):
        self.write(".gitignore", ".scratch/\n")
        self.git("add", ".gitignore")
        self.git("commit", "-q", "-m", "ignore")
        self.finish_round(1, "ACCEPTED")
        r = self.run_script("--no-reviewer-commit", "--close")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("**Status:** completed", self.git("show", f"HEAD:{TICKET}"))

    def test_ascii_terminal_does_not_turn_success_into_failure(self):
        self.finish_round(1, "ACCEPTED")
        self.env["PYTHONIOENCODING"] = "ascii"
        script = REPO / "templates/project/scripts/close-ticket.py"
        r = subprocess.run([sys.executable, str(script), "demo", "02", "--no-reviewer-commit", "--close"],
                           cwd=self.dir, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_code_changed_after_review(self):
        self.finish_round(1, "ACCEPTED")
        self.write("app.py", "x = 'later'\n")
        self.assert_rejected("app.py", "--no-reviewer-commit")


class WaitTimeoutHintTest(unittest.TestCase):
    def test_timeout_tells_coder_to_check_the_reviewer(self):
        script = REPO / "templates/project/scripts/wait-for-verdict.sh"
        r = subprocess.run(["bash", str(script), "/不存在.md", "0"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Reviewer", r.stdout)
        self.assertIn("3 次", r.stdout)


class SkillInstallTest(unittest.TestCase):
    """装到临时 HOME，不碰真实的技能目录。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        (self.home / ".claude/skills").mkdir(parents=True)
        r = subprocess.run(["bash", str(REPO / "skills/install.sh")], env={**os.environ, "HOME": str(self.home)},
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.skill = self.home / ".agents/skills/herdr-dual-agent"

    def test_whole_skeleton_is_installed(self):
        source = REPO / "templates/project"
        expected = {p.relative_to(source) for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        project = self.skill / "assets/project"
        self.assertEqual({p.relative_to(project) for p in project.rglob("*") if p.is_file()}, expected)
        for name in ("wait-for-verdict.sh", "close-ticket.py"):
            self.assertTrue(os.access(project / "scripts" / name, os.X_OK), name)
        self.assertTrue((self.home / ".claude/skills/herdr-dual-agent/SKILL.md").is_file())

    def test_no_paths_that_only_exist_in_the_source_repo(self):
        for path in self.skill.rglob("*.md"):
            with self.subTest(path.relative_to(self.skill)):
                self.assertNotIn("templates/", path.read_text(encoding="utf-8"))

    def test_skill_references_exist(self):
        text = (self.skill / "SKILL.md").read_text(encoding="utf-8")
        for name in re.findall(r"`(references/[\w./-]+)`", text):
            self.assertTrue((self.skill / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
