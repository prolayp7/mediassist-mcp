from mcp.server.auth.middleware.auth_context import get_access_token

from app.clients.mediassist_api import MediAssistAPIClient


async def get_doctor_availability(
    doctor_profile_id: int,
    date: str,
) -> dict:
    """
    Retrieve available appointment slots for a doctor on a given date.

    Doctor eligibility and date validation are handled by MediAssist API.
    """

    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    if doctor_profile_id <= 0:
        raise ValueError("Invalid doctor profile ID.")

    if not date.strip():
        raise ValueError("Appointment date is required.")

    client = MediAssistAPIClient()

    try:
        response = await client.get(
            endpoint=f"doctors/{doctor_profile_id}/availability/slots",
            access_token=access_token.token,
            params={
                "date": date.strip(),
            },
        )

        return response

    finally:
        await client.close()