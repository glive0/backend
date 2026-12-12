"""Secure MongoDB Atlas connection manager using ${MONGO_URI} or E2E .env (never logs credentials)."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pymongo import MongoClient
from pymongo.database import Database

_CREDENTIAL_RE = re.compile(r"(mongodb(?:\+srv)?://)([^:@/\s]+):([^@/\s]+)@")
_E2E_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def mask_uri(uri: str) -> str:
    """Redact username and password from any MongoDB URI for safe logging."""
    return _CREDENTIAL_RE.sub(r"\1******@", uri)


def _read_dotenv_file(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k:
            values[k] = v
    return values


def get_mongo_uri(env: dict[str, str] | None = None) -> str:
    if env is not None:
        uri = (env.get("MONGO_URI") or "").strip()
    else:
        uri = (os.environ.get("MONGO_URI") or "").strip()
        if not uri:
            uri = (_read_dotenv_file(_E2E_ENV_FILE).get("MONGO_URI") or "").strip()

    if not uri:
        raise ValueError("MONGO_URI environment variable is missing or empty.")
    parsed = urlparse(uri)
    if parsed.scheme not in {"mongodb", "mongodb+srv"} or not parsed.netloc:
        raise ValueError("MONGO_URI must be a valid mongodb:// or mongodb+srv:// URI.")
    return uri


def create_mongo_client(
    uri: str | None = None,
    timeout_ms: int = 5000,
    client_cls: Any = MongoClient,
) -> MongoClient:
    resolved_uri = uri if uri is not None else get_mongo_uri()
    parsed = urlparse(resolved_uri)
    if parsed.scheme not in {"mongodb", "mongodb+srv"} or not parsed.netloc:
        raise ValueError("Invalid MongoDB URI scheme or host.")
    use_tls = parsed.scheme == "mongodb+srv" or "tls=true" in resolved_uri.lower() or "ssl=true" in resolved_uri.lower()
    kwargs: dict[str, Any] = {"serverSelectionTimeoutMS": timeout_ms, "connectTimeoutMS": timeout_ms}
    if use_tls:
        kwargs["tls"] = True
    return client_cls(resolved_uri, **kwargs)


def get_e2e_database(client: MongoClient, db_name: str = "e2e_metrics") -> Database:
    return client[db_name]


def ping_mongo(client: MongoClient) -> bool:
    res = client.admin.command("ping")
    return float(res.get("ok", 0)) == 1.0
