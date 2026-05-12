"""Whitelist the Zava Expense Pipeline Agent SPN for Dataverse MCP access.

Creates a row in `allowedmcpclient` so the remote MCP endpoint at
{DATAVERSE_URL}/api/mcp accepts bearer tokens issued to this service
principal. Then re-runs an MCP `initialize` handshake to confirm.

Idempotent: skips creation if a row with this applicationid already exists.
"""
from __future__ import annotations

import os
import sys
import urllib.parse
import uuid

import requests
from dotenv import load_dotenv

sys.path.insert(0, ".")
load_dotenv()

from src.dataverse_client import DataverseClient, DataverseError

SOLUTION = "ZavaExpensePipeline"
NAME = "Zava Expense Pipeline Agent"
UNIQUE_NAME = "zava_ZavaExpensePipelineAgent"

APP_ID = os.environ["AZURE_CLIENT_ID"]
TENANT = os.environ["AZURE_TENANT_ID"]
SECRET = os.environ["AZURE_CLIENT_SECRET"]
DV_URL = os.environ["DATAVERSE_URL"].rstrip("/")


def ensure_allowed(client: DataverseClient) -> None:
    filter_ = urllib.parse.quote(f"applicationid eq '{APP_ID}'", safe="")
    existing = client.get(
        f"allowedmcpclients?$select=allowedmcpclientid,name,isenabled&$filter={filter_}"
    )
    if existing.get("value"):
        row = existing["value"][0]
        print(f"[=] allowedmcpclient already exists for {APP_ID}: "
              f"name='{row.get('name')}' isenabled={row.get('isenabled')}")
        if not row.get("isenabled"):
            client.request(
                "PATCH",
                f"allowedmcpclients({row['allowedmcpclientid']})",
                json={"isenabled": True},
            )
            print("[+] flipped isenabled -> true")
        return

    body = {
        "name": NAME,
        "applicationid": APP_ID,
        "uniquename": UNIQUE_NAME,
        "isenabled": True,
    }
    resp = client.request(
        "POST",
        "allowedmcpclients",
        json=body,
        headers={"MSCRM.SolutionUniqueName": SOLUTION},
    )
    print(f"[+] Created allowedmcpclient '{NAME}' (status {resp.status_code})")


def probe_mcp() -> bool:
    tok = requests.post(
        f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token",
        data={
            "client_id": APP_ID,
            "client_secret": SECRET,
            "grant_type": "client_credentials",
            "scope": f"{DV_URL}/.default",
        },
        timeout=30,
    ).json()
    token = tok["access_token"]

    init = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "zava-expense-pipeline-agent", "version": "0.1.0"},
        },
    }
    resp = requests.post(
        f"{DV_URL}/api/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        json=init,
        timeout=30,
    )
    print(f"[.] MCP initialize status: {resp.status_code}")
    body = resp.text[:1500]
    print(f"[.] body: {body}")
    return resp.status_code == 200


def main() -> int:
    client = DataverseClient.from_env()
    try:
        ensure_allowed(client)
    except DataverseError as e:
        print(f"[x] {e}")
        return 1
    ok = probe_mcp()
    print("[+] MCP access confirmed." if ok else "[x] MCP probe failed.")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
