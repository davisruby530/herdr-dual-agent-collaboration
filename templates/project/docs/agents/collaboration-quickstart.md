# 协作操作说明（给人看）

本项目采用 Coder–Reviewer 双智能体协作框架。agent 遵守的规则在根目录 `AGENTS.md`，本文件说明**人**每一步该做什么。

框架来源与完整指南：`herdr-dual-agent-collaboration` 仓库的 `docs/agents/coder-reviewer-herdr-collaboration-guide.md`。

---

## 一次性准备

1. **骨架已就位**：本文件随 `herdr-dual-agent` 的项目骨架复制而来，同时到位的还有 `AGENTS.md`、`CLAUDE.md`、`docs/reviews/` 下的两份评审模板、等待脚本 `scripts/wait-for-verdict.sh`、关单脚本 `scripts/close-ticket.py`，以及数据防线工具 `tools/audit_multiset_integrity.py`、`tools/verify_grounding_assertions.py`（只依赖 Python 标准库）。项目必须是 git 仓库：Coder 每张工单都会 commit，Reviewer 按 commit 在 worktree 里复验。如果项目原本就有 `AGENTS.md` 或 `CLAUDE.md`，复制时会被跳过，需要手工把规则合并进去。
2. **配置 tracker**：在项目里运行 `/setup-matt-pocock-skills`，选本地 `.scratch` 或 GitHub。Spec 和工单都会发布到这里。setup 会把 `## Agent skills` 写进 `CLAUDE.md`，这是正常的；pi、Codex 通过 `AGENTS.md` 第 0 节找到 tracker 配置。用 GitHub 的话，先确保 `gh auth status` 显示已登录。

## 每个 Spec 的流程

### 1. 开 Herdr 窗格
开两个窗格，都进入项目根目录：
- **Coder 窗格**：任选 Claude、pi、Codex；
- **Reviewer 窗格**：推荐推理更强的模型。

用 `herdr pane list` 确认两个窗格都在。

在 **Reviewer 窗格**发出启动语（每次新开 Reviewer 会话都要发）：

```
你是本项目的 Reviewer。按 AGENTS.md 第 7 节工作，等待 Herdr 的【提审】通知后开始复核；未收到通知时不做任何事。
```

### 2. 规划阶段（在 Coder 窗格进行，Reviewer 不参与）
1. `/grill-with-docs <你的想法>`：逐轮回答问题。这一步**不需要已有 Spec**。
2. `/to-spec`：把讨论结果整理成 Spec，发布到 tracker。
3. `/to-tickets`：审核拆分方案，检查粒度和前置工单是否正确，满意后批准。`Blocked by` 只写编号（没有就写 `None`），不附标题，否则标题里的年份等数字会被当成前置工单。

批准就是**交接点**。开工前先提交骨架文件、`docs/agents/` 下的配置，以及本地 tracker 的 Spec 和工单，直到 `git status` 干净，否则工单通过后关不了单。建议随后在 Coder 窗格 `/clear`，让执行阶段从干净的上下文开始，因为 Spec 和工单都已经落盘。

> **写论文时**：grill 的内容是目标期刊、论文现状和本轮修改重点；`/to-tickets` 时让它以框架仓库里 `templates/academic_paper_workflow.md` 的【1】–【7】为骨架拆分，【0】写进 Spec 作为通用写作规范。

### 3. 执行阶段
在 **Coder 窗格**发出：

```
/goal 你是本项目的 Coder。按 AGENTS.md 执行阶段规则，推进 Spec <链接> 下的全部工单，直至全部 completed 或需要上报。
```

之后 Coder 会自动循环：实现工单 → 自检 → commit → 提审，然后用 `scripts/wait-for-verdict.sh` 阻塞等待 Reviewer 裁决，裁决为 ACCEPTED 后由 `scripts/close-ticket.py` 核对并关单，再进入下一张，退回则修复后重新提审。评审记录在 `docs/reviews/<spec-slug>/`。

### 4. 你只需要处理上报
Coder 遇到以下情况会停下，并以【上报】开头说明原因：

| 上报原因 | 你要做的 |
| :--- | :--- |
| 同一工单连续 3 轮为 CHANGES_REQUIRED | 读最新的 submission 和 acceptance，裁定由谁让步。**先在 Reviewer 窗格亲自说明裁定**，再重新发 `/goal` 并写明同样的裁定（轮次从下一轮重新计数） |
| Coder 不认可某个必须修改项 | 在 Coder 与 Reviewer 之间仲裁，**在两个窗格分别亲自说明结论**，再重新发 `/goal`。Reviewer 不认 Coder 转述的裁定 |
| Reviewer 裁决为 SPEC_DEFECT，或 Coder 发现 Spec、工单有缺陷 | 回到规划阶段：`/grill-with-docs` 只针对缺陷修订 Spec，`/to-tickets` 重新生成受影响且未完成的工单，旧工单标为 `superseded`，把后续工单 `Blocked by` 中的旧编号改成新编号，全部提交后再重新发 `/goal`。**调用 `/to-tickets` 时务必说明："从现有最大编号加 1 开始编号，不要删除或改写已有工单文件"**，否则它会从 01 开始，覆盖旧工单。 |
| 等不到裁决 | 到 Reviewer 窗格查看：停在权限确认上就处理它；会话已断就新开并重发启动语。然后重新发 `/goal`，Coder 会接着等同一轮的裁决 |
| Reviewer 在等你确认裁定 | 到 Reviewer 窗格亲自说明裁定，让它继续复核同一轮，再重新发 `/goal`，并说明“裁定已确认，继续等本轮裁决” |
| 没有可开工的工单 | 查看剩余工单的前置工单是否已被替代，改正 `Blocked by` 并提交，再重新发 `/goal` |
| 关单脚本拒绝 | 按所给原因查看是谁在复验后又改了文件：无关的移到 `待入库/`，影响本工单的决定还原还是重新提审，再重新发 `/goal` |

已经 `completed` 的工单默认不重开。

## 执行期间要加资料或改文件

Coder 还在实现时可以直接加。**从提审到关单这段时间**，别往项目里直接放文件或提交，未提交的新文件也会让关单失败：

- **与当前工单无关**：放进 `待入库/`，告诉 Reviewer 要放到哪里、有什么用，由它记入 `待入库/说明.md`，关单后入库。如果是修改已有文件，或涉及规则、Spec、工单、参数，须你在 Reviewer 窗格明确同意，它才会改。
- **会影响当前工单**（规则、参数、Spec、依据资料），或者拿不准：在 Reviewer 窗格说明你的决定，由它提交并让 Coder 重新提审一轮；要改代码的，由 Coder 改。

详细规则见 `AGENTS.md` 第 3 节。

## 常见问题

- **Coder 没等裁决就开始下一张工单，或提审后反复"醒来—检查—结束"空转**：违反了 `AGENTS.md` 第 5 节。提醒它用 `scripts/wait-for-verdict.sh` 阻塞等待，不要用结束回合来等。
- **`wait-for-verdict.sh` 没有执行权限**：`chmod +x scripts/wait-for-verdict.sh` 后提交。
- **Reviewer 没反应**：先用 `herdr pane list` 检查窗格还在不在；如果会话是新开的，重发上面的启动语。
- **想看进度**：查 tracker 里各工单的 `Status`，或者看 `docs/reviews/<spec-slug>/` 下编号最大的那一轮。
