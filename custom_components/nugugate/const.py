from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "nugugate"
LOGGER = logging.getLogger(__package__)

CONF_USER_TOKEN = "user_cert_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_CODE_VERIFIER = "code_verifier"
CONF_DEVICE_ID = "device_id"

API_HOST = "https://mobile.sktsmarthome.com:9002"
LOGIN_HOST = "https://vmobile.sktsmarthome.com"

APP_NAME = "com.skt.sh"
APP_VERSION = "5.9.7"
# Base64 SHA-256 of the app's signing certificate. T ID only serves the login
# page to requests carrying a hash derived from it.
APP_SIGNATURE_HASH = "rSe2ihkc4tkSBLrbQ4VQ9GIAVMFev6E8ELSSzZmP3EA="

TID_HOST = "https://tapi.t-id.co.kr"
TID_CLIENT_ID = "ccae4af0-e47b-4dfd-a01d-74f8db7f3ce8"
TID_REDIRECT_URI = f"tid{TID_CLIENT_ID}.{APP_NAME}://tidauth/callback"
TID_SDK_VERSION = "2.6.0"

UPDATE_INTERVAL = timedelta(seconds=10)
REQUEST_TIMEOUT = 15

DEVICE_KIND_DEHUMIDIFIER = "005"

CMD_POWER = "D03"
CMD_CHILD_LOCK = "D04"
CMD_MODE = "D05"
CMD_TARGET_HUMIDITY = "D17"
CMD_AIRFLOW = "D19"

MODES = ["auto", "normal", "clothes_dry", "shoes_dry", "sleep", "boost"]

# The device numbers medium below low.
AIRFLOW_CODES = {"low": "02", "medium": "01", "high": "03"}

MIN_HUMIDITY = 35
MAX_HUMIDITY = 70

BUCKET_OK = "01"
