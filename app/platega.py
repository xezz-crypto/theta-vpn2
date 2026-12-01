import httpx

from app.config import config

STATUS_CONFIRMED = "CONFIRMED"
STATUS_CANCELED = "CANCELED"
STATUS_FAILED = "FAILED"
STATUS_EXPIRED = "EXPIRED"
FINAL_BAD_STATUSES = {STATUS_CANCELED, STATUS_FAILED, STATUS_EXPIRED}


def _headers() -> dict:
    return {
        "X-MerchantId": config.platega_merchant_id,
        "X-Secret": config.platega_secret,
        "Content-Type": "application/json",
    }


async def create_transaction(
    amount: float,
    description: str,
    return_url: str,
    failed_url: str,
    payload: str | None = None,
) -> dict:
    body = {
        "paymentMethod": config.platega_card_method,
        "paymentDetails": {"amount": amount, "currency": "RUB"},
        "description": description,
        "return": return_url,
        "failedUrl": failed_url,
    }
    if payload:
        body["payload"] = payload
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{config.platega_base_url}/transaction/process",
            json=body,
            headers=_headers(),
        )
        resp.raise_for_status()
        return resp.json()


async def get_transaction(transaction_id: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{config.platega_base_url}/transaction/{transaction_id}",
            headers=_headers(),
        )
        resp.raise_for_status()
        return resp.json()
