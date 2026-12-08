"""Config flow for the Horwin integration."""

from __future__ import annotations

import base64
import logging
import uuid
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from .api import (
    HorwinApiClient,
    HorwinApiError,
    HorwinAuthError,
    HorwinCaptchaRequiredError,
)
from .const import CONF_DEVICE_UID, CONF_REGION, DEFAULT_REGION, DOMAIN, REGION_CN, REGION_EU
from .http import (
    async_register_captcha_view,
    discard_captcha_images,
    store_captcha_images,
)

_LOGGER = logging.getLogger(__name__)

REGION_OPTIONS = [REGION_EU, REGION_CN]

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Required(CONF_REGION, default=DEFAULT_REGION): SelectSelector(
            SelectSelectorConfig(options=REGION_OPTIONS)
        ),
    }
)

STEP_CAPTCHA_SCHEMA = vol.Schema({vol.Required("gap_x"): vol.Coerce(float)})


class HorwinConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Horwin."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry = None
        # Generated once per flow and kept for the lifetime of the account,
        # so a captcha solved for it stays valid (see HorwinCaptchaRequiredError).
        self._device_uid: str | None = None
        self._pending: dict[str, Any] = {}
        self._captcha: dict[str, Any] = {}
        self._is_reauth = False

    def _new_client(self, region: str) -> HorwinApiClient:
        if self._device_uid is None:
            self._device_uid = str(uuid.uuid4())
        return HorwinApiClient(
            async_get_clientsession(self.hass),
            region=region,
            device_uid=self._device_uid,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = self._new_client(user_input[CONF_REGION])
            try:
                await client.async_login(
                    user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
                )
            except HorwinCaptchaRequiredError:
                _LOGGER.info(
                    "Horwin requires a one-time captcha solve for this new device"
                )
                self._pending = {**user_input}
                return await self._async_start_captcha()
            except HorwinAuthError as err:
                _LOGGER.warning("Horwin login rejected: %s", err)
                errors["base"] = "invalid_auth"
            except HorwinApiError as err:
                _LOGGER.error("Horwin login failed: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Horwin login")
                errors["base"] = "cannot_connect"
            else:
                return await self._async_finish(client, user_input)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def _async_start_captcha(self) -> ConfigFlowResult:
        """Fetch a fresh block-puzzle captcha and show it to the user."""
        client = self._new_client(self._pending[CONF_REGION])
        captcha = await client.async_get_captcha()
        self._captcha = captcha
        self._cache_captcha_images()
        return self._show_captcha_form()

    def _cache_captcha_images(self) -> None:
        """Decode the captcha images and make them reachable at a short URL.

        Embedding ~150kB of base64 PNG data directly in the form's
        description text makes the dialog render blank in the frontend, so
        instead the raw bytes are cached and served through HorwinCaptchaImageView.
        """
        async_register_captcha_view(self.hass)
        store_captcha_images(
            self.hass,
            self.flow_id,
            base64.b64decode(self._captcha["originalImageBase64"]),
            base64.b64decode(self._captcha["jigsawImageBase64"]),
        )

    def _show_captcha_form(self, errors: dict[str, str] | None = None) -> ConfigFlowResult:
        solver_url = f"/api/horwin/captcha/{self.flow_id}/solve"
        return self.async_show_form(
            step_id="captcha",
            data_schema=STEP_CAPTCHA_SCHEMA,
            errors=errors or {},
            description_placeholders={"solver_url": solver_url},
        )

    async def async_step_captcha(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._show_captcha_form()

        client = self._new_client(self._pending[CONF_REGION])
        token = self._captcha["token"]
        secret_key = self._captcha["secretKey"]
        point_json = f'{{"x":{user_input["gap_x"]},"y":5.0}}'

        try:
            await client.async_check_captcha(token, point_json, secret_key)
            await client.async_login(
                self._pending[CONF_USERNAME],
                self._pending[CONF_PASSWORD],
                captcha_token=token,
                captcha_point_json=point_json,
                captcha_secret_key=secret_key,
            )
        except HorwinAuthError as err:
            _LOGGER.warning("Horwin login rejected after captcha: %s", err)
            if self._is_reauth:
                return self.async_show_form(
                    step_id="reauth_confirm",
                    data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
                    errors={"base": "invalid_auth"},
                )
            return self.async_show_form(
                step_id="user",
                data_schema=STEP_USER_SCHEMA,
                errors={"base": "invalid_auth"},
            )
        except HorwinApiError as err:
            _LOGGER.warning("Horwin captcha solve failed, fetching a new one: %s", err)
            # the puzzle position was wrong, or the token expired - get a new one
            fresh_client = self._new_client(self._pending[CONF_REGION])
            self._captcha = await fresh_client.async_get_captcha()
            self._cache_captcha_images()
            return self._show_captcha_form(errors={"base": "captcha_incorrect"})
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error solving Horwin captcha")
            return self._show_captcha_form(errors={"base": "cannot_connect"})
        else:
            if self._is_reauth:
                await self._async_update_reauth_entry(
                    client, self._pending[CONF_PASSWORD]
                )
                return self.async_abort(reason="reauth_successful")
            return await self._async_finish(client, self._pending)

    async def _async_finish(
        self, client: HorwinApiClient, user_input: dict[str, Any]
    ) -> ConfigFlowResult:
        discard_captcha_images(self.hass, self.flow_id)
        unique_id = f"{user_input[CONF_REGION]}:{client.user_id}"
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=user_input[CONF_USERNAME],
            data={
                **user_input,
                CONF_DEVICE_UID: client.device_uid,
                "access_token": client.access_token,
                "refresh_token": client.refresh_token,
                "user_id": client.user_id,
            },
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when stored tokens stop working."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        self._is_reauth = True
        # keep using the device_uid this account was already trusted under
        self._device_uid = self._reauth_entry.data.get(CONF_DEVICE_UID)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and self._reauth_entry is not None:
            region = self._reauth_entry.data[CONF_REGION]
            client = self._new_client(region)
            try:
                await client.async_login(
                    self._reauth_entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
                )
            except HorwinCaptchaRequiredError:
                self._pending = {
                    **self._reauth_entry.data,
                    CONF_PASSWORD: user_input[CONF_PASSWORD],
                }
                return await self._async_start_captcha()
            except HorwinAuthError as err:
                _LOGGER.warning("Horwin re-auth rejected: %s", err)
                errors["base"] = "invalid_auth"
            except HorwinApiError as err:
                _LOGGER.error("Horwin re-auth failed: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Horwin re-auth")
                errors["base"] = "cannot_connect"
            else:
                await self._async_update_reauth_entry(client, user_input[CONF_PASSWORD])
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )

    async def _async_update_reauth_entry(
        self, client: HorwinApiClient, password: str
    ) -> None:
        discard_captcha_images(self.hass, self.flow_id)
        assert self._reauth_entry is not None
        self.hass.config_entries.async_update_entry(
            self._reauth_entry,
            data={
                **self._reauth_entry.data,
                CONF_PASSWORD: password,
                CONF_DEVICE_UID: client.device_uid,
                "access_token": client.access_token,
                "refresh_token": client.refresh_token,
                "user_id": client.user_id,
            },
        )
        await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
