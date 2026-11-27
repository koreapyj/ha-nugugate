from __future__ import annotations

import asyncio
import base64
import binascii
from dataclasses import dataclass
import hashlib
import json
import re
import secrets
import time
from typing import Any
from urllib.parse import quote, unquote, urlencode

import aiohttp
from yarl import URL

from .const import (
    AIRFLOW_CODES,
    API_HOST,
    APP_NAME,
    APP_SIGNATURE_HASH,
    APP_VERSION,
    BUCKET_OK,
    DEVICE_KIND_DEHUMIDIFIER,
    LOGIN_HOST,
    MODES,
    REQUEST_TIMEOUT,
    TID_CLIENT_ID,
    TID_HOST,
    TID_REDIRECT_URI,
    TID_SDK_VERSION,
)

_AIRFLOW_BY_CODE = {code: name for name, code in AIRFLOW_CODES.items()}


class NuguError(Exception):
    pass


class NuguConnectionError(NuguError):
    pass


class NuguAuthError(NuguError):
    pass


class NuguApiError(NuguError):
    pass


class TidLoginError(ValueError):
    pass


@dataclass(frozen=True)
class NuguDevice:
    dvc_id: str
    rtn_dvc_id: str


@dataclass(frozen=True)
class TidLogin:
    url: str
    code_verifier: str
    device_id: str


@dataclass(frozen=True)
class TidTokens:
    access_token: str
    refresh_token: str | None
    claims: dict[str, Any]


@dataclass(frozen=True)
class DehumidifierState:
    raw: dict[str, Any]
    name: str | None
    main_name: str | None
    serial: str | None
    manufacturer: str | None
    model: str | None
    online: bool
    is_on: bool | None
    humidity: int | None
    target_humidity: int | None
    mode: str | None
    airflow: str | None
    child_lock: bool | None
    bucket_full: bool | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> DehumidifierState:
        bucket = data.get("full_water_bucket")
        return cls(
            raw=data,
            name=data.get("dvcNm"),
            main_name=data.get("dvcMainNm"),
            serial=data.get("regSerialNo"),
            manufacturer=data.get("makerNm"),
            model=data.get("dvcModelNo"),
            online=data.get("connStatYn") == "Y",
            is_on=_on_off(data.get("power")),
            humidity=_to_int(data.get("humidity")),
            target_humidity=_to_int(data.get("humidity_hope")) or None,
            mode=mode_from_code(data.get("mode")),
            airflow=_AIRFLOW_BY_CODE.get(str(data.get("airflow"))),
            child_lock=_on_off(data.get("child_lock")),
            bucket_full=None if bucket is None else str(bucket) != BUCKET_OK,
        )


def _to_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _on_off(value: Any) -> bool | None:
    if not isinstance(value, str):
        return None
    return {"on": True, "off": False}.get(value.lower())


def mode_from_code(code: Any) -> str | None:
    index = _to_int(code)
    if index is None or not 1 <= index <= len(MODES):
        return None
    return MODES[index - 1]


def mode_to_code(mode: str) -> str:
    return f"{MODES.index(mode) + 1:02d}"


def parse_login_result(text: str) -> str:
    text = text.strip()
    if match := re.search(r"[?&#]code=([^&#'\"\s]+)", text):
        return unquote(match.group(1))
    if match := re.search(r"[?&#]error_description=([^&#'\"\s]+)", text):
        raise TidLoginError(unquote(match.group(1)))
    if match := re.search(r"[?&#]error=([^&#'\"\s]+)", text):
        raise TidLoginError(unquote(match.group(1)))
    if re.fullmatch(r"[\w.~-]+", text):
        return text
    raise ValueError("code missing")


def decode_response(status: int, text: str) -> dict[str, Any]:
    if status == 401:
        raise NuguAuthError("unauthorized")
    try:
        result = json.loads(text)
    except ValueError as err:
        # An invalid token is answered with an HTML error page and HTTP 500.
        if status == 500:
            raise NuguAuthError("token rejected") from err
        raise NuguApiError(f"unexpected response (HTTP {status})") from err
    if not isinstance(result, dict):
        raise NuguApiError(f"unexpected response (HTTP {status})")
    if result.get("resultCd") != "1":
        raise NuguApiError(result.get("resultMsg") or f"resultCd {result.get('resultCd')}")
    return result


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _timestamp() -> str:
    return str(int(time.time() * 1000))


def _device_info(device_id: str, nonce: str | None = None) -> str:
    info = {
        "os": "Android",
        "platform": "Android",
        "device_id": device_id,
        "manufacturer": "samsung",
        "model": "SM-S911N",
        "version": "14",
        "sdk_version": TID_SDK_VERSION,
    }
    if nonce is not None:
        digest = hashlib.sha256((APP_SIGNATURE_HASH + nonce).encode()).digest()
        info["app_key_hash"] = _b64url(digest)
    info["package_name"] = APP_NAME
    info["app_version"] = APP_VERSION
    return json.dumps(info, separators=(",", ":"))


def _tid_url(path: str, query: dict[str, str]) -> URL:
    return URL(f"{TID_HOST}{path}?{urlencode(query, quote_via=quote)}", encoded=True)


def create_login() -> TidLogin:
    device_id = secrets.token_hex(8)
    code_verifier = _b64url(secrets.token_bytes(43))
    nonce = _timestamp()
    url = _tid_url(
        "/oidc/v20/authorize",
        {
            "state": _timestamp(),
            "nonce": nonce,
            "response_type": "code",
            "client_id": TID_CLIENT_ID,
            "prompt": "login",
            "redirect_uri": TID_REDIRECT_URI,
            "acr_values": "login",
            "display": "nativeview",
            "device_info": _device_info(device_id, nonce),
            "code_challenge_method": "S256",
            "code_challenge": _b64url(hashlib.sha256(code_verifier.encode()).digest()),
        },
    )
    return TidLogin(url=str(url), code_verifier=code_verifier, device_id=device_id)


def claims_from_id_token(id_token: Any) -> dict[str, Any]:
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (AttributeError, IndexError, ValueError, binascii.Error):
        return {}
    return claims if isinstance(claims, dict) else {}


def build_login_body(tokens: TidTokens) -> dict[str, Any]:
    claims = tokens.claims
    if not tokens.access_token or not claims.get("sub") or not claims.get("login_id"):
        raise NuguAuthError("T ID returned no account")

    def text(key: str) -> str | None:
        return None if claims.get(key) is None else str(claims[key])

    def verified(key: str) -> bool:
        return str(claims.get(key)).lower() == "true"

    return {
        "accessToken": tokens.access_token,
        "dvcOsNm": "Android",
        "dvcTknVal": "",
        "email": text("email"),
        "email_verified": verified("email_verified"),
        "loginType": "10",
        "login_id": text("login_id"),
        "phone_number": text("phone_number"),
        "phone_number_id": text("phone_number_id"),
        "phone_number_id_verified": verified("phone_number_id_verified"),
        "phone_number_verified": verified("phone_number_verified"),
        "pushTknVal": "",
        "sub": text("sub"),
        # The app sends the literal string "null" when the claim is absent.
        "subs_id": text("subs_id") or "null",
    }


async def _fetch(
    session: aiohttp.ClientSession, method: str, url: URL, **kwargs: Any
) -> tuple[int, str]:
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            async with session.request(method, url, **kwargs) as resp:
                return resp.status, await resp.text()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise NuguConnectionError(str(err) or type(err).__name__) from err


def _parse_tid_response(status: int, text: str) -> dict[str, Any]:
    try:
        result = json.loads(text)
    except ValueError:
        result = None
    if status == 200 and isinstance(result, dict):
        return result
    detail = ""
    if isinstance(result, dict) and result.get("error"):
        detail = f" ({result['error']}, detail_code {result.get('detail_code')})"
    message = f"T ID answered HTTP {status}{detail}"
    if 400 <= status < 500:
        raise NuguAuthError(message)
    raise NuguApiError(message)


def _tid_headers(device_info: str) -> dict[str, str]:
    return {
        "Content-Type": "application/x-www-form-urlencoded",
        "tid-device-info": device_info,
    }


async def _async_tid_tokens(
    session: aiohttp.ClientSession, device_id: str, grant: dict[str, str]
) -> TidTokens:
    device_info = _device_info(device_id)
    status, text = await _fetch(
        session,
        "POST",
        _tid_url(
            "/oidc/v20/token",
            {
                "state": _timestamp(),
                "nonce": _timestamp(),
                "response_type": "code",
                "device_info": device_info,
                "client_id": TID_CLIENT_ID,
                **grant,
            },
        ),
        headers=_tid_headers(device_info),
        allow_redirects=False,
    )
    result = _parse_tid_response(status, text)
    access_token = result.get("access_token")
    if not access_token:
        raise NuguAuthError("T ID returned no access token")

    claims = claims_from_id_token(result.get("id_token"))
    if not claims.get("sub"):
        status, text = await _fetch(
            session,
            "POST",
            URL(f"{TID_HOST}/oidc/v20/userinfo/clients/{TID_CLIENT_ID}"),
            headers=_tid_headers(device_info) | {"Authorization": f"Bearer {access_token}"},
            allow_redirects=False,
        )
        claims = _parse_tid_response(status, text)
    return TidTokens(
        access_token=access_token, refresh_token=result.get("refresh_token"), claims=claims
    )


async def async_exchange_code(
    session: aiohttp.ClientSession, login: TidLogin, code: str
) -> TidTokens:
    return await _async_tid_tokens(
        session,
        login.device_id,
        {
            "redirect_uri": TID_REDIRECT_URI,
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": login.code_verifier,
        },
    )


async def async_refresh_tokens(
    session: aiohttp.ClientSession, device_id: str, refresh_token: str, code_verifier: str
) -> TidTokens:
    return await _async_tid_tokens(
        session,
        device_id,
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "code_verifier": code_verifier,
        },
    )


async def async_login_tid(session: aiohttp.ClientSession, tokens: TidTokens) -> str:
    status, text = await _fetch(
        session,
        "POST",
        URL(LOGIN_HOST).with_path("/api/v8/member/loginTid"),
        data=json.dumps(build_login_body(tokens)),
        headers={
            "Content-Type": "application/json;charset=UTF-8",
            "Authorization": "",
            "X-SH-OS-TYPE": "AOS",
            "X-SH-APP-VERSION": APP_VERSION,
            "smartmode": "true",
        },
    )
    try:
        result = json.loads(text)
    except ValueError as err:
        raise NuguApiError(f"unexpected response (HTTP {status})") from err
    body = result.get("body") if isinstance(result, dict) else None
    token = body.get("userCertTknVal") if isinstance(body, dict) else None
    if not isinstance(result, dict) or result.get("resultCd") != "1" or not token:
        code = result.get("resultCd") if isinstance(result, dict) else status
        raise NuguAuthError(f"login rejected (resultCd {code})")
    return token


class NuguApi:
    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self.token = token

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        status, text = await _fetch(
            self._session,
            method,
            URL(API_HOST).with_path(path),
            headers={"Authorization": self.token, "Accept": "application/json"},
            **kwargs,
        )
        return decode_response(status, text)

    async def async_get_devices(self) -> list[NuguDevice]:
        result = await self._request("GET", "/v1/common/newMain")
        return [
            NuguDevice(dvc_id=device["dvcId"], rtn_dvc_id=device["rtnDvcId"])
            for device in result.get("userDeviceList") or []
            if device.get("dvcKindCd") == DEVICE_KIND_DEHUMIDIFIER
            and device.get("dvcId")
            and device.get("rtnDvcId")
        ]

    async def async_get_state(self, dvc_id: str) -> DehumidifierState:
        result = await self._request(
            "GET", "/v1/device/deviceDisplayInfo", params={"dvcId": dvc_id}
        )
        return DehumidifierState.from_api(result)

    async def async_control(self, rtn_dvc_id: str, command: str, value: str) -> None:
        await self._request(
            "POST",
            "/v1/device/controlDevice",
            json={"commandType": command, "requestValue": value, "rtnDvcId": rtn_dvc_id},
        )
