"""Request schema and validation tests for the Android View Gate."""

import pytest


@pytest.fixture
def build_payload(release):
    from custom_components.smartqasa_view.controls import payload

    return payload


@pytest.mark.parametrize(
    "key,value",
    [
        ("brightness", -1),
        ("brightness", 1.5),
        ("brightness", True),
        ("brightness", "10"),
        ("brightness", float("nan")),
        ("volume_media", 101),
        ("volume_untrusted", 20),
        ("volume_media", None),
        ("screen_content", "unlock"),
        ("unknown_control", "5"),
        ("volume_assistant", 10),
        ("screen_content", "Screensaver"),
        ("keep_awake", 1),
        ("kiosk_protection", 1),
        ("kiosk_protection", "off"),
        ("kiosk_protection", None),
        ("view_overnight", "on"),
        ("view_channel", "Preview"),
        ("update_view", "https://example.invalid"),
        ("restart", {}),
        ("find_phone", True),
        ("open_url", None),
        ("push_connected", None),
    ],
)
def test_reject_invalid_control_and_value(build_payload, key, value):
    with pytest.raises(ValueError):
        build_payload(key, value)


@pytest.mark.parametrize(
    "channel",
    [
        "media",
        "ring",
        "notification",
        "alarm",
        "call",
        "system",
        "dtmf",
        "accessibility",
    ],
)
def test_audio_channels_use_integer_percentages(build_payload, channel):
    request = build_payload(f"volume_{channel}", 42.0)
    assert request["message"] == "view_maintenance"
    assert request["data"]["channel"] == channel
    assert request["data"]["command"] == "volume"
    assert request["data"]["value"] == 42
    assert type(request["data"]["value"]) is int


@pytest.mark.parametrize(
    "key,value,command",
    [
        ("screen_content", "Dashboard", "screen_on"),
        ("view_channel", "Beta", "channel_beta"),
        ("view_overnight", False, "overnight_off"),
    ],
)
def test_choice_commands_have_no_value_field(build_payload, key, value, command):
    data = build_payload(key, value)["data"]
    assert data["command"] == command
    assert set(data) == {"command", "issued_at", "request_id"}
