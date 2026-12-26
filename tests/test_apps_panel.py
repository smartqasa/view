"""Exercise the packaged HA panel over TLS and signed LAN sessions."""

import base64
import hashlib
import json
import os
import time
from pathlib import Path

import pytest
from conftest import settle
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from homeassistant.components.onboarding import (
    STEPS,
    STORAGE_KEY,
    STORAGE_VERSION,
    OnboardingStorage,
)
from homeassistant.setup import async_setup_component
from lab_tls import LabTLS
from test_managed import (
    ITEM,
    META,
    NEW,
    REMOVAL,
    URL,
    event,
    listed,
    report,
    result,
    second,
    secure_core,
    silent,
    tablet,
)
from test_managed_lan import lan_listed, lan_tablet

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("local", [False, True], ids=["https", "local-http"])
async def test_browser_admin_and_tablet(release, tmp_path, unused_tcp_port, local):
    playwright = pytest.importorskip("playwright.async_api")
    tls = None if local else LabTLS(tmp_path / "certs")
    base = f"{'http' if local else 'https'}://127.0.0.1:{unused_tcp_port}"
    launch_args = []
    if tls:
        key = x509.load_pem_x509_certificate(
            Path(tls.config["ssl_certificate"]).read_bytes()
        ).public_key()
        pin = base64.b64encode(
            hashlib.sha256(
                key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
            ).digest()
        ).decode()
        launch_args.append("--ignore-certificate-errors-spki-list=" + pin)
    async with (
        secure_core(release, tmp_path, unused_tcp_port, tls) as lab,
        playwright.async_playwright() as play,
    ):
        path = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(path).is_file():
            pytest.skip("Install Playwright Chromium or set VIEW_TEST_CHROMIUM")
        await OnboardingStorage(lab.hass, STORAGE_VERSION, STORAGE_KEY, private=True).async_save(
            {"done": STEPS}
        )
        for component in ("logger", "brands", "frontend"):
            assert await async_setup_component(lab.hass, component, {})
        await settle(lab.hass)
        connect = lan_tablet if local else tablet
        inventory = lan_listed if local else listed
        inspector = await connect(lab, name="Lab tablet")
        receiver = await connect(lab, name="Library tablet")
        result(await receiver.send("apk_removal_state", enabled=True))
        browser = await play.chromium.launch(executable_path=path, args=launch_args)

        async def open_panel(token):
            session = {
                "hassUrl": base,
                "clientId": base + "/",
                "access_token": token,
                "expires": (time.time() + 1800) * 1000,
                "expires_in": 1800,
                "refresh_token": "",
                "token_type": "Bearer",
            }
            p = await browser.new_page(viewport={"width": 1360, "height": 920})
            p.set_default_timeout(10000)
            await p.route(
                "**/*",
                lambda route: (
                    route.continue_() if route.request.url.startswith(base + "/") else route.abort()
                ),
            )
            await p.add_init_script(
                f"localStorage.setItem('hassTokens', JSON.stringify({json.dumps(session)}))"
            )
            await p.goto(base + "/smartqasa-view-apps")
            return p

        page = await open_panel(lab.token)
        root = page.locator("smartqasa-view-apps")

        async def preview(name):
            if directory := os.getenv("VIEW_PANEL_PREVIEWS"):
                prefix = "local-" if local else ""
                await page.screenshot(path=Path(directory) / (prefix + name + ".png"))

        def act(label):
            return root.get_by_role("button", name=label, exact=True)

        async def install(link):
            await root.get_by_label("APK web link").fill(link)
            await act("Install").click()
            rid = await event(receiver)
            assert result(await receiver.send("apk_claim", request_id=rid)) == {
                "operation": "inspect",
                "url": link,
            }
            return rid

        async def verify_and_finish(rid, meta, link):
            final = await second(receiver, rid, meta, link)
            result(await receiver.send("apk_commit", request_id=final, metadata=meta))
            await root.get_by_text("Waiting for Android").wait_for()
            assert not await root.get_by_text("Installation confirmed").count()
            await report(receiver, final, "installed", metadata=meta)
            await root.get_by_text("Installation confirmed").wait_for()
            await root.get_by_text("Version " + meta["version_name"], exact=False).first.wait_for()
            await silent(inspector)
            assert not await root.locator("dialog").count()

        try:
            await root.get_by_text("2 tablets connected").wait_for()
            await page.get_by_role("button", name="Confirm", exact=True).click()
            await page.get_by_role("button", name="Confirm", exact=True).wait_for(state="detached")
            assert await act("Install").is_disabled()
            await root.locator("#device").select_option(
                label=receiver.device.name + " · " + receiver.device.id[-6:]
            )
            await root.get_by_label("APK web link").fill(URL)
            await preview("direct")
            await silent(receiver)
            rid = await install(URL)
            await report(receiver, rid, "failed", error="network")
            await root.get_by_text("Request failed").wait_for()
            rid = await install(URL)
            await report(receiver, rid, "downloading", progress=42)
            await root.get_by_text("Downloading · 42%").wait_for()
            await verify_and_finish(rid, META, URL)
            link = URL.replace("1.apk", "2.apk")
            rid = await install(link)
            await verify_and_finish(rid, NEW, link)
            await preview("updated")
            await act("Show eligible apps").click()
            list_id = await inventory(receiver, [ITEM])
            await root.locator("#apps").select_option(value=ITEM["item_id"])
            await root.get_by_text("Lab Reader · Version 1.0.2 (build 2)").wait_for()
            warning = await root.locator("#warning").inner_text()
            assert receiver.device.name in warning and "deletes its local app data" in warning
            await silent(receiver)
            await preview("uninstall")
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.emulate_media(color_scheme="dark")
            await act("Uninstall from tablet").scroll_into_view_if_needed()
            await preview("mobile")
            assert await root.locator("main").evaluate(
                "(node) => node.scrollWidth <= node.clientWidth"
            )
            await act("Uninstall from tablet").click()
            rid = await event(receiver, REMOVAL)
            selection = {"list_id": list_id, "item_id": ITEM["item_id"]}
            assert result(await receiver.send("apk_removal_claim", request_id=rid)) == {
                "operation": "uninstall",
                **selection,
            }
            result(await receiver.send("apk_removal_commit", request_id=rid, **selection))
            assert not await root.locator("dialog").count()
            await root.get_by_text("Waiting for Android").wait_for()
            result(await receiver.send("apk_removal_result", request_id=rid, stage="uninstalled"))
            await root.get_by_text("Uninstalled from tablet").wait_for()
            assert ITEM["label"] not in await root.text_content()
            await silent(inspector)
            await act("Show eligible apps").click()
            await inventory(receiver, [])
            await root.get_by_text("No eligible apps were found on this tablet.").wait_for()
            result(await receiver.send("apk_removal_state", enabled=False))
            result(await receiver.send("apk_state", enabled=False))
            result(await inspector.send("apk_state", enabled=False))
            if local:
                result(await inspector.send("apk_removal_state", enabled=False))
            await root.get_by_text("0 tablets connected").wait_for()
            if local:
                await root.get_by_text("allow Local HTTP access", exact=False).wait_for()
                await preview("setup")
            assert await act("Install").is_disabled()
            assert await act("Show eligible apps").is_disabled()
            member = await open_panel(inspector.token)
            await member.locator("home-assistant-main").wait_for()
            await member.wait_for_function(
                "() => !!document.querySelector('home-assistant')?.hass?.panels"
            )
            assert not await member.locator("smartqasa-view-apps").count()
            assert await member.evaluate(
                "() => !document.querySelector('home-assistant').hass.panels['smartqasa-view-apps']"
            )
            await member.close()
        except Exception:
            await preview("failure")
            raise
        finally:
            await browser.close()
