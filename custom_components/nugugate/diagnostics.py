from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import NuguConfigEntry

TO_REDACT = {
    "refresh_token",
    "code_verifier",
    "device_id",
    "user_cert_token",
    "regSerialNo",
    "dvcId",
    "rtnDvcId",
    "userId",
    "userNm",
    "macAddr",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NuguConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "devices": [async_redact_data(state.raw, TO_REDACT) for state in coordinator.data.values()],
    }
