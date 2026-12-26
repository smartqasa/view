"""One administrator request for one opted-in Managed tablet. Home Assistant never fetches a web link."""

import json
import re
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_hex
from urllib.parse import urlsplit

import probatio as p
from homeassistant.components import websocket_api as ws
from homeassistant.components.http import (
    KEY_HASS_REFRESH_TOKEN_ID,
    KEY_HASS_USER,
    HomeAssistantView,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.helpers.http import current_request

from .app_lan import direct_local, unique_fields
from .controls import DOMAIN
from .transport import PREFIX, fleet_for

LEASE_SECONDS = 7 * 60
CLAIM_SECONDS = 15
TRANSFER_SECONDS = 300
INSTALL_SECONDS = 120
MAX_BYTES = 200 * 1024 * 1024
FIELDS = {"package_name", "version_name", "version_code", "signer_sha256", "sha256", "size"}
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
PACKAGE = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+")
DIGEST = re.compile(r"[a-f0-9]{64}")
FAILURES = {
    "network",
    "blocked",
    "invalid",
    "too_large",
    "mismatch",
    "downgrade",
    "denied",
    "installer",
    "timeout",
    "cancelled",
}
TRANSFER = {"claimed", "downloading", "verifying"}


def public_link(value):
    """Restrict the original URL. Only Android resolves and checks each actual network peer."""
    if (
        type(value) is not str
        or len(value) > 2048
        or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::443)?/[A-Za-z0-9._~+/@-]+", value)
    ):
        return False
    url = urlsplit(value)
    host = url.hostname
    labels = host.split(".")
    return (
        len(host) <= 253
        and len(labels) > 1
        and all(DNS_LABEL.fullmatch(part) for part in labels)
        and re.fullmatch("[a-z]{2,63}", labels[-1]) is not None
        and labels[-1] not in ("localhost", "local", "lan", "home", "internal", "arpa", "onion")
        and url.path.lower().endswith(".apk")
        and all(part not in ("", ".", "..") for part in url.path[1:].split("/"))
    )


def valid_metadata(value):
    """The tablet returns an exact identity for this transfer."""
    if type(value) is not dict or value.keys() != FIELDS:
        return False
    return (
        valid_identity(value)
        and type(value["size"]) is int
        and 0 < value["size"] <= MAX_BYTES
        and type(value["sha256"]) is str
        and DIGEST.fullmatch(value["sha256"]) is not None
    )


def valid_identity(value):
    package = value["package_name"]
    version = value["version_name"]
    return (
        type(package) is str
        and len(package) <= 255
        and PACKAGE.fullmatch(package) is not None
        and not package.lower().startswith(("com.smartqasa.view", "com.android.", "android."))
        and package.lower()
        not in {
            "com.google.android.packageinstaller",
            "com.google.android.permissioncontroller",
            "com.google.android.gms",
            "com.google.android.gsf",
        }
        and type(version) is str
        and 0 < len(version) <= 120
        and version.isprintable()
        and bool(version.strip())
        and type(value["version_code"]) is int
        and 0 < value["version_code"] <= 9007199254740991
        and type(value["signer_sha256"]) is str
        and DIGEST.fullmatch(value["signer_sha256"]) is not None
    )


def active_user(hass, token_id, user_id, *, admin=False):
    token = hass.auth.async_get_refresh_token(token_id) if token_id else None
    return bool(
        token
        and token.user.id == user_id
        and token.user.is_active
        and not token.user.system_generated
        and (not admin or token.user.is_admin)
    )


REMOVAL = "managed_app_removal"
INSTALL = "managed_apk"
LIST_LIFETIME = 120
LIST_SECONDS = 30
ITEM_FIELDS = {"package_name", "version_name", "version_code", "signer_sha256", "item_id", "label"}
REMOVAL_ERRORS = {
    "blocked",
    "denied",
    "invalid",
    "mismatch",
    "installer",
    "timeout",
    "cancelled",
    "too_large",
    "in_use",
}
COMMITTED = {"installing", "removing"}
ACTIVE = TRANSFER | COMMITTED | {"offered", "listed", "linking"}
HEX_ID = re.compile("[a-f0-9]{32}")


def eligible(session):
    return (
        session
        and session.subscribed
        and session.permission_open
        and not session.phone_mode
        and session.valid()
        and session.fleet.channels.get(session.install_id) is session
        and session.fleet.entry.subentries[session.row_id].data["platform"] == "Android"
        and active_user(
            session.fleet.hass, session.connection.refresh_token_id, session.connection.user.id
        )
    )


def decode_list(raw):
    """No app names in command logs, exceptions, entity state or HA storage."""
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if (
        type(data) is not dict
        or data.keys() != {"apps"}
        or type(data["apps"]) is not list
        or len(data["apps"]) > 512
    ):
        raise ValueError
    apps = {}
    packages = set()
    for item in data["apps"]:
        if (
            type(item) is not dict
            or item.keys() != ITEM_FIELDS
            or type(item["item_id"]) is not str
            or not HEX_ID.fullmatch(item["item_id"])
            or item["item_id"] in apps
            or type(item["label"]) is not str
            or not 0 < len(item["label"]) <= 120
            or not item["label"].strip()
            or not item["label"].isprintable()
            or not valid_identity(item)
            or item["package_name"] in packages
        ):
            raise ValueError
        packages.add(item["package_name"])
        apps[item["item_id"]] = item
    return apps


@dataclass(slots=True, repr=False)
class Lease:
    session: object
    until: dict = field(default_factory=dict)
    target: str = field(default_factory=lambda: token_hex(16))

    @property
    def label(self):
        row = self.session.fleet.entry.subentries[self.session.row_id]
        device = self.session.fleet.device(row)
        return f"{device.name_by_user or device.name or row.title} · {device.id[-6:]}"


@dataclass(slots=True, repr=False)
class Job:
    operator: tuple
    operation: str
    until: float
    request_id: str = field(default_factory=lambda: token_hex(16))
    action_id: str = field(init=False)
    stage: str = "offered"
    url: str | None = None
    expected: dict | None = None
    progress: int | None = None
    error: str | None = None
    unbind: object = None
    apps: dict | None = None
    list_digest: str | None = None
    list_id: str | None = None
    item_id: str | None = None
    expires: float | None = None
    timer: object = None

    def __post_init__(self):
        # The administrator can cancel the same action across both transfer IDs.
        self.action_id = self.request_id

    @property
    def kind(self):
        return REMOVAL if self.operation in ("list", "uninstall") else INSTALL

    def clear(self):
        if self.unbind:
            self.unbind()
            self.unbind = None
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.apps = self.url = self.item_id = self.list_id = self.list_digest = None

    def fail(self, reason):
        self.clear()
        self.error = reason
        self.stage = "unconfirmed" if self.stage in COMMITTED else "failed"
        self.expected = None


class Manager:
    """One current operation per registration. Targets, results and grants live in RAM."""

    def __init__(self, fleet):
        self.fleet = fleet
        self.now = fleet.hass.loop.time
        self.leases = {}
        self.jobs = {}

    def event(self, install, job, *, cancel=False):
        session = self.leases[install].session
        session.connection.send_event(
            session.subscription,
            {
                "kind": job.kind + ("_cancel" if cancel else ""),
                "request_id": job.request_id,
            },
        )

    def end(self, install, reason, *, notify=True):
        job = self.jobs.get(install)
        if not job or job.stage not in ACTIVE:
            return
        lease = self.leases.get(install)
        if notify and lease and job.stage not in COMMITTED and lease.session.valid():
            self.event(install, job, cancel=True)
        job.fail(reason)

    def detach(self, session):
        lease = self.leases.get(session.install_id)
        if lease and lease.session is session:
            self.end(session.install_id, "denied", notify=False)
            del self.leases[session.install_id]

    def withdraw(self, install, kind, *, notify):
        lease = self.leases.get(install)
        if not lease or kind not in lease.until:
            return
        if (job := self.jobs.get(install)) and job.kind == kind:
            self.end(install, "denied", notify=notify)
        del lease.until[kind]
        lease.target = token_hex(16)
        if not lease.until:
            del self.leases[install]

    def refresh(self):
        for install, lease in list(self.leases.items()):
            if not eligible(lease.session):
                self.detach(lease.session)
                continue
            for kind, deadline in list(lease.until.items()):
                if self.now() >= deadline:
                    self.withdraw(install, kind, notify=True)
        for install, job in list(self.jobs.items()):
            if not self.fleet.row(install):
                job.clear()
                del self.jobs[install]
            elif job.stage in ACTIVE:
                if self.now() >= job.until:
                    self.end(install, "timeout")
                elif not active_user(self.fleet.hass, *job.operator, admin=True):
                    self.end(install, "denied")

    def state(self, session, kind, enabled):
        install = session.install_id
        if enabled is not True:
            self.withdraw(install, kind, notify=False)
            if enabled is not False:
                raise ValueError
            return
        if install not in self.leases:
            self.leases[install] = Lease(session)
        self.leases[install].until[kind] = self.now() + LEASE_SECONDS

    def snapshot(self, operator, list_id=None, *, local=False):
        devices = []
        response = {"devices": devices}
        for install, lease in self.leases.items():
            if local and not lease.session.local_apps:
                continue
            item = {
                "target": lease.target,
                "label": lease.label,
                "install": INSTALL in lease.until,
                "removal": REMOVAL in lease.until,
            }
            devices.append(item)
            if not (job := self.jobs.get(install)):
                continue
            if job.operator != operator:
                if job.stage in ACTIVE:
                    item["busy"] = True
                continue
            state = item["job"] = {
                "request_id": job.action_id,
                "operation": "install" if job.kind == INSTALL else job.operation,
                "stage": job.stage,
                "error": job.error,
                "progress": job.progress,
            }
            if job.stage == "installed":
                state.update(
                    package_name=job.expected["package_name"],
                    version_name=job.expected["version_name"],
                )
            if job.stage == "listed" and list_id == job.request_id:
                state["apps"] = [
                    {k: v for k, v in app.items() if k != "signer_sha256"}
                    for app in job.apps.values()
                ]
                state["seconds_left"] = max(0, int(job.until - self.now()))
        return response

    def admin(self, operator, data, *, local=False):
        action = data.pop("action", None)
        if action == "status" and data.keys() <= {"list_id"}:
            return self.snapshot(operator, data.get("list_id"), local=local)
        target = data.pop("target", None)
        install = next((key for key, item in self.leases.items() if item.target == target), None)
        if not install:
            raise PermissionError
        lease = self.leases[install]
        if local and not lease.session.local_apps:
            # A previously granted HTTPS-only permission never enables LAN operators.
            raise PermissionError
        previous = self.jobs.get(install)
        if action == "cancel" and data.keys() == {"request_id"}:
            if (
                not previous
                or previous.operator != operator
                or previous.action_id != data["request_id"]
                or previous.stage not in ACTIVE
                or previous.stage in COMMITTED
            ):
                raise PermissionError
            self.end(install, "cancelled")
            return self.snapshot(operator, local=local)
        if action == "install" and data.keys() == {"url"} and public_link(data["url"]):
            job = Job(operator, "inspect", self.now() + CLAIM_SECONDS, url=data["url"])
        elif action == "list" and not data:
            job = Job(operator, "list", self.now() + CLAIM_SECONDS)
        elif action == "uninstall" and data.keys() == {"list_id", "item_id"}:
            if (
                not previous
                or previous.operator != operator
                or previous.stage != "listed"
                or previous.request_id != data["list_id"]
                or data["item_id"] not in previous.apps
            ):
                raise PermissionError
            deadline = previous.until
            job = Job(
                operator,
                "uninstall",
                min(deadline, self.now() + CLAIM_SECONDS),
                list_id=previous.request_id,
                item_id=data["item_id"],
                expires=deadline,
            )
            previous.clear()
        else:
            raise ValueError
        if job.kind not in lease.until:
            raise PermissionError
        if previous and previous.stage in ACTIVE and action != "uninstall":
            if previous.stage != "listed" or previous.operator != operator:
                raise PermissionError
            self.end(install, "cancelled")
        self.jobs[install] = job
        self.event(install, job)
        return self.snapshot(operator, local=local)

    def follow_up(self, install, job):
        # The inspection reply goes out first. A disconnect, revocation or cancel
        # between the two events invalidates the original administrator request.
        self.refresh()
        if self.jobs.get(install) is not job or job.stage != "linking":
            return
        job.request_id = token_hex(16)
        job.operation = "install"
        job.stage = "offered"
        job.progress = None
        job.until = self.now() + CLAIM_SECONDS
        self.event(install, job)

    def claim(self, session, job):
        if job.stage != "offered":
            raise PermissionError
        job.stage = "claimed"
        if job.kind == INSTALL:
            job.until = self.now() + TRANSFER_SECONDS
            result = {"operation": job.operation, "url": job.url}
            if job.operation == "install":
                result["expected"] = job.expected
            return result
        job.until = min(self.now() + LIST_SECONDS, job.expires or float("inf"))
        if job.operation == "uninstall":
            return {"operation": "uninstall", "list_id": job.list_id, "item_id": job.item_id}

        @callback
        def receive(hass, connection, data):
            if job.unbind:
                job.unbind()
                job.unbind = None
            self.refresh()
            if (
                connection is not session.connection
                or job.stage != "claimed"
                or self.jobs.get(session.install_id) is not job
            ):
                return
            try:
                if len(data) > 524288 + 32 or not data.startswith(job.request_id.encode("ascii")):
                    raise ValueError
                job.apps = decode_list(data[32:])
                if session.local_apps:
                    job.list_digest = sha256(data[32:]).hexdigest()
            except (ValueError, OverflowError, RecursionError):
                job.fail("invalid")

        try:
            handler, job.unbind = session.connection.async_register_binary_handler(receive)
        except RuntimeError:
            job.fail("denied")
            raise PermissionError from None
        return {"operation": "list", "handler_id": handler}

    def commit(self, job, data):
        if job.stage not in TRANSFER or job.operation not in ("install", "uninstall"):
            raise PermissionError
        if job.operation == "install":
            if not valid_metadata(data["metadata"]) or data["metadata"] != job.expected:
                job.fail("mismatch")
                raise ValueError
            job.stage = "installing"
        else:
            if data["list_id"] != job.list_id or data["item_id"] != job.item_id:
                job.fail("mismatch")
                raise PermissionError
            job.stage = "removing"
        job.clear()
        job.until = self.now() + INSTALL_SECONDS
        return {"authorized": True}

    def report(self, install, job, data):
        stage = data.pop("stage")
        errors = FAILURES if job.kind == INSTALL else REMOVAL_ERRORS
        if stage == "failed" and data.keys() == {"error"} and data["error"] in errors:
            job.fail(data["error"])
            job.stage = "failed"
            return
        if job.operation == "list" and job.apps is not None and stage == "listed" and not data:
            job.stage = "listed"
            job.until = self.now() + LIST_LIFETIME
            job.timer = self.fleet.hass.loop.call_at(job.until, self.refresh)
            return
        if (
            job.operation == "uninstall"
            and job.stage == "removing"
            and stage == "uninstalled"
            and not data
        ):
            job.stage = "uninstalled"
            return
        if job.kind == INSTALL:
            if (
                stage == "downloading"
                and job.stage in ("claimed", "downloading")
                and data.keys() <= {"progress"}
            ):
                value = data.get("progress", job.progress)
                if "progress" not in data or (
                    type(value) is int and (job.progress or 0) <= value <= 100
                ):
                    job.stage, job.progress = stage, value
                    return
            if stage == "verifying" and job.stage in TRANSFER and not data:
                job.stage = stage
                return
            if data.keys() == {"metadata"} and valid_metadata(data["metadata"]):
                if stage == "inspected" and job.operation == "inspect" and job.stage in TRANSFER:
                    job.stage = "linking"
                    job.expected = data["metadata"]
                    self.fleet.hass.loop.call_soon(self.follow_up, install, job)
                    return
                if (
                    stage == "installed"
                    and job.stage == "installing"
                    and data["metadata"] == job.expected
                ):
                    job.stage = stage
                    job.expected = {
                        key: job.expected[key] for key in ("package_name", "version_name")
                    }
                    return
        job.fail("invalid")
        raise ValueError

    def receive(self, session, command, data):
        install = session.install_id
        kind = REMOVAL if command.startswith("apk_removal_") else INSTALL
        if command.endswith("_state"):
            self.state(session, kind, data["enabled"])
            return None
        lease = self.leases.get(install)
        job = self.jobs.get(install)
        if (
            not lease
            or lease.session is not session
            or kind not in lease.until
            or not job
            or job.kind != kind
            or job.request_id != data.pop("request_id")
            or job.stage not in ACTIVE
            or job.stage in ("listed", "linking")
        ):
            raise PermissionError
        if command.endswith("_claim"):
            return self.claim(session, job)
        if job.stage == "offered":
            raise PermissionError
        if command.endswith("_commit"):
            return self.commit(job, data)
        # Never expose a binary list to an operator before the tablet attests its bytes.
        if (
            session.local_apps
            and command == "apk_removal_result"
            and data["stage"] == "listed"
            and (not job.list_digest or data.pop("list_sha256", None) != job.list_digest)
        ):
            job.fail("mismatch")
            raise ValueError
        self.report(install, job, data)
        return None


class AppsView(HomeAssistantView):
    """Same-origin, authenticated administrator requests. Inventory never crosses the HA event bus."""

    url = "/api/smartqasa_view/v1/apps"
    name = "api:smartqasa_view:apps"
    max_body_size = 4096

    def __init__(self, hass):
        self.hass = hass

    async def post(self, request):
        user = request[KEY_HASS_USER]
        token_id = request.get(KEY_HASS_REFRESH_TOKEN_ID)
        operator = (token_id, user.id)
        local = not request.secure
        origins = request.headers.getall("Origin", [])
        if local and (not direct_local(request) or not origins):
            return self.json_message(
                "Use this home’s HTTPS address or open View apps on its trusted local network.",
                403,
                "secure_required",
            )
        if (origins and origins != [f"{request.scheme}://{request.host}"]) or not active_user(
            self.hass, *operator, admin=True
        ):
            return self.json_message("Administrator required.", 403, "not_authorized")
        try:
            if request.content_type != "application/json" or request.query_string:
                raise ValueError
            payload = json.loads(
                (await request.read()).decode("utf-8"), object_pairs_hook=unique_fields
            )
            if type(payload) is not dict or any(type(v) is not str for v in payload.values()):
                raise ValueError
            entry = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, DOMAIN)
            if not entry or entry.state is not ConfigEntryState.LOADED:
                return self.json_message("SmartQasa View is unavailable.", 503, "unavailable")
            if not active_user(self.hass, *operator, admin=True):
                raise PermissionError
            manager = entry.runtime_data.managed
            manager.refresh()
            result = manager.admin(operator, payload, local=local)
        except (ValueError, OverflowError, RecursionError):
            return self.json_message("Check the request and APK link.", 400, "invalid_apk")
        except PermissionError:
            return self.json_message(
                "Check the tablet connection, permission and selection.", 403, "not_authorized"
            )
        return self.json(
            result, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        )


@callback
def handle(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    request = current_request.get()
    manager = fleet.managed
    command = msg["type"].removeprefix(PREFIX)
    local = command == "apk_local"
    if request is None or not (direct_local(request) if local else request.secure):
        connection.send_error(
            msg["id"],
            "secure_required",
            "Use HTTPS or signed app management on the trusted LAN.",
        )
        return
    try:
        manager.refresh()
        session = fleet.sessions.get(connection)
        if not eligible(session):
            raise PermissionError
        if local:
            if not session.local_apps:
                raise PermissionError
            command, data = session.local_apps.verify(msg["body"], msg["signature"])
            if command not in LOCAL_SCHEMAS:
                raise ValueError
            data = LOCAL_SCHEMAS[command](data)
        else:
            data = {k: v for k, v in msg.items() if k not in ("id", "type")}
        result = manager.receive(session, command, data)
        if local:
            result = session.local_apps.reply(msg["body"], result)
    except PermissionError:
        connection.send_error(
            msg["id"], "not_authorized", "Check permissions, connection and request."
        )
    except (ValueError, OverflowError, RecursionError, p.Invalid):
        connection.send_error(msg["id"], "invalid_apk", "Check the app and its signed identity.")
    else:
        connection.send_result(msg["id"], result)


SCHEMAS = {
    "apk_state": {"enabled": object},
    "apk_claim": {"request_id": str},
    "apk_commit": {"request_id": str, "metadata": object},
    "apk_result": {
        "request_id": str,
        "stage": str,
        p.Optional("progress"): object,
        p.Optional("error"): str,
        p.Optional("metadata"): object,
    },
    "apk_removal_state": {"enabled": object},
    "apk_removal_claim": {"request_id": str},
    "apk_removal_commit": {"request_id": str, "list_id": str, "item_id": str},
    "apk_removal_result": {"request_id": str, "stage": str, p.Optional("error"): str},
}
LOCAL_SCHEMAS = {name: p.Schema(fields, required=True) for name, fields in SCHEMAS.items()}
LOCAL_SCHEMAS["apk_removal_result"] = p.Schema(
    {**SCHEMAS["apk_removal_result"], p.Optional("list_sha256"): str}, required=True
)


def register(hass):
    hass.http.register_view(AppsView(hass))
    for name, fields in {
        **SCHEMAS,
        "apk_local": {"body": str, "signature": str},
    }.items():

        @callback
        @ws.websocket_command({"type": PREFIX + name, **fields})
        def dispatch(hass, connection, msg):
            handle(hass, connection, msg)

        ws.async_register_command(hass, dispatch)
