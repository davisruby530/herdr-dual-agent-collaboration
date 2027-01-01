# 基于 Herdr 的 Coder–Reviewer 双智能体协同与工单验收机制规范指南
### (The Coder-Reviewer Dual-Agent Collaboration & Acceptance Guide over Herdr)

> **版本**：v2.1（规划 / 执行两阶段，执行阶段由 `/goal` 驱动）  
> **适用场景**：复杂学术实证研究、大规模数据清洗与分析、高可靠性软件工程、学术论文修改等长期多智能体协作项目  
> **核心基础设施**：[Herdr](https://herdr.dev) 多智能体终端与工作区管理器；规划阶段技能 `grill-with-docs` / `to-spec` / `to-tickets`  
> **协作角色**：人类负责人 (Principal) + 执行智能体 (Coder) + 审查智能体 (Reviewer)  
> **术语**：见仓库根目录 [`GLOSSARY.md`](../../GLOSSARY.md)；两阶段设计的来由见 [ADR-0001](../adr/0001-规划与执行两阶段分离.md)

本指南是框架的唯一完整说明。可直接复制到项目里的规则文件是 [`templates/project/AGENTS.md`](../../templates/project/AGENTS.md)（随 `templates/project/` 骨架整体复制），二者冲突时以 `AGENTS.md` 为准并修正本指南。

---

## 一、设计哲学

单智能体执行长周期、高精度任务时有三种典型失败：
1. **自我放水**：写代码的 agent 自己评估自己，容易构造虚假测试、降低断言阈值以求过关；
2. **上下文漂移**：交互轮次一多，就偏离最初的设想与边界；
3. **闭环自欺**：遇到困难时用硬编码数据、默认放行或跳过来蒙混过关。

对策是**生产与验收分离**：Coder 负责实现，独立的 Reviewer 负责沙箱复验与验收，Principal 负责方向与仲裁。两者通过 Herdr 在不同窗格中通信，上下文互不干扰；每一轮提审与验收都落成书面记录。

但**分离只适用于执行**。确定要做什么（Spec）是 Principal 与 agent 的对话，无法"提审"。因此框架分为两个阶段：

```mermaid
flowchart LR
    subgraph P["规划阶段（铁律不适用）"]
        G["/grill-with-docs"] --> S["/to-spec"] --> T["/to-tickets"]
    end
    T -- "交接点：Principal 批准拆分" --> E
    subgraph E["执行阶段（两大铁律生效）"]
        C["Coder（/goal 驱动）"] -- "提审" --> R["Reviewer"]
        R -- "ACCEPTED / CHANGES_REQUIRED / SPEC_DEFECT" --> C
    end
    E -. "上报：Spec 缺陷" .-> G
```

---

## 二、角色与权责

| 角色 | 规划阶段 | 执行阶段 | 红线 |
| :--- | :--- | :--- | :--- |
| **Principal** | 与 agent 一起 grill，产出 Spec；在 `/to-tickets` 中批准拆分方案 | 用 `/goal` 启动 Coder；只处理上报 | 不陷入日常工单的微观沟通 |
| **Coder** | （可由同一 agent 担任规划对话方） | 逐张实现工单、自检、提审、按裁决返修 | 自评通过 ≠ 验收通过；不得自行把工单标为 `completed` |
| **Reviewer** | 不参与 | 独立复核每一轮提审，出具书面裁决与证据 | 不替 Coder 重新设计；不以风格偏好阻碍验收 |

框架不依赖特定模型。Coder 适合工程吞吐与工具调用能力强的模型，Reviewer 适合推理深、批判性强的模型。

---

## 三、规划阶段

1. **`/grill-with-docs`**：Principal 与 agent 逐轮澄清需求，同时沉淀 `GLOSSARY.md` 与 ADR。此时**不需要任何已有 Spec**。
2. **`/to-spec`**：把对话综合成 Spec，发布到项目 tracker。
3. **`/to-tickets`**：把 Spec 拆成垂直切片工单，每张都写明前置工单和验收标准。Principal 审核粒度与依赖关系。
4. **交接点**：Principal 批准拆分方案、工单发布后，规划阶段结束。开工前先提交骨架文件、`docs/agents/` 下的配置，以及本地 tracker 的 Spec 和工单，直到 `git status` 干净；`Blocked by` 只写编号，不附标题。

规划阶段不实现工单、不提审、不经过 Reviewer。

> 学术论文修改可以使用预制骨架：[`templates/academic_paper_workflow.md`](../../templates/academic_paper_workflow.md)。grill 目标期刊与修改重点后，`/to-tickets` 以它的【1】–【7】为骨架拆分。

---

## 四、执行阶段的两大铁律

### 铁律一：逐单必审
- 一张工单只有在其**所有前置工单都已 `completed`** 后才能开工；
- 每张工单完成后必须单独提审；
- Coder 同一时间只处理一张工单（详见 ADR-0001）。

### 铁律二：严禁擅自闭环
- 只有 Reviewer 的书面 **ACCEPTED** 能让工单变为 `completed`，并且必须由关单脚本 `scripts/close-ticket.py` 核对后关单；自测、`code-review`、运行成功都不算；
- **CHANGES_REQUIRED** 时工单保持 `in_progress`，Coder 做根因修复，不得降低断言、删除测试或硬编码结果，然后递增轮次重新提审。

---

## 五、用 `/goal` 驱动执行

Principal 在 Coder 窗格中发出一条 goal，例如：

```
/goal 你是本项目的 Coder。按 AGENTS.md 执行阶段规则，推进 Spec <链接> 下的全部工单，直至全部 completed 或需要上报。
```

Reviewer 窗格不会从 goal 得知自己的角色，因此每次新开 Reviewer 会话都要先发启动语：

```
你是本项目的 Reviewer。按 AGENTS.md 第 7 节工作，等待 Herdr 的【提审】通知后开始复核；未收到通知时不做任何事。
```

单张工单的步骤、等待规则与上报条件都写在 `AGENTS.md` 里，所以 goal 指令保持很短，并可用于支持 `/goal` 的 agent；不支持的按普通指令发，去掉 `/goal` 即可。注意：`/implement`、`/implement-spec` 都设置了 `disable-model-invocation`，goal 模式下 Coder 无法自行调用；`implement-spec` 还会自动关单，违反铁律二，因此执行阶段不使用它们。

### 1. 单张工单的循环
1. 先接着做已经 `in_progress` 的工单；没有才选一张可开工的工单（前置工单全部 `completed`，多张时取编号最小者），状态改为 `in_progress`；
2. 判定**工单类型**并执行：
   - **代码**：调用 `tdd`；
   - **数据**：调用 `tdd`，并满足第八节的数据防线；
   - **写作**：按验收标准与写作规范修改，逐条自检；
3. 每一轮提审前都重跑全部测试；代码和数据工单调用 `code-review` 自检并修复。缺少这两个技能的 agent，按测试先行、提交前自审的原则手工执行，并在报告中注明；
4. **提交（commit）本工单改动**，提审报告写明 commit hash；
5. 写提审报告，用 Herdr 通知 Reviewer，进入等待。

### 2. 等待：在一次工具调用内阻塞
Claude Code 的 `/goal` 用 Stop hook 实现：**每轮结束后检查目标是否达成，未达成就让 agent 继续工作**。所以 Coder 不能用"结束回合"来等待，否则会被立即续跑，反复空转消耗 token，甚至自作主张往下推进。

正确做法是运行骨架自带的等待脚本，在一次工具调用内阻塞：

```bash
scripts/wait-for-verdict.sh docs/reviews/<spec-slug>/<NN>-acceptance-round<N>.md   # 命令超时设为 600 秒
```

- 退出码 0：验收报告已出现；
- 退出码 2：约 9 分钟内尚未出结果。先用 `herdr agent get` 和 `herdr agent read` 查看 Reviewer 状态，再继续等；连续 3 次没有进展，或 Reviewer 窗格已不存在，就上报。判断进展的办法见 `AGENTS.md` 第 5 节。

为避免读到写了一半的报告，Reviewer 先写 evidence，再把验收报告写到 `.tmp` 文件，最后 `mv` 成正式文件名。Herdr 的【裁决】通知只是提示，以文件为准。

### 3. 处理裁决
- **ACCEPTED**：运行 `python3 scripts/close-ticket.py <spec-slug> <NN> --no-reviewer-commit --close`。脚本核对前置工单、三份记录、裁决、commit，以及复验后有没有其他改动（包括工单的验收标准）；通过后改为 `completed`，并把各轮提审、验收和证据一起提交。远程 tracker 把 `--close` 换成 `--remote-tracker`，脚本只检查，提交和关单由 Coder 完成。该脚本防止疏漏，不能防止蓄意伪造；
- **CHANGES_REQUIRED**：只修必须修改项及其直接影响，重跑全部测试，以 Round N+1 重新提审；
- **SPEC_DEFECT**：问题出在 Spec 或工单本身，直接上报，不计入退回轮次；
- **goal 完成条件**：当前 Spec 下全部工单为 `completed` 或 `superseded`，且 `待入库/说明.md` 不存在；或已上报。goal 的完成条件里必须包含"或已上报"，否则上报后 Stop hook 仍会让 Coder 继续工作。

### 4. 提审到关单期间要加资料或改文件
关单脚本会比较“Reviewer 复验的版本”和“现在的版本”，除本 Spec 的评审记录和工单文件外，多出任何改动都拒绝，未提交的新文件也算。这是有意的：防止没审过的内容跟着过关，所以不给“参考资料”之类的目录开免检，它们可能正是计算依据。

- **与本工单无关**：新资料放进 `待入库/`，对已有文件的修改记在 `待入库/说明.md`，关单后、下一张工单开工前由 Coder 通知 Reviewer 入库。修改已有文件，或涉及规则、Spec、工单、参数的，须 Principal 亲自确认；
- **会影响本工单，或分不清**：由 Principal 决定，同意后提交，本工单重新提审一轮，不计入连续退回；
- **已经误提交**：用 `git revert` 撤回。脚本只看最终差别，撤回后不影响关单；误提交如果带上了评审记录或工单文件，撤回后要从该提交中恢复它们。

Coder 实现期间不受此限。规则全文见 `AGENTS.md` 第 3 节。

### 5. 上报 Principal
遇到以下任一情况，Coder 停止推进，在最后一条消息以【上报】开头写明原因与相关文件：
- 同一工单连续 3 轮为 CHANGES_REQUIRED（Principal 仲裁后从下一轮重新计数）；
- Coder 不认可某个必须修改项；
- 裁决为 SPEC_DEFECT，或 Coder 发现 Spec、工单本身有缺陷；
- 等待裁决时连续 3 次超时且没有进展、Reviewer 窗格已不存在，或 Reviewer 在等 Principal 确认裁定；
- 关单脚本拒绝，且原因不是自己能补齐的遗漏；
- 还有工单未完成，但没有可开工的工单。

Principal 处理后如何恢复（是否增加轮次、提审哪个 commit），见 `AGENTS.md` 第 5 节“上报后恢复”。Principal 的裁定要亲自告诉 Reviewer，或写进 Spec、工单并提交；Reviewer 不认 Coder 转述的裁定。

Spec 缺陷的处理回路：Principal 回到规划阶段，只针对缺陷修订 Spec → `/to-tickets` 重新生成受影响且未 `completed` 的工单 → 被替换的旧工单标为 `superseded`，后续工单的前置编号随之更新 → 全部提交 → 重新发出 `/goal`。已 `completed` 的工单默认不重开。

**重新生成工单时，要明确告诉 `/to-tickets`"从现有最大编号加 1 开始编号，不得删除或改写已有工单文件"。** `/to-tickets` 默认从 `01` 编号，不加这句话会覆盖旧工单文件，评审记录也会撞名。

```mermaid
sequenceDiagram
    autonumber
    actor P as Principal
    participant C as Coder（/goal）
    participant H as Herdr
    participant R as Reviewer

    P->>C: /goal 推进 Spec 下全部工单
    loop 每张可开工工单
        Note over C: 判定类型 → tdd / 写作自检 → code-review
        C->>C: commit，写 <NN>-submission-roundN.md
        C->>H: 提审通知
        Note over C: wait-for-verdict.sh 阻塞等待
        H->>R: 唤醒
        Note over R: 沙箱复验 + 逐条核对验收标准
        R->>R: 写 evidence，再写 acceptance（.tmp → mv）
        R->>H: 裁决通知
        Note over C: 等待脚本检测到报告，返回<br/>（超时则先看 Reviewer 状态）
        alt CHANGES_REQUIRED（未满连续 3 轮）
            C->>C: 修复必须修改项，Round N+1
        else ACCEPTED
            C->>C: close-ticket.py 核对并关单，取下一张
        else SPEC_DEFECT 或其他上报条件
            C->>P: 上报并暂停
        end
    end
```

---

## 六、审查尺度

### 1. 验收依据
主检查清单是**工单的验收标准**加 **Spec 相关条目**。数据防线只在数据工单中强制检查。Reviewer 复核 Coder 声明的工单类型，判定有误时列为必须修改项。

### 2. 必须修改项与可选建议
- **必须修改项**：事实或数值错误、逻辑漏洞、边界未覆盖、未声明依赖、数据丢失或计数不符、虚假断言放行、交付物失真、未满足验收标准；
- **可选建议**：文字风格、用词、排版、配色等偏好，以及已明确豁免的细节。

### 3. 最低必要修改
每个必须修改项都要写明实际问题、后果，以及最低改到什么程度即可通过。不得推翻已确认的方案或要求推倒重来；历史讨论中的建议不会自动成为新的验收条件。

### 4. 沙箱复验
Reviewer 不能只看代码或只信 Coder 的日志。复验对象是提审报告写明的 commit：用 `git worktree add --detach /tmp/sandbox-review-<spec-slug>-<NN>-r<N> <commit>` 检出，**每一轮都在其中重新运行全部测试与关键计算**；返修轮的人工复核以前轮必须修改项及其影响范围为主，新发现的回归也属于必须修改项。未纳入 git 的文件按报告列出的路径只读引用并核对 SHA-256，复验结束后 `git worktree remove`。这样 Coder 工作区的后续变动不会影响复验，复验对象也有据可查。

---

## 七、Herdr 通信与评审记录

### 1. 动态寻址
每次通知前先确认环境与对方窗格，不要凭旧的 pane 编号猜测：

```bash
test "${HERDR_ENV:-}" = 1 || exit 1
herdr pane list        # 根据 cwd 与 agent/label 字段确定 <PANE_CODER> / <PANE_REVIEWER>
```

### 2. 评审记录目录
```
docs/reviews/
├── submission-template.md        ← 来自 templates/project/ 骨架
├── acceptance-template.md        ← 来自 templates/project/ 骨架
└── <spec-slug>/
    ├── 01-submission-round1.md
    ├── 01-acceptance-round1.md
    ├── 01-evidence-round1.json
    └── ...
```
- **`<spec-slug>`**：本地 tracker 时取 `.scratch/<spec-slug>/` 的目录名；GitHub 等远程 tracker 时取 `spec-<Spec 的 issue 号>`。
- **`<NN>`**：本地 tracker 时取工单文件的编号前缀；远程 tracker 时取工单的 issue 号。

`/to-tickets` 的编号在每个 Spec 内都从 01 开始，所以要按 Spec 分目录。不保留不带轮次的副本，最新一轮就是编号最大的那一轮。

### 3. 通知格式
通知只是指针，详细内容都写在报告文件里：

```bash
# Coder → Reviewer（先保存提审报告）
herdr agent prompt <PANE_REVIEWER> "【提审】<spec-slug>/<NN> <工单标题> Round <N>，类型：<代码/数据/写作>，commit：<hash>，报告：docs/reviews/<spec-slug>/<NN>-submission-round<N>.md"

# Reviewer → Coder（先保存证据，再 mv 出验收报告）
herdr agent prompt <PANE_CODER> "【裁决】<spec-slug>/<NN> Round <N>：<ACCEPTED/CHANGES_REQUIRED/SPEC_DEFECT>，报告：docs/reviews/<spec-slug>/<NN>-acceptance-round<N>.md"
```

辅助排查：`herdr agent get <PANE_ID>` 看状态，`herdr agent read <PANE_ID> --lines 50` 看最近输出。

---

## 八、数据防线（数据工单强制）

### 1. 多重集守恒与分母闭合
输入与输出的唯一键多重集必须对得上，不得有缺失、重复或静默丢弃：
$$N = N_{\text{valid}} + N_{\text{excluded}}$$
工具：[`tools/audit_multiset_integrity.py`](../../templates/project/tools/audit_multiset_integrity.py)（随骨架复制）。

### 2. 字符切片硬断言
抽取的每一条记录都要附 `[char_start, char_end]`，并通过 `source_text[char_start:char_end] == extracted_quote` 校验。不允许模糊匹配、空串放行，也不允许回退成整段文本。工具：[`tools/verify_grounding_assertions.py`](../../templates/project/tools/verify_grounding_assertions.py)（随骨架复制）。

### 3. SHA-256 资产清单
关键资产的 SHA-256 与字节数写入 `manifest.json`；下游读取前先校验，不一致立即中止。

### 4. 反伪造
绘图与统计必须读取已验收的持久化资产，不得手写数组冒充"动态读取"；模型交叉审核保留真实的 `request_id` 与时间戳；不得出现无法核验的参考文献。

---

## 九、新项目落地清单

- [ ] 1. 复制项目骨架：`cp -rn templates/project/. <项目根目录>/`。这会放入 `AGENTS.md`、`CLAUDE.md`（内容为 `@AGENTS.md`，因为 Claude Code 只读 `CLAUDE.md`）、`docs/reviews/` 下的两份评审模板、等待脚本 `scripts/wait-for-verdict.sh`、关单脚本 `scripts/close-ticket.py`、数据防线工具 `tools/`，以及给人看的操作说明 `docs/agents/collaboration-quickstart.md`，路径与 `AGENTS.md` 的引用一致。项目必须是 git 仓库（Coder 按工单提交，Reviewer 用 worktree 复验）。若项目已有 `AGENTS.md`/`CLAUDE.md`，`-n` 会跳过它们，需要手工合并。
- [ ] 2. 运行 `/setup-matt-pocock-skills`，配置 tracker（本地 `.scratch` 或 GitHub 等）。由于骨架已放入 `CLAUDE.md`，setup 会把 `## Agent skills` 一节写进 `CLAUDE.md`；pi、Codex 读不到这一节，但 `AGENTS.md` 第 0 节直接指向 `docs/agents/issue-tracker.md`，所以不影响它们。
- [ ] 3. 启动 Herdr，开两个窗格分别运行 Coder 与 Reviewer，用 `herdr pane list` 确认，并在 Reviewer 窗格发出启动语（见第五节）。
- [ ] 4. 规划阶段：`/grill-with-docs` → `/to-spec` → `/to-tickets`，批准拆分方案；把测试缓存和 `/待入库/` 写进 `.gitignore`，然后提交骨架文件、`docs/agents/` 下的配置、Spec 和工单，直到 `git status` 干净。
- [ ] 5. 执行阶段：在 Coder 窗格发出 `/goal`，观察第一张工单走完一次完整的提审与验收闭环。
- [ ] 6. （可选）用 `templates/ticket-index.md` 维护给人看的工单索引，放在 `docs/agents/ticket-index.md`。不要叫 `issue-tracker.md`，那个文件名已被 setup 用于 tracker 配置。

---

## 十、已用旧版的项目如何升级

`AGENTS.md` 里没有提到 `scripts/close-ticket.py` 的，就是旧版规则。旧版可以继续用，不必升级。提到了该脚本、但没有 `待入库/` 一节的，是上一版，也可以按下面的步骤更新。要升级时：

1. 等手头的工单关单后再做，不在工单进行中更换规则。
2. 用新骨架替换 `AGENTS.md`、`docs/reviews/` 下的两份模板、`scripts/`、`tools/` 下的两个数据工具，以及 `docs/agents/collaboration-quickstart.md`。**项目自己加的内容要先找出来，再合并回去**。不要只重跑 `cp -rn`：它会跳过已有文件，留下新脚本配旧规则。
3. 检查全部工单的状态行：写成 `**Status:** <状态>`，后面不加说明（已完成的也要改，否则后续工单会因读不出前置状态而关不了）。未完成的工单，`Blocked by` 只写编号，没有就写 `None`。
4. 把 `/待入库/` 写进 `.gitignore`（规则第 3 节要用）。
5. 提交全部改动，直到 `git status` 干净；Coder 与 Reviewer 都新开会话，重新读规则。
