# Risk-tiered four-eyes approval and non-blocking ontology major releases

To reconcile conflicting baseline wording (`1.1`/`T015` vs `4.6a` and `4.4b`), KGovern enforces two unambiguous governance invariants: (1) self-approval is permitted with mandatory visible and filterable audit markers for routine and minor/patch changes, while irreversible or platform-wide destructive actions—ontology major versions, physical hard delete / compliance destruction, and security classification changes—strictly require a second distinct approver (`approver != proposer`); (2) structurally incompatible ontology changes do not block publishing a new ontology major version once a migration plan is recorded and an affected-graph remediation list is generated, but publishing any graph that targets the new ontology version is hard-blocked until remediation is cleared or explicitly waived with an audit trail.

**Considered Options**
- **Global self-approval with audit-only tracking**: rejected because single-actor irreversible deletion or classification downgrade creates unacceptable governance exposure.
- **Hard-blocking ontology publication while legacy graphs remain unmigrated**: rejected because it breaks `4.2b` independent ontology/graph release lines where existing graphs stay pinned to their original ontology version.
