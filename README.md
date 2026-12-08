# Horwin – Home Assistant Integration (unofficial)

This unofficial Home Assistant integration reads vehicle data for a
**Horwin SK1** (and likely other Horwin e-mopeds/motorcycles) from Horwin's
cloud API – the same API the official "Horwin" app uses.

It was built by analyzing the official Android app (v2.0.6) to make your own
vehicle data visible in your private Home Assistant instance. This is not an
official Horwin product and has no connection to Horwin.

> [!IMPORTANT]
> **This is a pure AI reverse-engineering project.** The entire code of this
> integration – including the analysis of the official app's network
> protocol (login encryption, request signing, control-command encryption) –
> was written by [Claude](https://claude.com) (Anthropic), based on a
> decompilation of the official Horwin app performed by the repo owner.
> There was no documentation from or involvement by Horwin. Accordingly:
> **no guarantee of correctness or functionality**, use at your own risk, and
> be cautious about handing credentials/vehicle control to a piece of
> software that Horwin has not reviewed.
>
> **Only works with direct access to Home Assistant, not behind a
> reverse proxy** (e.g. nginx) with a subpath. The one-time device captcha
> step during setup serves a small, self-contained HTML page via a
> root-relative path (`/api/horwin/...`) – under a proxy subpath (e.g.
> `https://domain.tld/homeassistant/...`) this path breaks. So access Home
> Assistant directly for the initial setup (e.g.
> `http://homeassistant.local:8123`); normal operation (sensors, control)
> afterwards works fine through a proxy too.

## Prerequisites

1. **The moped must already be bound to your account in the official Horwin
   app.** This requires the long VIN printed under the seat. This binding
   has to happen once in the app; the Home Assistant integration itself does
   **not** need the VIN – after login it simply fetches every vehicle bound
   to your account.
2. A Horwin app account (email/phone number + password).
3. Home Assistant 2024.4 or newer.

## Installation via HACS

1. Open HACS → "Integrations" → menu (⋮) → "Custom repositories".
2. Add `https://github.com/schu-r/ha-horwin`, category "Integration".
3. Install "Horwin" and restart Home Assistant.

### Manual installation (simplest alternative, no GitHub needed)

Copy the `custom_components/horwin` folder directly into the
`custom_components` directory of your Home Assistant configuration and
restart Home Assistant. This works exactly as well as installing via HACS,
just without automatic update notifications.

## Setup

Settings → Devices & services → Add integration → search for "Horwin".
Enter your credentials (email/phone + password) and pick the region
(default: EU). Every vehicle bound to your account is then added
automatically as a device.

## Logo

The Horwin app icon lives under `custom_components/horwin/brand/` and is
shown automatically as the integration's icon (e.g. under Settings → Devices
& services) starting with Home Assistant 2026.3 – without needing an entry
in the central `home-assistant/brands` repo. On older HA versions the
generic placeholder icon is shown instead, which is harmless. `icon.png` /
`logo.png` in the repo root are additionally used for the HACS store
listing.

## What gets created?

Per vehicle:

| Entity | Type | Description |
|---|---|---|
| Battery | Sensor | State of charge in % |
| Range | Sensor | Estimated remaining range in km |
| Charging | Binary sensor | Whether the vehicle is currently charging |
| Power on | Binary sensor | Main power status |
| Location | device_tracker | Last known GPS position |
| Power / Lock | Switch | Main power/lock toggle |
| Seat lock | Switch | Lock/unlock the seat box |
| Horn | Button | Honks once |
| Flash lights | Button | Flashes the lights |
| Distance today / Drive status / Seat status | Sensor (disabled) | Extra diagnostic data, disabled by default |

Data is polled every 2 minutes (`cloud_polling`).

## How does this work technically?

The app talks exclusively to Horwin's cloud gateway
(`fdt-gateway-customer-eu.horwincloud.com`), not directly to the vehicle over
Bluetooth. Every request is signed with an HMAC-like SHA-256 scheme, login
uses an RSA-encrypted password, and control commands (horn, lock, …) are
additionally AES-encrypted before being sent to the API. This integration
replicates that exact scheme, the same way a number of well-known unofficial
vehicle integrations (e.g. for other EV/scooter brands) do in the Home
Assistant community.

## Known limitations

- **Unofficial:** if Horwin changes their API, this integration can stop
  working without warning.
- **Captcha protection on login (one-time per device):** the first time an
  unknown `device_uid` logs in, Horwin's backend demands a puzzle captcha
  ("graphical captcha"). The integration generates a fixed `device_uid` on
  setup and stores it permanently in the config entry, so this step is
  really only needed once. The dialog links to a "puzzle solver" with an
  actual slider for this – see the proxy note above for why this link must
  be opened directly (not through a reverse proxy).
- The encryption/signing logic was tested in isolation (unit checks); the
  field mapping for battery/range/location was cross-checked against real
  live data and corrected. If you spot further discrepancies with the app,
  please check the log output (Settings → System → Logs).

## Disclaimer

This integration is a private, unofficial project. Use at your own risk, and
only for vehicles/accounts that belong to you.
