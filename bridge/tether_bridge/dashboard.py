"""Dashboard for the owner: camera feed with the zone, safety state, recent events and calls.

Pure helpers (tail_jsonl, summarise_call, to_jpeg) plus `register`, which adds three routes.
These routes are NOT for the agent: the strict sandbox policy only allows POST /tools/*.
  GET /dashboard     the page (a static shell; it asks for the token and holds no data)
  GET /frame.jpg     latest annotated camera frame   (bearer token)
  GET /logs/recent   state, last events and calls    (bearer token)
"""
import json
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from fastapi import Depends, Response
from fastapi.responses import HTMLResponse, JSONResponse

PAGE = Path(__file__).with_name("dashboard.html")
CALL_FIELDS = ("t", "tool", "status", "safety_state", "duration_ms", "error")


def tail_jsonl(path, count):
    """The last `count` valid JSON lines of a file (oldest first); [] if it does not exist."""
    path = Path(path)
    if not path.exists():
        return []
    with path.open() as handle:
        lines = deque(handle, maxlen=count + 1)   # +1: the last line may be half written
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue   # a half-written last line
    return entries[-count:]


def summarise_call(entry):
    """Drop bulky fields (arguments, results) so the dashboard shows who called what, not data."""
    return {key: entry[key] for key in CALL_FIELDS if key in entry}


def to_jpeg(width, height, rgb_bytes, quality):
    image = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape(height, width, 3)
    ok, buffer = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
                              [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return buffer.tobytes()


def register(app, authorised, link, call_log, safety_log, settings):
    guard = [Depends(authorised)]

    @app.get("/dashboard", response_class=HTMLResponse)
    def page():
        return PAGE.read_text()

    @app.get("/frame.jpg", dependencies=guard)
    def frame():
        latest = link.latest_frame()
        if latest is None:
            return JSONResponse({"ok": False, "error": "no camera frame yet"}, status_code=503)
        return Response(to_jpeg(*latest, settings["jpeg_quality"]), media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})

    @app.get("/logs/recent", dependencies=guard)
    def recent():
        state = link.snapshot()
        return {"safety_state": state.safety_state if state else "UNKNOWN",
                "events": tail_jsonl(safety_log, settings["events"]),
                "tool_calls": [summarise_call(e) for e in tail_jsonl(call_log, settings["calls"])]}
