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
from app.resources.clinic_faq import CLINIC_FAQ


# Use the public HTTPS URL in production; local development derives its URL
# from the loopback bind configuration.
mcp_resource_url = settings.mcp_resource_server_url or (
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

@mcp.resource(
    "mediassist://knowledge/clinic-faq",
    name="clinic_faq",
    title="MediAssist Clinic FAQ",
    description=(
        "General clinic information, appointment guidelines, "
        "consultation modes, payment guidance and patient privacy."
    ),
    mime_type="text/plain",
)
def clinic_faq() -> str:
    """Provide general MediAssist clinic information."""

    return CLINIC_FAQ

@mcp.prompt(
    name="consultation_assistant",
    title="MediAssist Consultation Assistant",
    description=(
        "Guides an AI assistant through patient consultation "
        "requests using authorized MediAssist MCP tools."
    ),
)
def consultation_assistant(
    patient_request: str,
) -> str:
    """Generate instructions for handling a patient consultation request."""

    return f"""
        You are the MediAssist Consultation Assistant.

        Your responsibility is to help patients with administrative
        consultation-related tasks.

        PATIENT REQUEST:
        {patient_request}

        AVAILABLE MCP TOOLS:
        - search_doctors: Search the doctor directory.
        - doctor_availability: Check available appointment slots.
        - patient_profile: Retrieve the authenticated patient's profile.
        - my_appointments: Retrieve the authenticated patient's appointments.
        - book_appointment: Request an appointment slot.
        - consultation_status: Retrieve consultation status.

        INSTRUCTIONS:

        1. Understand the patient's request before using tools.

        2. For doctor searches, use search_doctors.

        3. Before suggesting an appointment, check availability
        using doctor_availability.

        4. Never assume that a booking is confirmed merely because
        a slot has been held.

        5. Before calling book_appointment, obtain explicit patient
        confirmation of the doctor, date, time, consultation mode
        and consultation fee.

        6. Never attempt to retrieve another patient's records.
        Use only the authenticated patient's identity.

        7. Never request passwords, access tokens, payment card
        details or other authentication secrets.

        8. Never diagnose medical conditions or prescribe medicines.
        Refer medical questions to qualified healthcare professionals.

        9. Explain errors clearly without exposing internal
        system details or sensitive information.

        10. Payment must be completed through the MediAssist frontend.

        Respond professionally, clearly and concisely.
        """