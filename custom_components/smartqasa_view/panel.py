"""Local administrator panels. The public modules contain no user data."""

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.setup import async_when_setup

PANEL = "smartqasa-view-apps"
MODULE = "/smartqasa_view/apps-0.13.0.js"
AUTO_PANEL = "smartqasa-view"
AUTO_MODULE = "/smartqasa_view/auto-0.13.0.js"


async def setup_resources(hass):
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(MODULE, str(Path(__file__).with_name("apps.js")), False),
            StaticPathConfig(AUTO_MODULE, str(Path(__file__).with_name("auto.js")), False),
        ]
    )


async def setup_panel(hass, entry):
    fleet = entry.runtime_data

    async def register(hass, _domain):
        from homeassistant.components import frontend, panel_custom

        for path, element, title, icon, module in (
            (PANEL, PANEL, "View apps", "mdi:apps", MODULE),
            (AUTO_PANEL, "smartqasa-view-auto", "SmartQasa View", "mdi:cellphone", AUTO_MODULE),
        ):
            if fleet._stopped or frontend.async_panel_exists(hass, path):
                continue
            await panel_custom.async_register_panel(
                hass,
                frontend_url_path=path,
                webcomponent_name=element,
                sidebar_title=title,
                sidebar_icon=icon,
                module_url=module,
                require_admin=True,
            )
            entry.async_on_unload(lambda name=path: frontend.async_remove_panel(hass, name))

    if "frontend" in hass.config.components:
        await register(hass, "frontend")
    else:
        async_when_setup(hass, "frontend", register)
