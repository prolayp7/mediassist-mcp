from mcp.server.auth.middleware.auth_context import get_access_token

from app.clients.mediassist_api import MediAssistAPIClient, MediAssistAPIError


async def get_my_appointments() -> dict:
    """
    Retrieve appointments belonging to the authenticated patient.

    Patient identity is determined by the authenticated MCP token.
    """

    # Retrieve the authenticated token for this request.
    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    client = MediAssistAPIClient()

    try:
        response = await client.get(
            endpoint="appointments/patient/me",
            access_token=access_token.token,
        )

        return response

    finally:
        await client.close()



async def get_consultation_status(appointment_id: int) -> dict:
    """
    Retrieve the status of a consultation.

    The authenticated user's permissions and appointment ownership
    are verified by the MediAssist API.

    Returns only approved consultation information.
    """
    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    if appointment_id <= 0:
        raise ValueError("Invalid appointment ID.")

    client = MediAssistAPIClient()

    try:
        response = await client.get(
            endpoint=f"appointments/{appointment_id}",
            access_token=access_token.token,
        )

        appointment = response.get("data", {})

        if not appointment:
            return {
                "success": False,
                "message": "Consultation information is unavailable.",
            }

        return {
            "success": True,
            "data": {
                "appointment_number": appointment.get(
                    "appointment_number"
                ),
                "status": appointment.get("status"),
                "scheduled_start_at": appointment.get(
                    "scheduled_start_at"
                ),
                "scheduled_end_at": appointment.get(
                    "scheduled_end_at"
                ),
                "timezone": appointment.get("timezone"),
                "consultation_mode": appointment.get(
                    "consultation_mode"
                ),
            },
        }

    except MediAssistAPIError as exc:
        if exc.status_code == 403:
            return {
                "success": False,
                "message": "You are not authorized to view this consultation.",
            }

        if exc.status_code == 404:
            return {
                "success": False,
                "message": "Consultation not found.",
            }

        if exc.status_code == 401:
            return {
                "success": False,
                "message": "Authentication failed. Please reconnect.",
            }

        return {
            "success": False,
            "message": str(exc),
        }

    finally:
        await client.close()
