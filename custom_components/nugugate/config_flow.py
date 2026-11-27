from __future__ import annotations

from collections.abc import Mapping
from ipaddress import ip_address
from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .api import (
    NuguAuthError,
    NuguError,
    async_create_login_url,
    async_login_tid,
    parse_redirect_url,
    subject_from_id_token,
)
from .const import (
    CALLBACK_PATH,
    CONF_ID_TOKEN,
    CONF_STATE,
    CONF_USER_TOKEN,
    DOMAIN,
    LOGGER,
    PASTE_REDIRECT_URI,
)
from .http import async_register_pending_flow, async_unregister_pending_flow

ENTRY_TITLE = "NUGU Smart Home"


def _is_accepted_redirect_host(host: str | None) -> bool:
    # The SKT ID WAF rejects authorize requests whose redirect_uri points at
    # localhost or a private IPv4 address.
    if not host or host == "localhost":
        return False
    try:
        address = ip_address(host)
    except ValueError:
        return True
    return address.version != 4 or address.is_global


class NuguConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._callback_url: str | None = None
        self._paste_login_url: str | None = None
        self._tokens: tuple[str, str] | None = None

    def _find_callback_url(self) -> str | None:
        try:
            base = get_url(self.hass, require_current_request=True)
        except NoURLAvailableError:
            try:
                base = get_url(self.hass)
            except NoURLAvailableError:
                return None
        if not _is_accepted_redirect_host(URL(base).host):
            return None
        return f"{base}{CALLBACK_PATH}"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._callback_url = self._find_callback_url()
        if self._callback_url is None:
            return await self.async_step_paste()
        return self.async_show_menu(step_id="user", menu_options=["callback", "paste"])

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()

    async def async_step_callback(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._tokens = (user_input[CONF_STATE], user_input[CONF_ID_TOKEN])
            return self.async_external_step_done(next_step_id="finish")
        try:
            login_url, state = await async_create_login_url(
                async_get_clientsession(self.hass), self._callback_url
            )
        except NuguError as err:
            LOGGER.warning("Could not prepare login: %s", err)
            return self.async_abort(reason="cannot_connect")
        async_register_pending_flow(self.hass, state, self.flow_id)
        return self.async_external_step(step_id="callback", url=login_url)

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        state, id_token = self._tokens
        try:
            token = await async_login_tid(async_get_clientsession(self.hass), state, id_token)
        except NuguAuthError as err:
            LOGGER.warning("Login rejected: %s", err)
            return self.async_abort(reason="invalid_auth")
        except NuguError as err:
            LOGGER.warning("Login failed: %s", err)
            return self.async_abort(reason="cannot_connect")
        return await self._async_finish(state, id_token, token)

    async def async_step_paste(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        session = async_get_clientsession(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                state, id_token = parse_redirect_url(user_input[CONF_URL])
            except ValueError:
                errors["base"] = "invalid_url"
            else:
                try:
                    token = await async_login_tid(session, state, id_token)
                except NuguAuthError as err:
                    LOGGER.warning("Login rejected: %s", err)
                    errors["base"] = "invalid_auth"
                    self._paste_login_url = None
                except NuguError as err:
                    LOGGER.warning("Login failed: %s", err)
                    errors["base"] = "cannot_connect"
                else:
                    return await self._async_finish(state, id_token, token)

        if self._paste_login_url is None:
            try:
                self._paste_login_url, _ = await async_create_login_url(session, PASTE_REDIRECT_URI)
            except NuguError as err:
                LOGGER.warning("Could not prepare login: %s", err)
                return self.async_abort(reason="cannot_connect")
        return self.async_show_form(
            step_id="paste",
            data_schema=vol.Schema({vol.Required(CONF_URL): str}),
            errors=errors,
            description_placeholders={"login_url": self._paste_login_url},
        )

    async def _async_finish(self, state: str, id_token: str, token: str) -> ConfigFlowResult:
        data = {CONF_STATE: state, CONF_ID_TOKEN: id_token, CONF_USER_TOKEN: token}
        subject = subject_from_id_token(id_token)
        if self.source == SOURCE_REAUTH:
            entry = self._get_reauth_entry()
            if subject and entry.unique_id and subject != entry.unique_id:
                return self.async_abort(reason="wrong_account")
            return self.async_update_reload_and_abort(entry, data=data)
        if subject:
            await self.async_set_unique_id(subject)
            self._abort_if_unique_id_configured()
        return self.async_create_entry(title=ENTRY_TITLE, data=data)

    @callback
    def async_remove(self) -> None:
        async_unregister_pending_flow(self.hass, self.flow_id)
