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

## Logging in

You log in with T ID. The password is never entered into Home Assistant and is not stored. There are two ways to hand the login result back.

### Log in and return automatically

A T ID login window opens, and you are sent back to Home Assistant when the login finishes.

This option is not offered when you are using Home Assistant through a private IP address such as `http://192.168.0.10:8123`, or through `localhost`. The SKT login server blocks requests that would return to such an address. Open Home Assistant through `homeassistant.local` or an external domain to use it.

### Log in and paste the address manually

1. Open the **T ID login page** link shown on screen and log in.
2. The browser then lands on `nugugate.invalid`, a page that cannot be loaded. This is expected.
3. Copy the whole address from the address bar of that page, including everything after `#`, and paste it into the field.

When the login expires, the integration tries to renew it with the stored login result. If that fails, Home Assistant asks you to log in again.

## Troubleshooting

If a device is missing or shows wrong values, go to **Settings → Devices & services → SKT NUGU Smart Home → Download diagnostics** and attach the file to an issue. Tokens and device identifiers are redacted.
