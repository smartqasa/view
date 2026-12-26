"""Edit a real registered phone's layout in the packaged Home Assistant panel."""

import json
import os
import time
from pathlib import Path

import pytest
from conftest import settle
from homeassistant.components.onboarding import (
    STEPS,
    STORAGE_KEY,
    STORAGE_VERSION,
    OnboardingStorage,
)
from homeassistant.setup import async_setup_component
from test_managed import secure_core


@pytest.mark.asyncio
async def test_auto_editor(release, tmp_path, unused_tcp_port):
    playwright = pytest.importorskip("playwright.async_api")
    base = f"http://127.0.0.1:{unused_tcp_port}"
    async with (
        secure_core(release, tmp_path, unused_tcp_port, None) as lab,
        playwright.async_playwright() as play,
    ):
        path = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(path).is_file():
            pytest.skip("Install Playwright Chromium or set VIEW_TEST_CHROMIUM")
        await OnboardingStorage(
            lab.hass, STORAGE_VERSION, STORAGE_KEY, private=True
        ).async_save({"done": STEPS})
        for component in ("logger", "brands", "frontend"):
            assert await async_setup_component(lab.hass, component, {})
        phone = await lab.register("first", name="Pixel 9 Pro", model="Pixel 9 Pro")
        other = await lab.register("second", name="Second phone")
        for client in (phone, other):
            await client.subscribe(phone_sensors_v2=True)
        for entity, title, state, device_class in (
            ("cover.garage", "Garage", "closed", "garage"),
            ("cover.driveway_gate", "Driveway gate", "open", "gate"),
            ("light.porch", "Porch lights", "on", "light"),
            ("scene.arrive", "Arrive home", "unknown", ""),
            ("scene.evening", "Evening", "unknown", ""),
            ("scene.depart", "Leave home", "unknown", ""),
            ("script.all_off", "All lights off", "off", ""),
            ("alarm_control_panel.home", "Home alarm", "armed_away", ""),
            ("lock.entry", "Front door", "locked", ""),
        ):
            lab.hass.states.async_set(
                entity, state, {"friendly_name": title, "device_class": device_class}
            )
        await settle(lab.hass)
        browser = await play.chromium.launch(executable_path=path)
        page = await browser.new_page(
            viewport={"width": 1512, "height": 990}, has_touch=True
        )
        page.set_default_timeout(7000)
        await page.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(base + "/")
                else route.abort()
            ),
        )
        session = {
            "hassUrl": base,
            "clientId": base + "/",
            "access_token": lab.token,
            "expires": (time.time() + 1800) * 1000,
            "expires_in": 1800,
            "refresh_token": "",
            "token_type": "Bearer",
        }
        await page.add_init_script(
            f"localStorage.setItem('hassTokens', JSON.stringify({json.dumps(session)}))"
        )
        await page.goto(base + "/smartqasa-view")
        await page.get_by_role("button", name="Confirm", exact=True).click()
        root = page.locator("smartqasa-view-auto")
        el = root.locator

        async def preview(name):
            if directory := os.getenv("VIEW_AUTO_PREVIEWS"):
                await page.screenshot(path=Path(directory) / (name + ".png"))

        async def add(entity):
            await el("#add").click()
            await el("#search").fill(entity)
            await el(f'#results button[data-entity="{entity}"]').click()

        try:
            await el("#phone").select_option(phone.install)
            await el("#tabList .choose").first.click()
            assert await el("#tabList .choose").count() == 3
            # The editor renders the current states but never operates a device.
            await add("cover.garage")
            assert await el("#confirm").get_attribute("aria-checked") == "true"
            for entity in ("cover.driveway_gate", "light.porch", "scene.arrive"):
                await add(entity)
            await el("#glyph").select_option("arrive")
            await el("#tabList .choose").nth(1).click()
            for entity in (
                "scene.arrive",
                "scene.evening",
                "scene.depart",
                "script.all_off",
            ):
                await add(entity)
            await el("#tabList .choose").last.click()
            for entity in (
                "cover.garage",
                "cover.driveway_gate",
                "lock.entry",
                "alarm_control_panel.home",
            ):
                await add(entity)
            assert await el("#confirm").is_disabled()
            await el("#tabList .choose").first.click()
            await el("#items .choose").first.click()
            await el("#night").click()
            assert (await el("#car").bounding_box())["height"] >= 250
            assert (
                await el("#tiles .tile").first.locator("small").text_content()
                == "Closed"
            )
            await preview("editor")
            await el("#day").click()
            await preview("editor-day")
            await el("#night").click()
            await el("#expand").click()
            await el("#zoom #tiles .tile").first.wait_for()
            await el("#expand").click()
            await el("#preview").wait_for()
            await el("#items .grip").first.press("ArrowDown")
            assert "Driveway" in await el("#items .choose").first.text_content()
            await el("#undo").click()
            assert "Garage" in await el("#items .choose").first.text_content()
            grips = el("#tabList .grip")
            await grips.first.drag_to(grips.nth(1))
            assert "Scenes" in await el("#tabList .choose").first.text_content()
            await el("#undo").click()
            await el("#newTab").click()
            await el("#title").fill("Lights")
            await el("#format").select_option("list")
            await el("#tabForm button.primary").click()
            assert await el("#newTab").is_disabled()
            await el("#save").click()
            await el("#toast").filter(has_text="Layout saved").wait_for()
            assert phone.row.data["android_auto_v1"]["revision"] == 1
            assert "android_auto_v1" not in other.row.data
            await el("#phone").select_option(other.install)
            assert await el("#items .choose").count() == 0
            await page.reload()
            await el("#phone").select_option(phone.install)
            assert await el("#tabList .choose").count() == 4
            assert await el("#items .choose").count() == 4
            assert await el("#label").input_value() == "Garage"
            lab.hass.states.async_set(
                "cover.garage", "open", {"device_class": "garage"}
            )
            await (
                el("#tiles .tile")
                .first.locator("small")
                .filter(has_text="Open")
                .wait_for()
            )
            lab.hass.states.async_set(
                "cover.garage", "closed", {"device_class": "garage"}
            )
            await (
                el("#tiles .tile")
                .first.locator("small")
                .filter(has_text="Closed")
                .wait_for()
            )
            await el("#day").click()
            await el("#compact").click()
            await preview("day")
            for width in (1060, 320, 390):
                await page.set_viewport_size({"width": width, "height": 844})
                # HA closes its desktop drawer asynchronously at the mobile breakpoint.
                # Measure only after the panel actually owns the mobile viewport.
                app = el(".app")
                if width < 600:
                    await playwright.expect(app).to_have_js_property("clientWidth", width)
                await page.evaluate("document.fonts.ready")
                await preview(f"editor-{width}")
                visible, content = await app.evaluate("el => [el.clientWidth, el.scrollWidth]")
                assert 0 < visible <= width and content <= visible + 1, (width, visible, content)
            # Touch users can also tap the grip to choose a precise location.
            await el("#items .grip").first.tap()
            await el("#dialog [data-move='1']").tap()
            assert "Driveway" in await el("#items .choose").first.text_content()
            await el("#undo").tap()
            await el("#tiles button").first.click()
            assert lab.hass.states.get("cover.garage").state == "closed"
            # The saved layout is immediately readable by the phone on a fresh proof.
            await phone.ws.close()
            assert (await phone.open())["success"]
            snapshot = (await phone.send("auto_get"))["result"]
            assert snapshot["revision"] == 1
            assert snapshot["tabs"][0]["items"][0]["state"] == "closed"
            assert snapshot["tabs"][2]["items"][0]["action"] == "status"
            # A browser editing the previous revision cannot overwrite a newer layout.
            changed = await lab.admin.send(
                "auto_save",
                phone=phone.install,
                revision=1,
                tabs=phone.row.data["android_auto_v1"]["tabs"],
            )
            assert changed["success"]
            await el("#label").fill("New name")
            await el("#save").click()
            await el("#message").filter(has_text="changed elsewhere").wait_for()
            assert await el("#save").is_disabled()
            assert phone.row.data["android_auto_v1"]["revision"] == 2
        except Exception:
            await preview("failure")
            raise
        finally:
            await browser.close()
