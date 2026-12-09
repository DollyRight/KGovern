from __future__ import annotations

import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

DEFAULT_IMAGE = "terminusdb/terminusdb-server:v12.0.9"
DEFAULT_ADMIN_PASS = "root"


@dataclass
class TerminusContainer:
    name: str
    port: int
    image: str = DEFAULT_IMAGE
    admin_pass: str = DEFAULT_ADMIN_PASS

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        self.stop()
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                self.name,
                "-p",
                f"127.0.0.1:{self.port}:6363",
                "-e",
                f"TERMINUSDB_ADMIN_PASS={self.admin_pass}",
                self.image,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self._wait_ready()

    def stop(self) -> None:
        subprocess.run(
            ["docker", "rm", "-f", self.name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )

    def exec_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["docker", "exec", self.name, "/app/terminusdb/terminusdb", *args],
            check=True,
            capture_output=True,
            text=True,
        )

    def copy_from(self, container_path: str, host_path: Path) -> None:
        subprocess.run(
            ["docker", "cp", f"{self.name}:{container_path}", str(host_path)],
            check=True,
            capture_output=True,
            text=True,
        )

    def copy_to(self, host_path: Path, container_path: str) -> None:
        subprocess.run(
            ["docker", "cp", str(host_path), f"{self.name}:{container_path}"],
            check=True,
            capture_output=True,
            text=True,
        )

    def _wait_ready(self, timeout_seconds: float = 30.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        with httpx.Client(trust_env=False, timeout=2.0) as client:
            while time.monotonic() < deadline:
                try:
                    response = client.get(f"{self.base_url}/api/ok")
                    if response.status_code == 200:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(0.3)
        raise RuntimeError(f"TerminusDB container {self.name} did not become ready at {self.base_url}")


class TerminusClient:
    def __init__(self, base_url: str, user: str = "admin", password: str = DEFAULT_ADMIN_PASS) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.Client(trust_env=False, auth=(user, password), timeout=15.0)

    def close(self) -> None:
        self._http.close()

    def server_info(self) -> dict[str, Any]:
        response = self._http.get(f"{self.base_url}/api/info")
        response.raise_for_status()
        return response.json()

    def create_db(self, org: str, db: str, label: str, comment: str = "") -> dict[str, Any]:
        response = self._http.post(
            f"{self.base_url}/api/db/{org}/{db}",
            json={"label": label, "comment": comment, "schema": True},
        )
        response.raise_for_status()
        return response.json()

    def insert_documents(
        self,
        org: str,
        db: str,
        documents: list[dict[str, Any]],
        *,
        graph_type: str = "instance",
        author: str = "poc",
        message: str = "insert",
    ) -> list[str]:
        response = self._http.post(
            f"{self.base_url}/api/document/{org}/{db}",
            params={"graph_type": graph_type, "author": author, "message": message},
            json=documents,
        )
        response.raise_for_status()
        return response.json()

    def replace_document(
        self,
        org: str,
        db: str,
        document: dict[str, Any],
        *,
        author: str = "poc",
        message: str = "replace",
    ) -> list[str]:
        response = self._http.put(
            f"{self.base_url}/api/document/{org}/{db}",
            params={"author": author, "message": message},
            json=document,
        )
        response.raise_for_status()
        return response.json()

    def get_document_at_commit(self, org: str, db: str, commit_id: str, doc_id: str) -> dict[str, Any]:
        response = self._http.get(
            f"{self.base_url}/api/document/{org}/{db}/local/commit/{commit_id}",
            params={"id": doc_id},
        )
        response.raise_for_status()
        return response.json()

    def list_commits(self, org: str, db: str) -> list[dict[str, Any]]:
        response = self._http.get(f"{self.base_url}/api/log/{org}/{db}")
        response.raise_for_status()
        return response.json()

    def run_woql(self, org: str, db: str, query: dict[str, Any]) -> dict[str, Any]:
        response = self._http.post(f"{self.base_url}/api/woql/{org}/{db}", json={"query": query})
        response.raise_for_status()
        return response.json()


def export_bundle_and_import_into_empty_db(
    source: TerminusContainer,
    target: TerminusContainer,
    source_db: str,
    target_db: str,
    org: str = "admin",
) -> int:
    with tempfile.TemporaryDirectory() as tmp_dir:
        host_bundle = Path(tmp_dir) / f"{source_db}.bundle"
        container_bundle = f"/tmp/{source_db}.bundle"
        source.exec_cli("bundle", f"{org}/{source_db}", "-o", container_bundle)
        source.copy_from(container_bundle, host_bundle)
        bundle_size = host_bundle.stat().st_size
        target.copy_to(host_bundle, container_bundle)
        target_client = TerminusClient(target.base_url)
        try:
            target_client.create_db(org, target_db, label=f"Restored {target_db}")
        finally:
            target_client.close()
        target.exec_cli("unbundle", f"{org}/{target_db}", container_bundle)
        return bundle_size
