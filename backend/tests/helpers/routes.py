"""Every API route, for the tests that check them all."""

from fastapi.routing import APIRoute

from app.main import app


def api_routes() -> list[APIRoute]:
    """Fails when it finds only a few: in newer fastapi versions, app.routes holds the included routers, not their routes, and
    a check of "all routes" would then check none and still pass."""
    found = [r for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/v1/")]
    assert len(found) > 200, f"only {len(found)} API routes found: this fastapi lists them in another way"
    return found
