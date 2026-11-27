from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "nugugate"
LOGGER = logging.getLogger(__package__)

CONF_STATE = "state"
CONF_ID_TOKEN = "id_token"
CONF_USER_TOKEN = "user_cert_token"

API_HOST = "https://mobile.sktsmarthome.com:9002"
LOGIN_HOST = "https://vmobile.sktsmarthome.com"
AUTH_HOST = "https://auth.skt-id.co.kr"

APP_NAME = "com.skt.sh"
CLIENT_ID = "6931b1a6-16af-4325-b89b-67cbb7dd6703"

CALLBACK_PATH = "/api/nugugate/callback"
# Nothing answers on this host: the browser lands on an error page and the user
# copies the address. The SKT ID WAF rejects localhost and private IPs here.
PASTE_REDIRECT_URI = "http://nugugate.invalid/login_success"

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
