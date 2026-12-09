# Content-addressed local filesystem BlobStore with S3/MinIO seam

Raw files (>500MB resumable uploads, immutable by SHA-256 hash) and parsed artifacts are stored behind a `BlobStore` repository port whose default pilot adapter writes content-addressed objects (sharded by SHA-256) onto a local Docker volume rather than introducing MinIO or storing blobs in PostgreSQL. This keeps offline single-node Docker Compose deployment minimal (`8.1`) while preserving a clean swap seam to S3/MinIO when scaling horizontally.

**Considered Options**
- **Mandatory MinIO container in pilot**: rejected because it adds another stateful daemon, credential surface, and backup path without solving a pilot-stage constraint.
- **PostgreSQL BYTEA / Large Objects**: rejected because >500MB resumable file uploads bloat WAL/backups and degrade transactional metadata performance.
