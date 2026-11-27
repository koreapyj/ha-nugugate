from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    DehumidifierState,
    NuguApi,
    NuguAuthError,
    NuguDevice,
    NuguError,
    async_login_tid,
    async_refresh_tokens,
)
from .const import (
    CONF_CODE_VERIFIER,
    CONF_DEVICE_ID,
    CONF_REFRESH_TOKEN,
    CONF_USER_TOKEN,
    DOMAIN,
    LOGGER,
    UPDATE_INTERVAL,
)

type NuguConfigEntry = ConfigEntry[NuguCoordinator]


class NuguCoordinator(DataUpdateCoordinator[dict[str, DehumidifierState]]):
    config_entry: NuguConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NuguConfigEntry) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._session = async_get_clientsession(hass)
        self.api = NuguApi(self._session, entry.data[CONF_USER_TOKEN])
        self.devices: dict[str, NuguDevice] | None = None
        self._relogin_lock = asyncio.Lock()

    async def _async_fetch(self) -> dict[str, DehumidifierState]:
        if self.devices is None:
            self.devices = {device.dvc_id: device for device in await self.api.async_get_devices()}
        states = await asyncio.gather(
            *(self.api.async_get_state(dvc_id) for dvc_id in self.devices)
        )
        return dict(zip(self.devices, states, strict=True))

    async def _async_relogin(self) -> None:
        data = self.config_entry.data
        if CONF_REFRESH_TOKEN not in data:
            raise NuguAuthError("token rejected")
        tokens = await async_refresh_tokens(
            self._session,
            data[CONF_DEVICE_ID],
            data[CONF_REFRESH_TOKEN],
            data[CONF_CODE_VERIFIER],
        )
        token = await async_login_tid(self._session, tokens)
        self.api.token = token
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={
                **data,
                CONF_USER_TOKEN: token,
                CONF_REFRESH_TOKEN: tokens.refresh_token or data[CONF_REFRESH_TOKEN],
            },
        )

    async def _async_with_relogin[T](self, func) -> T:
        token = self.api.token
        try:
            return await func()
        except NuguAuthError:
            LOGGER.debug("Token rejected, logging in again")
        async with self._relogin_lock:
            if self.api.token == token:
                try:
                    await self._async_relogin()
                except NuguAuthError as err:
                    raise ConfigEntryAuthFailed(str(err)) from err
        return await func()

    async def _async_update_data(self) -> dict[str, DehumidifierState]:
        try:
            return await self._async_with_relogin(self._async_fetch)
        except NuguError as err:
            raise UpdateFailed(str(err)) from err

    async def async_control(self, dvc_id: str, command: str, value: str) -> None:
        device = self.devices[dvc_id]
        try:
            await self._async_with_relogin(
                lambda: self.api.async_control(device.rtn_dvc_id, command, value)
            )
        except ConfigEntryAuthFailed as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(str(err)) from err
        except NuguError as err:
            raise HomeAssistantError(str(err)) from err
        await self.async_request_refresh()
