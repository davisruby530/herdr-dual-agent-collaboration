#!/usr/bin/env python3
"""核对一张工单能否关闭；加 --close 时在通过后改为 completed 并提交。

用法（在实现工单的分支上、项目工作区内运行）：
    python3 scripts/close-ticket.py <spec-slug> <NN> [--close]

    --close               检查通过后更新工单状态，连同本工单的评审记录一起提交
    --no-reviewer-commit  Reviewer 不自行提交裁决的项目使用，跳过 Reviewer 提交范围检查
    --remote-tracker      工单不在本地 Markdown 中：跳过工单文件检查，不能与 --close 同用

退出码：0 = 可以关单（或已关单）；1 = 拒绝，原因见 stderr，且未改动任何内容；64 = 用法错误

本脚本用来防止疏漏，不能防止蓄意伪造，也查不出还没提交就被删掉的评审记录：各 agent 使用同一系统用户，git 记录不足以证明身份。
除本工单的评审记录外，被 .gitignore 排除的文件不在检查范围内，由提审报告中的 SHA-256 负责。
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERDICTS = ("ACCEPTED", "CHANGES_REQUIRED", "SPEC_DEFECT")
STATUS = re.compile(r"^((?:\*\*Status:\*\*|Status:)[ \t]*`?)([A-Za-z_-]+)(`?[ \t]*\r?)$", re.M)
# 到空行或下一个字段为止
BLOCKED = re.compile(r"^(?:\*\*Blocked by:\*\*|Blocked by:)[ \t]*(.*\S.*(?:\n|\Z)(?:(?!\*\*[^*\n]+(?::\*\*|：\*\*|\*\*[:：])|Status:).*\S.*(?:\n|\Z))*)", re.M)
STATUS_LINE = re.compile(r"^(?:\*\*Status:\*\*|Status:).*$", re.M)
CHECKBOX = re.compile(r"^(\s*(?:[-*+]|\d+[.)]) \[)[xX](\])", re.M)


class Rejected(Exception):
    pass


def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    if r.returncode:
        raise Rejected(f"git {args[0]} 失败：{r.stderr.decode(errors='replace').strip()}")
    return r.stdout.decode("utf-8", "surrogateescape")


def paths(output):
    return [p for p in output.split("\0") if p]


def field(text, name, where):
    """取报告头部形如 `> **名称**：值` 的字段；必须恰好出现一次。"""
    found = re.findall(rf"^[>\s]*\*\*{re.escape(name)}\*\*[ \t]*[：:][ \t]*(.*?)[ \t\r]*$", text, re.M)
    if len(found) != 1:
        raise Rejected(f"{where}的“{name}”字段应恰好出现一次，实际 {len(found)} 次")
    return found[0]


class Closer:
    def __init__(self, opts):
        self.opts = opts
        try:
            self.root = Path(git("rev-parse", "--show-toplevel").rstrip("\n"))
        except (Rejected, FileNotFoundError):
            raise Rejected("当前目录不在 git 仓库中，或未安装 git")
        self.reviews = f"docs/reviews/{opts.slug}/"
        self.issues = f".scratch/{opts.slug}/issues/"
        self.ticket = None

    def git(self, *args):
        return git(*args, cwd=self.root)

    def read(self, rel, label):
        path = self.root / rel
        if not path.is_file():
            raise Rejected(f"缺少{label}：{rel}")
        try:
            return path.read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise Rejected(f"{label}不是 UTF-8 文本：{rel}")

    # ---- 工单 ----
    def ticket_path(self, number):
        found = sorted((self.root / self.issues).glob(f"{number}-*.md"))
        if len(found) != 1:
            raise Rejected(f"编号 {number} 应恰好对应一个工单文件，在 {self.issues} 找到 {len(found)} 个")
        return self.issues + found[0].name

    def status(self, rel):
        found = STATUS.findall(self.read(rel, "工单文件"))
        if len(found) != 1:
            raise Rejected(f"工单文件应恰好有一行可读的 Status，实际 {len(found)} 行：{rel}")
        return found[0][1]

    def check_ticket(self):
        self.ticket = self.ticket_path(self.opts.number)
        if not self.git("ls-files", "--", self.ticket).strip():
            raise Rejected(f"工单文件未纳入 git：{self.ticket}")
        status = self.status(self.ticket)
        if status != "in_progress":
            raise Rejected(f"工单状态应为 in_progress，实际为 {status}")

    def check_blockers(self):
        found = BLOCKED.findall(self.read(self.ticket, "工单文件"))
        if len(found) != 1:
            raise Rejected(f"工单应恰好有一处 Blocked by，实际 {len(found)} 处")
        text = found[0].strip()
        # 宁可多查：文中出现的每个两位以上数字都按前置工单处理
        numbers = sorted(set(re.findall(r"(?<!\d)\d{2,}(?!\d)", text)))
        if not numbers and re.match(r"(none|无)(?!\w)", text, re.I):
            return
        if not numbers:
            raise Rejected(f"无法从 Blocked by 读出工单编号：{text}")
        for number in numbers:
            status = self.status(self.ticket_path(number))
            if status != "completed":
                raise Rejected(f"前置工单 {number} 尚未完成（{status}）")

    # ---- 评审记录 ----
    def check_reports(self):
        number, rounds = self.opts.number, set()
        folder = self.root / self.reviews
        for p in folder.glob(f"{number}-*") if folder.is_dir() else ():
            if not re.match(rf"{number}-(submission|acceptance|evidence)-round.*\.(md|json)$", p.name):
                continue
            m = re.fullmatch(rf"{number}-(?:(?:submission|acceptance)-round([1-9]\d*)\.md|evidence-round([1-9]\d*)\.json)", p.name)
            if not m:
                raise Rejected(f"评审记录命名不符合约定：{self.reviews}{p.name}")
            rounds.add(int(m[1] or m[2]))
        if not rounds:
            raise Rejected(f"没有找到工单 {number} 的提审报告：{self.reviews}")
        n = self.round = max(rounds)
        self.acceptance = f"{self.reviews}{number}-acceptance-round{n}.md"
        self.evidence = f"{self.reviews}{number}-evidence-round{n}.json"
        submission = self.read(f"{self.reviews}{number}-submission-round{n}.md", f"第 {n} 轮提审报告")
        acceptance = self.read(self.acceptance, f"第 {n} 轮验收报告")
        try:
            evidence = json.loads(self.read(self.evidence, f"第 {n} 轮证据"))
        except ValueError as e:
            raise Rejected(f"证据不是有效的 JSON：{self.evidence}（{e}）")
        if not isinstance(evidence, (dict, list)) or not evidence:
            raise Rejected(f"证据内容为空或不是对象、列表：{self.evidence}")

        verdict = field(acceptance, "裁决", "验收报告").strip("*` ")
        if verdict not in VERDICTS:
            raise Rejected(f"裁决取值非法：{verdict!r}，只允许 {'、'.join(VERDICTS)}")
        if verdict != "ACCEPTED":
            raise Rejected(f"第 {n} 轮裁决为 {verdict}，不能关单")

        submitted = self.commit_of(field(submission, "提审 commit", "提审报告"), "提审报告")
        self.commit = self.commit_of(field(acceptance, "复验 commit", "验收报告"), "验收报告")
        if submitted != self.commit:
            raise Rejected(f"复验 commit 与提审 commit 不一致：{self.commit[:12]} / {submitted[:12]}")

    def commit_of(self, value, where):
        m = re.match(r"`?([0-9a-f]{7,64})(?![0-9A-Za-z])", value)
        if not m:
            raise Rejected(f"{where}中的 commit 无法读取：{value!r}")
        try:
            return self.git("rev-parse", "--verify", "--quiet", "--end-of-options", m[1] + "^{commit}").strip()
        except Rejected:
            raise Rejected(f"{where}中的 commit 不存在或有歧义：{m[1]}")

    # ---- 复验之后的改动 ----
    def check_changes(self):
        try:
            self.git("symbolic-ref", "--quiet", "HEAD")
        except Rejected:
            raise Rejected("当前不在任何分支上（detached HEAD），请切换到 Spec 分支")
        try:
            self.git("merge-base", "--is-ancestor", self.commit, "HEAD")
        except Rejected:
            raise Rejected(f"复验 commit 不在当前分支上：{self.commit[:12]}")
        self.check_ticket_text()
        self.check_deleted_reports()
        changed = set(paths(self.git("diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", self.commit, "HEAD")))
        changed |= self.uncommitted()
        outside = sorted(p for p in changed if not self.allowed(p))
        if outside:
            more = f" 等 {len(outside)} 个" if len(outside) > 10 else ""
            raise Rejected("复验之后还有其他改动：" + "、".join(outside[:10]) + more +
                           "\n处理办法：与本工单无关的，先移到 待入库/（已提交的用 git revert 撤回），关单后再入库；"
                           "会影响本工单的，由负责人决定，同意后重新提审一轮")

    def check_ticket_text(self):
        """除状态行、勾选框和空白外，工单内容须与复验时一致。"""
        if self.opts.remote_tracker:
            return
        try:
            reviewed = self.git("show", f"{self.commit}:{self.ticket}")
        except Rejected:
            raise Rejected(f"复验 commit 中没有工单文件：{self.ticket}")

        def normal(text):
            text = text.replace("\r\n", "\n").removeprefix("\ufeff")
            text = CHECKBOX.sub(r"\1 \2", STATUS_LINE.sub("", text, count=1))
            return [line.rstrip() for line in text.split("\n") if line.strip()]

        if normal(reviewed) != normal(self.read(self.ticket, "工单文件")):
            raise Rejected(f"复验之后工单内容有改动（状态行和勾选框除外）：{self.ticket}")

    def is_record(self, path):
        name = path.rsplit("/", 1)[-1]
        return bool(re.fullmatch(rf"{self.opts.number}-(?:(?:submission|acceptance)-round[1-9]\d*\.md|evidence-round[1-9]\d*\.json)", name))

    def check_deleted_reports(self):
        """复验之后入库过的评审记录不能再删除，否则最新一轮会被认错。"""
        records = f":(top,glob){self.reviews}{self.opts.number}-*"
        gone = set(paths(self.git("log", "--full-history", "-m", "--diff-filter=D", "--no-renames", "--format=", "--name-only", "-z",
                                  f"{self.commit}..HEAD", "--", records)))
        gone |= set(paths(self.git("diff", "--name-only", "--diff-filter=D", "--no-renames", "-z", "HEAD", "--", records)))
        gone = sorted(p for p in gone if self.is_record(p) and not (self.root / p).exists())
        if gone:
            raise Rejected("本工单的评审记录被删除，请先恢复：" + "、".join(gone))

    def check_ignored_reports(self):
        records = f":(top,glob){self.reviews}{self.opts.number}-*"
        ignored = [p for p in paths(self.git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", records))
                   if self.is_record(p)]
        if ignored:
            raise Rejected("评审记录被 .gitignore 排除，不会入库；请改 .gitignore，或用 git add -f 加入：" + "、".join(ignored))

    def uncommitted(self):
        out = paths(self.git("status", "--porcelain=v1", "--no-renames", "--untracked-files=all", "--ignore-submodules=none", "-z"))
        return {entry[3:] for entry in out}

    def allowed(self, path):
        if path.startswith(self.reviews) and path.endswith((".md", ".json")):
            return True
        return not self.opts.remote_tracker and path.startswith(self.issues) and path.endswith(".md")

    def check_reviewer_commit(self):
        expected = {self.acceptance, self.evidence}
        if expected & self.uncommitted():
            raise Rejected("Reviewer 的裁决或证据有未提交的改动")
        commits = self.git("log", "--full-history", "--format=%H", f"{self.commit}..HEAD", "--", *sorted(expected)).split()
        if len(commits) != 1:
            raise Rejected(f"Reviewer 的裁决和证据应由同一个提交一次写入，之后不再修改；实际涉及 {len(commits)} 个提交")
        touched = set(paths(self.git("diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", commits[0])))
        if touched != expected:
            extra = "、".join(sorted(touched ^ expected))
            raise Rejected(f"Reviewer 的提交只能且必须包含本轮裁决和证据，不符的文件：{extra}")

    # ---- 执行 ----
    def check(self):
        if not self.opts.remote_tracker:
            self.check_ticket()
            self.check_blockers()
        self.check_reports()
        self.check_ignored_reports()
        self.check_changes()
        if not self.opts.no_reviewer_commit:
            self.check_reviewer_commit()

    def close(self):
        path = self.root / self.ticket
        original = path.read_bytes()
        index = Path(self.root, self.git("rev-parse", "--git-path", "index").rstrip("\n"))
        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp, "index")
            shutil.copy2(index, backup)
            try:
                text = STATUS.sub(lambda m: m[1] + "completed" + m[3], original.decode("utf-8"))
                path.write_bytes(text.encode("utf-8"))
                prefix = f"{self.reviews}{self.opts.number}-"
                files = [self.ticket, *sorted(p for p in self.uncommitted() if p.startswith(prefix))]
                self.git("add", "-A", "-f", "--", *files)  # 工单目录可能在 .gitignore 中
                self.git("commit", "-q", "-m", f"Close ticket {self.opts.slug}/{self.opts.number}: ACCEPTED in round {self.round}", "--", *files)
            except BaseException:
                path.write_bytes(original)
                shutil.copy2(backup, index)
                raise


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(64, f"用法错误：{message}\n")


def main():
    for stream in (sys.stdout, sys.stderr):  # 终端不支持中文时照样给出正确的返回码
        stream.reconfigure(errors="backslashreplace")
    p = Parser(description="核对一张工单能否关闭")
    p.add_argument("slug", help="Spec 目录名")
    p.add_argument("number", help="工单编号，如 02")
    p.add_argument("--close", action="store_true", help="通过后改状态并提交")
    p.add_argument("--no-reviewer-commit", action="store_true", help="跳过 Reviewer 提交范围检查")
    p.add_argument("--remote-tracker", action="store_true", help="跳过工单文件检查，只核对评审记录和改动")
    opts = p.parse_args()
    if not re.fullmatch(r"\w[\w.-]*", opts.slug):
        p.error(f"spec-slug 不合法：{opts.slug}")
    if not re.fullmatch(r"[0-9]+", opts.number):
        p.error(f"工单编号不合法：{opts.number}")
    if opts.close and opts.remote_tracker:
        p.error("--remote-tracker 不能与 --close 同用，请在远程系统中更新状态")
    try:
        closer = Closer(opts)
        closer.check()
        if opts.close:
            closer.close()
    except Rejected as e:
        print(f"REJECTED: {e}", file=sys.stderr)
        return 1
    print(f"{'CLOSED' if opts.close else 'READY'}: {opts.slug}/{opts.number}，第 {closer.round} 轮，commit {closer.commit[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
