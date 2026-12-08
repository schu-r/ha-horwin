"""Minimal async client for Horwin's cloud API.

Reimplements, in Python, the request flow used by the official Horwin
Android app so that a user's own vehicle data can be pulled into Home
Assistant. See const.py for provenance of the cryptographic constants.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import string
import time
import uuid
from typing import Any

import aiohttp
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from .const import (
    CONTROL_AES_IV,
    OAUTH_CLIENT_ID,
    OAUTH_CLIENT_SECRET,
    OAUTH_GRANT_TYPE_PASSWORD,
    OAUTH_GRANT_TYPE_REFRESH,
    REGION_HOSTS,
    SIGN_CREDENTIALS,
)

_LOGGER = logging.getLogger(__name__)

_JAVA_URLENCODE_SAFE = string.ascii_letters + string.digits + ".-*_"
_WHITESPACE_RE = re.compile(r"\s+")


class HorwinApiError(Exception):
    """Generic Horwin API error."""


class HorwinAuthError(HorwinApiError):
    """Raised when login/token refresh fails."""


class HorwinCaptchaRequiredError(HorwinApiError):
    """Raised when Horwin's backend demands a block-puzzle captcha solve.

    This happens for a login attempt from a device_uid the backend has not
    seen before (see DeviceUtils in the app: a real install generates this
    value once and reuses it forever, so it only ever solves this once).
    """


def _java_url_encode(value: str) -> str:
    """Mimic Java's URLEncoder.encode(value, "UTF-8")."""
    out: list[str] = []
    for char in value:
        if char == " ":
            out.append("+")
        elif char in _JAVA_URLENCODE_SAFE:
            out.append(char)
        else:
            for byte in char.encode("utf-8"):
                out.append(f"%{byte:02X}")
    return "".join(out)


def _strip_whitespace(value: str) -> str:
    return _WHITESPACE_RE.sub("", value)


class HorwinApiClient:
    """Talks to the Horwin customer gateway."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        region: str,
        device_uid: str | None = None,
        access_token: str | None = None,
        refresh_token: str | None = None,
        user_id: str | None = None,
        token_expires_at: float = 0.0,
    ) -> None:
        self._session = session
        self._region = region
        self._host = REGION_HOSTS[region]
        sign_creds = SIGN_CREDENTIALS[region]
        self._sign_ak = sign_creds["ak"]
        self._sign_secret = sign_creds["secret"]
        # A real app install generates this once and keeps it forever
        # (see DeviceUtils in the app). Reusing the same value across every
        # call is what lets Horwin's backend consider this device "known"
        # after the captcha has been solved for it once.
        self.device_uid = device_uid or str(uuid.uuid4())
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.user_id = user_id
        self.token_expires_at = token_expires_at
        self._public_key_pem: str | None = None

    @property
    def base_url(self) -> str:
        return f"https://{self._host}"

    # ---------------------------------------------------------------- auth

    async def async_login(
        self,
        username: str,
        password: str,
        captcha_token: str | None = None,
        captcha_point_json: str | None = None,
        captcha_secret_key: str | None = None,
    ) -> None:
        """Log in with an email/phone + password, storing the resulting tokens.

        If Horwin demands a captcha for this device_uid, raises
        HorwinCaptchaRequiredError; solve it with async_get_captcha() /
        async_check_captcha() and pass the resulting captcha_* values back in.
        """
        pem = await self._async_get_public_key()
        enc_username = _rsa_encrypt(pem, username)
        enc_password = _rsa_encrypt(pem, password)

        body = {
            "username": enc_username,
            "password": enc_password,
            "grant_type": OAUTH_GRANT_TYPE_PASSWORD,
            "device_uid": self.device_uid,
        }
        if captcha_token and captcha_point_json and captcha_secret_key:
            body["captchaVerification"] = _aes_ecb_encrypt_b64(
                f"{captcha_token}---{captcha_point_json}", captcha_secret_key
            )
        data = await self._async_request(
            "POST",
            "/app-user/exterior/user/login",
            json_body=body,
            use_oauth_basic=True,
            authenticated=False,
        )
        self._store_token(data)

    async def async_refresh_token(self) -> None:
        """Refresh the access token using the stored refresh token."""
        if not self.refresh_token:
            raise HorwinAuthError("No refresh token available")
        body = {
            "grant_type": OAUTH_GRANT_TYPE_REFRESH,
            "refresh_token": self.refresh_token,
            "device_uid": self.device_uid,
        }
        data = await self._async_request(
            "POST",
            "/app-user/exterior/user/login",
            json_body=body,
            use_oauth_basic=True,
            authenticated=False,
        )
        self._store_token(data)

    # ------------------------------------------------------------- captcha

    async def async_get_captcha(self) -> dict[str, Any]:
        """Fetch a new block-puzzle captcha challenge.

        Returns a dict with originalImageBase64 (background with a gap cut
        out of it), jigsawImageBase64 (the piece, flush at x=0), token and
        secretKey.
        """
        return await self._async_request(
            "POST",
            "/app-user/exterior/aj-captcha/get",
            json_body={"captchaType": "blockPuzzle"},
            authenticated=False,
        )

    async def async_check_captcha(
        self, token: str, point_json: str, secret_key: str
    ) -> None:
        """Submit the solved (x, y) position for a captcha token.

        Raises HorwinApiError if the position was wrong. On success, pass
        the same token/point_json/secret_key into async_login().
        """
        await self._async_request(
            "POST",
            "/app-user/exterior/aj-captcha/check",
            json_body={
                "captchaType": "blockPuzzle",
                "token": token,
                "pointJson": _aes_ecb_encrypt_b64(point_json, secret_key),
            },
            authenticated=False,
        )

    def _store_token(self, data: dict[str, Any]) -> None:
        self.access_token = data["accessToken"]
        self.refresh_token = data.get("refreshToken", self.refresh_token)
        self.user_id = data.get("userId", self.user_id)
        expires_in = float(data.get("expiresIn", 0))
        # refresh a bit early, matching OauthTokenUtils.h() (2/3 of the ttl)
        self.token_expires_at = time.time() + expires_in * (2 / 3)

    async def _async_ensure_token(self) -> None:
        if self.access_token and time.time() < self.token_expires_at:
            return
        await self.async_refresh_token()

    async def _async_get_public_key(self) -> str:
        if self._public_key_pem:
            return self._public_key_pem
        data = await self._async_request(
            "GET",
            "/app-user/exterior/user/getPubKey",
            authenticated=False,
        )
        key = data["publicKey"]
        self._public_key_pem = _ensure_pem(key)
        return self._public_key_pem

    # ------------------------------------------------------------ vehicles

    async def async_get_vehicles(self) -> list[dict[str, Any]]:
        return await self._async_request(
            "GET", "/app-vehicle/exterior/user/vehicles/getUserVehicles"
        )

    async def async_get_vehicle_status(self, vid: str) -> dict[str, Any]:
        return await self._async_request(
            "GET",
            "/app-vehicle/exterior/vehicleStatus/getVehicleStatus",
            params={"vid": vid},
        )

    async def async_get_vehicle_detail(self, vid: str) -> dict[str, Any]:
        return await self._async_request(
            "GET",
            "/app-vehicle/exterior/user/vehicles/getUserVehicleDetail",
            params={"vid": vid},
        )

    async def async_get_trip_today(self, vid: str) -> dict[str, Any]:
        return await self._async_request(
            "GET",
            "/app-vehicle/exterior/trip/today",
            params={"vid": vid},
        )

    # ------------------------------------------------------------- control

    async def async_control(
        self, vid: str, control_type: str, operation: dict[str, Any]
    ) -> None:
        """Send an encrypted control command (engine, horn, lights, seat lock...)."""
        if not self.user_id:
            raise HorwinAuthError("No user id available for control encryption")
        payload = {
            "identifier": {"vid": vid},
            "type": control_type,
            "operation": operation,
        }
        encrypted = _aes_encrypt_for_control(self.user_id, json.dumps(payload))
        await self._async_request(
            "POST",
            f"/app-vehicle/exterior/control/{control_type}",
            json_body={"data": encrypted},
        )

    # --------------------------------------------------------- low level

    async def _async_request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        use_oauth_basic: bool = False,
        authenticated: bool = True,
    ) -> Any:
        if authenticated:
            await self._async_ensure_token()

        headers = {"Accept-Encoding": "identity"}
        if use_oauth_basic:
            basic = base64.b64encode(
                f"{OAUTH_CLIENT_ID}:{OAUTH_CLIENT_SECRET}".encode()
            ).decode()
            headers["Authorization"] = f"Basic {basic}"
        elif authenticated and self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if authenticated and self.user_id:
            headers["userId"] = self.user_id

        query = dict(params or {})
        uuid_check = str(uuid.uuid4())
        query["uuid_check"] = uuid_check

        sign_params = dict(query)
        body_bytes: bytes | None = None
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            sign_params["json"] = _strip_whitespace(json.dumps(json_body))

        timestamp = str(int(time.time() * 1000))
        sign = self._sign(method, path, timestamp, sign_params)
        headers["ice-auth-appkey"] = self._sign_ak
        headers["ice-auth-timestamp"] = timestamp
        headers["ice-auth-sign"] = sign
        if json_body is not None:
            headers["Content-Type"] = "application/json; charset=UTF-8"

        url = f"{self.base_url}{path}"
        _LOGGER.debug("Horwin request %s %s params=%s", method, url, query)
        try:
            async with self._session.request(
                method,
                url,
                params=query,
                data=body_bytes,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                status = resp.status
                text = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.error("Horwin request to %s failed: %r", url, err)
            raise HorwinApiError(f"Could not reach {url}: {err}") from err

        try:
            envelope = json.loads(text) if text else {}
        except ValueError as err:
            _LOGGER.error(
                "Horwin %s returned non-JSON (HTTP %s): %s", path, status, text[:500]
            )
            raise HorwinApiError(f"Invalid JSON from {path}: {text[:200]}") from err

        code = envelope.get("code")
        if code not in (0, 200):
            msg = envelope.get("msg") or f"HTTP {status}"
            _LOGGER.error(
                "Horwin %s failed: HTTP %s code=%s msg=%s body=%s",
                path,
                status,
                code,
                msg,
                text[:500],
            )
            if code in (401, 100401):
                raise HorwinAuthError(msg)
            if code == 100704:
                raise HorwinCaptchaRequiredError(msg)
            raise HorwinApiError(f"{path} failed ({code}): {msg}")
        return envelope.get("data")

    def _sign(
        self, method: str, path: str, timestamp: str, params: dict[str, str]
    ) -> str:
        parts = [method.upper(), path, "ice-auth-appkey", ":", self._sign_ak]
        parts += ["ice-auth-timestamp", ":", timestamp]
        if params:
            for key in sorted(params.keys(), key=str.lower):
                parts.append(f"{key.lower()}={params[key]}")
        parts.append(self._sign_secret)
        raw = "".join(parts)
        encoded = _java_url_encode(raw)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest().lower()


def _ensure_pem(key: str) -> str:
    key = key.strip()
    if "BEGIN PUBLIC KEY" in key:
        return key
    body = "\n".join(key[i : i + 64] for i in range(0, len(key), 64))
    return f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----\n"


def _rsa_encrypt(pem: str, plaintext: str) -> str:
    public_key = load_pem_public_key(pem.encode("utf-8"))
    ciphertext = public_key.encrypt(plaintext.encode("utf-8"), asym_padding.PKCS1v15())
    return base64.b64encode(ciphertext).decode("ascii")


def _aes_encrypt_for_control(user_id: str, plaintext: str) -> str:
    key = hashlib.sha256(user_id.encode("utf-8")).digest()
    padder = PKCS7(128).padder()
    padded = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(CONTROL_AES_IV)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return ciphertext.hex().upper()


def _aes_ecb_encrypt_b64(plaintext: str, secret_key: str) -> str:
    """Mimic com.horwin.motor.captcha.utils.AESUtil.a (AES/ECB/PKCS7Padding).

    Used for the aj-captcha "blockPuzzle" challenge: the raw ASCII bytes of
    the per-challenge secretKey are used directly as the AES key (no hashing).
    """
    key = secret_key.encode("utf-8")
    padder = PKCS7(128).padder()
    padded = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(ciphertext).decode("ascii")
