from __future__ import annotations

from http import HTTPStatus

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import UnknownFlow
from homeassistant.util.hass_dict import HassKey

from .const import CALLBACK_PATH, CONF_ID_TOKEN, CONF_STATE, DOMAIN

PENDING_FLOWS: HassKey[dict[str, str]] = HassKey(f"{DOMAIN}_pending_flows")

# The id_token comes back in the URL fragment, which never reaches the server,
# so the page has to read it and post it back.
CALLBACK_PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NUGU Smart Home</title>
<style>
body {
  font-family: sans-serif;
  margin: 3em auto;
  max-width: 28em;
  padding: 0 1em;
  text-align: center;
}
</style>
</head>
<body>
<p id="message">로그인 처리 중… / Finishing login…</p>
<script>
(async () => {
  const message = document.getElementById("message");
  const params = new URLSearchParams(location.search);
  for (const [key, value] of new URLSearchParams(location.hash.slice(1))) params.set(key, value);
  const fail = () => {
    message.textContent =
      "로그인에 실패했습니다. Home Assistant에서 다시 시도하세요. / " +
      "Login failed. Try again from Home Assistant.";
  };
  if (!params.get("state") || !params.get("id_token")) return fail();
  try {
    const resp = await fetch(location.pathname, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state: params.get("state"), id_token: params.get("id_token") }),
    });
    if (!resp.ok) return fail();
  } catch (err) {
    return fail();
  }
  history.replaceState(null, "", location.pathname);
  message.textContent =
    "로그인 완료. 이 창을 닫아도 됩니다. / Logged in. You can close this window.";
  window.close();
})();
</script>
</body>
</html>
"""


@callback
def async_register_pending_flow(hass: HomeAssistant, state: str, flow_id: str) -> None:
    if PENDING_FLOWS not in hass.data:
        hass.data[PENDING_FLOWS] = {}
        hass.http.register_view(NuguCallbackView())
    hass.data[PENDING_FLOWS][state] = flow_id


@callback
def async_unregister_pending_flow(hass: HomeAssistant, flow_id: str) -> None:
    pending = hass.data.get(PENDING_FLOWS, {})
    for state in [state for state, pending_id in pending.items() if pending_id == flow_id]:
        del pending[state]


class NuguCallbackView(HomeAssistantView):
    url = CALLBACK_PATH
    name = "api:nugugate:callback"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        return web.Response(
            text=CALLBACK_PAGE,
            content_type="text/html",
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        try:
            body = await request.json()
            state = body[CONF_STATE]
            id_token = body[CONF_ID_TOKEN]
        except (ValueError, KeyError, TypeError):
            return self.json_message("invalid request", HTTPStatus.BAD_REQUEST)
        if not isinstance(state, str) or not isinstance(id_token, str):
            return self.json_message("invalid request", HTTPStatus.BAD_REQUEST)

        flow_id = hass.data[PENDING_FLOWS].get(state)
        if flow_id is None:
            return self.json_message("unknown state", HTTPStatus.BAD_REQUEST)
        try:
            await hass.config_entries.flow.async_configure(
                flow_id, {CONF_STATE: state, CONF_ID_TOKEN: id_token}
            )
        except UnknownFlow:
            return self.json_message("unknown flow", HTTPStatus.BAD_REQUEST)
        return self.json({"ok": True})
