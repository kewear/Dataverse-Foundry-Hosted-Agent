"""MCP auth helper — bootstrap and manage delegated tokens for Dataverse MCP.

Uses the Dataverse CLI public client app (0c412cc3) with device-code flow.
Run interactively once to bootstrap; thereafter tokens refresh silently.

Usage:
    # Bootstrap (interactive, one-time)
    python scripts/mcp_auth.py bootstrap

    # Get a fresh access token (silent, for pipeline use)
    python scripts/mcp_auth.py token

    # Verify MCP connectivity
    python scripts/mcp_auth.py verify
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

import msal
from dotenv import load_dotenv

load_dotenv()

# Microsoft's Dataverse CLI public client — already on the MCP allow-list
DV_CLI_APP_ID = "0c412cc3-0dd6-449b-987f-05b053db9457"

TENANT_ID = os.environ.get("AZURE_TENANT_ID", "")
DV_URL = os.environ.get("DATAVERSE_URL", "").rstrip("/")
SCOPES = [f"{DV_URL}/mcp.tools"] if DV_URL else []

# Token cache location — resolved in priority order:
# 1. MCP_TOKEN_CACHE env var (path to file)
# 2. MCP_TOKEN_CACHE_B64 env var (base64-encoded cache, decoded to temp file)
# 3. Default: scripts/_mcp_token_cache.bin (local dev)
def _resolve_cache_path() -> pathlib.Path:
    if os.environ.get("MCP_TOKEN_CACHE"):
        return pathlib.Path(os.environ["MCP_TOKEN_CACHE"])

    if os.environ.get("MCP_TOKEN_CACHE_B64"):
        import base64, tempfile
        tmp = pathlib.Path(tempfile.gettempdir()) / "mcp_token_cache.bin"
        tmp.write_bytes(base64.b64decode(os.environ["MCP_TOKEN_CACHE_B64"]))
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        return tmp

    return pathlib.Path(__file__).with_name("_mcp_token_cache.bin")


CACHE_PATH = _resolve_cache_path()


def _build_app() -> msal.PublicClientApplication:
    if not TENANT_ID:
        print("ERROR: AZURE_TENANT_ID not set", file=sys.stderr)
        sys.exit(1)
    cache = msal.SerializableTokenCache()
    if CACHE_PATH.exists():
        cache.deserialize(CACHE_PATH.read_text())
    return msal.PublicClientApplication(
        DV_CLI_APP_ID,
        authority=f"https://login.microsoftonline.com/{TENANT_ID}",
        token_cache=cache,
    ), cache


def _save_cache(cache: msal.SerializableTokenCache) -> None:
    if cache.has_state_changed:
        CACHE_PATH.write_text(cache.serialize())
        try:
            os.chmod(CACHE_PATH, 0o600)
        except Exception:
            pass
        # If running from B64, update the env var so callers can persist it
        if os.environ.get("MCP_TOKEN_CACHE_B64"):
            import base64
            os.environ["MCP_TOKEN_CACHE_B64"] = base64.b64encode(
                CACHE_PATH.read_bytes()
            ).decode()


def get_token(silent_only: bool = False) -> str:
    """Return a valid MCP access token. Raises RuntimeError on failure."""
    app, cache = _build_app()

    # Try silent refresh first
    for acct in app.get_accounts():
        result = app.acquire_token_silent(SCOPES, account=acct)
        if result and "access_token" in result:
            _save_cache(cache)
            return result["access_token"]

    if silent_only:
        raise RuntimeError(
            "No cached token available. Run 'python scripts/mcp_auth.py bootstrap' interactively first."
        )

    # Interactive device-code flow
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise RuntimeError(f"Device flow init failed: {json.dumps(flow, indent=2)}")

    print()
    print("=" * 70)
    print(flow["message"])
    print("=" * 70)
    print()
    sys.stdout.flush()

    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        raise RuntimeError(f"Token acquisition failed: {json.dumps(result, indent=2)}")

    _save_cache(cache)
    return result["access_token"]


def cmd_bootstrap(_args: argparse.Namespace) -> int:
    """Interactive bootstrap — device code flow, saves refresh token."""
    token = get_token(silent_only=False)
    import base64
    seg = token.split(".")[1]
    seg += "=" * (-len(seg) % 4)
    claims = json.loads(base64.urlsafe_b64decode(seg))
    print(f"\nBootstrapped successfully!")
    print(f"  User:  {claims.get('upn')}")
    print(f"  App:   {claims.get('appid')}")
    print(f"  Scope: {claims.get('scp')}")
    print(f"  Cache: {CACHE_PATH}")
    print(f"\nThe pipeline agent can now acquire tokens silently.")
    return 0


def cmd_token(_args: argparse.Namespace) -> int:
    """Print a fresh access token (silent only)."""
    try:
        token = get_token(silent_only=True)
        print(token)
        return 0
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


def cmd_verify(_args: argparse.Namespace) -> int:
    """Get token silently and call MCP initialize."""
    import urllib.request

    try:
        token = get_token(silent_only=True)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    url = f"{DV_URL}/api/mcp"
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "zava-pipeline", "version": "1.0"},
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        method="POST",
    )
    try:
        import urllib.error
        resp = urllib.request.urlopen(req, timeout=30)
        body = json.loads(resp.read())
        server = body.get("result", {}).get("serverInfo", {})
        print(f"MCP OK — {server.get('name')} v{server.get('version')}")
        return 0
    except urllib.error.HTTPError as e:
        print(f"MCP FAILED — HTTP {e.code}")
        print(e.read().decode()[:500])
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Dataverse MCP auth helper")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("bootstrap", help="Interactive device-code flow (one-time)")
    sub.add_parser("token", help="Print a fresh access token (silent)")
    sub.add_parser("verify", help="Token + MCP initialize probe")

    args = parser.parse_args()
    handlers = {
        "bootstrap": cmd_bootstrap,
        "token": cmd_token,
        "verify": cmd_verify,
    }
    if args.command not in handlers:
        parser.print_help()
        return 1
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
