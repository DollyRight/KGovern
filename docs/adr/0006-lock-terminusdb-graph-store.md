# Lock TerminusDB Community Edition as primary graph store

Following T001 PoC verification against `terminusdb/terminusdb-server:v12.0.9` (all three gates passing: two-hop WOQL traversal, three-revision commit time travel, and full-history `bundle`/`unbundle` migration into an isolated empty container plus `triples dump` Turtle export parsed by `rdflib`), KGovern locks TerminusDB Community Edition as its primary versioned graph store. Because TerminusDB rejects bare `urn:` prefixes for database-level `@base`/`@schema`, the repository adapter keeps standard TerminusDB internal prefixes and maps canonical `urn:kgovern:...` identifiers at the domain/RDF serialization boundary.

**Considered Options**
- **TuGraph Community Edition**: lacks native immutable commit history and RDF/Turtle support, requiring a custom snapshot store plus external historical RDF index (Oxigraph) for interactive graph time travel.
