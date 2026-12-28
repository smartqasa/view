"""Private View profile format. No images, credentials or match history."""

import base64
import json
import math
import re
import struct
import unicodedata
from secrets import token_bytes, token_hex

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MODEL = "sface_2021dec_fp32_v1"
MAX_PROFILES = 64
PROFILE_ID = re.compile(r"[a-zA-Z0-9_-]{16,80}")
VECTOR = struct.Struct("<128f")


def seal(data, key, binding):
    """Bind a document to this home, View entry and format version."""
    plain = json.dumps(data, ensure_ascii=True, allow_nan=False).encode()
    nonce = token_bytes(12)
    sealed = nonce + AESGCM(key).encrypt(nonce, plain, binding)
    return {"sealed": base64.b64encode(sealed).decode("ascii")}


def unseal(stored, key, binding):
    sealed = base64.b64decode(stored["sealed"], validate=True)
    return json.loads(AESGCM(key).decrypt(sealed[:12], sealed[12:], binding))


def _vector(value):
    if not isinstance(value, str) or len(value) != 684:
        raise ValueError
    raw = base64.b64decode(value, validate=True)
    if len(raw) != VECTOR.size or base64.b64encode(raw).decode("ascii") != value:
        raise ValueError
    norm = math.hypot(*VECTOR.unpack(raw))
    if not 0.99 <= norm <= 1.01:  # Reject NaN, infinity and degenerate features.
        raise ValueError
    return value


def initial(name):
    """One Unicode code point, including decomposed accented initials."""
    first = unicodedata.normalize("NFC", name.strip())[:1]
    if not first or unicodedata.category(first)[0] in ("C", "M"):
        return None
    return first.upper()[:1]


def enroll(msg, data, people, now):
    """Validate a complete enrollment before assigning a home-local profile ID."""
    templates = msg.get("templates")
    profiles = data["profiles"]
    if (
        msg.get("model") != MODEL
        or msg.get("consent") is not True
        or type(msg.get("household", False)) is not bool
        or not isinstance(templates, list)
        or len(templates) != 3
        or len(profiles) >= MAX_PROFILES
        or ("person_id" in msg) == ("guest_name" in msg)
    ):
        raise ValueError
    record = {
        "id": token_hex(16),
        "model": MODEL,
        "consented_at": now,
        "tablets": list(data["enabled"]),
        "templates": [_vector(value) for value in templates],
    }
    if msg.get("household"):
        record["household"] = True
    if "person_id" in msg:
        person_id = msg["person_id"]
        if (
            not isinstance(person_id, str)
            or person_id not in people
            or "expires_at" in msg
            or any(item.get("person_id") == person_id for item in profiles)
        ):
            raise ValueError
        record["person_id"] = person_id
        record["suspended"] = False
        name = people[person_id]
    else:
        name = msg["guest_name"]
        if (
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 64
            or any(unicodedata.category(c).startswith("C") for c in name)
        ):
            raise ValueError
        record["guest_name"] = name.strip()
        if "expires_at" in msg:
            expiry = msg["expires_at"]
            if type(expiry) is not int or not now < expiry <= 253402300799:
                raise ValueError
            record["expires_at"] = expiry
    if letter := initial(name):
        record["initial"] = letter
    profiles.append(record)
    return record["id"]


def revoke(data, tablet):
    """A retired registration loses its old grants even if previously paused."""
    if tablet in data["enabled"]:
        data["enabled"].remove(tablet)
    if tablet in data.get("remote_enabled", ()):
        data["remote_enabled"].remove(tablet)
    for profile in data["profiles"]:
        if tablet in profile["tablets"]:
            profile["tablets"].remove(tablet)


def visible(profile, install):
    """Only an explicit grant extends consent beyond the original tablets."""
    return profile.get("household") is True or install in profile["tablets"]


def sync(data, install, revision):
    """Include a display hint for consented profiles, never names or pictures."""
    result = {"revision": data["revision"]}
    if revision != result["revision"]:
        result["profiles"] = [
            {
                k: profile[k]
                for k in (
                    "id",
                    "templates",
                    "expires_at",
                    "initial",
                    "person_entity_id",
                )
                if k in profile
            }
            for profile in data["profiles"]
            if install in data["enabled"]
            and visible(profile, install)
            and not profile.get("suspended")
            and profile["model"] == MODEL
        ]
    return result
