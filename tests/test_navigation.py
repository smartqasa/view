"""View links must never migrate a device or change access to it."""

import asyncio
import json
import os
import re
import time
from pathlib import Path

import pytest
from conftest import DOMAIN, settle
from homeassistant.components.onboarding import (
    STEPS,
    STORAGE_KEY,
    STORAGE_VERSION,
    OnboardingStorage,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

pytestmark = pytest.mark.asyncio


async def test_device_links_in_browser(lab, unused_tcp_port):
    """Click native device rows in the actual HA frontend, with no external requests."""
    playwright = pytest.importorskip("playwright.async_api")
    async with playwright.async_playwright() as play:
        executable = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(executable).is_file():
            pytest.skip("Install Playwright Chromium or set VIEW_TEST_CHROMIUM")
        await OnboardingStorage(lab.hass, STORAGE_VERSION, STORAGE_KEY, private=True).async_save(
            {"done": STEPS}
        )
        for component in ("labs", "logger", "brands", "frontend"):
            assert await async_setup_component(lab.hass, component, {})
        await lab.setup()
        tablet = await lab.register("tablet", name="Kitchen Tablet", version="0.1.0-beta.9")
        phone = await lab.register(
            "phone", name="Office Phone", model="Pixel 10", version="0.1.0-internal.3"
        )
        await tablet.subscribe(permissions={"finder": True, "reboot": True})
        await phone.subscribe(permissions={"finder": True, "reboot": False})
        readings = {
            "display_mode": "Kiosk",
            "view_installed": "0.1.0-beta.10",
            "view_latest": "0.1.0-beta.11",
            "brightness": 50,
            "volume_media": 30,
            "view_remote_kiosk_protection": True,
            "view_device_owner": True,
            "view_remote_maintenance": True,
            "dashboard_capture": True,
            "view_remote_updates": False,
        }
        await tablet.report(**readings, kiosk_protection=False, kiosk_mode=False)
        assert "mobile_app" not in lab.hass.config.components
        base = f"http://127.0.0.1:{unused_tcp_port}"
        tokens = {
            "hassUrl": base,
            "clientId": base + "/",
            "access_token": lab.token,
            "expires": (time.time() + 1800) * 1000,
            "expires_in": 1800,
            "refresh_token": "",
            "token_type": "Bearer",
        }
        browser = await play.chromium.launch(executable_path=executable)
        try:
            page = await browser.new_page(has_touch=True)
            page.set_default_timeout(8000)
            await page.route(
                "**/*",
                lambda route: (
                    route.continue_() if route.request.url.startswith(base + "/") else route.abort()
                ),
            )
            await page.add_init_script(
                f"localStorage.setItem('hassTokens', JSON.stringify({json.dumps(tokens)}))"
            )
            entry = base + "/config/integrations/integration/" + DOMAIN
            rows = page.locator("ha-config-sub-entry-row")

            async def check(client, mode="click", *, exercise_switch=False):
                label = re.compile(client.device.model + " .*entities")
                button = page.get_by_role("button", name=label)
                if mode == "tap":
                    await button.tap()
                elif mode == "keyboard":
                    await button.press("Enter")
                else:
                    await button.click()
                await page.wait_for_url(base + "/config/devices/device/" + client.device.id)
                await page.get_by_text("Device info", exact=True).first.wait_for()
                card = page.locator("ha-device-info-card")

                async def firmware(version):
                    await card.get_by_text(
                        f"Firmware: Android 17 · View {version}", exact=True
                    ).wait_for()

                # The sidebar also contains this label and may be hidden on mobile.
                await card.get_by_text("SmartQasa View", exact=True).first.wait_for()
                await page.get_by_text("Mobile App", exact=True).first.wait_for(state="detached")
                control = page.get_by_role("switch", name=re.compile("Kiosk Mode"))
                if exercise_switch:
                    # Keep this device page open while a version arrives over v1.
                    await firmware("0.1.0-beta.10")
                    readings["view_installed"] = "0.1.0-beta.11"
                    await tablet.report(**readings, kiosk_protection=False, kiosk_mode=False)
                    await firmware("0.1.0-beta.11")
                    await playwright.expect(control).not_to_be_checked()
                    await page.get_by_text("Screen capture", exact=True).first.wait_for()
                    for other in (tablet, phone):
                        with pytest.raises(TimeoutError):
                            await asyncio.wait_for(other.ws.receive_json(), 0.08)
                    # Click real native Press controls against the simulator only.
                    for label, command in (
                        ("Maintenance · Restart View", "restart"),
                        ("Maintenance · Clear cache and reload", "clear_cache"),
                        ("Maintenance · Reboot Android", "reboot"),
                        ("Finder · Ring at maximum volume", "find_phone"),
                        ("Finder · Stop ringing", "stop_ring"),
                    ):
                        item = page.get_by_role("listitem").filter(has_text=label)
                        await item.get_by_role("button", name="Press", exact=True).click()
                        event = await tablet.receipt()
                        if command in ("find_phone", "stop_ring"):
                            assert event == {"message": "view_" + command}
                        else:
                            assert event["data"]["command"] == command
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(phone.ws.receive_json(), 0.08)
                    for enable in (True, False):
                        # The native switch draws its visible thumb over the input.
                        await control.scroll_into_view_if_needed()
                        box = await control.bounding_box()
                        await page.mouse.click(
                            box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                        )
                        echo = await tablet.receive_protection(enable)
                        assert (await tablet.send("confirm", **echo))["success"]
                        assert tablet.state("kiosk_protection").state == ("off" if enable else "on")
                        await tablet.report(**readings, kiosk_protection=enable, kiosk_mode=enable)
                        await playwright.expect(control).to_be_checked(checked=enable)
                elif client is phone:
                    if mode == "tap":
                        await firmware("0.1.0-internal.3")
                        # With no sensor, permission or status yet, both groups must be
                        # discoverable from the actual device page on a phone.
                        for count, choices in (
                            (32, ("Geocoded location", "Android Auto", "Sleep confidence")),
                            (113, ("Heart rate", "Wi-Fi network name", "High accuracy mode")),
                        ):
                            await page.get_by_text(f"+{count} disabled entities", exact=True).first.click()
                            for label in choices:
                                await page.get_by_text(label, exact=True).first.wait_for()
                            await page.get_by_text("Show less", exact=True).first.click()
                        phone.metadata["app_version"] = "0.1.0-internal.4"
                        await phone.subscribe(
                            phone_sensors_v2=True,
                            permissions={"finder": True, "reboot": False},
                        )
                        await firmware("0.1.0-internal.4")
                        diagnostics = [eid for key, eid in phone.entities().items() if key.startswith("diag_")]
                        assert len(diagnostics) == 145
                        assert all(lab.hass.states.get(eid) is None for eid in diagnostics)
                        await phone.report(display_mode="Phone", battery_level=90, charging=True)
                        header = page.locator("button.battery")
                        await playwright.expect(header).to_have_text("90%")
                        grants = {"finder": True, "reboot": False}
                        await phone.subscribe(permissions=grants, phone_sensors_v2=True)
                        assert (
                            await phone.send(
                                "report", status=None, retain_battery=True, permissions=grants
                            )
                        )["success"]
                        await settle(lab.hass)
                        assert phone.state("diag_last_check_in").state == "unavailable"
                        await playwright.expect(header).to_have_text("90%")
                        await playwright.expect(
                            header.locator("ha-battery-icon ha-icon")
                        ).to_have_js_property("icon", "mdi:battery-charging-90")
                        assert (await phone.send("report", status=None))["success"]
                        await playwright.expect(header).to_have_count(0)
                        # Reopen on a sensor-aware Phone. Reproduce the real background handoff.
                        await phone.subscribe(permissions=grants, phone_sensors_v2=True)
                        selected = {
                            "phone_wifi_connected": True,
                            "phone_wifi_signal": -53,
                            "phone_volume_media": 40,
                            "phone_screen_brightness": 62,
                            "phone_battery_state": "discharging",
                            "phone_charger_type": "none",
                        }
                        await phone.report(
                            display_mode="Phone",
                            interactive=True,
                            view_installed="0.1.0-internal.4",
                            battery_level=73,
                            charging=False,
                            phone_sensors=selected,
                            phone_sensors_v2=True,
                        )
                        await phone.subscribe(permissions=grants, phone_sensors_v2=True)
                        assert (
                            await phone.send(
                                "report",
                                permissions=grants,
                                status=None,
                                retain_battery=True,
                                retain_phone_sensors=sorted(selected),
                            )
                        )["success"]
                        await settle(lab.hass)
                        await playwright.expect(header).to_have_text("73%")
                        for label in (
                            "Wi-Fi signal strength",
                            "Battery state",
                            "Volume · Media",
                            "Screen brightness",
                            "Screen interactive at last check-in",
                            "Last check-in",
                            "Updates · Installed version",
                        ):
                            await page.get_by_text(label, exact=True).first.wait_for()
                        for label in (
                            "Screen capture",
                            "Maintenance · Remote access",
                            "Unavailable",
                        ):
                            await playwright.expect(
                                page.get_by_text(label, exact=True)
                            ).to_have_count(0)
                        if target := os.getenv("VIEW_PHONE_PREVIEW"):
                            await page.set_viewport_size({"width": 1480, "height": 1240})
                            await page.wait_for_timeout(400)
                            await page.screenshot(path=target)
                            await page.set_viewport_size({"width": 390, "height": 844})
                    await firmware("0.1.0-internal.4")
                    await playwright.expect(control).to_have_count(0)
                    await playwright.expect(
                        page.get_by_text("Maintenance · Restart View", exact=True)
                    ).to_have_count(0)
                    await page.get_by_text("Finder · Stop ringing", exact=True).first.wait_for()
                else:
                    await firmware("0.1.0-beta.11")
                await page.go_back()
                await page.wait_for_url(entry)
                await playwright.expect(rows).to_have_count(2)

            await page.goto(entry)
            await playwright.expect(rows).to_have_count(2)
            await page.get_by_role("button", name="Confirm", exact=True).click()
            await playwright.expect(
                rows.get_by_role("button", name="Optional controls")
            ).to_have_count(0)
            row = rows.filter(has_text="Kitchen Tablet")
            await row.get_by_role("button", name="Menu", exact=True).first.click()
            await row.locator('ha-dropdown-item[value="delete"]').first.wait_for()
            await page.keyboard.press("Escape")
            await page.get_by_role("button", name="Add View device").first.click()
            await page.get_by_text("More → View settings", exact=False).first.wait_for()
            await page.keyboard.press("Escape")
            await check(tablet, exercise_switch=True)
            await page.reload()
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.emulate_media(color_scheme="dark")
            await phone.subscribe(phone_sensors_v2=True, permissions={"finder": True, "reboot": False})
            await check(phone, "tap")
            search = page.get_by_role("textbox").first
            await search.fill("Kitchen")
            await playwright.expect(rows).to_have_count(1)
            await playwright.expect(rows).to_contain_text("Kitchen Tablet")
            await search.fill("")
            await playwright.expect(rows).to_have_count(2)
            for client in (phone, tablet):
                dr.async_get(lab.hass).async_update_device(client.device.id, name_by_user="Same")
            await settle(lab.hass)
            await playwright.expect(rows.filter(has_text="Same")).to_have_count(2)
            await check(phone, "keyboard")
            await check(tablet)
        finally:
            await browser.close()
