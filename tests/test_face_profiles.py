"""Use only synthetic vectors. Can also run in isolation without Home Assistant."""

import base64
import importlib.util
import json
import struct
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

source = Path(__file__).parents[1] / "custom_components/smartqasa_view/face_profiles.py"
spec = importlib.util.spec_from_file_location("face_profiles", source)
faces = importlib.util.module_from_spec(spec)
spec.loader.exec_module(faces)


def vector(first):
    return base64.b64encode(struct.pack("<128f", first, *([0.0] * 127))).decode()


REQUEST = {
    "person_id": "stable",
    "consent": True,
    "model": "sface_2021dec_fp32_v1",
    "templates": [vector(1), vector(-1), vector(1)],
}
PEOPLE = {"stable": "Alex Sample", "second": "Blair Sample"}


def book():
    return {"profiles": [], "enabled": ["a", "b"], "revision": 1}


def test_encryption_rejects_tamper_and_cross_home_replay():
    data = book()
    faces.enroll(REQUEST, data, PEOPLE, 12)
    key = bytes(range(32))
    record = faces.seal(data, key, b"one")
    assert faces.unseal(record, key, b"one") == data
    assert faces.seal(data, key, b"one") != record
    assert REQUEST["person_id"] not in json.dumps(record)
    assert REQUEST["templates"][0] not in json.dumps(record)
    with pytest.raises(InvalidTag):
        faces.unseal(record, key, b"two")
    with pytest.raises(InvalidTag):
        faces.unseal(record, key[::-1], b"one")
    raw = bytearray(base64.b64decode(record["sealed"]))
    raw[-1] ^= 1
    with pytest.raises(InvalidTag):
        faces.unseal({"sealed": base64.b64encode(raw)}, key, b"one")


def test_only_consented_tablets_get_templates_and_never_names():
    data = book()
    uid = faces.enroll(REQUEST, data, PEOPLE, 12)
    assert faces.PROFILE_ID.fullmatch(uid)
    data["enabled"].append("c")
    assert faces.sync(data, "c", None)["profiles"] == []
    assert faces.sync(data, "b", 1) == {"revision": 1}
    assert faces.sync(data, "a", None)["profiles"] == [
        {"id": uid, "templates": REQUEST["templates"], "initial": "A"}
    ]
    faces.revoke(data, "a")
    data["enabled"].append("a")
    assert faces.sync(data, "a", None)["profiles"] == []
    assert faces.sync(data, "b", None)["profiles"]


def test_household_consent_only_reaches_enabled_tablets():
    data = book()
    original = faces.enroll(REQUEST | {"household": False}, data, PEOPLE, 12)
    shared = faces.enroll(
        REQUEST | {"person_id": "second", "household": True}, data, PEOPLE, 12
    )
    assert not faces.sync(data, "c", None)["profiles"]
    data["enabled"].append("c")
    assert [p["id"] for p in faces.sync(data, "c", None)["profiles"]] == [shared]
    data["enabled"].remove("a")
    assert not faces.sync(data, "a", None)["profiles"]
    data["enabled"].append("a")
    assert [p["id"] for p in faces.sync(data, "a", None)["profiles"]] == [
        original,
        shared,
    ]
    data["enabled"].remove("a")
    faces.revoke(data, "a")
    assert all("a" not in p["tablets"] for p in data["profiles"])


def test_stable_person_link_never_stores_name_or_user_id():
    data = book()
    faces.enroll(REQUEST, data, PEOPLE, 12)
    assert PEOPLE["stable"] not in str(data)
    assert faces.sync(data, "b", 0)["profiles"][0]["initial"] == "A"
    assert "stable" not in str(faces.sync(data, "b", 0))
    with pytest.raises(ValueError):
        faces.enroll(REQUEST, data, PEOPLE, 13)
    with pytest.raises(ValueError):
        faces.enroll(
            {k: v for k, v in REQUEST.items() if k != "person_id"}, book(), PEOPLE, 13
        )
    with pytest.raises(ValueError):
        faces.enroll(REQUEST, book(), {"different": PEOPLE["stable"]}, 13)
    data["profiles"][0]["suspended"] = True
    assert faces.sync(data, "a", None)["profiles"] == []


@pytest.mark.parametrize(
    ("name", "initial"),
    [(" e\u0301lodie ", "É"), ("ß", "S"), ("李明", "李"), ("𐐨", "𐐀"), ("  ", None)],
)
def test_initial(name, initial):
    assert faces.initial(name) == initial


@pytest.mark.parametrize(
    "override",
    [
        {"templates": []},
        {"templates": ["!" * 684] * 3},
        {"templates": [vector(0)] * 3},
        {"templates": [vector(float("nan"))] * 3},
        {"templates": [vector(float("inf"))] * 3},
        {"templates": [vector(1.2)] * 3},
        {"templates": ["A" * 684] * 3},
        {"templates": [vector(1)] * 4},
        {"person_id": None},
        {"person_id": True},
        {"person_id": []},
        {"person_id": "person.alex_sample"},
        {"person_id": "Alex Sample"},
        {"person_id": ""},
        {"model": "other"},
        {"consent": 1},
        {"consent": False},
        {"household": None},
        {"household": 0},
        {"household": 1},
        {"household": "true"},
    ],
)
def test_invalid_enrollment_is_atomic(override):
    data = book()
    with pytest.raises(ValueError):
        faces.enroll(REQUEST | override, data, PEOPLE, 12)
    assert data == book()
