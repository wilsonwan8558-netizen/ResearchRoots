"""Single application entry point: REST API + static website (+ MCP over stdio on demand)."""
import base64
import secrets
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from .api.routes import routes
from .config import ROOT, settings



class BasicAuth:
    """HTTP Basic auth for the whole site when AUTH_ENABLED=1; /health stays public for Render.

    Credentials come from AUTH_USERNAME / AUTH_PASSWORD, read per request. Enabled without
    both set, every request is refused (fail closed) instead of silently leaving the site open.
    """
    PUBLIC = {"/health"}

    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        cfg = settings()
        if scope["type"] != "http" or not cfg["auth_enabled"] or scope["path"] in self.PUBLIC:
            return await self.app(scope, receive, send)
        if not (cfg["auth_username"] and cfg["auth_password"]):
            return await PlainTextResponse("Authentication is enabled but AUTH_USERNAME/AUTH_PASSWORD are not set.", 503)(scope, receive, send)
        header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        user = password = ""
        if header[:6].lower() == "basic ":
            try: user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
            except (ValueError, UnicodeDecodeError): pass
        ok = secrets.compare_digest(user.encode(), cfg["auth_username"].encode()) & secrets.compare_digest(password.encode(), cfg["auth_password"].encode())
        if ok: return await self.app(scope, receive, send)
        await PlainTextResponse("Authentication required.", 401, headers={"WWW-Authenticate": 'Basic realm="ResearchRoots", charset="UTF-8"'})(scope, receive, send)


app = BasicAuth(Starlette(routes=routes + [Mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")]))


def main():
    import uvicorn
    cfg = settings()
    print(f"ResearchRoots on http://{cfg['host']}:{cfg['port']}  (data={cfg['data_provider']}, llm={cfg['llm_provider']})")
    uvicorn.run(app, host=cfg["host"], port=cfg["port"], log_level="warning")


if __name__ == "__main__":
    main()
