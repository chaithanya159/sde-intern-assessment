"""HTTP layer. Deliberately thin: parse the body, hand it to the pipeline, return the envelope.

Notes
  * The outcome (ok / error code) is in the JSON body, as the brief specifies. Every
    well-formed call returns HTTP 200; only an unexpected crash returns HTTP 500.
  * Routes are `async def` on purpose: FastAPI then runs handlers one at a time on the event
    loop, so two requests can never change the same session at the same moment.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .data_store import get_store
from .errors import INVALID_REQUEST
from .catalog import tool_catalog
from .pipeline import failure, run_tool, success

log = logging.getLogger("alcovia")
app = FastAPI(title="Alcovia tool layer")


@app.post("/tools/{tool_name}")
async def call_tool(tool_name: str, request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except ValueError:  # malformed JSON or bad encoding
        body = None
    try:
        return JSONResponse(run_tool(get_store(), tool_name, body))
    except Exception:  # a bug: log it, never show internals to the caller
        log.exception("unexpected error in tool %s", tool_name)
        return JSONResponse(
            failure(INVALID_REQUEST, "Internal error: the request was not processed. Do not assume it took effect."),
            status_code=500,
        )


@app.get("/tools")
async def list_tool_definitions() -> list[dict]:
    """The tools a model may call: name, description, and a JSON schema for the arguments."""
    return tool_catalog()


@app.post("/reset")
async def reset() -> dict:
    """Restore the original dataset and empty the action log (used by the test harness)."""
    get_store().reset()
    return success({"message": "Dataset restored and action log cleared."})
