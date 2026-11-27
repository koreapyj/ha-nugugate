from __future__ import annotations

import asyncio
import base64
import binascii
from dataclasses import dataclass
import json
import secrets
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import aiohttp
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from yarl import URL

from .const import (
    AIRFLOW_CODES,
    API_HOST,
    APP_NAME,
    AUTH_HOST,
    BUCKET_OK,
    CLIENT_ID,
    DEVICE_KIND_DEHUMIDIFIER,
    LOGIN_HOST,
    MODES,
    REQUEST_TIMEOUT,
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


@dataclass(frozen=True)
class NuguDevice:
    dvc_id: str
    rtn_dvc_id: str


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
            target_humidity=_to_int(data.get("humidity_hope")),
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


def parse_redirect_url(url: str) -> tuple[str, str]:
    parts = urlsplit(url.strip())
    params = dict(parse_qsl(parts.query)) | dict(parse_qsl(parts.fragment))
    state = params.get("state")
    id_token = params.get("id_token")
    if not state or not id_token:
        raise ValueError("state or id_token missing")
    return state, id_token


def subject_from_id_token(id_token: str) -> str | None:
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, binascii.Error):
        return None
    if not isinstance(claims, dict) or not claims.get("sub"):
        return None
    return str(claims["sub"])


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


def _b64url_int(value: str) -> int:
    return int.from_bytes(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)), "big")


def _session_key(jwk: dict[str, str]) -> str:
    public_key = rsa.RSAPublicNumbers(_b64url_int(jwk["e"]), _b64url_int(jwk["n"])).public_key()
    token = _b64url(secrets.token_bytes(16)).encode()
    return _b64url(public_key.encrypt(token, padding.PKCS1v15()))


async def _fetch(
    session: aiohttp.ClientSession, method: str, url: URL, **kwargs: Any
) -> tuple[int, str]:
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            async with session.request(method, url, **kwargs) as resp:
                return resp.status, await resp.text()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise NuguConnectionError(str(err) or type(err).__name__) from err


async def _fetch_json(session: aiohttp.ClientSession, url: URL) -> dict[str, Any]:
    status, text = await _fetch(session, "GET", url)
    try:
        result = json.loads(text)
    except ValueError as err:
        raise NuguApiError(f"unexpected response (HTTP {status})") from err
    if not isinstance(result, dict):
        raise NuguApiError(f"unexpected response (HTTP {status})")
    return result


async def async_create_login_url(
    session: aiohttp.ClientSession, redirect_uri: str
) -> tuple[str, str]:
    auth_info = await _fetch_json(
        session,
        URL(API_HOST)
        .with_path("/v5/member/getAuthKey")
        .with_query(TAG="ReqBase", dvcOsNm="Android"),
    )
    try:
        common = {
            "app_name": APP_NAME,
            "client_id": CLIENT_ID,
            "client_secret": auth_info["clientSecret"],
            "imei": "null",
            "nonce": auth_info["nonceKey"],
            "state": auth_info["stateCd"],
        }
    except KeyError as err:
        raise NuguApiError(auth_info.get("resultMsg") or "getAuthKey failed") from err

    jwk = await _fetch_json(
        session,
        URL(AUTH_HOST)
        .with_path("/auth/api/v1/keys.do")
        .with_query(
            **common,
            client_type="ANDROID",
            device_id=secrets.token_hex(8),
            use_type="API",
        ),
    )
    try:
        session_key = _session_key(jwk)
        kid = jwk["kid"]
    except (KeyError, ValueError) as err:
        raise NuguApiError("keys.do failed") from err

    login_url = (
        URL(AUTH_HOST)
        .with_path("/auth/authorize.do")
        .with_query(
            **common,
            client_type="WEB",
            device_id=secrets.token_hex(8),
            kid=kid,
            redirect_uri=redirect_uri,
            response_type="id_token",
            scope="openid",
            session_key=session_key,
            service_type="10",
        )
    )
    return str(login_url), common["state"]


async def async_login_tid(session: aiohttp.ClientSession, state: str, id_token: str) -> str:
    result = await _fetch_json(
        session,
        URL(LOGIN_HOST)
        .with_path("/api/v7/member/loginTid")
        .with_query(
            app_name=APP_NAME,
            dvcOsNm="Android",
            loginType="10",
            stateCd=state,
            tIdTknVal=id_token,
        ),
    )
    token = (result.get("body") or {}).get("userCertTknVal")
    if result.get("resultCd") != "1" or not token:
        raise NuguAuthError(result.get("resultMsg") or "login failed")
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
