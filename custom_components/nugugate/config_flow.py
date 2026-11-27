from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    NuguApi,
    NuguAuthError,
    NuguError,
    TidLogin,
    TidLoginError,
    async_exchange_code,
    async_login_tid,
    create_login,
    parse_login_result,
)
from .const import (
    CONF_CODE_VERIFIER,
    CONF_DEVICE_ID,
    CONF_REFRESH_TOKEN,
    CONF_USER_TOKEN,
    DOMAIN,
    LOGGER,
)

ENTRY_TITLE = "NUGU Smart Home"


class NuguConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._login: TidLogin | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["login", "token"])

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()

    async def async_step_token(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            try:
                await NuguApi(async_get_clientsession(self.hass), token).async_get_devices()
            except NuguAuthError:
                errors["base"] = "invalid_token"
            except NuguError as err:
                LOGGER.warning("Could not verify token: %s", err)
                errors["base"] = "cannot_connect"
            else:
                return self._async_finish({CONF_USER_TOKEN: token})
        return self.async_show_form(
            step_id="token",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            errors=errors,
        )

    async def async_step_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and self._login is not None:
            session = async_get_clientsession(self.hass)
            try:
                code = parse_login_result(user_input[CONF_URL])
            except TidLoginError as err:
                LOGGER.warning("T ID refused the login: %s", err)
                errors["base"] = "login_refused"
                self._login = None
            except ValueError:
                errors["base"] = "invalid_url"
            else:
                try:
                    tokens = await async_exchange_code(session, self._login, code)
                    token = await async_login_tid(session, tokens)
                except NuguAuthError as err:
                    LOGGER.warning("Login rejected: %s", err)
                    errors["base"] = "invalid_auth"
                    self._login = None
                except NuguError as err:
                    LOGGER.warning("Login failed: %s", err)
                    errors["base"] = "cannot_connect"
                else:
                    data = {CONF_USER_TOKEN: token}
                    if tokens.refresh_token:
                        data |= {
                            CONF_REFRESH_TOKEN: tokens.refresh_token,
                            CONF_CODE_VERIFIER: self._login.code_verifier,
                            CONF_DEVICE_ID: self._login.device_id,
                        }
                    return self._async_finish(data)

        if self._login is None:
            self._login = create_login()
        return self.async_show_form(
            step_id="login",
            data_schema=vol.Schema({vol.Required(CONF_URL): str}),
            errors=errors,
            description_placeholders={"login_url": self._login.url},
        )

    def _async_finish(self, data: dict[str, str]) -> ConfigFlowResult:
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
        return self.async_create_entry(title=ENTRY_TITLE, data=data)
