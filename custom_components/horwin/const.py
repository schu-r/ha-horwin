"""Constants for the Horwin integration.

The values below were recovered by reverse-engineering the official Horwin
app (v2.0.6) for the purpose of building a personal Home Assistant
integration for devices the user owns. They mirror constants embedded in
the app itself (some inside its native library) and are required to talk
to Horwin's own cloud API the same way the app does.
"""

from __future__ import annotations

DOMAIN = "horwin"

CONF_REGION = "region"
CONF_VID = "vid"
CONF_DEVICE_UID = "device_uid"

REGION_EU = "eu"
REGION_CN = "cn"
DEFAULT_REGION = REGION_EU

# host / scheme per region, as found in com.horwin.motor.base.authority.AuthorityEnum
REGION_HOSTS = {
    REGION_EU: "fdt-gateway-customer-eu.horwincloud.com",
    REGION_CN: "fdt-gateway-customer-cn.horwincloud.com",
}

# "ice-auth-*" request signing credentials (per region), found in
# com.horwin.motor.base.kernel.interceptor.SignatureInterceptor /
# libcom-base.so (Java_..._SignatureInterceptor_geProductSignAk / SecretKey)
SIGN_CREDENTIALS = {
    REGION_EU: {
        "ak": "2991705264",
        "secret": "af6674df6abe51477231aebe9c99b34f",
    },
    REGION_CN: {
        "ak": "8406821922",
        "secret": "4b34f3e3eea02d0b8e4001f3dd7e0a1f",
    },
}

# OAuth2 client credentials (shared across regions), found in
# com.horwin.motor.base.kernel.interceptor.OauthInterceptor / libcom-base.so
OAUTH_CLIENT_ID = "3508694845"
OAUTH_CLIENT_SECRET = "22a77a3e558a48a899a7a989038b1e19"

# Fixed AES IV used to encrypt vehicle control commands, found in
# com.horwin.motor.motorcycle.util.ControlUtils
CONTROL_AES_IV = bytes([10, 11, 12, 13, 14, 15, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9])

OAUTH_GRANT_TYPE_PASSWORD = "urn:ietf:params:oauth:grant-type:password"
OAUTH_GRANT_TYPE_REFRESH = "refresh_token"

# Vehicle control command "type" values and their "operation" payloads, found
# in com.horwin.motor.motorcycle.layout.MotoControlHeadLayout and friends.
CONTROL_TYPE_ENGINE = "engine"  # operation: {"on": bool} - main power/lock toggle
CONTROL_TYPE_FIND_CAR = "findCar"  # operation: {"opt": "HORN" | "LIGHT"}
CONTROL_TYPE_SEAT_LOCK = "setSeatLock"  # operation: {"on": bool}

DEFAULT_SCAN_INTERVAL_SECONDS = 120
