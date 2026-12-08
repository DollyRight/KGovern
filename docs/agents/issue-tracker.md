# Issue tracker: Local task table (Other)

Issues and tasks for this repo live in **one shared local task table outside the repository**:

- Path: `C:\Users\Administrator\.orca\rnd-backlog\TASKS.md`
- Sole writer: **Backlog Maintainer** (other bots and people are read-only)

This is a single-table workflow, not the `.scratch/` local-markdown convention. Below are the substitutions that matter for the engineering skills.

## Conventions

- One task per section, headed `## T<NNN>` and given a unique Task ID. Never reuse an ID.
- Each task carries: `Repository`, `Issue URL`, `Spec`, `Requirements`, `Verification`, `Priority`, `Status`, `Branch`, `Worktree`, `Commit SHA`, `PR URL`, `Result`.
- `Spec` names the source spec file plus chapter/section, so every task traces back to a confirmed requirement (SDD).
- `Verification` must be assertable — each item has to convert into an automated test case (TDD).
- Status values: `TODO → READY → DESIGNING → DEVELOPING → TESTING → NEEDS_FIX → WAITING_APPROVAL → 交付 → DONE`; any stage may go to `BLOCKED`.
- Changes to a task are recorded in the `## 状态修改记录` table at the bottom of the task table.

## When a skill says "publish to the issue tracker"

Ask Backlog Maintainer to add the task (`@Backlog Maintainer` in the group, or a handoff). Do not write to `TASKS.md` yourself.

## When a skill says "fetch the relevant ticket"

Read the `## T<NNN>` section of `TASKS.md` for the given Task ID.

## Per-task artifacts inside this repo

Because the task table cannot hold spec or design prose, per-task artifacts live in the repository and the task row links to them:

- `docs/designs/<TASK-ID>/spec.md` — spec for that task
- `docs/designs/<TASK-ID>/design.md` — technical approach, files touched, steps, risks, rollback
- `docs/designs/<TASK-ID>/tasks.md` — breakdown and blocking edges
- `docs/verification/<TASK-ID>/` — QA acceptance records (cases, logs, verdict)

Publishing a task means: create the task row in `TASKS.md`, and put the artifact path in that row.

## Triage state

There is no label mechanism in the local task table. Use the `Status:` field of the task as the single source of truth; `triage-labels.md` maps the five canonical roles to those statuses.

## Wayfinding

`/wayfinder` is not used against this tracker: the task table is flat and its blocking edges are expressed in the task text, not in separate map/child files.