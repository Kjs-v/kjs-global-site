"""The KJS lead platform (backlog R146): it sends the leads sales pick; each becomes a buyer record.

- `router` is mounted at /api/v1/integrations/lead-agent: a machine call, no login. It is checked by its signature
  (core/service_key.require_lead_agent_signature: LEAD_AGENT_SECRET, 5-minute window) and the `lead_agent` area.
  Nginx refuses /api/v1/integrations/ from outside, so the lead platform calls it over the private Docker network.
- `staff_router` is mounted at /api/v1/lead-agent: the records page's status line (records.lead_agent).
Rules: services/lead_agent_service.py.
"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.core.modules import area
from app.core.service_key import require_lead_agent_signature
from app.models.user import User
from app.services import lead_agent_service

router = APIRouter(dependencies=[Depends(require_lead_agent_signature())])
staff_router = APIRouter(dependencies=area("lead_agent"))


class AgentLead(BaseModel):
    # Lengths here only stop silly input; each value is cut to its column in the service
    external_key: str = Field("", max_length=200)
    company: str = Field("", max_length=1000)
    contact_name: str = Field("", max_length=1000)
    email: str = Field("", max_length=1000)
    phone: str = Field("", max_length=200)
    country: str = Field("", max_length=200)
    website: str = Field("", max_length=2000)
    products: list[str] = Field(default_factory=list, max_length=50)
    notes: str = Field("", max_length=20000)


class AgentLeads(BaseModel):
    list_name: str = Field("", max_length=300)  # e.g. the search task's name
    # The real cap is config/lead_agent.ini max_leads_per_call (the service refuses more)
    leads: list[AgentLead] = Field(default_factory=list, max_length=500)


@router.post("/records")
async def receive_records(request: Request, db: AsyncSession = Depends(get_db)):
    # No body parameter on purpose: FastAPI would read the whole body before the signature check and its size cap
    # (core/service_key.py). The check has read it (at most 1 MB) and kept it, so this read is from memory.
    try:
        body = AgentLeads.model_validate_json(await request.body())
    except ValidationError as e:
        raise AppError(
            422,
            "bad_request",
            "The leads could not be read.",
            # Only where and what: the raw input can be bytes, which can't go into a JSON answer
            {"errors": [{"loc": list(x["loc"]), "msg": x["msg"], "type": x["type"]} for x in e.errors()[:5]]},
        ) from None
    return await lead_agent_service.receive(db, body.list_name, [x.model_dump() for x in body.leads])


@staff_router.get("/status")
async def agent_status(
    user: User = Depends(require_permission("records.lead_agent")), db: AsyncSession = Depends(get_db)
):
    return await lead_agent_service.status(db)
