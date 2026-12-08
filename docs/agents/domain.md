# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root.
- **`docs/adr/`**: read ADRs that touch the area you're about to work in.

If either doesn't exist, **proceed silently**. Don't flag the absence and don't suggest creating them upfront. `/domain-modeling` (via `/grill-with-docs`) creates them lazily when terms or decisions actually get resolved.

This repo is **single-context**: one `GLOSSARY.md` and one `docs/adr/` at the root. There is no `GLOSSARY-MAP.md` and no per-context glossary.

## File structure

```
/
├── GLOSSARY.md
├── docs/
│   ├── adr/                      ← architecture decisions (0001-…)
│   ├── specs/                    ← requirements baseline, sole writer Issue Monitor
│   ├── designs/<TASK-ID>/        ← per-task spec / design / tasks
│   ├── verification/<TASK-ID>/   ← QA acceptance records
│   └── guides/                   ← ops and offline deployment guides
└── src/
```

## Use the glossary's vocabulary

When your output names a domain concept (issue title, refactor proposal, hypothesis, test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use, or there's a real gap to note for `/domain-modeling`.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (event-sourced orders), but worth reopening because…_