# SKT NUGU Smart Home for Home Assistant

A custom integration that connects devices registered to an SKT Smart Home (NUGU Smart Home) account to Home Assistant. It polls the SKT cloud API every 10 seconds; no MQTT broker or separate bridge is needed.

This is not an official SKT integration. It uses a private API, so it may stop working without notice when SKT changes something.

## Supported devices

Only dehumidifiers are supported for now. Each device gets these entities:

| Entity | What it does |
|---|---|
| Dehumidifier | Power, target humidity (35–70%), mode (auto, normal, clothes drying, shoe drying, sleep, boost), current humidity |
| Airflow | Selects low, medium or high |
| Child lock | Switch for the control panel lock |
| Humidity | Current humidity sensor |
| Water bucket | Reports a problem when the bucket is full |

## Installation

1. In HACS, open the menu at the top right, choose **Custom repositories**, and add this repository as an **Integration**.
2. Install **SKT NUGU Smart Home** from HACS and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and pick **SKT NUGU Smart Home**.

To install without HACS, copy the `custom_components/nugugate` folder into `custom_components` in your Home Assistant configuration folder.

Only one account can be configured.

## Signing in

There are two ways to sign in.

### Log in with T ID

1. In Chrome or Edge, press F12 first. Then open the **T ID login page** link shown on screen and log in. The password is never entered into Home Assistant and is not stored.
2. The browser then tries to open the SKT Smart Home app, so nothing appears to happen.
3. Copy the address it tried to open. It starts with `tid` and contains `code=`.
   - Chrome and Edge show it in an error message in the Console tab.
   - Firefox shows it in the address bar.
4. Paste it into the field.

The integration keeps a T ID refresh token and uses it to sign in again when SKT stops accepting the current session. If that fails too, Home Assistant asks you to sign in again.

### Enter an access token

Paste the `userCertTknVal` value of your SKT Smart Home account. This is the token the SKT Smart Home app sends in the `Authorization` header of its API requests.

A token entered this way cannot be renewed automatically. When SKT stops accepting it, Home Assistant asks you to sign in again.

## Troubleshooting

If a device is missing or shows wrong values, go to **Settings → Devices & services → SKT NUGU Smart Home → Download diagnostics** and attach the file to an issue. Tokens and device identifiers are redacted.
