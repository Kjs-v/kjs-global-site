"""Lead harvesting pages (/api/v1/lead-harvest): the KJS lead platform worked from the portal.

/api/... passes each call on to the lead platform as the logged-in person; the rules (who reads, works, manages; the
audit rows) are in services/lead_harvest_service.py. /people names the portal people leads can be given to.
"""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.models.user import User
from app.services import lead_harvest_service as svc

router = APIRouter()  # mounted with area("lead_harvest")


@router.get("/people")
async def people(_: User = Depends(require_permission(svc.VIEW)), db: AsyncSession = Depends(get_db)):
    return await svc.people(db)


async def _body(request: Request) -> bytes:
    """Read the body ourselves and stop at the cap (a body sent in chunks has no Content-Length to check first)."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > svc.MAX_BODY:
            raise AppError(413, "too_large", "This is too big to send.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.api_route(
    "/api", methods=list(svc.METHODS), include_in_schema=False
)  # a pass-through: see the lead platform
@router.api_route("/api/{path:path}", methods=list(svc.METHODS), include_in_schema=False)
async def gateway(
    request: Request,
    path: str = "",
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    status, media, content = await svc.forward(
        db,
        user,
        request.method,
        path,
        request.url.query,
        await _body(request),
        request.headers.get("content-type"),
    )
    headers = (
        {"Content-Disposition": 'attachment; filename="leads.csv"'} if path.strip("/") == svc.EXPORT else None
    )
    if status == 204:
        return Response(status_code=204)
    return Response(content=content, status_code=status, media_type=media, headers=headers)
