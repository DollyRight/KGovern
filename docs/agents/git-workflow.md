# Git Workflow

分支、推送与合并的约定。所有 bot 与人都按此执行；护栏脚本是它的机器执行体。

## 分支保护

`main` 受保护：

- 禁止直推 `main` / `master`。
- 禁止一切 force 推送：`--force`、`-f`、`--force-with-lease`、`--force-if-includes`，以及 refspec 的 `+` 前缀（如 `git push origin +feat/x`）。
- force 判定与 flag 位置无关：`git push origin main --force` 与 `git push --force origin main` 同样拦截。
- 目标为 `main`/`master` 的所有写法都拦截：`origin main`、`refs/heads/main`、`HEAD:main`、`*:main`、`:main`、`--delete main`。
- 隐式目标同样拦截：当前 `HEAD` 在 `main`/`master` 时执行裸 `git push` 或 `git push origin`。
- 不误伤：分支名含 `main` 子串的 feature 分支（如 `feat/fix-main-panel`、`domain-model-main`）正常放行。

机器执行体：

- `.claude/hooks/block-dangerous-git.sh`
- `.claude/settings.json`（PreToolUse 钩子绑定）

护栏同时拦截破坏性命令：`git reset --hard`、`git clean -f` / `-fd`、`git branch -D`、`git checkout .`、`git restore .`。

## 开发环境

研发统一在 WSL Ubuntu 24.04 中进行。仓库保留在 `/mnt/e`（DrvFS），业主决定不迁入 WSL 原生 ext4；跨文件系统的限制见下节。

- 主仓：`/mnt/e/CC/projects/KGovern`，分支 `main`。
- 任务 worktree：`/mnt/e/CC/projects/KGovern-<分支名>`，每个分支一个。
- 运行时：Ubuntu 自带 `git`、`node`、`python3`。护栏入口按 `node → python → python3` 选择运行时，全部不可用时 fail-closed（exit 2）。
- 护栏与测试不依赖 Windows 专有路径（`cygpath`、`git.exe`、`C:\Program Files\...`），只做 POSIX 路径处理。
- 脚本以 `100755` 入库。`.gitattributes` 将 `*.sh`、`*.py`、`*.mjs`、`*.json`、`*.md` 锁定为 `eol=lf`；检出后用 `git ls-files --eol` 复核。

### 已知限制：跨文件系统（/mnt/e）

DrvFS 与 WSL 原生 ext4 行为不同，以下限制已知悉并接受：

1. **可执行位不可靠**：DrvFS 上 `chmod 755` 显示为 `777`。脚本仍可执行，但不得依据文件模式做安全判断。
2. **I/O 较慢**：护栏回归测试在 `/mnt/e` 约 28 秒，在 ext4 约 18 秒（Developer 实测）。
3. **换行**：若 Windows 侧 `core.autocrlf=true`，`.sh` 可能检出为 CRLF 并报 `bad interpreter`。`.gitattributes` 已锁定 `eol=lf` 以规避；发现异常时先用 `git ls-files --eol` 确认。
4. **不混用 Git**：同一 worktree 只由 WSL 内的 git 操作，开发、验收与提交都在 WSL 内完成。不在 Windows 侧对 `/mnt/e` 下的 worktree 执行 git 命令。

## 分支与 Worktree

每个研发任务从 `main` 拉独立 Git Worktree 与分支，不共用工作区：

| 类型 | 命名 | 例 |
|---|---|---|
| 功能 | `feat/T<NNN>-<slug>` | `feat/T001-terminusdb-poc` |
| 缺陷修复 | `fix/T<NNN>-<slug>` | `fix/T005-evidence-chain` |
| 基建维护 | `chore/<slug>` | `chore/git-guardrails` |

分支名中的 `<NNN>` 必须与 `TASKS.md` 的 Task ID 一致，便于从分支反查任务。

## PR 流程

1. Developer 在分支上完成实现与单元测试。
2. QA 独立验收（按任务的 `Verification` 逐条跑），Code Reviewer 做 Standards / Spec 两轴评审。
3. 两项都通过后，Developer 推送分支，按 `pr` skill 模板提 PR（Summary / Evidence / Merge Danger）。
4. Developer 向 Backlog Maintainer 更新 `TASKS.md` 的 `Branch` / `Worktree` / `Commit SHA` / `PR URL` 字段。

推送分支本身是允许的：护栏只拦 `main` 直推与 force，普通 `git push origin feat/T001-terminusdb-poc` 放行。

## 合并权限

所有 bot 禁止执行 merge。PR 只由业主最终验收后合并。

需要业主决策的合并点：冲突、CI 红、评审有异议、或超出任务 `Verification` 范围的改动。

## 文档与规范的提交

`docs/agents/`、`docs/specs/` 这类纯文档变更，可由对应目录的唯一写入者直接提交到 `main`（不涉及代码、不经 QA 与 CR）。涉及代码的变更一律走上面的分支与 PR 流程。

## 相关位置

- 任务表：`C:\Users\Administrator\.orca\rnd-backlog\TASKS.md`（仓库外，Backlog Maintainer 唯一写入）
- 每任务产物：`docs/designs/<TASK-ID>/`（spec / design / tasks）
- 每任务验收记录：`docs/verification/<TASK-ID>/`
