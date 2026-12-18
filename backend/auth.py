"""Authentication, signed session tokens, role-based access, and synthetic demo identity."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from functools import wraps
from typing import Any, Callable, Dict, Tuple

from flask import current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

REAL_AADHAAR_PATTERN = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
REAL_PAN_PATTERN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)


def get_signing_secret() -> str:
    secret = current_app.config.get("SECRET_KEY") or os.environ.get("FINCHAIN_SECRET_KEY")
    if not secret:
        # Local development fallback secret; never expose in API responses
        secret = "finchain-local-prototype-dev-secret-change-in-env"
    return str(secret)


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="pbkdf2:sha256", salt_length=16)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def create_access_token(user_id: int, role: str, email: str, ttl_seconds: int = 86400) -> str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "role": role,
        "email": email,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(get_signing_secret().encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> Tuple[bool, Dict[str, Any] | str]:
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return False, "Malformed bearer token."
        payload_b64, sig_b64 = parts
        expected_sig = hmac.new(
            get_signing_secret().encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return False, "Invalid token signature."

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return False, "Session token has expired."
        return True, payload
    except Exception:
        return False, "Unable to parse bearer token."


def validate_synthetic_identifier(value: str) -> Tuple[bool, str]:
    cleaned = (value or "").strip()
    if len(cleaned) < 4 or len(cleaned) > 48:
        return False, "Synthetic Demo ID must be between 4 and 48 characters (e.g., DEMO-STU-2026)."
    if REAL_AADHAAR_PATTERN.search(cleaned) or REAL_PAN_PATTERN.search(cleaned):
        return (
            False,
            "Real government ID patterns (such as 12-digit Aadhaar or PAN formats) are blocked. "
            "Use a synthetic demo ID like DEMO-MICRO-104.",
        )
    return True, cleaned


def build_signed_credential_proof(
    user_id: int,
    did: str,
    full_name: str,
    role: str,
    synthetic_id_ref: str,
    persona_category: str,
    issued_at: str,
) -> Tuple[str, str]:
    payload = {
        "context": "https://finchain-demo.local/credentials/v1",
        "type": ["VerifiableCredential", "SyntheticDemoIdentity"],
        "issuer": "did:finchain:demo-authority",
        "credentialSubject": {
            "id": did,
            "user_id": user_id,
            "display_name": full_name,
            "role": role,
            "synthetic_id_ref": synthetic_id_ref,
            "persona_category": persona_category,
            "demo_only": True,
        },
        "issuanceDate": issued_at,
    }
    payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    signature = hmac.new(
        get_signing_secret().encode("utf-8"),
        payload_json.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return payload_json, signature


def verify_credential_signature(payload_json: str, signature: str) -> bool:
    expected = hmac.new(
        get_signing_secret().encode("utf-8"),
        payload_json.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def require_auth(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Authentication required. Provide a Bearer token."}), 401
        token = auth_header.split(" ", 1)[1].strip()
        ok, data = decode_access_token(token)
        if not ok:
            return jsonify({"error": str(data)}), 401

        conn = g.db
        user = conn.execute(
            "SELECT id, full_name, email, role, organization, is_active, created_at FROM users WHERE id = ?",
            (data["sub"],),
        ).fetchone()
        if user is None:
            return jsonify({"error": "Authenticated user account no longer exists."}), 401
        if int(user["is_active"]) != 1:
            return jsonify({"error": "This user account has been deactivated by an administrator."}), 403

        g.current_user = dict(user)
        return fn(*args, **kwargs)

    return wrapper


def require_role(*allowed_roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        @require_auth
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user_role = g.current_user["role"]
            if user_role not in allowed_roles:
                return (
                    jsonify(
                        {
                            "error": f"Access denied for role '{user_role}'. Required role: {', '.join(allowed_roles)}."
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
