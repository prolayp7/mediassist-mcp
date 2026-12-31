from typing import Literal

from mcp.server.auth.middleware.auth_context import get_access_token

from app.clients.mediassist_api import MediAssistAPIClient


async def get_doctors(
    search: str = "",
    specialization: int | None = None,
    page: int = 1,
    per_page: int = 12,
    sort: Literal[
        "name",
        "qualification",
        "experience_years",
        "consultation_fee",
    ] = "name",
    order: Literal["asc", "desc"] = "asc",
) -> dict:
    """
    Search and retrieve doctors from the MediAssist public doctor directory.

    Supports search, specialization filtering, pagination and sorting.
    """

    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    # Validate pagination.
    if page < 1:
        raise ValueError("Page must be at least 1.")

    if not 1 <= per_page <= 100:
        raise ValueError("Per-page value must be between 1 and 100.")

    # Validate specialization.
    if specialization is not None and specialization <= 0:
        raise ValueError("Invalid specialization ID.")

    client = MediAssistAPIClient()

    try:
        response = await client.get(
            endpoint="doctors/directory",
            access_token=access_token.token,
            params={
                "search": search.strip(),
                "specialization": specialization,
                "page": page,
                "perPage": per_page,
                "sort": sort,
                "order": order,
            },
        )

        return response

    finally:
        await client.close()