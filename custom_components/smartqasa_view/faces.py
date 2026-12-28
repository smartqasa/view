"""PIN-unlocked View Kiosk profiles over HTTPS or a protected direct LAN session."""

import asyncio
import base64
import logging
from copy import deepcopy
from datetime import timedelta
from secrets import token_bytes
from time import time

import probatio as p
from cryptography.exceptions import InvalidTag
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api as ws
from homeassistant.components.person.const import DATA_PERSON
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.collection import CHANGE_REMOVED
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.http import current_request
from homeassistant.helpers.storage import Store

from . import app_lan, face_lan
from . import face_profiles as profiles
from .controls import DOMAIN
from .transport import PREFIX, fleet_for

COMMAND = PREFIX + "faces"
FEATURE = "faces_v1"
FIELDS = {
    "status": set(),
    "enable": set(),
    "delete": {"profile_id"},
    "enroll": {
        "revision",
        "consent",
        "model",
        "templates",
        "guest_name",
        "expires_at",
        "person_id",
    },
    "sync": {"revision", "model"},
}


def secure():
    request = current_request.get()
    return request is not None and request.scheme == "https"


def _omit_faces(record):
    # Core traces received messages before validation and serialized responses
    # after dispatch. This also covers coalesced/batched messages.
    text = record.getMessage()
    return not any(
        marker in text
        for marker in (COMMAND, FEATURE, face_lan.FEATURE, "faces_signature")
    )


def register(hass):
    logging.getLogger(
        "homeassistant.components.websocket_api.http.connection"
    ).addFilter(_omit_faces)
    ws.async_register_command(hass, handle)
    ws.async_register_command(hass, handle_lan)


def _stores(hass, entry):
    prefix = f"{DOMAIN}.faces.{entry.entry_id}"
    return (
        Store(hass, 1, prefix, private=True, atomic_writes=True),
        Store(hass, 1, prefix + ".key", private=True, atomic_writes=True),
    )


async def remove(hass, entry):
    store, key_store = _stores(hass, entry)
    await key_store.async_remove()
    await store.async_remove()


async def _persist(store, value):
    # Core 2026.12 logs certain write failures instead of raising them. Verify
    # the exact private payload before acknowledging any grant or enrollment.
    if store.hass.is_stopping:
        raise OSError
    await store.async_save(value)
    if await store.async_load() != value:
        raise OSError


class Conflict(Exception):
    """Consent must reflect the kiosks enabled at enrollment."""


class Faces:
    def __init__(self, fleet):
        self.fleet = fleet
        self.store, self.keys = _stores(fleet.hass, fleet.entry)
        self.binding = f"{COMMAND}:1:{fleet.entry.entry_id}".encode()
        self.lock = asyncio.Lock()
        self.key = None
        self.data = None
        self.watching = False
        self.deleted = set()

    async def setup(self):
        """No private storage is created until a registered kiosk opts in."""
        try:
            stored = await self.store.async_load()
            keys = await self.keys.async_load()
            if keys is not None:
                self.key = base64.b64decode(keys["key"], validate=True)
                if len(self.key) != 32:
                    raise ValueError
            if stored is None:
                self.data = {"enabled": [], "profiles": [], "revision": 0}
            elif self.key is not None:
                self.data = profiles.unseal(stored, self.key, self.binding)
        except (
            InvalidTag,
            HomeAssistantError,
            TypeError,
            OSError,
            KeyError,
            ValueError,
        ):
            # Do not log decryption exceptions, regenerate a key or overwrite a
            # damaged document. The rest of View must still work.
            self.data = None
        if self.data is None:
            return
        self._people()
        self.fleet.entry.async_on_unload(
            async_track_time_interval(
                self.fleet.hass, self.maintain, timedelta(seconds=30)
            )
        )

    async def close(self):
        """Drain outstanding writes before config entry removal or reload."""
        async with self.lock:
            self.data = self.key = None
            self.deleted.clear()

    def _people(self):
        # Read the actual Person collections. Names, entity IDs, user IDs and
        # synthetic person.* states are not valid substitutes for its stable ID.
        domain = self.fleet.hass.data.get(DATA_PERSON)
        if domain is None:
            return {}
        result = {}
        for collection in (domain.storage_collection, domain.yaml_collection):
            if not self.watching:
                self.fleet.entry.async_on_unload(
                    collection.async_add_listener(self._person_change)
                )
            for item in collection.async_items():
                result[item["id"]] = item["name"]
        self.watching = True
        return result

    async def _person_change(self, kind, person_id, item):
        if self.data and kind == CHANGE_REMOVED:
            self.deleted.add(person_id)
            await self.maintain()

    def _display(self, item, people):
        """Refresh the encrypted display hints as part of the profile revision."""
        person = item.get("person_id")
        name = people.get(person, "") if person is not None else item["guest_name"]
        item.pop("initial", None)
        item.pop("person_entity_id", None)
        if letter := profiles.initial(name):
            item["initial"] = letter
        if person is None or person not in people:
            return
        # A reused entity ID or a similar display name cannot change the link.
        hass = self.fleet.hass
        entity = er.async_get(hass).async_get_entity_id("person", "person", person)
        state = hass.states.get(entity) if entity else None
        if (
            state is not None
            and state.state != STATE_UNAVAILABLE
            and state.attributes.get("id") == person
        ):
            item["person_entity_id"] = entity

    def _tablets(self):
        return {
            row.unique_id: row.title
            for row in self.fleet.entry.subentries.values()
            if self.fleet.native(row)
            and row.data["platform"] == "Android"
            and row.data.get("phone_personal") is False
        }

    async def _save(self, new):
        new["revision"] += 1
        if self.key is None:
            key = token_bytes(32)
            await _persist(self.keys, {"key": base64.b64encode(key).decode("ascii")})
            self.key = key
        await _persist(self.store, profiles.seal(new, self.key, self.binding))
        self.data = new

    async def maintain(self, now=None):
        async with self.lock:
            try:
                await self._prune()
            except (HomeAssistantError, OSError):
                # Retry on the next tick. Every sync must also pass _prune.
                return

    async def _prune(self):
        if not self.data or (not self.data["profiles"] and not self.data["enabled"]):
            self.deleted.clear()
            return
        tablets, people = self._tablets(), self._people()
        deleted = self.deleted.copy()
        new = deepcopy(self.data)
        for install in set(new["enabled"]) - tablets.keys():
            profiles.revoke(new, install)
        now = int(time())
        kept = []
        for item in new["profiles"]:
            person = item.get("person_id")
            if person in deleted or (
                "expires_at" in item and item["expires_at"] <= now
            ):
                continue
            if person is not None:
                item["suspended"] = person not in people
            self._display(item, people)
            kept.append(item)
        new["profiles"] = kept
        if new != self.data:
            await self._save(new)
        self.deleted.difference_update(deleted)

    def _status(self, session):
        install = session.install_id
        enabled = self.data["enabled"]
        result = {"enabled": install in enabled, "revision": self.data["revision"]}
        if install not in enabled:
            return result
        people, tablets = self._people(), self._tablets()
        result["tablets"] = [{"id": uid, "name": tablets[uid]} for uid in enabled]
        result["people"] = [{"id": uid, "name": name} for uid, name in people.items()]
        result["profiles"] = [
            {
                "name": item["guest_name"]
                if "guest_name" in item
                else people.get(item["person_id"], "Unavailable person"),
                **{k: item[k] for k in ("id", "person_id", "expires_at") if k in item},
            }
            for item in self.data["profiles"]
            if install in item["tablets"]
        ]
        return result

    def _authorize(self, session):
        # View checks the PIN locally before opening its settings drawer.
        # The server authenticates the signed device session, never a PIN or face.
        if (
            not session
            or not session.valid()
            or session.subscribed
            or session.reported
            or session.install_id not in self._tablets()
            or self.fleet.hass.loop.time() >= session.faces_until
        ):
            raise PermissionError

    async def request(self, session, msg):
        action = msg.get("action")
        if (
            not isinstance(action, str)
            or action not in FIELDS
            or msg.keys() - {"type", "id", "action"} - FIELDS[action]
            or (
                "revision" in msg
                and (type(msg["revision"]) is not int or msg["revision"] < 0)
            )
        ):
            raise ValueError
        async with self.lock:
            self._authorize(session)
            if self.data is None:
                raise RuntimeError
            await self._prune()
            self._authorize(session)
            if self.deleted:
                raise RuntimeError
            session.one_shot_until = 0
            session.faces_until = self.fleet.hass.loop.time() + 30
            install = session.install_id
            enabled = install in self.data["enabled"]
            if action not in ("status", "enable") and not enabled:
                raise PermissionError
            if action == "sync":
                if msg.get("model") != profiles.MODEL:
                    raise ValueError
                result = profiles.sync(self.data, install, msg.get("revision"))
                permissions = session.connection.user.permissions
                for item in result.get("profiles", ()):
                    entity = item.get("person_entity_id")
                    if entity and not permissions.check_entity(entity, POLICY_READ):
                        del item["person_entity_id"]
                return result
            if action == "status":
                return self._status(session)
            new = deepcopy(self.data)
            if action == "enable":
                if not enabled:
                    new["enabled"].append(install)
            elif action == "delete":
                uid = msg.get("profile_id")
                if not isinstance(uid, str) or not profiles.PROFILE_ID.fullmatch(uid):
                    raise ValueError
                new["profiles"] = [
                    item
                    for item in new["profiles"]
                    if item["id"] != uid or install not in item["tablets"]
                ]
                if new == self.data:
                    raise ValueError
            elif action == "enroll":
                if msg.get("revision") != self.data["revision"]:
                    raise Conflict
                people = self._people()
                uid = profiles.enroll(msg, new, people, int(time()))
                self._display(new["profiles"][-1], people)
            if self.data != new:
                await self._save(new)
            self._authorize(session)
            result = self._status(session)
            if action == "enroll":
                result["profile_id"] = uid
            return result


@ws.websocket_command(
    {
        "type": COMMAND,
        "action": object,
        **{p.Optional(key): object for key in set.union(*FIELDS.values())},
    }
)
@ws.async_response
async def handle(hass, connection, msg):
    await _dispatch(hass, connection, msg, lan=False)


@ws.websocket_command(
    {"type": PREFIX + "faces_lan", "key": object, "signature": object, "body": object}
)
@ws.async_response
async def handle_lan(hass, connection, msg):
    await _dispatch(hass, connection, msg, lan=True)


async def _dispatch(hass, connection, msg, *, lan):
    fleet = fleet_for(hass, connection, msg)
    if fleet is None:
        return
    session = fleet.sessions.get(connection)
    try:
        if lan:
            if not app_lan.direct_local(current_request.get()):
                raise PermissionError
            fleet.faces._authorize(session)
            if session.local_faces is None:
                raise PermissionError
            fields, encrypt = session.local_faces.open(msg)
            result = encrypt(await fleet.faces.request(session, fields))
        elif secure():
            result = {FEATURE: True, **await fleet.faces.request(session, msg)}
        else:
            raise PermissionError
    except PermissionError:
        connection.send_error(msg["id"], "not_authorized", "View face access denied.")
    except Conflict:
        connection.send_error(
            msg["id"], "stale_revision", "Review the enabled tablets again."
        )
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "Invalid View face request.")
    except Exception:  # noqa: BLE001 - Core logs the full request on unhandled errors.
        connection.send_error(
            msg["id"], "unavailable", "View face profiles are unavailable."
        )
    else:
        connection.send_result(msg["id"], result)
