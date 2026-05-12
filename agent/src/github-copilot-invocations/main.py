# Copyright (c) Microsoft. All rights reserved.

"""Getting-started: GitHub Copilot SDK with the Foundry invocations protocol."""

import asyncio
import json
import logging
import os
import pathlib
import uuid

from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse


from azure.ai.agentserver.invocations import InvocationAgentServerHost
from copilot import CopilotClient, SubprocessConfig
from copilot.session import PermissionHandler

from copilot.generated.session_events import SessionEventType

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if not os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    logger.warning(
        "APPLICATIONINSIGHTS_CONNECTION_STRING not set — traces will not be sent to "
        "Application Insights. Set it to enable local telemetry. "
        "(This variable is auto-injected in hosted Foundry containers — do not declare it in agent.manifest.yaml.)"
    )

if not os.environ.get("GITHUB_TOKEN"):
    raise EnvironmentError(
        "GITHUB_TOKEN environment variable is not set. "
        "Supply a GitHub fine-grained PAT with 'Copilot Requests → Read-only' permission. "
        "Create one at https://github.com/settings/personal-access-tokens/new"
    )


def _render_mcp_config() -> None:
    """Render mcp-config.template.json -> ~/.copilot/mcp-config.json at startup.

    Keeps the Dataverse MCP URL out of the image: ``DATAVERSE_URL`` is
    injected as an env var by the hosted-agent runtime (or local ``.env``)
    and substituted into the template here. Cross-platform: works in the
    Linux container at ``/root/.copilot/`` and on Windows/macOS at
    ``~/.copilot/``.
    """
    template = pathlib.Path(__file__).parent / "mcp-config.template.json"
    if not template.exists():
        logger.warning("mcp-config.template.json not found at %s; skipping MCP config render", template)
        return
    dataverse_url = (os.environ.get("DATAVERSE_URL") or "").rstrip("/")
    if not dataverse_url:
        logger.warning("DATAVERSE_URL not set; MCP config will not be rendered (Dataverse tools will be unavailable).")
        return
    target_dir = pathlib.Path.home() / ".copilot"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "mcp-config.json"
    rendered = template.read_text(encoding="utf-8").replace("${DATAVERSE_URL}", dataverse_url)
    target.write_text(rendered, encoding="utf-8")
    logger.info("Rendered MCP config -> %s", target)


_render_mcp_config()

app = InvocationAgentServerHost()

_client: CopilotClient | None = None
_client_lock = asyncio.Lock()
_skills_dir = str(pathlib.Path(__file__).parent / "skills")


async def _ensure_client():
    """Start the CopilotClient once (lazy singleton, race-safe)."""
    global _client
    if _client is not None:
        return _client
    async with _client_lock:
        if _client is not None:
            return _client
        _client = CopilotClient(
            SubprocessConfig(github_token=os.environ["GITHUB_TOKEN"]),
            auto_start=False,
        )
        await _client.start()
        logger.info("CopilotClient started.")
        return _client


async def _create_session():
    """Create a fresh session for each invocation — no stale state."""
    client = await _ensure_client()
    session_id = str(uuid.uuid4())
    working_dir = os.environ.get("HOME", "/home")

    session = await client.create_session(
        session_id=session_id,
        on_permission_request=PermissionHandler.approve_all,
        streaming=True,
        skill_directories=[_skills_dir],
        working_directory=working_dir,
        github_token=os.environ["GITHUB_TOKEN"],
    )
    logger.info("Created fresh session: %s", session_id)
    return session, session_id


async def _stream_response(invocation_id: str, input_text: str):
    """Forward Copilot SDK session events as SSE."""
    session, session_id = await _create_session()
    queue: asyncio.Queue = asyncio.Queue()

    def on_event(event):
        if event.type == SessionEventType.SESSION_IDLE:
            queue.put_nowait(None)
        elif event.type == SessionEventType.SESSION_ERROR:
            queue.put_nowait(RuntimeError(
                getattr(event.data, "message", "error")))
        else:
            queue.put_nowait(event)

    unsubscribe = session.on(on_event)
    try:
        await session.send(input_text)
        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                yield f"data: {json.dumps({'type': 'error', 'message': str(item)})}\n\n".encode()
                break
            yield f"data: {json.dumps(item.to_dict())}\n\n".encode()

        yield f"event: done\ndata: {json.dumps({'invocation_id': invocation_id, 'session_id': session_id})}\n\n".encode()
    finally:
        unsubscribe()


@app.invoke_handler
async def handle_invoke(request: Request) -> Response:
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("body is not a JSON object")
        input_text = data.get("input")
        if not isinstance(input_text, str) or not input_text.strip():
            raise ValueError('missing or empty "input" field')
    except (json.JSONDecodeError, ValueError):
        return JSONResponse(
            status_code=400,
            content={
                "error": "invalid_request",
                "message": (
                    'Request body must be a JSON object with a non-empty "input" string, '
                    'e.g. {"input": "What can you help me with?"}'
                ),
            },
        )
    return StreamingResponse(
        _stream_response(request.state.invocation_id, input_text),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


if __name__ == "__main__":
    app.run()
