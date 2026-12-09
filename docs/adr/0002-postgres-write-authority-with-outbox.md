# PostgreSQL as transactional write authority with idempotent Outbox to graph store

Workflow state (proposals, approvals, RBAC, classification, append-only hash-chained audit) lives in PostgreSQL while versioned schema/instance graphs live in the graph store (TerminusDB primary, TuGraph fallback). Every approved mutation commits its approval record, audit entry, and an idempotent Outbox job in a single PostgreSQL transaction before an executor applies the graph mutation and records the resulting graph commit ID back in PostgreSQL. This prevents split-brain states where a graph write succeeds without an audit/approval trail (or vice versa) and keeps the write pipeline identical if the graph store is ever swapped.

**Considered Options**
- **Graph-first writes**: rejected because TerminusDB `CommitInfo` cannot carry transactional RBAC/approval workflows and an interrupted write leaves un-audited graph mutations requiring manual reconciliation.
- **Distributed two-phase commit (2PC)**: rejected because TerminusDB does not participate in XA/2PC transactions and operational complexity is disproportionate for offline single-node deployments.
