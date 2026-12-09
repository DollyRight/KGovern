from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
from pathlib import Path

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def _validate_content_hash(content_hash: str) -> str:
    if not _SHA256_HEX_RE.fullmatch(content_hash):
        raise ValueError(f"Invalid SHA-256 content hash: {content_hash!r}")
    return content_hash


class LocalCasBlobStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, content_hash: str) -> Path:
        normalized = _validate_content_hash(content_hash)
        return self.root / normalized[:2] / normalized[2:]

    def put(self, content: bytes) -> str:
        content_hash = hashlib.sha256(content).hexdigest()
        destination = self.path_for(content_hash)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
        try:
            try:
                os.link(temporary, destination)
            except FileExistsError:
                with destination.open("rb") as existing:
                    if hashlib.file_digest(existing, "sha256").hexdigest() != content_hash:
                        raise ValueError("Stored blob hash mismatch")
        finally:
            temporary.unlink(missing_ok=True)
        return content_hash

    def open(self, content_hash: str) -> io.BufferedReader:
        return self.path_for(content_hash).open("rb")

