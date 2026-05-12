"""Thin Dataverse Web API client.

Uses OAuth2 client credentials against the Dataverse resource. No native
deps (keeps us portable on Windows ARM64 where the cryptography wheel
isn't available).

This file is the canonical source. It is duplicated at
``agent/src/github-copilot-invocations/lib/dataverse_client.py`` so the
hosted agent's Docker build context is self-contained. Use
``scripts/sync_lib.py`` to keep the two copies in sync.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import requests


API_VERSION = "v9.2"


@dataclass
class DataverseClient:
    url: str
    tenant_id: str
    client_id: str
    client_secret: str
    _token: str = ""
    _token_expiry: float = 0.0
    _session: requests.Session = field(default_factory=requests.Session)

    @classmethod
    def from_env(cls) -> "DataverseClient":
        required = ["DATAVERSE_URL", "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"]
        missing = [k for k in required if not os.getenv(k)]
        if missing:
            raise RuntimeError(f"Missing .env values: {', '.join(missing)}")
        return cls(
            url=os.environ["DATAVERSE_URL"].rstrip("/"),
            tenant_id=os.environ["AZURE_TENANT_ID"],
            client_id=os.environ["AZURE_CLIENT_ID"],
            client_secret=os.environ["AZURE_CLIENT_SECRET"],
        )

    @property
    def api_base(self) -> str:
        return f"{self.url}/api/data/{API_VERSION}/"

    def _acquire_token(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token
        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        resp = requests.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": f"{self.url}/.default",
            },
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        self._token = payload["access_token"]
        self._token_expiry = time.time() + int(payload.get("expires_in", 3600))
        return self._token

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._acquire_token()}",
            "Accept": "application/json",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
            "Content-Type": "application/json; charset=utf-8",
        }
        if extra:
            headers.update(extra)
        return headers

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = urljoin(self.api_base, path.lstrip("/"))
        headers = kwargs.pop("headers", {})
        headers = {**self._headers(), **headers}
        resp = self._session.request(method, url, headers=headers, timeout=300, **kwargs)
        if not resp.ok:
            raise DataverseError(resp)
        return resp

    def get(self, path: str, **kw: Any) -> Any:
        return self.request("GET", path, **kw).json()

    def post(self, path: str, json: Any, **kw: Any) -> requests.Response:
        return self.request("POST", path, json=json, **kw)

    def post_batch(self, entity_set: str, records: list[dict[str, Any]]) -> dict[str, Any]:
        """Bulk-create records using the Dataverse ``$batch`` API.

        Returns ``{"created": N, "errors": [{"index": i, "status": S, "body": ...}, ...]}``.

        Each inner part in the batch response is parsed for its HTTP
        status line: 201/204 → success, anything else → error. A part
        whose Content-ID we cannot find in the response is treated as an
        error (never as a silent success) so failures cannot be masked.
        """
        batch_id = str(uuid.uuid4())
        changeset_id = str(uuid.uuid4())
        boundary = f"batch_{batch_id}"
        cs_boundary = f"changeset_{changeset_id}"

        body_parts: list[str] = [f"--{boundary}", f"Content-Type: multipart/mixed; boundary={cs_boundary}", ""]
        for i, rec in enumerate(records):
            body_parts.append(f"--{cs_boundary}")
            body_parts.append("Content-Type: application/http")
            body_parts.append("Content-Transfer-Encoding: binary")
            body_parts.append(f"Content-ID: {i + 1}")
            body_parts.append("")
            body_parts.append(f"POST {self.api_base}{entity_set} HTTP/1.1")
            body_parts.append("Content-Type: application/json; charset=utf-8")
            body_parts.append("")
            body_parts.append(json.dumps(rec))
        body_parts.append(f"--{cs_boundary}--")
        body_parts.append(f"--{boundary}--")

        payload = "\r\n".join(body_parts)
        resp = self._session.post(
            f"{self.url}/api/data/{API_VERSION}/$batch",
            data=payload.encode("utf-8"),
            headers={
                **self._headers(),
                "Content-Type": f"multipart/mixed; boundary={boundary}",
            },
            timeout=300,
        )
        if not resp.ok:
            raise DataverseError(resp)

        return _parse_batch_response(resp.text, len(records))

    def whoami(self) -> dict[str, Any]:
        return self.get("WhoAmI")


def _parse_batch_response(text: str, expected_count: int) -> dict[str, Any]:
    """Parse a Dataverse ``$batch`` multipart response.

    Splits the response into per-record windows by ``Content-ID: N`` and
    examines each for an HTTP status line. 201/204 = created; anything
    else (including missing) = error.
    """
    created = 0
    errors: list[dict[str, Any]] = []
    for i in range(expected_count):
        cid_marker = f"Content-ID: {i + 1}"
        cid_index = text.find(cid_marker)
        if cid_index == -1:
            errors.append({
                "index": i,
                "status": "missing",
                "body": "no Content-ID part found in batch response",
            })
            continue

        # Window from this Content-ID up to the next one (or end of text).
        next_index = text.find("Content-ID: ", cid_index + len(cid_marker))
        window = text[cid_index:next_index] if next_index != -1 else text[cid_index:]

        status_code, status_reason = _extract_status(window)
        if status_code in (201, 204):
            created += 1
        else:
            errors.append({
                "index": i,
                "status": status_code or "unknown",
                "body": status_reason or window[:200].strip(),
            })
    return {"created": created, "errors": errors}


def _extract_status(window: str) -> tuple[int | None, str | None]:
    """Return (status_code, reason_or_body_snippet) from a batch part."""
    for line in window.splitlines():
        stripped = line.strip()
        if stripped.startswith("HTTP/1.1 ") or stripped.startswith("HTTP/2 "):
            parts = stripped.split(" ", 2)
            if len(parts) >= 2 and parts[1].isdigit():
                code = int(parts[1])
                reason = parts[2] if len(parts) == 3 else ""
                return code, reason
    return None, None


class DataverseError(Exception):
    def __init__(self, resp: requests.Response) -> None:
        self.status = resp.status_code
        self.body = resp.text
        try:
            err = resp.json().get("error", {})
            msg = err.get("message", resp.text)
            code = err.get("code", "")
            super().__init__(f"[{resp.status_code} {code}] {msg}")
        except Exception:  # noqa: BLE001
            super().__init__(f"[{resp.status_code}] {resp.text[:500]}")
