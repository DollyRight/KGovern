# Python backend with Vue 3 + TypeScript + Vite frontend in a split monorepo

KGovern uses Python 3.12 (FastAPI + Pydantic v2, managed by `uv`) under `backend/` for the governance backend and Vue 3 + TypeScript + Vite under `frontend/` for the interactive Web UI in one repository, keeping root free of language-specific manifests/lockfiles and keeping a single application service layer shared by Web and MCP. Python gives first-class ecosystem support for RDF/SHACL (`rdflib`, `pyshacl`), official MCP SDK, and document/time-series parsing while pilot bottlenecks sit in the graph store (Rust TerminusDB), PostgreSQL, parsers, and external LLM inference rather than the API server; Vue 3 + TypeScript + Vite provides fast offline static builds for the interactive graph canvas (`T003`), resumable uploads (`T004`), and runtime i18n (`1.12`).

**Considered Options**
- **Rust (Axum) backend**: rejected because re-implementing SHACL/SKOS/RDF tooling and parser bindings multiplies delivery cost without solving an actual bottleneck; isolated Rust/PyO3 hot-path extensions remain an escape hatch if profiling ever justifies them.
- **React + TypeScript frontend**: viable, but Vue 3 + TypeScript was selected per team preference.
- **Server-rendered HTML / HTMX**: rejected because interactive ontology graph editing with persisted team/personal layouts still requires a full client-side graph runtime.
