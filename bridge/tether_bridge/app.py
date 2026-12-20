"""FastAPI routes, bearer-token check and one JSON log line per call."""
import json
import secrets
import threading
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from tether_bridge import dashboard, schemas
from tether_bridge.controller import SafetyStop, Unavailable
from tether_bridge.validation import Rejected


class CallLog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

    def write(self, **entry):
        with self.lock, self.path.open("a") as handle:
            handle.write(json.dumps({"t": time.time(), **entry}, default=str) + "\n")


class AuthError(Exception):
    pass


def create_app(controller, link, token, log_path, safety_log_path=None, dashboard_settings=None):
    if not token:
        raise ValueError("TETHER_BRIDGE_TOKEN is not set")
    app = FastAPI(title="tether Tool Bridge", docs_url=None, redoc_url=None, openapi_url=None)
    log, motion_lock = CallLog(log_path), threading.Lock()

    def authorised(request: Request):
        given = request.headers.get("authorization", "")
        if not secrets.compare_digest(given.encode(), f"Bearer {token}".encode()):
            raise AuthError()

    def safety_state():
        state = link.snapshot()
        return state.safety_state if state else "UNKNOWN"

    def record(tool, args, status, started, **extra):
        log.write(tool=tool, args=args, status=status, safety_state=safety_state(),
                  duration_ms=round((time.monotonic() - started) * 1000, 1), **extra)

    def fail(code, message):
        return JSONResponse({"ok": False, "error": message}, status_code=code)

    def run(tool, args, action, moves=True):
        started = time.monotonic()
        if moves and not motion_lock.acquire(blocking=False):
            record(tool, args, "rejected", started, error="busy")
            return fail(409, "another motion is still running")
        try:
            result = action()
            record(tool, args, "ok", started, result=result)
            return result
        except Rejected as error:
            record(tool, args, "rejected", started, error=str(error))
            return fail(422, str(error))
        except SafetyStop:
            record(tool, args, "error", started, error="safety_stop")
            return {"ok": False, "error": "safety_stop", "safety_state": "STOPPED"}
        except Unavailable as error:
            record(tool, args, "error", started, error=str(error))
            return fail(503, str(error))
        except Exception as error:  # still logged, and the caller gets no internals
            record(tool, args, "error", started, error=repr(error))
            return fail(500, "internal error, see the bridge log")
        finally:
            if moves:
                motion_lock.release()

    @app.exception_handler(AuthError)
    def on_auth(request: Request, _error):
        record(request.url.path, None, "rejected", time.monotonic(), error="unauthorized")
        return fail(401, "missing or wrong bearer token")

    @app.exception_handler(RequestValidationError)
    def on_invalid(request: Request, error):
        message = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}"
            for e in error.errors())
        record(request.url.path.rsplit("/", 1)[-1], str(error.body)[:500], "rejected",
               time.monotonic(), error=message)
        return fail(422, message)

    guard = [Depends(authorised)]

    @app.post("/tools/get_arm_state", dependencies=guard)
    def get_arm_state(_body: schemas.Empty):
        return run("get_arm_state", {}, controller.get_arm_state, moves=False)

    @app.post("/tools/move_to_pose", dependencies=guard)
    def move_to_pose(body: schemas.MoveRequest):
        args = body.model_dump(exclude_none=True)
        return run("move_to_pose", args, lambda: controller.move_to_pose(**args))

    @app.post("/tools/set_gripper", dependencies=guard)
    def set_gripper(body: schemas.GripperRequest):
        def action():
            controller.set_gripper("open_rad" if body.state == "open" else "closed_rad")
            return {"ok": True, "safety_state": safety_state()}
        return run("set_gripper", body.model_dump(), action)

    @app.post("/tools/pick_cube", dependencies=guard)
    def pick_cube(_body: schemas.Empty):
        return run("pick_cube", {}, controller.pick_cube)

    @app.post("/tools/place_cube", dependencies=guard)
    def place_cube(_body: schemas.Empty):
        return run("place_cube", {}, controller.place_cube)

    if dashboard_settings:
        dashboard.register(app, authorised, link, log_path, safety_log_path, dashboard_settings)

    # Not for the agent: the sandbox policy (M6) does not allow this path.
    @app.post("/admin/reset", dependencies=guard)
    def reset():
        def action():
            link.reset()
            return {"ok": True}
        return run("admin_reset", {}, action)

    return app
