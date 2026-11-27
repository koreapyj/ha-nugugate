import base64
import json

import pytest

from custom_components.nugugate.api import (
    DehumidifierState,
    NuguApiError,
    NuguAuthError,
    decode_response,
    mode_from_code,
    mode_to_code,
    parse_redirect_url,
    subject_from_id_token,
)
from custom_components.nugugate.const import MODES


def _jwt(claims: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


@pytest.mark.parametrize(
    "url",
    [
        "http://nugugate.invalid/login_success#state=S1&id_token=T1",
        "http://nugugate.invalid/login_success?state=S1&id_token=T1",
        "  http://nugugate.invalid/login_success?state=S1#id_token=T1&token_type=bearer\n",
    ],
)
def test_parse_redirect_url(url):
    assert parse_redirect_url(url) == ("S1", "T1")


@pytest.mark.parametrize(
    "url",
    ["", "not a url", "http://nugugate.invalid/login_success#state=S1", "http://x/#error=denied"],
)
def test_parse_redirect_url_rejects_incomplete(url):
    with pytest.raises(ValueError):
        parse_redirect_url(url)


def test_subject_from_id_token():
    assert subject_from_id_token(_jwt({"sub": "user-1"})) == "user-1"
    assert subject_from_id_token(_jwt({"aud": "x"})) is None
    assert subject_from_id_token("garbage") is None
    assert subject_from_id_token("a.!!!.c") is None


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
