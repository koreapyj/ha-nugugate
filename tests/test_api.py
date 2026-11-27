import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from custom_components.nugugate.api import (
    DehumidifierState,
    NuguApiError,
    NuguAuthError,
    TidLoginError,
    TidTokens,
    build_login_body,
    claims_from_id_token,
    create_login,
    decode_response,
    mode_from_code,
    mode_to_code,
    parse_login_result,
)
from custom_components.nugugate.const import APP_SIGNATURE_HASH, MODES, TID_REDIRECT_URI


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@pytest.mark.parametrize(
    "text",
    [
        f"{TID_REDIRECT_URI}?code=abc-123&state=1",
        f"  {TID_REDIRECT_URI}?state=1&code=abc-123\n",
        f"Failed to launch '{TID_REDIRECT_URI}?code=abc-123&state=1' because the scheme does "
        "not have a registered handler.",
        "abc-123",
    ],
)
def test_parse_login_result(text):
    assert parse_login_result(text) == "abc-123"


def test_parse_login_result_decodes():
    assert parse_login_result(f"{TID_REDIRECT_URI}?code=a%2Fb%3D") == "a/b="


@pytest.mark.parametrize("text", ["", "not a code", f"{TID_REDIRECT_URI}?state=1"])
def test_parse_login_result_rejects(text):
    with pytest.raises(ValueError) as err:
        parse_login_result(text)
    assert not isinstance(err.value, TidLoginError)


def test_parse_login_result_reports_tid_error():
    url = f"{TID_REDIRECT_URI}?error=invalid_request&detail_code=4008&error_description=a%20b"
    with pytest.raises(TidLoginError, match="a b"):
        parse_login_result(url)
    with pytest.raises(TidLoginError, match="denied"):
        parse_login_result(f"{TID_REDIRECT_URI}?error=denied")


def test_create_login():
    login = create_login()
    url = urlsplit(login.url)
    query = {key: value[0] for key, value in parse_qs(url.query).items()}
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://tapi.t-id.co.kr/oidc/v20/authorize"
    assert query["response_type"] == "code"
    assert query["client_id"] == "ccae4af0-e47b-4dfd-a01d-74f8db7f3ce8"
    assert query["redirect_uri"] == TID_REDIRECT_URI
    assert query["code_challenge_method"] == "S256"
    assert query["code_challenge"] == _b64url(hashlib.sha256(login.code_verifier.encode()).digest())
    device_info = json.loads(query["device_info"])
    assert device_info["device_id"] == login.device_id
    assert device_info["package_name"] == "com.skt.sh"
    assert device_info["app_key_hash"] == _b64url(
        hashlib.sha256((APP_SIGNATURE_HASH + query["nonce"]).encode()).digest()
    )
    assert create_login().code_verifier != login.code_verifier


def test_claims_from_id_token():
    token = f"h.{_b64url(json.dumps({'sub': 'S'}).encode())}.s"
    assert claims_from_id_token(token) == {"sub": "S"}
    assert claims_from_id_token("garbage") == {}
    assert claims_from_id_token("a.!!!.c") == {}
    assert claims_from_id_token(None) == {}


def test_build_login_body():
    body = build_login_body(
        TidTokens(
            access_token="AT",
            refresh_token="RT",
            claims={
                "sub": "S",
                "login_id": "user",
                "email": "a@b.c",
                "email_verified": True,
                "phone_number_verified": "false",
                "iss": "ignored",
            },
        )
    )
    assert body == {
        "accessToken": "AT",
        "dvcOsNm": "Android",
        "dvcTknVal": "",
        "email": "a@b.c",
        "email_verified": True,
        "loginType": "10",
        "login_id": "user",
        "phone_number": None,
        "phone_number_id": None,
        "phone_number_id_verified": False,
        "phone_number_verified": False,
        "pushTknVal": "",
        "sub": "S",
        "subs_id": "null",
    }


@pytest.mark.parametrize(
    ("access_token", "claims"),
    [
        ("", {"sub": "S", "login_id": "user"}),
        ("AT", {"login_id": "user"}),
        ("AT", {"sub": "S"}),
        ("AT", {}),
    ],
)
def test_build_login_body_requires_account(access_token, claims):
    with pytest.raises(NuguAuthError):
        build_login_body(TidTokens(access_token=access_token, refresh_token=None, claims=claims))


def test_mode_codes_round_trip():
    for mode in MODES:
        assert mode_from_code(mode_to_code(mode)) == mode
    assert mode_to_code("auto") == "01"
    assert mode_to_code("boost") == "06"
    assert mode_from_code("3") == "clothes_dry"
    assert mode_from_code("00") is None
    assert mode_from_code("07") is None
    assert mode_from_code(None) is None


def test_state_from_api():
    state = DehumidifierState.from_api(
        {
            "dvcNm": "거실 제습기",
            "connStatYn": "Y",
            "power": "ON",
            "humidity": "52.0",
            "humidity_hope": "45",
            "mode": "05",
            "airflow": "01",
            "child_lock": "off",
            "full_water_bucket": "02",
        }
    )
    assert state.online is True
    assert state.is_on is True
    assert state.humidity == 52
    assert state.target_humidity == 45
    assert state.mode == "sleep"
    assert state.airflow == "medium"
    assert state.child_lock is False
    assert state.bucket_full is True


@pytest.mark.parametrize(
    ("code", "expected"), [("02", "low"), ("01", "medium"), ("03", "high"), ("09", None)]
)
def test_airflow_codes(code, expected):
    assert DehumidifierState.from_api({"airflow": code}).airflow == expected


def test_state_from_api_tolerates_missing_fields():
    state = DehumidifierState.from_api({"connStatYn": "N", "full_water_bucket": "01"})
    assert state.online is False
    assert state.is_on is None
    assert state.humidity is None
    assert state.mode is None
    assert state.airflow is None
    assert state.bucket_full is False
    assert DehumidifierState.from_api({}).bucket_full is None
    assert DehumidifierState.from_api({"humidity_hope": "0"}).target_humidity is None


def test_decode_response():
    assert decode_response(200, '{"resultCd": "1", "x": 2}') == {"resultCd": "1", "x": 2}
    with pytest.raises(NuguApiError, match="실패"):
        decode_response(200, '{"resultCd": "500", "resultMsg": "실패"}')
    with pytest.raises(NuguApiError):
        decode_response(502, "<html>bad gateway</html>")
    with pytest.raises(NuguApiError):
        decode_response(200, "[]")


def test_decode_response_auth_errors():
    with pytest.raises(NuguAuthError):
        decode_response(401, '{"resultCd": "401"}')
    with pytest.raises(NuguAuthError):
        decode_response(500, "<html>error</html>")
