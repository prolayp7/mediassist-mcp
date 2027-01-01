from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from typing import Literal

from app.config.settings import settings
from app.core.mcp_token_verifier import MediAssistTokenVerifier
from app.tools.patient_tools import get_my_patient_profile
from app.tools.appointment_tools import (
    get_my_appointments,
    get_consultation_status,
)
from app.tools.doctor_tools import get_doctors
from app.tools.availability_tools import get_doctor_availability
from app.tools.booking_tools import hold_appointment_slot
from app.audit.audit_middleware import AuditMiddleware
from app.audit.rate_limit_middleware import RateLimitMiddleware


# Construct the MCP resource URL.
mcp_resource_url = (
    f"http://{settings.app_host}:"
    f"{settings.app_port}{settings.mcp_path}"
)


# Configure MCP authentication.
auth_settings = AuthSettings(
    issuer_url=settings.mediassist_jwt_issuer,
    resource_server_url=mcp_resource_url,
    required_scopes=["mcp:tools"],
    scopes_supported=["mcp:tools"],
    validate_token_resource=False,
)


# Create the authenticated MediAssist MCP server.
mcp = MCPServer(
    name="MediAssist MCP Server",
    version="1.0.0",
    token_verifier=MediAssistTokenVerifier(),
    auth=auth_settings,
    middleware=[
        AuditMiddleware(),
        RateLimitMiddleware(),
    ],
)


@mcp.tool()
def mcp_server_status() -> dict:
    """
    Check whether the MediAssist MCP server is running.

    This is a diagnostic tool used to verify the MCP connection.
    """

    return {
        "success": True,
        "service": "MediAssist MCP Server",
        "status": "running",
        "message": "MediAssist MCP server is operational.",
    }

@mcp.tool()
async def patient_profile() -> dict:
    """
    Retrieve the authenticated patient's own profile.
    """
    return await get_my_patient_profile()

@mcp.tool()
async def my_appointments() -> dict:
    """
    Retrieve appointments belonging to the authenticated patient.
    """
    return await get_my_appointments()

@mcp.tool()
async def search_doctors(
    search: str = "",
    specialization: int | None = None,
    page: int = 1,
    per_page: int = 12,
    sort: str = "name",
    order: str = "asc",
) -> dict:
    """
    Search the MediAssist doctor directory.

    Supports search, specialization filtering, pagination and sorting.
    """
    return await get_doctors(
        search=search,
        specialization=specialization,
        page=page,
        per_page=per_page,
        sort=sort,
        order=order,
    )

@mcp.tool()
async def doctor_availability(
    doctor_profile_id: int,
    date: str,
) -> dict:
    """
    Retrieve available appointment slots for a doctor on a specific date.

    Requires the doctor's profile ID and date in YYYY-MM-DD format.
    """
    return await get_doctor_availability(
        doctor_profile_id=doctor_profile_id,
        date=date,
    )

@mcp.tool()
async def book_appointment(
    availability_slot_id: int,
    idempotency_key: str,
    consultation_mode: Literal["in_person", "video"] = "in_person",
    reason_for_visit: str | None = None,
) -> dict:
    """
    Hold an appointment slot for the authenticated patient.

    Only invoke after the patient explicitly confirms the doctor,
    appointment date, time, consultation mode and consultation fee.

    Payment must be completed through the MediAssist frontend.
    The appointment is confirmed only after successful Stripe payment.
    """
    return await hold_appointment_slot(
        availability_slot_id=availability_slot_id,
        idempotency_key=idempotency_key,
        consultation_mode=consultation_mode,
        reason_for_visit=reason_for_visit,
    )


@mcp.tool()
async def consultation_status(appointment_id: int) -> dict:
    """
    Retrieve the status and schedule of a consultation.

    The authenticated user's permissions and appointment ownership
    are enforced by the MediAssist API.
    """
    return await get_consultation_status(
        appointment_id=appointment_id
    )