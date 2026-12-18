"""Configurable IPFS document storage with clearly labelled local content-addressed fallback.

If IPFS_ENABLED=true and an IPFS daemon is reachable at IPFS_API_URL
(default http://127.0.0.1:5001/api/v0), documents are stored and retrieved via
the IPFS HTTP API. Otherwise, documents are stored in a local content-addressed
directory (`storage/objects/`) and explicitly labelled as `local_fallback`.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, Dict, Tuple

import requests


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class DocumentStore:
    def __init__(
        self,
        local_dir: Path | str,
        ipfs_enabled: OptionalBool = None,
        ipfs_api_url: str | None = None,
    ):
        self.local_dir = Path(local_dir)
        self.local_dir.mkdir(parents=True, exist_ok=True)
        if ipfs_enabled is None:
            env_flag = os.environ.get("IPFS_ENABLED", "false").strip().lower()
            self.ipfs_enabled = env_flag in ("1", "true", "yes", "on")
        else:
            self.ipfs_enabled = bool(ipfs_enabled)
        self.ipfs_api_url = (
            ipfs_api_url or os.environ.get("IPFS_API_URL", "http://127.0.0.1:5001/api/v0")
        ).rstrip("/")

    def get_status(self) -> Dict[str, Any]:
        if not self.ipfs_enabled:
            return {
                "ipfs_configured": False,
                "ipfs_connected": False,
                "active_mode": "local_fallback",
                "ipfs_api_url": self.ipfs_api_url,
                "label": "Local Content-Addressed Fallback (IPFS disabled by configuration)",
            }

        try:
            resp = requests.post(f"{self.ipfs_api_url}/version", timeout=2.0)
            if resp.status_code == 200:
                version_info = resp.json()
                return {
                    "ipfs_configured": True,
                    "ipfs_connected": True,
                    "active_mode": "ipfs",
                    "ipfs_api_url": self.ipfs_api_url,
                    "ipfs_version": version_info.get("Version", "unknown"),
                    "label": "IPFS HTTP API Connected",
                }
        except Exception as exc:
            return {
                "ipfs_configured": True,
                "ipfs_connected": False,
                "active_mode": "local_fallback",
                "ipfs_api_url": self.ipfs_api_url,
                "error": str(exc),
                "label": "Local Content-Addressed Fallback (Configured IPFS node unreachable)",
            }

        return {
            "ipfs_configured": True,
            "ipfs_connected": False,
            "active_mode": "local_fallback",
            "ipfs_api_url": self.ipfs_api_url,
            "label": "Local Content-Addressed Fallback (IPFS node returned non-200)",
        }

    def store_bytes(self, filename: str, content: bytes) -> Dict[str, Any]:
        sha256_hex = compute_sha256(content)
        status = self.get_status()

        if status["active_mode"] == "ipfs":
            try:
                resp = requests.post(
                    f"{self.ipfs_api_url}/add",
                    files={"file": (filename, content)},
                    timeout=5.0,
                )
                resp.raise_for_status()
                data = resp.json()
                cid = data["Hash"]
                return {
                    "cid": cid,
                    "sha256_hash": sha256_hex,
                    "storage_mode": "ipfs",
                    "storage_path": f"ipfs://{cid}",
                    "file_size": len(content),
                }
            except Exception:
                # Fall back safely if upload fails transiently, labelling honestly
                pass

        local_cid = f"local-sha256-{sha256_hex[:32]}"
        target_path = self.local_dir / local_cid
        target_path.write_bytes(content)

        return {
            "cid": local_cid,
            "sha256_hash": sha256_hex,
            "storage_mode": "local_fallback",
            "storage_path": str(target_path),
            "file_size": len(content),
        }

    def retrieve_bytes(self, cid: str, storage_mode: str, storage_path: str) -> Tuple[bytes, str]:
        if storage_mode == "ipfs":
            resp = requests.post(
                f"{self.ipfs_api_url}/cat",
                params={"arg": cid},
                timeout=5.0,
            )
            resp.raise_for_status()
            return resp.content, "ipfs"

        candidate = Path(storage_path)
        if not candidate.exists():
            candidate = self.local_dir / cid
        if not candidate.exists():
            raise FileNotFoundError(f"Stored object not found for CID {cid}")
        return candidate.read_bytes(), "local_fallback"

    def verify_bytes(self, content: bytes, expected_sha256: str) -> Dict[str, Any]:
        actual = compute_sha256(content)
        return {
            "is_verified": actual == expected_sha256,
            "expected_sha256": expected_sha256,
            "actual_sha256": actual,
            "byte_length": len(content),
        }


OptionalBool = bool | None
