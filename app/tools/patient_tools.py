from mcp.server.auth.middleware.auth_context import get_access_token

from app.clients.mediassist_api import MediAssistAPIClient


async def get_my_patient_profile() -> dict:
    """
    Retrieve the authenticated patient's own profile.

    The patient identity is determined by the authenticated MCP token.
    No patient ID is accepted from the caller.
    """

    # Get the token belonging to the current MCP request.
    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    # Create an API client for this request.
    client = MediAssistAPIClient()

    try:
        response = await client.get(
            endpoint="patients/me",
            access_token=access_token.token,
        )

        return response

    finally:
        await client.close()