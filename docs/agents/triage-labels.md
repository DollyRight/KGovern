# Triage Labels

The skills speak in terms of five canonical triage roles. This repo's tracker is the local task table (`TASKS.md`), which has no label mechanism, so each role maps to a `Status` value instead.

| Label in mattpocock/skills | Where it lives in our tracker | Meaning |
| -------------------------- | ----------------------------- | ------- |
| `needs-triage`             | `Status: TODO`                | Maintainer needs to evaluate this task |
| `needs-info`               | `Status: BLOCKED`             | Waiting on the reporter or owner for information |
| `ready-for-agent`          | `Status: READY`               | Fully specified, spec and verification are in place |
| `ready-for-human`          | `Status: READY` (needs a human decision first) | Requires human implementation or a human decision |
| `wontfix`                  | 不建任务条目（已建的在「状态修改记录」写明取消理由后移除） | Will not be actioned |

When a skill mentions a role (for example "apply the AFK-ready triage label"), set the corresponding `Status` on the task row.

Only Backlog Maintainer writes `Status`; request the change rather than editing the table.