"""One tile, one row per registration, links to the existing device pages."""

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigSubentryFlow,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .controls import DOMAIN
from .face_timing import BATTERY, POWERED, REPEAT, RETURN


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


class WholeNumberSelector(NumberSelector):
    """The standard number box accepts fractional values even with step one."""

    def __call__(self, data):
        value = super().__call__(data)
        if isinstance(data, bool) or not value.is_integer():
            raise probatio.Invalid("Enter a whole number")
        return int(value)


class ReportingOptions(OptionsFlow):
    """Reading updates and recognition timing for this home."""

    async def async_step_init(self, user_input=None):
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**options, **user_input})

        fields = {
            probatio.Required(
                "every_report", default=options.get("every_report", False)
            ): bool,
        }
        for timing in (POWERED, BATTERY, REPEAT, RETURN):
            fields[probatio.Required(timing.key, default=timing.value(options))] = (
                WholeNumberSelector(
                    NumberSelectorConfig(
                        min=timing.minimum,
                        max=timing.maximum,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement=timing.unit,
                    )
                )
            )
        return self.async_show_form(step_id="init", data_schema=probatio.Schema(fields))
