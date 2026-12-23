from communication.api_client import CloudApiClient
from config.settings import EdgeSettings


def ensure_device_activated(
    settings: EdgeSettings,
    api_client: CloudApiClient,
    extra_meta: dict | None = None,
) -> str:
    """
    Ensure this Raspberry Pi 5 has an active revocable X-Device-Token.
    If not activated yet, exchanges DEVICE_ID + REGISTRATION_CODE at /devices/activate.
    """
    if api_client._device_token:
        return api_client._device_token

    if not settings.registration_code:
        raise RuntimeError(
            "No saved device token found and REGISTRATION_CODE is empty. "
            "Set REGISTRATION_CODE from the BillGuard AI Device Management page."
        )

    res = api_client.post_json(
        "/devices/activate",
        {
            "device_code": settings.device_id,
            "registration_code": settings.registration_code,
            "hardware_model": settings.hardware_model,
        },
        require_token=False,
    )
    token = res["device_token"]
    meta = {
        "account_id": res.get("account_id"),
        "organization_id": res.get("organization_id"),
        "location_id": res.get("location_id"),
        "camera_id": res.get("camera_id"),
    }
    if extra_meta:
        meta.update(extra_meta)
    api_client.save_credentials(token, meta=meta)
    return token
