"""One tile, one row per registration, links to the existing device pages."""

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigSubentryFlow,
    OptionsFlow,
)
from homeassistant.core import callback

from .controls import DOMAIN


class ViewConfigFlow(ConfigFlow, domain=DOMAIN):
    """Setup requires no credentials or device pairing."""

    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ReportingOptions()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {"registration": RegistrationFlow}

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=probatio.Schema({}))
        return self.async_create_entry(title="Phones and tablets", data={})


class RegistrationFlow(ConfigSubentryFlow):
    """Registration and permissions are managed in View on the device."""

    async def async_step_user(self, user_input=None):
        return self.async_abort(reason="enroll")


class ReportingOptions(OptionsFlow):
    """Preserve per-report attribute updates for existing automations on request."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, **user_input})
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        "every_report", default=self.config_entry.options.get("every_report", False)
                    ): bool,
                }
            ),
        )
