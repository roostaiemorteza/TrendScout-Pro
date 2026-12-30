"""Bounded, stateless public demo: no visitor data can be stored."""
import asyncio
import re

from starlette.responses import JSONResponse

MAX_BODY = 16 * 1024
MAX_QUERY = 2048
READ_PATHS = re.compile(
    r"^/api/v1/(?:meta|dashboard|settings|products(?:/\d+)?|pricing/products/\d+|"
    r"reports/(?:analysis\.xlsx|products\.csv)|templates/products\.(?:csv|xlsx)|"
    r"samples/products\.xlsx)$"
)
CALCULATIONS = {"/api/v1/pricing/calculate", "/api/v1/pricing/batch", "/api/v1/scenarios/compare"}


class DemoSafetyMiddleware:
    def __init__(self, app):
        self.app = app
        self.slots = asyncio.Semaphore(4)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        api = path.startswith("/api/")
        allowed = (method == "GET" and READ_PATHS.fullmatch(path)) or (method == "POST" and path in CALCULATIONS)
        if (api and not allowed) or (not api and method not in ("GET", "HEAD")):
            return await JSONResponse({"error": {"code": "DEMO_READ_ONLY", "message": "Read-only demo.", "details": []}}, status_code=403)(scope, receive, send)
        if len(scope.get("query_string", b"")) > MAX_QUERY:
            return await JSONResponse({"error": {"code": "REQUEST_TOO_LARGE", "message": "Request too large.", "details": []}}, status_code=413)(scope, receive, send)
        try:
            await asyncio.wait_for(self.slots.acquire(), timeout=3)
        except TimeoutError:
            return await JSONResponse({"error": {"code": "BUSY", "message": "Please retry.", "details": []}}, status_code=503)(scope, receive, send)
        try:
            if method == "POST":
                chunks, size = [], 0
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    data = message.get("body", b"")
                    size += len(data)
                    if size > MAX_BODY:
                        return await JSONResponse({"error": {"code": "REQUEST_TOO_LARGE", "message": "Request too large.", "details": []}}, status_code=413)(scope, receive, send)
                    chunks.append(data)
                    if not message.get("more_body", False):
                        break
                body = b"".join(chunks)
                sent = False
                original_receive = receive

                async def replay():
                    nonlocal sent
                    if not sent:
                        sent = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    return await original_receive()

                receive = replay

            await self.app(scope, receive, send)
        finally:
            self.slots.release()
