"""关单脚本测试：在临时 git 仓库中以子进程运行，只看返回码、提示和文件变化。"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "templates/project/scripts/close-ticket.py"
SLUG = "demo"
REVIEWS = f"docs/reviews/{SLUG}"
ISSUES = f".scratch/{SLUG}/issues"
TICKET = f"{ISSUES}/02-feature.md"


class CloseTicketCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        self.git("init", "-q", "-b", "spec")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.invalid")
        self.write(f"{ISSUES}/01-base.md", "# 01\n\n**Blocked by:** None (can start immediately)\n\n**Status:** completed\n")
        self.ticket()
        self.write("app.py", "x = 1\n")
        self.commit("tickets")

    # ---- 搭建 ----
    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, name, text):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def ticket(self, status="in_progress", blocked="01"):
        self.write(TICKET, f"# 02: 功能\n\n**Blocked by:** {blocked}\n\n**Status:** {status}\n\n- [ ] 标准\n")

    def implement(self, text=None):
        self.serial = getattr(self, "serial", 1) + 1
        text = text or f"x = {self.serial}\n"
        self.write("app.py", text)
        return self.commit("impl")

    def submission(self, sha, n=1):
        self.write(f"{REVIEWS}/02-submission-round{n}.md", f"# 提审\n\n> **提审 commit**：`{sha}`  \n")
        self.commit("submit")

    def acceptance(self, sha, n=1, verdict="ACCEPTED", line=None, evidence=None):
        evidence = evidence or f'{{"commit": "{sha}"}}'
        line = f"> **裁决**：**{verdict}**" if line is None else line
        self.write(f"{REVIEWS}/02-acceptance-round{n}.md",
                   f"# 验收\n\n> **复验 commit**：`{sha}`（与提审报告一致）  \n{line}\n\n## 四、裁决\n")
        self.write(f"{REVIEWS}/02-evidence-round{n}.json", evidence)

    def reviewed(self, **kw):
        sha = self.implement()
        self.submission(sha)
        self.acceptance(kw.pop("sha", sha), **kw)
        self.commit("review")
        return sha

    # ---- 断言 ----
    def snapshot(self):
        files = {str(p.relative_to(self.dir)): p.read_bytes() for p in self.dir.rglob("*")
                 if p.is_file() and ".git" not in p.relative_to(self.dir).parts}
        return files, self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("diff", "--cached")

    def run_script(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), SLUG, "02", *args],
                              cwd=self.dir, env=self.env, capture_output=True, text=True)

    def assert_rejected(self, reason, *args):
        for mode in ((), ("--close",)):
            before = self.snapshot()
            r = self.run_script(*args, *mode)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(reason, r.stderr)
            self.assertEqual(before, self.snapshot(), "拒绝时不得改动任何内容")


class PassTest(CloseTicketCase):
    def test_check_only_passes_and_changes_nothing(self):
        self.reviewed()
        before = self.snapshot()
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(before, self.snapshot())

    def test_close_updates_status_and_commits(self):
        self.reviewed()
        head = self.git("rev-parse", "HEAD")
        r = self.run_script("--close")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("**Status:** completed\n", (self.dir / TICKET).read_text(encoding="utf-8"))
        self.assertEqual(self.git("rev-parse", "HEAD^"), head)
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD"), TICKET)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_second_close_is_rejected(self):
        self.reviewed()
        self.run_script("--close")
        self.assert_rejected("in_progress")

    def test_accepted_after_rework(self):
        self.reviewed(verdict="CHANGES_REQUIRED")
        sha = self.implement("x = 3\n")
        self.submission(sha, 2)
        self.acceptance(sha, 2)
        self.commit("review2")
        self.assertEqual(self.run_script().returncode, 0)

    def test_round_10_is_newer_than_round_9(self):
        self.reviewed(n=1, verdict="CHANGES_REQUIRED")
        sha = self.git("rev-parse", "HEAD")
        for n, v in ((9, "ACCEPTED"), (10, "CHANGES_REQUIRED")):
            self.submission(sha, n)
            self.acceptance(sha, n, v)
            self.commit("review")
        self.assert_rejected("CHANGES_REQUIRED")

    def test_short_hash_matches_full_hash(self):
        sha = self.implement()
        self.submission(sha[:10])
        self.acceptance(sha)
        self.commit("review")
        self.assertEqual(self.run_script().returncode, 0)

    def test_failed_commit_restores_everything(self):
        self.reviewed()
        hook = self.dir / ".git/hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        before = self.snapshot()
        r = self.run_script("--close")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(before, self.snapshot())


class TicketTest(CloseTicketCase):
    def test_ticket_not_in_progress(self):
        self.ticket(status="ready-for-agent")
        self.reviewed()
        self.assert_rejected("in_progress")

    def test_blocker_not_completed(self):
        self.write(f"{ISSUES}/01-base.md", "# 01\n\n**Blocked by:** None\n\n**Status:** in_progress\n")
        self.reviewed()
        self.assert_rejected("前置工单 01")

    def test_every_listed_blocker_is_checked(self):
        for sep in ("01、03", "01, 03", "01 and 03", "01: 基础\n- 03: 其他"):
            with self.subTest(sep):
                self.ticket(blocked=sep)
                self.write(f"{ISSUES}/03-other.md", "# 03\n\n**Blocked by:** None\n\n**Status:** ready-for-agent\n")
                self.reviewed()
                self.assert_rejected("前置工单 03")

    def test_missing_blocker_file(self):
        self.ticket(blocked="01、09")
        self.reviewed()
        self.assert_rejected("09")

    def test_field_after_blockers_is_not_a_blocker(self):
        self.ticket(blocked="None\n**Created:** 2026-12-31")
        self.reviewed()
        self.assertEqual(self.run_script().returncode, 0)

    def test_unreadable_blockers(self):
        for text in ("待定", "无法确定", "Nonexistent"):
            with self.subTest(text):
                self.ticket(blocked=text)
                self.reviewed()
                self.assert_rejected("Blocked by")

    def test_no_blockers(self):
        for text in ("None", "None (can start immediately)", "无", "无（可立即开工）"):
            with self.subTest(text):
                self.ticket(blocked=text)
                self.reviewed()
                self.assertEqual(self.run_script().returncode, 0)

    def test_duplicate_status_line(self):
        self.write(TICKET, "**Blocked by:** 01\n\n**Status:** in_progress\n\n**Status:** completed\n")
        self.reviewed()
        self.assert_rejected("Status")

    def test_missing_ticket(self):
        self.reviewed()
        self.git("rm", "-q", TICKET)
        self.git("commit", "-q", "-m", "rm")
        self.assert_rejected("工单文件")


class ReportTest(CloseTicketCase):
    def test_other_verdicts(self):
        for verdict in ("CHANGES_REQUIRED", "SPEC_DEFECT"):
            with self.subTest(verdict):
                self.reviewed(verdict=verdict)
                self.assert_rejected(verdict)

    def test_no_reports(self):
        self.assert_rejected("提审报告")

    def test_missing_acceptance(self):
        self.submission(self.implement())
        self.assert_rejected("验收报告")

    def test_missing_evidence(self):
        self.reviewed()
        self.git("rm", "-q", f"{REVIEWS}/02-evidence-round1.json")
        self.git("commit", "-q", "-m", "rm")
        self.assert_rejected("证据")

    def test_bad_evidence(self):
        for text in ("{oops", "{}", '"x"'):
            with self.subTest(text):
                self.reviewed(evidence=text)
                self.assert_rejected("证据")

    def test_verdict_missing(self):
        self.reviewed(line="")
        self.assert_rejected("裁决")

    def test_verdict_twice(self):
        self.reviewed(line="> **裁决**：**ACCEPTED**\n> **裁决**：**CHANGES_REQUIRED**")
        self.assert_rejected("恰好出现一次")

    def test_verdict_illegal(self):
        for v in ("PASS", "ACCEPTED / CHANGES_REQUIRED", "NOT ACCEPTED", "accepted"):
            with self.subTest(v):
                self.reviewed(verdict=v)
                self.assert_rejected("取值非法")

    def test_newer_submission_exists(self):
        sha = self.reviewed()
        self.submission(sha, 2)
        self.assert_rejected("第 2 轮")

    def test_deleted_round_is_rejected(self):
        sha = self.reviewed()
        self.submission(sha, 2)
        self.acceptance(sha, 2, "CHANGES_REQUIRED")
        self.commit("review2")
        for p in (self.dir / REVIEWS).glob("02-*-round2.*"):
            p.unlink()
        self.assert_rejected("删除")
        self.commit("drop")
        self.assert_rejected("删除")

    def test_misnamed_report_can_be_renamed(self):
        sha = self.reviewed()
        folder = self.dir / REVIEWS
        (folder / "02-evidence-round01.json").write_text("{}", encoding="utf-8")
        self.commit("misnamed")
        self.assert_rejected("命名")
        (folder / "02-evidence-round01.json").unlink()
        self.commit("fixed")
        self.assertEqual(self.run_script().returncode, 0, self.run_script().stderr)

    def test_ignored_log_beside_reports_is_not_a_record(self):
        self.write(".gitignore", "*.log\n*.tmp\n")
        self.reviewed()
        self.write(f"{REVIEWS}/02-pytest.log", "x")
        self.write(f"{REVIEWS}/02-acceptance-round1.md.tmp", "x")
        self.assertEqual(self.run_script().returncode, 0, self.run_script().stderr)

    def test_evidence_with_bom(self):
        sha = self.implement()
        self.submission(sha)
        self.acceptance(sha, evidence='\ufeff{"a": 1}')
        self.commit("review")
        self.assertEqual(self.run_script().returncode, 0)

    def test_malformed_round_name(self):
        self.reviewed()
        self.write(f"{REVIEWS}/02-submission-round02.md", "x")
        self.commit("odd")
        self.assert_rejected("命名")


class CommitTest(CloseTicketCase):
    def test_commit_mismatch(self):
        self.reviewed(sha=self.git("rev-parse", "HEAD"))
        self.assert_rejected("不一致")

    def test_unknown_commit(self):
        self.submission("deadbeef" * 5)
        self.acceptance("deadbeef" * 5)
        self.commit("review")
        self.assert_rejected("不存在")

    def test_commit_on_other_branch(self):
        self.git("switch", "-q", "-c", "other")
        sha = self.implement()
        self.git("switch", "-q", "spec")
        self.submission(sha)
        self.acceptance(sha)
        self.commit("review")
        self.assert_rejected("当前分支")

    def test_code_committed_after_review(self):
        self.reviewed()
        self.implement("x = 99\n")
        self.assert_rejected("app.py")

    def test_code_changed_uncommitted(self):
        self.reviewed()
        self.write("app.py", "x = 99\n")
        self.assert_rejected("app.py")

    def test_code_staged_but_reverted_in_worktree(self):
        self.reviewed()
        self.write("app.py", "x = 99\n")
        self.git("add", "app.py")
        self.write("app.py", "x = 2\n")
        self.assert_rejected("app.py")

    def test_untracked_file_in_chinese_dir(self):
        self.reviewed()
        self.write("新目录/新文件.py", "1\n")
        self.assert_rejected("新目录/新文件.py")

    def test_unrelated_file_can_wait_in_ignored_folder(self):
        self.write(".gitignore", "/待入库/\n")
        self.commit("ignore")
        self.reviewed()
        self.write("资料.md", "新资料\n")
        self.assert_rejected("待入库/")
        (self.dir / "待入库").mkdir()
        (self.dir / "资料.md").rename(self.dir / "待入库/资料.md")
        self.assertEqual(self.run_script("--close").returncode, 0)
        self.assertTrue((self.dir / "待入库/资料.md").is_file())

    def test_unrelated_commit_can_be_reverted(self):
        self.reviewed()
        self.write("资料.md", "新资料\n")
        self.commit("extra")
        self.assert_rejected("git revert")
        self.git("revert", "--no-edit", "HEAD")
        self.assertEqual(self.run_script("--close").returncode, 0)

    def test_code_moved_into_reviews(self):
        self.reviewed()
        self.git("mv", "app.py", f"{REVIEWS}/app.py")
        self.assert_rejected("app.py")

    def test_acceptance_criteria_changed_after_review(self):
        self.reviewed()
        path = self.dir / TICKET
        path.write_text(path.read_text(encoding="utf-8").replace("标准", "降低后的标准"), encoding="utf-8")
        self.assert_rejected("工单内容")
        self.commit("weaken")
        self.assert_rejected("工单内容")

    def test_ticked_checkbox_and_status_may_change(self):
        self.ticket(status="ready-for-agent")
        self.reviewed()
        self.ticket()
        path = self.dir / TICKET
        path.write_text(path.read_text(encoding="utf-8").replace("[ ]", "[x]"), encoding="utf-8")
        r = self.run_script("--close")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_status_line_and_checkbox_variants_may_change(self):
        for before, after in (
            ("**Status:** 待办\n\n- [ ] 标准\n", "**Status:** in_progress\n\n- [x] 标准\n"),
            ("**Status:** ready for agent（可开工）\n\n1. [ ] 标准", "**Status:** `in_progress`\n\n1. [x] 标准\n\n"),
            ("- [ ] 标准\n", "**Status:** in_progress\n\n- [ ] 标准  \n"),
        ):
            with self.subTest(before=before):
                head = "# 02\n\n**Blocked by:** 01\n\n"
                self.write(TICKET, head + before)
                self.reviewed()
                self.write(TICKET, head + after)
                self.assertEqual(self.run_script().returncode, 0, self.run_script().stderr)

    def test_spec_changed_after_review(self):
        self.reviewed()
        self.write(f".scratch/{SLUG}/spec.md", "改了\n")
        self.assert_rejected("spec.md")


class ReviewerScopeTest(CloseTicketCase):
    FLAG = "--no-reviewer-commit"

    def test_reviewer_commit_touches_other_file(self):
        sha = self.implement()
        self.submission(sha)
        self.acceptance(sha)
        self.write(f"{REVIEWS}/02-submission-round1.md", f"改写\n> **提审 commit**：`{sha}`\n")
        self.commit("review")
        self.assert_rejected("Reviewer")

    def test_verdict_edited_after_review(self):
        sha = self.reviewed(verdict="CHANGES_REQUIRED")
        self.acceptance(sha)
        self.commit("tamper")
        self.assert_rejected("Reviewer")

    def test_verdict_and_evidence_both_rewritten_after_review(self):
        sha = self.reviewed(verdict="CHANGES_REQUIRED")
        self.acceptance(sha, evidence='{"tests": "rewritten"}')
        self.commit("tamper")
        self.assert_rejected("Reviewer")

    def test_verdict_edited_without_commit(self):
        sha = self.reviewed(verdict="CHANGES_REQUIRED")
        self.acceptance(sha)
        self.assert_rejected("Reviewer")

    def test_uncommitted_reports_need_the_flag(self):
        sha = self.implement()
        self.submission(sha)
        self.acceptance(sha)
        self.assert_rejected("Reviewer")
        self.assertEqual(self.run_script(self.FLAG).returncode, 0)

    def test_flag_close_commits_all_reports_of_the_ticket(self):
        sha = self.implement()
        self.write(f"{REVIEWS}/02-submission-round1.md", f"> **提审 commit**：`{sha}`\n")
        self.acceptance(sha)
        r = self.run_script(self.FLAG, "--close")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(len(self.git("diff", "--name-only", "HEAD^", "HEAD").splitlines()), 4)

    def test_flag_still_checks_code(self):
        self.reviewed()
        self.write("app.py", "x = 99\n")
        self.assert_rejected("app.py", self.FLAG)


class UsageTest(CloseTicketCase):
    def test_remote_tracker_checks_without_ticket_file(self):
        self.git("rm", "-qr", ".scratch")
        self.git("commit", "-q", "-m", "remote tracker")
        self.reviewed()
        r = self.run_script("--remote-tracker")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_script("--remote-tracker", "--close").returncode, 64)

    def test_bad_usage(self):
        for args in (["../x", "02"], [SLUG, "abc"], [SLUG]):
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], cwd=self.dir, env=self.env,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 64, args)

    def test_detached_head_is_rejected(self):
        self.reviewed()
        self.git("switch", "-q", "--detach")
        self.assert_rejected("分支")

    def test_outside_git(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), SLUG, "02"], cwd=d, env=self.env,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("git", r.stderr)


if __name__ == "__main__":
    unittest.main()
