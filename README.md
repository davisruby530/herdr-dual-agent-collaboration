# 基于 Herdr 的 Coder–Reviewer 双智能体协作框架

一套多智能体协作框架，分为两个阶段：

- **规划阶段**：Principal 与 agent 用 `grill-with-docs → to-spec → to-tickets` 产出 Spec 与工单；
- **执行阶段**：由 `/goal` 驱动 Coder 逐张实现工单，每张都由独立的 Reviewer 通过 [Herdr](https://herdr.dev) 沙箱复验并书面验收。

**完整指南**：[`docs/agents/coder-reviewer-herdr-collaboration-guide.md`](./docs/agents/coder-reviewer-herdr-collaboration-guide.md)

## 前提

- [Herdr](https://herdr.dev)、git、Python 3.9 或更高版本；Linux 或 macOS。
- 规划用的 `/setup-matt-pocock-skills`、`/grill-with-docs`、`/to-spec`、`/to-tickets`，以及执行时用的 `tdd`、`code-review`，都来自第三方技能库 [mattpocock/skills](https://github.com/mattpocock/skills)，请按其说明安装。没有 `tdd`、`code-review` 也能执行，办法见 `AGENTS.md` 第 4 节。

## 作为技能安装

让 Claude Code、Codex、Antigravity（agy）、pi 等直接调用本框架：

```bash
bash skills/install.sh          # 安装到 ~/.agents/skills/herdr-dual-agent 并建软链接
bash skills/install.sh --force  # 仓库更新后重装
```

安装后新开会话，对 agent 说“用双 agent 协作推进本项目”即可。不安装技能时，按下面的步骤手工使用。

已用旧版的项目不会随技能更新而改变，升级办法见[完整指南](./docs/agents/coder-reviewer-herdr-collaboration-guide.md)第十节。

## 快速上手

1. 把项目骨架复制到项目根目录（`-n` 不覆盖已有文件）：
   ```bash
   cp -rn templates/project/. <你的项目>/
   ```
   这会放入 `AGENTS.md`、`CLAUDE.md`、`docs/reviews/` 下的两份评审模板、等待脚本 `scripts/wait-for-verdict.sh`、关单脚本 `scripts/close-ticket.py`、数据防线工具 `tools/`，以及给人看的操作说明 `docs/agents/collaboration-quickstart.md`。路径与 `AGENTS.md` 中的引用一致，无需改名。项目须是 git 仓库；再运行一次 `/setup-matt-pocock-skills` 配置 tracker。
2. 规划：`/grill-with-docs` → `/to-spec` → `/to-tickets`，批准拆分方案。然后提交骨架、`docs/agents/` 配置、Spec 和工单，直到 `git status` 干净；有未提交的文件会关不了单。
3. 执行：启动 Herdr 的 Coder 与 Reviewer 两个窗格。在 Reviewer 窗格发出启动语：
   ```
   你是本项目的 Reviewer。按 AGENTS.md 第 7 节工作，等待 Herdr 的【提审】通知后开始复核；未收到通知时不做任何事。
   ```
   在 Coder 窗格发出：
   ```
   /goal 你是本项目的 Coder。按 AGENTS.md 执行阶段规则，推进 Spec <链接> 下的全部工单，直至全部 completed 或需要上报。
   ```

## 仓库内容

| 路径 | 用途 |
| :--- | :--- |
| [`GLOSSARY.md`](./GLOSSARY.md) | 框架术语（规划阶段、执行阶段、工单、提审、上报等） |
| [`docs/adr/`](./docs/adr/) | 架构决策记录 |
| [`skills/`](./skills/) | `herdr-dual-agent` 技能的 `SKILL.md` 与安装脚本 |
| [`templates/project/`](./templates/project/) | 项目骨架，目录结构与落地后一致，整体复制即可 |
| ├ [`AGENTS.md`](./templates/project/AGENTS.md) | 项目协作规则：两大铁律、单张工单的执行步骤、上报条件 |
| ├ [`CLAUDE.md`](./templates/project/CLAUDE.md) | 让 Claude Code 加载 `AGENTS.md` |
| ├ [`docs/reviews/submission-template.md`](./templates/project/docs/reviews/submission-template.md) | Coder 提审报告模板 |
| ├ [`scripts/wait-for-verdict.sh`](./templates/project/scripts/wait-for-verdict.sh) | Coder 提审后阻塞等待裁决，避免 `/goal` 续跑空转 |
| ├ [`scripts/close-ticket.py`](./templates/project/scripts/close-ticket.py) | 裁决为 ACCEPTED 后核对并关单，补交各轮评审记录 |
| ├ [`tools/`](./templates/project/tools/) | 数据防线工具：多重集守恒审计、字符切片断言 |
| ├ [`docs/agents/collaboration-quickstart.md`](./templates/project/docs/agents/collaboration-quickstart.md) | 给人看的操作说明：每一步做什么、如何处理上报 |
| └ [`docs/reviews/acceptance-template.md`](./templates/project/docs/reviews/acceptance-template.md) | Reviewer 验收报告模板 |
| [`templates/ticket-index.md`](./templates/ticket-index.md) | 可选的工单索引视图（放在项目的 `docs/agents/ticket-index.md`） |
| [`templates/academic_paper_workflow.md`](./templates/academic_paper_workflow.md) | 学术论文修改的预制工单骨架 |
| [`tools/`](./tools/README.md) | 通用工具：学术 Word 排版、分发打包；回归测试（含骨架内工具） |
