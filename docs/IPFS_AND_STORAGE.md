# Decentralized Document Storage: IPFS & Local Fallback

## Overview (`storage/document_store.py`)

Loan agreements and supporting documents are stored using a configurable storage adapter that never mislabels local storage as IPFS.

## Mode 1: Connected Local IPFS Node
Set the following environment variables before starting Flask:

```powershell
$env:IPFS_ENABLED="true"
$env:IPFS_API_URL="http://127.0.0.1:5001/api/v0"
```

When enabled and reachable (`POST /api/v0/version` returns `200`):
- Uploads use `POST /api/v0/add` and store the returned IPFS CID.
- Retrievals use `POST /api/v0/cat?arg=<cid>`.
- Database and UI label documents as `ipfs` (`IPFS Node`).

## Mode 2: Local Content-Addressed Fallback (Default)
When `IPFS_ENABLED` is `false` (default) or the configured IPFS node is unreachable:
- Bytes are hashed with SHA-256 and saved under `storage/objects/local-sha256-<hash_prefix>`.
- The CID is explicitly prefixed `local-sha256-...` and `storage_mode` is set to `local_fallback`.
- The UI banner, Admin overview, and Documents table clearly label this as **Local Content-Addressed Fallback (IPFS Not Connected)**.

## Hash Integrity Verification
Every uploaded document stores its full `sha256_hash` in SQLite (`documents`) and in a `DOCUMENT_STORED` ledger block. Clicking **Verify Hash** (`GET /api/documents/<id>/verify`) reads the stored bytes back from IPFS or `storage/objects/`, recomputes SHA-256, and reports `is_verified: true` or `HASH MISMATCH DETECTED` if the file was modified.
