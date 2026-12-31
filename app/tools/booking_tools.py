from mcp.server.auth.middleware.auth_context import get_access_token
from typing import Literal

from app.clients.mediassist_api import MediAssistAPIClient


async def hold_appointment_slot(
    availability_slot_id: int,
    idempotency_key: str,
    consultation_mode: Literal["in_person", "video"] = "in_person",
    reason_for_visit: str | None = None,
) -> dict:
    """
    Hold an available appointment slot for the authenticated patient.

    Only call this tool after the patient explicitly confirms
    the doctor, date, time, consultation mode and consultation fee.

    The appointment remains pending_payment until Stripe confirms
    successful payment through the webhook.

    Never expose Stripe client secrets or payment credentials.
    """

    access_token = get_access_token()

    if access_token is None:
        raise PermissionError("Authentication is required.")

    if availability_slot_id <= 0:
        raise ValueError("Invalid availability slot ID.")

    if consultation_mode not in ("in_person", "video"):
        raise ValueError("Invalid consultation mode.")

    if not 16 <= len(idempotency_key) <= 100:
        raise ValueError("Invalid idempotency key.")

    client = MediAssistAPIClient()

    try:
        response = await client.post(
            endpoint="appointments/hold",
            access_token=access_token.token,
            json_data={
                "availability_slot_id": availability_slot_id,
                "consultation_mode": consultation_mode,
                "reason_for_visit": reason_for_visit,
                "idempotency_key": idempotency_key,
            },
        )

        appointment = response.get("data", {}).get("appointment", {})
        payment = response.get("data", {}).get("payment", {})

        return {
            "success": True,
            "message": (
                "Appointment slot held successfully. "
                "Payment is required to confirm the appointment."
            ),
            "appointment": {
                "appointment_number": appointment.get("appointment_number"),
                "scheduled_start_at": appointment.get("scheduled_start_at"),
                "scheduled_end_at": appointment.get("scheduled_end_at"),
                "timezone": appointment.get("timezone"),
                "status": appointment.get("status"),
                "consultation_fee": appointment.get("consultation_fee"),
                "consultation_mode": appointment.get("consultation_mode"),
            },
            "payment": {
                "status": payment.get("status"),
                "amount_minor": payment.get("amount_minor"),
                "currency": payment.get("currency"),
                "hold_expires_at": payment.get("hold_expires_at"),
            },
            "next_action": (
                "Complete payment through the MediAssist payment interface "
                "before the slot hold expires."
            ),
        }

    finally:
        await client.close()