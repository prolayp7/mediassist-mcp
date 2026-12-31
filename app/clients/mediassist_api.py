import httpx

from typing import Any

from app.config.settings import settings


class MediAssistAPIError(Exception):
    """
    Represents a safe error returned by the MediAssist API client.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
    ):
        super().__init__(message)

        self.status_code = status_code


class MediAssistAPIClient:
    """
    HTTP client for communicating with the MediAssist CodeIgniter API.

    The calling user's JWT is supplied separately for every request.
    No user token is stored in the shared HTTP client.
    """

    def __init__(self):

        base_url = settings.mediassist_api_base_url.rstrip("/") + "/"

        timeout = httpx.Timeout(
            settings.mcp_request_timeout,
            connect=5.0,
        )

        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            follow_redirects=False,
        )

    async def request(
        self,
        method: str,
        endpoint: str,
        access_token: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
    ) -> Any:

        if not access_token or not access_token.strip():
            raise MediAssistAPIError(
                "Authentication is required."
            )

        # Prevent accidental absolute URLs or path traversal.
        if (
            endpoint.startswith(("http://", "https://", "//"))
            or ".." in endpoint.split("/")
        ):
            raise MediAssistAPIError(
                "Invalid API endpoint."
            )

        endpoint = endpoint.lstrip("/")

        try:

            response = await self.client.request(
                method=method.upper(),
                url=endpoint,
                headers={
                    "Authorization": f"Bearer {access_token}",
                },
                params=params,
                json=json_data,
            )

            response.raise_for_status()

            # Some APIs return an empty response for successful operations.
            if response.status_code == 204 or not response.content:
                return None

            try:
                return response.json()

            except ValueError:
                raise MediAssistAPIError(
                    "MediAssist API returned an invalid response."
                )

        except httpx.HTTPStatusError as exc:

            status_code = exc.response.status_code

            # Do not expose internal API response details to MCP callers.
            if status_code == 401:
                message = "MediAssist authentication failed."

            elif status_code == 403:
                message = "You are not authorized to perform this operation."

            elif status_code == 404:
                message = "The requested MediAssist resource was not found."

            elif status_code == 429:
                message = "MediAssist API rate limit exceeded."

            elif status_code >= 500:
                message = "MediAssist API is temporarily unavailable."

            else:
                message = "MediAssist API request failed."

            raise MediAssistAPIError(
                message,
                status_code=status_code,
            ) from exc

        except httpx.TimeoutException as exc:

            raise MediAssistAPIError(
                "MediAssist API request timed out."
            ) from exc

        except httpx.RequestError as exc:

            raise MediAssistAPIError(
                "Unable to connect to MediAssist API."
            ) from exc

    async def get(
        self,
        endpoint: str,
        access_token: str,
        params: dict[str, Any] | None = None,
    ) -> Any:

        return await self.request(
            method="GET",
            endpoint=endpoint,
            access_token=access_token,
            params=params,
        )

    async def post(
        self,
        endpoint: str,
        access_token: str,
        json_data: dict[str, Any] | None = None,
    ) -> Any:

        return await self.request(
            method="POST",
            endpoint=endpoint,
            access_token=access_token,
            json_data=json_data,
        )

    async def patch(
        self,
        endpoint: str,
        access_token: str,
        json_data: dict[str, Any] | None = None,
    ) -> Any:

        return await self.request(
            method="PATCH",
            endpoint=endpoint,
            access_token=access_token,
            json_data=json_data,
        )

    async def delete(
        self,
        endpoint: str,
        access_token: str,
    ) -> Any:

        return await self.request(
            method="DELETE",
            endpoint=endpoint,
            access_token=access_token,
        )

    async def close(self):

        await self.client.aclose()