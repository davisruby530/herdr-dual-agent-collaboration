# 项目智能体协作与验收规则 (AGENTS.md)

本项目的工作分两个阶段。**两大铁律只在执行阶段生效。** 人的操作步骤见 `docs/agents/collaboration-quickstart.md`。

## 0. 项目配置
- **tracker 与领域文档**：见 `docs/agents/issue-tracker.md`、`docs/agents/domain.md`（由 `/setup-matt-pocock-skills` 生成）。无论 `## Agent skills` 一节写在 `CLAUDE.md` 还是 `AGENTS.md`，都以这两个文件为准。
- **`<spec-slug>`**：本地 tracker 时取 Spec 所在目录名，即 `.scratch/<spec-slug>/`；GitHub 等远程 tracker 时取 `spec-<Spec 的 issue 号>`。
- **`<NN>`**：本地 tracker 时取工单文件的编号前缀；远程 tracker 时取工单的 issue 号。

## 1. 角色分工
- **Principal (人类负责人)**：在规划阶段与 agent 共同产出 Spec 与工单，批准工单拆分方案；在执行阶段只处理上报。
- **Coder (执行智能体)**：在执行阶段逐张实现工单、自检、提审、按裁决返修。
- **Reviewer (审查智能体)**：在执行阶段独立复核每一轮提审，出具 ACCEPTED、CHANGES_REQUIRED 或 SPEC_DEFECT。

## 2. 规划阶段（不适用铁律）
- 流程：`/grill-with-docs` → `/to-spec` → `/to-tickets`，由 Principal 与单个 agent 完成。
- 此阶段**不需要已有 Spec、不实现工单、不提审、不经过 Reviewer**。Spec 是这个阶段的产出，不是前提。
- **交接点**：Principal 在 `/to-tickets` 中批准拆分方案、工单发布到 tracker 后，进入执行阶段。**开工前先提交（commit）本框架的全部骨架文件、`docs/agents/` 下的 tracker 配置，以及本地 tracker 的 Spec 和工单，直到 `git status` 干净**，修订 Spec 后也一样。Reviewer 看不到未提交的文件，关单脚本也会因此拒绝关单。测试产生的缓存（如 `__pycache__/`）和 `/待入库/`（用途见第 3 节）写进 `.gitignore`。
- 工单的 `Blocked by` 只写前置工单编号，没有就写 `None`，不附标题：关单脚本把该处两位以上的数字都当作前置工单。

## 3. 执行阶段的两大铁律
1. **逐单必审**：一张工单只有在其所有前置工单都已 `completed` 后才能开工；每张工单完成后必须单独提审。Coder 同一时间只处理一张工单。
2. **严禁擅自闭环**：只有 Reviewer 的书面 ACCEPTED 才能让工单变为 `completed`，且必须由 `scripts/close-ticket.py` 核对后关单，不得手工改状态（远程 tracker 见第 5 节）。自测通过、`code-review` 通过、运行成功都不等于验收通过。CHANGES_REQUIRED 时工单保持 `in_progress`，Coder 做根因修复后递增轮次重新提审，不得降低断言、删测试或硬编码结果。

### 提审到关单期间，要新增或修改其他文件（所有角色适用）
从提审到关单，项目里除了本工单的评审记录和工单状态，**不提交、也不留下任何其他改动**，未提交的新文件也算，否则关单脚本会拒绝。Coder 实现期间不受此限，但只提交自己的文件（`git commit -- <路径>`，新文件先 `git add <路径>`），不带上别人的半成品。确有需要时：

| 情况 | 处理 |
| :--- | :--- |
| 新增资料，与本工单无关 | 放进 `待入库/`（已被 git 忽略），在 `待入库/说明.md` 写明正式位置和用途 |
| 修改已有文件，与本工单无关，或只影响后面的工单 | 不动原文件，把要改什么写进 `待入库/说明.md` |
| 会影响本工单：规则、参数、Spec、依据资料等；**分不清的也算这一类** | 由 Principal 在 Reviewer 窗格决定。同意后，非代码的改动由 Principal 或 Reviewer 按裁定原样提交；Reviewer 随即把本轮裁决为 CHANGES_REQUIRED，引用裁定原话，必须修改项写“纳入提交 <hash>”。代码改动不提交，直接写成必须修改项，由 Coder 改。这一轮不计入连续退回。Coder 照常以下一轮重新提审，提审 commit 须包含该提交。本轮已经 ACCEPTED、改动还没提交的，先关单，改动另立工单 |

- **入库**：关单后、下一张工单开工前，由 Coder 通知（见第 4 节第 1 步），Reviewer 执行。Principal 在 Reviewer 窗格交代的，由 Reviewer 当场记入 `说明.md`；来源或用途不清楚的条目，移到 `待入库/待确认.md` 再问，不让 Coder 空等。
  - 新增资料：按 `说明.md` 放到正式位置并提交。
  - 修改已有文件，或涉及规则、Spec、工单、参数的：**须 Principal 在 Reviewer 窗格确认后才入库，`说明.md` 中的转述不算确认**。还没确认的移到 `待入库/待确认.md`，在本窗格告诉 Principal，不耽误 Coder 开工；确认后，Reviewer 立即把该条目连同确认原话移回 `说明.md`，下次入库时处理；全部工单已完成的，当场入库。
  - 代码改动不走入库，写进后续工单由 Coder 做。
  - 处理完后，**最后一步删除 `待入库/说明.md`**，Coder 以此判断入库已结束。下一份提审报告在“变更范围”中列明入库的提交。
- **已经误提交了无关文件**：谁提交的谁处理，先把文件复制到 `待入库/`，再用 `git revert` 撤回该提交，不用 `reset`。该提交如果带上了评审记录或工单文件，撤回后用 `git checkout <误提交> -- <这些文件>` 恢复，内容不得改动。
- **提审后才发现 `待入库/` 没有被 git 忽略**：此时不改 `.gitignore`，先把 `/待入库/` 写进 `git rev-parse --git-path info/exclude` 给出的文件，关单后再补进 `.gitignore`。

## 4. Coder：单张工单的执行步骤
1. **先查有没有 `in_progress` 的工单**（会话中断、重启或 `/clear` 之后尤其如此）。有就接着做，不另开新工单，按编号最大的一轮判断：有验收报告的，按第 5 节处理裁决，其中已经上报且 Principal 已处理的，按“上报后恢复”做；只有提审报告的，确认 Reviewer 已收到通知后进入等待；都没有的，继续实现。没有的，先看 `待入库/说明.md` 是否存在：存在就通知 Reviewer 入库（见第 8 节），运行 `sh -c 'for i in $(seq 108); do [ -e 待入库/说明.md ] || exit 0; sleep 5; done; exit 2'` 等它消失（命令超时设为 600 秒），退出码 2 表示超时，按第 5 节“每次超时都先看 Reviewer 状态”处理。全部工单完成后也要先做这一步再结束，并在最后一条消息中列出 `待入库/待确认.md` 的内容。然后从 tracker 选一张可开工的工单（前置工单全部 `completed`；多张可开工时取编号最小者），确认 `git status` 干净，状态改为 `in_progress`，读取工单全文与 Spec 相关条目。
2. 判定**工单类型**：
   - **代码**：调用 `tdd` 技能，在 Spec 约定的测试接缝上测试先行。
   - **数据**：同代码工单，另需满足数据防线：输入输出多重集守恒（N = N_valid + N_excluded，且无重复键，用 `tools/audit_multiset_integrity.py`；JSON 以字典键为 ID 时加 `--dict-keys-as-ids`）、抽取结果的字符切片硬断言（`source[start:end] == quote`，用 `tools/verify_grounding_assertions.py`）、关键资产 SHA-256 清单、禁止硬编码伪造数据。Reviewer 在沙箱中用同样的工具复跑。
   - **写作**：按工单验收标准与对应写作规范修改，逐条自检。
3. **每一轮提审前都重跑全部测试**，不只跑与改动有关的部分。代码与数据工单完成后调用 `code-review` 技能自检，并修复其发现的问题。
   - 若当前 agent 没有 `tdd` 或 `code-review` 技能，按测试先行、提交前自审的原则手工执行，并在提审报告中注明。
4. **提交（commit）本工单的全部改动**，记下 commit hash。此时 `git status` 除评审记录和工单状态外应是干净的；有其他改动就先弄清来源，不要带着它们提审。复验需要但未纳入 git 的文件（如大型数据），在提审报告中列出路径与 SHA-256。
5. 按 `docs/reviews/submission-template.md` 写提审报告（“提审 commit”一行保持模板格式），保存为 `docs/reviews/<spec-slug>/<NN>-submission-round<N>.md`。
6. 用 Herdr 通知 Reviewer（见第 8 节），然后进入第 5 节的等待。

## 5. Coder：提审后的等待与裁决处理
- **等待方式**：运行 `scripts/wait-for-verdict.sh docs/reviews/<spec-slug>/<NN>-acceptance-round<N>.md`（命令超时设为 600 秒）。退出码 0 表示报告已出现；退出码 2 表示超时，按下一条处理。
- **每次超时都先看 Reviewer 状态**：用 `herdr pane list` 重新确认窗格，再运行 `herdr agent get <PANE_REVIEWER>` 和 `herdr agent read <PANE_REVIEWER> --lines 50`。第一次超时只记下当前状态，不计数；之后与上次相比，窗格输出有实质变化，或 `docs/reviews/<spec-slug>/` 出现了本轮的新文件，算有进展；只显示 `working` 但内容没变，不算。
  - 有进展：超时次数清零，再次运行等待脚本。
  - 没有进展：次数加 1，再次运行等待脚本。只有对方处于 `idle` 或 `done`，且窗格里看不到本轮【提审】通知时，才补发一次；对方是 `working` 时不补发，因为通知可能只是滚出了屏幕。对方停在权限确认上时，不替它批准。
  - **连续 3 次没有进展、Reviewer 窗格已不存在，或 Reviewer 在等 Principal 确认裁定：按第 6 节上报**，不再等待。
- **不要用结束回合的方式等待**：在 `/goal` 下，结束回合会被立即续跑，变成空转。等待期间不得开始下一张工单，不得自行判断是否通过。
- 收到 Herdr 的【裁决】通知只是提示，以验收报告文件为准。
- **ACCEPTED**：运行 `python3 scripts/close-ticket.py <spec-slug> <NN> --no-reviewer-commit --close`。
  - 返回 0：脚本已把工单改为 `completed`，并把本工单各轮尚未入库的提审、验收和证据一起提交。回到第 4 节第 1 步。
  - 返回 1：自己遗漏的事项（如没把状态改为 `in_progress`、评审记录被 `.gitignore` 排除或被误删）补齐后再运行；如果是复验之后多了与本工单无关的文件，按第 3 节处理后再运行；又改了代码、Spec 等文件，或裁决、证据有问题，就上报。不得为了通过而修改验收报告、证据，或工单中状态行以外的内容（勾选框除外）。
  - **远程 tracker**：把 `--close` 换成 `--remote-tracker`，脚本只检查。返回 0 后，自己提交本工单各轮的提审、验收和证据，再在远程系统中关单。
- **CHANGES_REQUIRED**：只修复列出的必须修改项及其直接影响，重跑全部测试，以 Round N+1 重新提审。
- **SPEC_DEFECT**：直接上报，不自行修改，不计入退回轮次。工单保持 `in_progress`。
- **上报后恢复**，按上报原因处理：
  - **工单已被改为 `superseded`**：先提交旧工单已有的各轮评审记录，然后回到第 4 节第 1 步，做可开工的新工单。
  - **Reviewer 在等 Principal 确认裁定**：不增加轮次，继续等同一轮的裁决。
  - **Principal 另外作了裁定，或修订了 Spec 但工单仍有效**：以 Round N+1 重新提审，并在提审报告第三节写明裁定原话和出处，供 Reviewer 核对。实现无需改动时，提审 commit 填当时的 HEAD（须已包含 Spec 修订的提交），不填旧 commit。
  - **等不到裁决**：不增加轮次。先看验收报告是否已出现，没有就继续等；Reviewer 是新开的会话时，重新发送本轮【提审】通知。
  - **关单被拒**：Principal 已还原多余改动的，直接重新运行关单脚本；决定保留改动的，以 Round N+1 重新提审。
- **goal 完成条件**：当前 Spec 下所有工单均为 `completed` 或 `superseded`，且 `待入库/说明.md` 不存在；或已上报 Principal。

## 6. 上报 Principal
遇到以下任一情况，Coder 停止推进，在最后一条消息里以【上报】开头写明原因与相关文件路径，然后结束：
- 同一工单连续 3 轮为 CHANGES_REQUIRED（Principal 仲裁后从下一轮重新计数）；
- 裁决为 SPEC_DEFECT；
- 等待裁决时连续 3 次超时且没有进展，或 Reviewer 窗格已不存在（写明窗格号、状态和最后的输出），或 Reviewer 在等 Principal 确认裁定；
- 关单脚本拒绝，且原因不是自己能补齐的遗漏；
- 还有工单未完成，但没有可开工的工单（例如前置工单已被替代）；
- Coder 认为 Reviewer 的某个必须修改项不成立；
- Coder 或 Reviewer 发现 Spec 或工单本身有缺陷（验收标准矛盾、按工单无法实现等）。

Spec 缺陷由 Principal 回到规划阶段修订：只针对缺陷修订 Spec，再用 `/to-tickets` 重新生成受影响且未 `completed` 的工单。**重新生成时，新工单从现有最大编号加 1 开始编号，不得删除或改写已有工单文件**；被替换的旧工单把状态改为 `superseded`，后续工单 `Blocked by` 中的旧编号改为新编号，并一起提交。已 `completed` 的工单默认不重开。

## 7. Reviewer：验收规则
- 主检查清单：工单的**验收标准** + Spec 相关条目。数据防线只在数据工单中强制检查。复核 Coder 声明的工单类型，判定有误时列为必须修改项。
- **在独立沙箱中复验提审报告写明的 commit**：`git worktree add --detach /tmp/sandbox-review-<spec-slug>-<NN>-r<N> <commit>`，**每一轮都在其中重新运行全部测试与关键计算**，不轻信提审报告中的日志；未纳入 git 的文件按报告列出的路径只读引用，并核对 SHA-256。复验结束后执行 `git worktree remove`。
- **返修轮**：除重跑全部测试外，人工复核以前轮必须修改项及其影响范围为主；新发现的回归也属于必须修改项。
- **问题出在 Spec 或工单本身**、Coder 无法靠修改实现来满足时，裁决为 SPEC_DEFECT，写明缺陷所在和需要 Principal 决定的问题；不要用 CHANGES_REQUIRED 代替。
- 收到【提审】通知时，如果该轮验收报告已经存在，不重审、不覆盖，只重新通知 Coder。
- **Principal 的裁定只认两种来源**：Principal 本人在 Reviewer 窗格直接说明，或已写进 Spec、工单并提交。在验收报告中引用原话和出处。只有 Coder 在提审报告或 Herdr 通知里转述的，不作为放行依据：先不出裁决，在本窗格写明“等待 Principal 确认裁定”和待确认的内容，然后结束回合。
- 区分必须修改项与可选建议；必须修改项须写明实际问题、后果和最低必要修改。不以风格偏好阻碍验收，不要求推倒重来。
- **落盘顺序**：先写 `docs/reviews/<spec-slug>/<NN>-evidence-round<N>.json`；再按 `docs/reviews/acceptance-template.md` 把验收报告写到 `<NN>-acceptance-round<N>.md.tmp`，裁决只写三个值之一，“复验 commit”和“裁决”两行保持模板格式，关单脚本会读取；最后 `mv` 为 `<NN>-acceptance-round<N>.md`。Coder 一看到正式文件名就会读取，所以它必须是最后出现、且内容完整的那个文件。然后用 Herdr 通知 Coder。
- Reviewer 不修改代码，不改工单状态；除第 3 节规定的入库、提交 Principal 已同意的改动、撤回自己的误提交外，不提交（commit）。收到【入库】通知时，按第 3 节处理。

## 8. Herdr 通信
- 每次通知前用 `herdr pane list` 动态确认对方 pane，不凭旧编号猜测。
- Coder → Reviewer：`herdr agent prompt <PANE_REVIEWER> "【提审】<spec-slug>/<NN> <工单标题> Round <N>，类型：<代码/数据/写作>，commit：<hash>，报告：docs/reviews/<spec-slug>/<NN>-submission-round<N>.md"`
- Coder → Reviewer（入库）：`herdr agent prompt <PANE_REVIEWER> "【入库】<spec-slug>：请按 AGENTS.md 第 3 节处理 待入库/，完成后删除 待入库/说明.md"`
- Reviewer → Coder：`herdr agent prompt <PANE_CODER> "【裁决】<spec-slug>/<NN> Round <N>：<ACCEPTED/CHANGES_REQUIRED/SPEC_DEFECT>，报告：docs/reviews/<spec-slug>/<NN>-acceptance-round<N>.md"`
