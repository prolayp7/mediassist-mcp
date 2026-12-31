from mcp.server.auth.middleware.auth_context import get_access_token

from app.clients.mediassist_api import MediAssistAPIClient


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