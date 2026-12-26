"""Exercise the packaged administrator dialog in Chromium using isolated HA responses."""

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from homeassistant.components.onboarding import (
    STEPS,
    STORAGE_KEY,
    STORAGE_VERSION,
    OnboardingStorage,
)
from homeassistant.setup import async_setup_component

pytestmark = pytest.mark.asyncio

# A small square PNG for the browser decoder. The panel must never generate the QR.
IMAGE = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAYElEQVR4nO3P"
    "QQ0AIBDAMMC/50MEj4ZkVbDtmVk/OzrgVQNaA1oDWgNaA1oDWgNaA1oDWgNaA1oDWgNaA1oDWgNaA1o"
    "DWgNaA1oDWgNaA1oDWgNaA1oDWgNaA1oDWgNaA1oDWgNaA1oDWgPaBXKqA31N0fbGAAAAAElFTkSuQmCC"
)


def result(channel="stable", **changes):
    return {
        "channel": channel,
        "version": "0.3.7" if channel == "stable" else "0.3.8-beta.1",
        "verified_at": "2026-12-26T10:00:00+00:00",
        "image": IMAGE,
        "cached": False,
        **changes,
    }


@pytest_asyncio.fixture
async def panel(release):
    playwright = pytest.importorskip("playwright.async_api")
    async with playwright.async_playwright() as play:
        path = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(path).is_file():
            pytest.skip("Install Playwright Chromium or set VIEW_TEST_CHROMIUM")
        browser = await play.chromium.launch(executable_path=path)
        page = await browser.new_page(viewport={"width": 320, "height": 640})
        page.set_default_timeout(3000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.route("**/*", lambda route: route.abort())
        await page.set_content(
            "<style>html,body{margin:0;height:100%}</style>"
            "<smartqasa-view-auto></smartqasa-view-auto>"
        )
        await page.add_script_tag(
            path=release / "custom_components" / "smartqasa_view" / "auto.js"
        )
        await page.evaluate(
            """() => {
              window.requests = [];
              window.panel = document.querySelector("smartqasa-view-auto");
              window.home = {
                user: {id: "owner", is_admin: true}, connection: {}, states: {},
                callWS(message) {
                  if (message.type === "smartqasa_view/v1/auto_list")
                    return Promise.resolve({phones: []});
                  return new Promise((resolve, reject) => requests.push({message, resolve, reject}));
                }
              };
              panel.hass = home;
            }"""
        )
        try:
            yield page
            assert not errors
        finally:
            await browser.close()


async def answer(page, reply, *, index=-1, failed=False):
    await page.evaluate(
        "([n, key, value]) => requests.at(n)[key](value)",
        [index, "reject" if failed else "resolve", reply],
    )


async def test_default_stable_explicit_beta_and_offline_retry(panel):
    await panel.get_by_role("button", name="Provision Tablet").click()
    dialog = panel.get_by_role("dialog", name="Provision Tablet")
    assert await panel.evaluate("requests.map(r => r.message)") == [
        {"type": "smartqasa_view/v1/provision_tablet", "channel": "stable"}
    ]
    await answer(panel, result())
    image = dialog.get_by_role("img")
    await image.wait_for()
    assert await image.get_attribute("src") == IMAGE
    assert "Stable · 0.3.7" in await dialog.inner_text()
    assert "Verified" in await dialog.inner_text()
    assert await dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    assert await panel.locator(".app").evaluate(
        "el => el.scrollWidth <= el.clientWidth"
    )
    await panel.set_viewport_size({"width": 853, "height": 533})
    bounds = await image.bounding_box()
    assert bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 533
    assert await dialog.evaluate("el => el.scrollHeight <= el.clientHeight")
    await dialog.get_by_role("combobox").select_option("beta")
    assert await image.count() == 0
    assert await panel.evaluate("requests.at(-1).message.channel") == "beta"
    await answer(panel, result("beta", cached=True))
    await image.wait_for()
    assert "Beta · 0.3.8-beta.1" in await dialog.inner_text()
    assert "last verified code" in await dialog.inner_text()
    await dialog.get_by_role("button", name="Retry").click()
    assert await image.count() == 0
    assert await panel.evaluate("requests.at(-1).message.channel") == "beta"
    await answer(panel, result("beta"))
    await image.wait_for()
    assert "last verified code" not in await dialog.inner_text()
    await dialog.get_by_role("button", name="Close").click()
    await panel.get_by_role("button", name="Provision Tablet").click()
    assert await panel.evaluate("requests.at(-1).message.channel") == "stable"
    assert await image.count() == 0


async def test_failed_refresh_clears_the_code_and_never_uses_an_untrusted_source(panel):
    await panel.set_viewport_size({"width": 980, "height": 754})
    await panel.locator("#provision").click()
    dialog = panel.get_by_role("dialog", name="Provision Tablet")
    await answer(panel, result())
    await dialog.get_by_role("img").wait_for()
    for error, expected in [
        ("enrollment_withdrawn", "withdrawn"),
        ("enrollment_unavailable", "No verified code"),
        ("not_loaded", "not ready"),
        ("unauthorized", "administrator account"),
        ("unknown_command", "Update the SmartQasa View integration"),
    ]:
        await dialog.get_by_role("button", name="Retry").click()
        await answer(panel, {"code": error}, failed=True)
        await dialog.get_by_text(expected).wait_for()
        assert await dialog.get_by_role("img").count() == 0
    for reply in [
        result("beta"),
        result(image="https://example.invalid/code.png"),
        result(image=IMAGE[:50]),
        result(verified_at="not a date"),
        result(cached="false"),
    ]:
        await dialog.get_by_role("button", name="Retry").click()
        await answer(panel, reply)
        await dialog.get_by_text("No verified code").wait_for()
        assert await dialog.get_by_role("img").count() == 0


async def test_stale_channel_closed_dialog_and_lost_access(panel):
    await panel.locator("#provision").click()
    dialog = panel.get_by_role("dialog", name="Provision Tablet")
    await dialog.get_by_role("combobox").select_option("beta")
    await answer(panel, result("beta"))
    await dialog.get_by_role("img").wait_for()
    await answer(panel, result(), index=0)
    assert "0.3.8-beta.1" in await dialog.inner_text()
    await dialog.get_by_role("button", name="Retry").click()
    await panel.keyboard.press("Escape")
    await panel.locator("#provision").click()
    await answer(panel, result("beta"), index=2)
    assert await dialog.get_by_role("img").count() == 0
    await panel.evaluate(
        "panel.hass = {...home, user: {...home.user, is_admin: false}}"
    )
    await answer(panel, result())
    assert not await dialog.is_visible()
    assert not await panel.locator("#provision").is_visible()
    assert not await panel.locator(".enrollment img").count()


async def test_fresh_home_admin_can_provision_before_any_device_registers(
    lab, unused_tcp_port, monkeypatch
):
    """Use Core's real sidebar, admin session and WebSocket with an offline catalog fixture."""
    playwright = pytest.importorskip("playwright.async_api")
    base = f"http://127.0.0.1:{unused_tcp_port}"
    async with playwright.async_playwright() as play:
        path = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(path).is_file():
            pytest.skip("Install Playwright Chromium or set VIEW_TEST_CHROMIUM")
        await OnboardingStorage(
            lab.hass, STORAGE_VERSION, STORAGE_KEY, private=True
        ).async_save({"done": STEPS})
        for component in ("logger", "brands", "frontend"):
            assert await async_setup_component(lab.hass, component, {})
        await lab.setup()
        service = lab.view.runtime_data.enrollment
        monkeypatch.setattr(service, "refresh", AsyncMock(return_value=False))
        service.verified_at = datetime.now(UTC)
        service.catalog = {
            "channels": {
                "stable": {"version": "0.3.7", "png": IMAGE.split(",")[1]},
                "beta": {"withdrawn": True},
            }
        }
        token = {
            "hassUrl": base,
            "clientId": base + "/",
            "access_token": lab.token,
            "expires": (time.time() + 1800) * 1000,
            "expires_in": 1800,
            "refresh_token": "",
            "token_type": "Bearer",
        }
        browser = await play.chromium.launch(executable_path=path)
        try:
            page = await browser.new_page(viewport={"width": 853, "height": 533})
            page.set_default_timeout(7000)
            await page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(base + "/")
                    else route.abort()
                ),
            )
            await page.add_init_script(
                f"localStorage.setItem('hassTokens', JSON.stringify({json.dumps(token)}))"
            )
            await page.goto(base + "/smartqasa-view")
            await page.get_by_role("button", name="Confirm", exact=True).click()
            await page.get_by_role("button", name="Provision Tablet").click()
            dialog = page.get_by_role("dialog", name="Provision Tablet")
            await dialog.get_by_text("Stable · 0.3.7").wait_for()
            await dialog.get_by_text("last verified code").wait_for()
            assert await dialog.get_by_role("img").get_attribute("src") == IMAGE
            await dialog.get_by_role("combobox").select_option("beta")
            await dialog.get_by_text("withdrawn").wait_for()
            assert not await dialog.get_by_role("img").count()
            assert service.refresh.await_count == 2
        finally:
            await browser.close()
