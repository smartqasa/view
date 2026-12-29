"""SmartQasa View owns one native device per enrolled installation."""

from collections import Counter
from datetime import timedelta
from itertools import count
from pathlib import Path
from types import MappingProxyType

from homeassistant.components import websocket_api
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryState,
    ConfigSubentry,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import slugify

from . import (
    android_auto,
    app_lan,
    camera_popup,
    enrollment,
    faces,
    managed,
    phone,
    tracking,
)
from .capture import claim
from .controls import (
    CAPTURE,
    CONNECTION_DIAGNOSTICS,
    DOMAIN,
    FACE_CONTROL,
    FINDER,
    IMAGE,
    KIOSK_STATE,
    SENSOR_UPDATES,
    ConnectionDiagnostics,
    Report,
    is_app_version,
)
from .entity import MIRRORED_READINGS
from .notification_receipts import (
    Notifications,
    notification_action,
    notification_cleared,
    notification_status,
)
from .panel import setup_panel, setup_resources
from .telemetry import BATTERY, PHONE_CORE, STATUS_AGE, Batch, SensorUpdate, stamp
from .transport import (
    RETAIN_BATTERY,
    RETAIN_PHONE,
    challenge,
    confirm,
    open_session,
    read_permissions,
    report_status,
    scan_tag,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.NOTIFY,
    Platform.DEVICE_TRACKER,
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.UPDATE,
)


OPTIONAL_ENTITIES = {"find_phone": "button", "stop_ring": "button", "tracker": "device_tracker"}

TABLET_COMMANDS = tracking.COMMANDS | {CAPTURE}
TABLET_OPTIONAL = TABLET_COMMANDS | tracking.ENTITIES | {
    "tracker", IMAGE, "last_successful_notification", "last_connection_error",
}


def _default_options(item, phone_diagnostic):
    """Accept only Core's exact exposure defaults and the phone sensor's own precision."""
    for domain, settings in item.options.items():
        if (
            domain in {"conversation", "cloud.alexa", "cloud.google_assistant"}
            and len(settings) == 1
            and settings.get("should_expose") is False
        ):
            continue
        if (
            phone_diagnostic and domain == "sensor" and item.domain == "sensor"
            and len(settings) == 1
        ):
            value = settings.get("suggested_display_precision")
            name = (item.translation_key or "").removeprefix("diag_")
            if type(value) is int and value == phone.default_precision(name):
                continue
        return False
    return bool(item.options)


def stock_entity(item, row, device_id, *, phone_diagnostic=False, check_id=True):
    """Only fold an unmodified, enabled entity still bound to this installation."""
    label = " ".join(filter(None, (row.data["name"], item.object_id_base)))
    return (
        item.config_subentry_id == row.subentry_id
        and item.device_id == device_id
        and (not check_id or item.entity_id == f"{item.domain}.{slugify(label)}")
        and not (
            item.disabled
            or item.hidden
            or item.name
            or item.icon
            or item.area_id
            or any(isinstance(alias, str) for alias in item.aliases)
            or item.labels
            or item.categories
            or (item.options and not _default_options(item, phone_diagnostic))
            or item.device_class
        )
    )


def software_version(data):
    return f"{data['platform']} {data['os_version']} · View {data['app_version']}"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    for command in (
        challenge,
        open_session,
        report_status,
        scan_tag,
        enrollment.provision_tablet,
        android_auto.auto_list,
        android_auto.auto_save,
        android_auto.auto_get,
        android_auto.auto_tap,
        confirm,
        claim,
        notification_action,
        notification_cleared,
        notification_status,
    ):
        websocket_api.async_register_command(hass, command)
    camera_popup.register(hass)
    faces.register(hass)
    managed.register(hass)
    await setup_resources(hass)
    return True


def _suite_present(root: Path) -> bool:
    """Recognize installed Suite assets for appearance only, never for authorization."""
    try:
        if not (root / "smartqasa/packages/configuration.yaml").is_file():
            return False
        with (root / "www/smartqasa/portal/edition.txt").open("rb") as marker:
            return marker.read(32).strip() in {b"home", b"community", b"pro"}
    except OSError:
        return False


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    entry.runtime_data = fleet = Fleet(hass, entry)
    fleet.suite = await hass.async_add_executor_job(_suite_present, Path(hass.config.config_dir))
    fleet.app_signer = await app_lan.load_signer(hass, entry)
    await fleet.faces.setup()
    fleet.enrollment = enrollment.Enrollment(hass)
    await fleet.enrollment.setup(entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    fleet.start()
    await setup_panel(hass, entry)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await faces.remove(hass, entry)
    await app_lan.key_store(hass, entry).async_remove()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.faces.close()


async def async_remove_config_entry_device(hass, entry, device_entry):
    row = entry.subentries.get(device_entry.config_subentry_id)
    if (
        not row
        or device_entry.config_entry_id != entry.entry_id
        or (DOMAIN, row.unique_id) not in device_entry.identifiers
    ):
        return False
    hass.config_entries.async_remove_subentry(entry, row.subentry_id)
    return True


class Fleet:
    """Config subentries hold identities and capabilities. Live grants exist only in memory."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.platforms = []
        self.entities = {}
        self.captures = {}
        self.notifications = Notifications()
        self.batches = {}
        self.channels = {}
        self.sessions = {}
        self.challenges = {}
        self.suite = False
        self.app_signer = None
        self.managed = managed.Manager(self)
        self.faces = faces.Faces(self)
        self.challenge_order = count(1)
        self._pending = None
        self._dirty = set()
        self._full = False
        self._by_install = {}
        self._stopped = False

    def row(self, install):
        return next(
            (r for r in self.entry.subentries.values() if r.unique_id == install), None
        )

    @staticmethod
    def native(row):
        """Never reinterpret stored registration choices as live control grants."""
        return (
            row.subentry_type == "registration"
            and not row.data.keys() & {"maintenance", "capture", "finder", "reboot"}
        )

    def device(self, row):
        if row is None or not self.native(row):
            return None
        device = dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, row.unique_id), self.entry.entry_id
        )
        if device and device.config_subentry_id == row.subentry_id:
            return device
        return None

    def _create(self, row):
        data = row.data
        dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            config_subentry_id=row.subentry_id,
            identifiers={(DOMAIN, row.unique_id)},
            name=data["name"],
            model=data["model"],
            manufacturer=data["manufacturer"],
            sw_version=software_version(data),
        )

    @callback
    def enroll(self, install, owner, meta):
        # The fingerprint ledger survives row deletion, even while the entry is unloaded.
        # A retry can retrieve a live row but cannot recreate a retired installation.
        row = ConfigSubentry(
            subentry_type="registration",
            unique_id=install,
            title=meta["name"],
            data=MappingProxyType(
                {
                    **meta,
                    "owner": owner,
                    "default_title": meta["name"],
                }
            ),
        )
        manager = self.hass.config_entries
        manager.async_update_entry(
            self.entry,
            data={"issued": [*self.entry.data.get("issued", ()), install]},
        )
        manager.async_add_subentry(self.entry, row)
        self._create(row)
        self.schedule()
        return row

    @callback
    def start(self):
        self.entry.async_on_unload(self.stop)
        self.entry.async_on_unload(
            async_dispatcher_connect(
                self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._entry_changed
            )
        )
        for event in (
            dr.EVENT_DEVICE_REGISTRY_UPDATED,
            er.EVENT_ENTITY_REGISTRY_UPDATED,
        ):
            self.entry.async_on_unload(
                self.hass.bus.async_listen(event, self._registry_changed)
            )
        self.entry.async_on_unload(
            async_track_time_interval(self.hass, self.schedule, timedelta(seconds=10))
        )
        for row in self.entry.subentries.values():
            if not self.native(row):
                continue
            self.batches[row.unique_id] = Batch.from_registration(row.data)
            if device := self.device(row):
                self._group_readings(row, device)
            else:
                self._create(row)
        self._refresh()

    def _group_readings(self, row, device):
        """Hide untouched mirrors on first grouping. Keep their state and history active."""
        if row.data.get("phone_personal"):
            return
        registry = er.async_get(self.hass)
        entries = {
            item.unique_id.removeprefix(f"{row.unique_id}_"): item
            for item in er.async_entries_for_device(registry, device.id)
            if item.config_entry_id == self.entry.entry_id
            and item.config_subentry_id == row.subentry_id
            and item.platform == DOMAIN
        }
        for key in MIRRORED_READINGS & entries.keys():
            item = entries.get(f"diag_{key}")
            # Already grouped rows with Core's default exposure options used
            # to be skipped. Respect any custom options or explicit unhide.
            if (
                item and not entries[key].hidden and not entries[key].disabled
                and (item.original_name == item.object_id_base or item.options)
                and stock_entity(item, row, device.id)
            ):
                registry.async_update_entity(
                    item.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
                )

    def _empty_optional(self, entity):
        """Decide only presentation. Keep actual readings, grants and services intact."""
        row = self.entry.subentries.get(entity.row_id)
        if not row or row.data.get("phone_personal") is not False:
            return None
        if entity.key in TABLET_COMMANDS and not entity.report.connected:
            # A disconnected tablet did not withdraw a previously granted control.
            return None
        if entity.key == "last_connection_error":
            # "unavailable" is itself a valid Android error code.
            return entity.native_value in (None, "none")
        if entity.key == "high_accuracy_reason" and entity.report.tracking_state.get("mode") == "off":
            return True
        return not entity.available

    def sync_visibility(self, entity):
        if entity.key not in TABLET_OPTIONAL or not entity._registered:
            return
        hidden = self._empty_optional(entity)
        if hidden is None:
            return
        registry = er.async_get(self.hass)
        item = registry.async_get(entity.entity_id)
        if (
            not item or item.id != entity.registry_entry.id
            or item.hidden == hidden or item.disabled
        ):
            return
        if hidden:
            row = self.entry.subentries[entity.row_id]
            # Command availability follows the tablet, independent of the
            # entity ID used by automations. Respect explicit display choices.
            if stock_entity(
                item, row, entity.device_id,
                phone_diagnostic=entity.key.startswith("diag_"),
                check_id=entity.key not in TABLET_COMMANDS,
            ):
                registry.async_update_entity(
                    item.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
                )
        elif item.hidden_by is er.RegistryEntryHider.INTEGRATION:
            registry.async_update_entity(item.entity_id, hidden_by=None)

    @callback
    def _entry_changed(self, change, entry):
        if entry is self.entry:
            self.schedule()

    @callback
    def _registry_changed(self, event):
        if event.event_type == dr.EVENT_DEVICE_REGISTRY_UPDATED:
            self.schedule()
        elif event.data.get("action") == "update":
            item = er.async_get(self.hass).async_get(event.data["entity_id"])
            if item and item.config_entry_id == self.entry.entry_id:
                if (
                    event.data["changes"].get("hidden_by") and not item.hidden
                    and (entity := self.entities.get(item.unique_id))
                    and (
                        entity.key.startswith("diag_") and entity.key[5:] in MIRRORED_READINGS
                        or entity.key in TABLET_OPTIONAL and self._empty_optional(entity)
                    )
                ):
                    # An explicit unhide while the reading is still empty (or a
                    # mirror) survives future reports and restarts. Normal data
                    # arrival never stores a choice or a reading.
                    er.async_get(self.hass).async_update_entity_options(
                        item.entity_id, DOMAIN, {"visible": True}
                    )
                self.schedule()

    @callback
    def stop(self):
        self._stopped = True
        for session in list(self.sessions.values()):
            session.close("unavailable")
        for _, timer, _ in self.challenges.values():
            timer.cancel()
        self.challenges.clear()
        self.batches.clear()
        self.notifications.deliveries.clear()
        if self._pending:
            self._pending.cancel()

    @callback
    def schedule(self, _event=None, *, install=None):
        if install is None:
            self._full = True
        else:
            self._dirty.add(install)
        if not self._stopped and not self._pending:
            self._pending = self.hass.loop.call_soon(self._refresh)

    def report(self, row):
        install = row.unique_id
        batch = self.batches.get(install)
        values = dict(batch.current()) if batch else {}
        session = self.channels.get(install)
        connected = bool(session and session.valid())
        # An earlier subscription's status cannot arm a replacement socket.
        if not connected or not batch or session.protection_stamp != batch.last:
            for key in KIOSK_STATE:
                values.pop(key, None)
        for key in list(values):
            entity = self.entities.get(f"{install}_diag_{key}")
            if entity and not entity.linked:
                del values[key]
        if "last_check_in" not in values:
            values.clear()
        image = self.entities.get(f"{install}_{IMAGE}")
        state = {}
        if connected and session.tracking_until > self.hass.loop.time():
            state.update(session.tracking)
        sensor_frequency = None
        if (
            connected
            and session.sensor_until > self.hass.loop.time()
            and (
                session.sensor_background
                or batch
                and session.sensor_foreground == batch.last
                and "display_mode" in values
            )
        ):
            sensor_frequency = session.sensor_frequency
        if batch and batch.fix_accuracy is not None:
            state.update(
                location_accuracy=batch.fix_accuracy,
                last_location_update=batch.fix,
                location_source=batch.location_source,
            )
            if batch.address and "phone_geocoded_location" in row.data.get(
                "phone_sensors", ()
            ):
                state["address"] = batch.address
        notify = self.entities.get(f"{install}_notify")
        can_test = bool(
            connected and session.notification_feedback and notify and notify.linked
        )
        return Report(
            connected=connected,
            known=set(row.data.get("known", ())),
            values=values,
            capabilities=set(row.data.get("control_groups", ())),
            location=batch.position if batch else None,
            zone_ids=batch.zone_ids if batch else None,
            tracking_state=state,
            tracking_capable=bool(row.data.get(tracking.FEATURE)),
            connection_capable=bool(row.data.get(CONNECTION_DIAGNOSTICS)),
            connection=session.live_diagnostics if connected else None,
            test_notification=can_test,
            last_notification=session.last_notification if can_test else None,
            sensor_capable=bool(row.data.get(SENSOR_UPDATES)),
            sensor_frequency=sensor_frequency,
            permissions=session.permissions if connected else frozenset(),
            admin_ready=bool(
                connected and batch and batch.last and session.admin_stamp == batch.last
            ),
            face_state=session.face_state if connected and self.faces.data is not None else None,
            image_enabled=image is None or image.linked,
            retained=dict(batch.retained) if batch else {},
            reading_times=batch.reading_times(
                self.entry.options.get("every_report", False)
            )
            if batch
            else {},
        )

    @callback
    def accept(self, session, msg):
        batch = self.batches.setdefault(session.install_id, Batch())
        channel = self.channels.get(session.install_id)
        row = self.entry.subentries[session.row_id]
        if session is not channel and ("permissions" in msg or msg.get("status") is not None):
            # One-shot sockets may carry location, background samples or withdrawals only.
            raise ValueError
        if session is channel and "status" in msg and "permissions" not in msg:
            # A withdrawal may omit the grants. Never renew authority by omission.
            msg = {**msg, "permissions": None}
        previous_permissions = channel.permissions if channel else None
        refresh = bool(
            msg.keys()
            & {"permissions", "status", SENSOR_UPDATES, CONNECTION_DIAGNOSTICS}
        )
        if channel and refresh:
            # A refresh between ticks must not rescue an expired pending request.
            self._invalidate(row)
            if "status" in msg:
                channel.protection_stamp = channel.admin_stamp = None
                channel.face_state = None
        status = msg.get("status")
        selected = None
        selection_stamp = None
        sensors = None
        try:
            if FACE_CONTROL in msg and (
                session is not channel
                or row.data["platform"] != "Android"
                or session.phone_sensors
                or not isinstance(status, dict)
                or status.get("display_mode") != "Kiosk"
                or msg[FACE_CONTROL] not in ("on", "off", "blocked")
            ):
                raise ValueError
            if SENSOR_UPDATES in msg:
                if row.data["platform"] != "Android":
                    raise ValueError
                sensors = SensorUpdate.parse(
                    msg[SENSOR_UPDATES], status, row.data, batch.replay_floor
                )
                if sensors.sampled:
                    # A sample can arrive on a one-shot socket. It cannot renew
                    # administrative grants or change location policy with it.
                    if (
                        session.order < batch.reading_source
                        or session is not channel
                        and session.order < batch.sample_order
                        or msg.keys() - {"id", "type", SENSOR_UPDATES}
                        or channel
                        and channel.sensor_until > self.hass.loop.time()
                        and not channel.sensor_background
                        and session is not channel
                    ):
                        raise ValueError
                elif session is not channel:
                    raise ValueError
                if not sensors.enabled:
                    if RETAIN_BATTERY in msg or RETAIN_PHONE in msg:
                        raise ValueError
                    msg = {**msg, "status": None}
            diagnostics = None
            if CONNECTION_DIAGNOSTICS in msg:
                if session is not channel or row.data["platform"] != "Android":
                    raise ValueError
                diagnostics = ConnectionDiagnostics.parse(msg[CONNECTION_DIAGNOSTICS])
                if (
                    diagnostics
                    and "status" in msg
                    and status is None
                    and RETAIN_BATTERY not in msg
                ):
                    raise ValueError
            settings = None
            if tracking.FEATURE in msg:
                if session is not channel or row.data["platform"] != "Android":
                    raise ValueError
                settings = tracking.state(msg[tracking.FEATURE])
            location = msg.get("location")
            if isinstance(location, dict):
                if session.order < batch.location_epoch:
                    raise ValueError
                if "source" in location and (
                    not isinstance(location["source"], str)
                    or location["source"] not in tracking.SOURCES
                ):
                    raise ValueError
                policy = settings or (channel.tracking if channel else {})
                mode = policy.get("mode")
                if mode and (
                    mode == "off" or (mode == "zones") != ("zones" in location)
                ):
                    raise ValueError
                if "zones" in location:
                    ids = location["zones"]
                    if (
                        "address" in location
                        or not isinstance(ids, list)
                        or len(ids) > 512
                        or not all(
                            tracking.allowed_zone(self.hass, session.connection.user, z)
                            for z in ids
                        )
                        or len(ids) != len(set(ids))
                    ):
                        raise ValueError
                if "address" in location:
                    phone.reading("phone_geocoded_location", location["address"])
            readings = {}
            if isinstance(status, dict) and "phone_sensors" in status:
                if not session.phone_sensors or status.get("display_mode") != "Phone":
                    raise ValueError
                status = dict(status)
                extra = status.pop("phone_sensors")
                if (
                    status.pop("phone_sensors_v2", None) is not True
                    or not isinstance(extra, dict)
                    or not extra.keys() <= phone.PHONE_READINGS
                ):
                    raise ValueError
                # A rejected reading can never expand a grant. Validate the
                # selection and its ordering independently of sibling values.
                if session.order < batch.reading_source:
                    raise ValueError
                selection_stamp = stamp(
                    status.get("last_check_in"), STATUS_AGE, batch.replay_floor
                )
                selected = set(extra)
                readings = {
                    key: phone.reading(key, value)
                    for key, value in extra.items()
                    if value is not None
                }
                msg = {**msg, "status": status}
            if (
                session.order < batch.version_source
                and isinstance(status, dict)
                and "view_installed" in status
                and status["view_installed"] != row.data["app_version"]
            ):
                # A superseded socket cannot undo a newer signed version, even
                # with a later client clock. Other partial reports remain valid.
                raise ValueError
            if status is not None and not isinstance(msg.get("permissions"), dict):
                raise ValueError
            if "permissions" in msg:
                grants = (
                    read_permissions(msg["permissions"])
                    if msg["permissions"] is not None
                    else frozenset()
                )
            if RETAIN_BATTERY in msg and not (
                msg[RETAIN_BATTERY] is True
                and "status" in msg
                and status is None
                and session is channel
                and not session.reported
                and isinstance(msg.get("permissions"), dict)
                and "reboot" not in grants
            ):
                raise ValueError
            if RETAIN_PHONE in msg:
                keep = msg[RETAIN_PHONE]
                if (
                    RETAIN_BATTERY not in msg
                    or row.data["platform"] != "Android"
                    or not isinstance(keep, list)
                    or len(keep) > len(phone.PHONE_READINGS)
                    or any(
                        type(key) is not str or key not in phone.PHONE_READINGS
                        for key in keep
                    )
                    or len(keep) != len(set(keep))
                ):
                    raise ValueError
            if (
                "status" in msg
                or "location" in msg
                or (
                    "permissions" not in msg
                    and sensors is None
                    and CONNECTION_DIAGNOSTICS not in msg
                )
            ):
                batch.accept(msg)
        except (ValueError, OverflowError):
            # Honor withdrawals even if another supplied field is malformed.
            if session is channel and (
                CONNECTION_DIAGNOSTICS in msg or "status" in msg
            ):
                session.set_diagnostics(None)
            if tracking.FEATURE in msg:
                session.tracking = {}
                session.tracking_until = 0.0
            if "permissions" in msg:
                session.grants = frozenset()
            if SENSOR_UPDATES in msg:
                session.sensor_frequency = None
                session.sensor_background = False
                session.sensor_until = 0.0
            if "status" in msg:
                batch.values.clear()
                if status is None:
                    # A malformed background request must never mask an opt-out.
                    data = dict(row.data)
                    batch.reading_source = max(batch.reading_source, session.order)
                    batch.update_readings(data, {})
                    if data != row.data:
                        self.hass.config_entries.async_update_subentry(
                            self.entry, row, data=data
                        )
                elif selected is not None and selection_stamp is not None:
                    # This is a reduction of previously accepted readings only.
                    # Never treat a failed report as a fresh observation.
                    data = dict(row.data)
                    remaining = set(data.get("phone_sensors", ())) & selected
                    keep = {key for key in remaining if extra[key] is not None}
                    batch.restrict_readings(data, PHONE_CORE | keep)
                    if "phone_sensors" in data:
                        self._phone_choices(
                            row, data, remaining, session.device_id
                        )
                    if data != row.data:
                        batch.reading_source = session.order
                        batch.last = selection_stamp
                        data["withdrawal_replay_floor"] = selection_stamp.isoformat()
                        self.hass.config_entries.async_update_subentry(
                            self.entry, row, data=data
                        )
                if channel:
                    channel.grants -= {"reboot"}
            if "location" in msg and msg["location"] is None:
                batch.clear_location()
            self._invalidate(row)
            self.schedule()
            raise
        session.reported = True
        if session is channel and (CONNECTION_DIAGNOSTICS in msg or "status" in msg):
            session.set_diagnostics(diagnostics)
            if diagnostics and not row.data.get(CONNECTION_DIAGNOSTICS):
                # Only persist discovery. Values and opt-ins belong to this subscription.
                self.hass.config_entries.async_update_subentry(
                    self.entry, row, data={**row.data, CONNECTION_DIAGNOSTICS: True}
                )
                row = self.entry.subentries[session.row_id]
                self.schedule()
        if settings is not None:
            if settings["mode"] != session.tracking.get("mode"):
                batch.location_epoch = session.order
            session.tracking = settings
            session.tracking_until = self.hass.loop.time() + STATUS_AGE.total_seconds()
            if (
                settings["mode"] == "off"
                or (settings["mode"] == "zones" and batch.position is not None)
                or (settings["mode"] != "zones" and batch.zone_ids is not None)
            ):
                batch.clear_location()
            data = dict(row.data)
            if settings["mode"] != "off" and not data.get(tracking.FEATURE):
                data[tracking.FEATURE] = True
                registry = er.async_get(self.hass)
                for name in tracking.ACCURACY:
                    domain = "binary_sensor" if name.endswith("_mode") else "sensor"
                    uid = f"{session.install_id}_diag_{name}"
                    eid = registry.async_get_entity_id(domain, DOMAIN, uid)
                    item = registry.async_get(eid) if eid else None
                    if (
                        item
                        and item.disabled_by is er.RegistryEntryDisabler.INTEGRATION
                    ):
                        registry.async_update_entity(eid, disabled_by=None)
                        self.entities.pop(uid, None)
                self._by_install.pop(session.install_id, None)
            if settings["mode"] != "exact" or "phone_geocoded_location" not in (
                selected if selected is not None else data.get("phone_sensors", ())
            ):
                batch.address = None
                batch.restrict_readings(
                    data,
                    (PHONE_CORE | phone.PHONE_READINGS) - {"phone_geocoded_location"},
                )
                readings.pop("phone_geocoded_location", None)
            if data != row.data:
                self.hass.config_entries.async_update_subentry(
                    self.entry, row, data=data
                )
                row = self.entry.subentries[session.row_id]
        if "permissions" in msg:
            session.set_permissions(grants)
        if sensors is not None:
            if "status" in msg:
                session.sensor_foreground = batch.last if status is not None else None
            row = self._sensor_update(row, session, channel, batch, sensors)
        elif "status" in msg and channel:
            channel.sensor_foreground = None
            channel.sensor_frequency = None
            channel.sensor_background = False
            channel.sensor_until = 0.0
        if "status" in msg:
            kiosk = batch.values.get("display_mode") == "Kiosk"
            if channel:
                if status is not None:
                    channel.phone_mode = session.phone_sensors or not kiosk
                    if channel.phone_mode:
                        self.managed.detach(channel)
                if (
                    kiosk and session is channel and not channel.phone_mode
                    and batch.last >= channel.opened - timedelta(seconds=30)
                ):
                    channel.admin_stamp = batch.last
                    channel.face_state = msg.get(FACE_CONTROL)
                if not channel.admin_stamp or "view_remote_updates" not in batch.values:
                    channel.grants -= {"reboot"}
            if (
                session is channel
                and row.data["platform"] == "Android"
                and session.admin_stamp
                and KIOSK_STATE <= batch.values.keys()
            ):
                session.protection_stamp = batch.last
            else:
                for key in KIOSK_STATE:
                    batch.values.pop(key, None)
            data = dict(row.data)
            if status is None or session.order >= batch.reading_source:
                batch.reading_source = max(batch.reading_source, session.order)
                if RETAIN_BATTERY in msg:
                    # This is a mask, never a source of readings or a new check-in.
                    allowed = (
                        PHONE_CORE | set(msg[RETAIN_PHONE])
                        if RETAIN_PHONE in msg
                        else set()
                    )
                    if sensors is not None:
                        allowed.update(("last_check_in", "interactive"))
                    batch.restrict_readings(data, allowed)
                    if RETAIN_PHONE in msg and "phone_sensors" in data:
                        selected = set(data["phone_sensors"]) & allowed
                else:
                    keys = BATTERY if selected is None else BATTERY | PHONE_CORE
                    if sensors is not None and status is not None:
                        keys = keys | {"last_check_in", "interactive"}
                        if sensors.trigger:
                            readings.update(sensors.history(batch.last))
                    for key in keys & batch.values.keys():
                        entity = self.entities.get(f"{session.install_id}_diag_{key}")
                        if not entity or entity.linked:
                            if key == "view_installed" and not is_app_version(
                                batch.values[key]
                            ):
                                continue
                            readings[key] = batch.values[key]
                    heartbeat = (
                        status is not None
                        and sensors is not None
                        and not sensors.trigger
                    )
                    batch.update_readings(data, readings, partial=heartbeat)
                if selected is not None:
                    self._phone_choices(
                        row, data, selected, session.device_id
                    )
                if status is not None:
                    data["phone_personal"] = not kiosk
            batch.record_version(
                data, session.order, batch.values.get("view_installed")
            )
            groups = set(data.get("control_groups", ()))
            if kiosk:
                if session is channel and session.face_state is not None:
                    groups.add(FACE_CONTROL)
                if "view_remote_maintenance" in batch.values:
                    groups.add("maintenance")
                if "dashboard_capture" in batch.values:
                    groups.add("capture")
                if (
                    data["platform"] == "Android"
                    and "view_remote_updates" in batch.values
                ):
                    groups.add("managed")
            data["control_groups"] = sorted(groups)
            known = set(data.get("known", ()))
            new_keys = set(batch.values)
            if not kiosk:
                new_keys -= {"dashboard_capture", "view_remote_maintenance"}
            data["known"] = sorted(known | new_keys)
            if data != row.data:
                self.hass.config_entries.async_update_subentry(
                    self.entry, row, data=data
                )
        self.sync_optional(session, msg)
        if refresh:
            # Even a second report in this loop turn cannot undo revocation.
            self._invalidate(
                self.entry.subentries[row.subentry_id], new_status="status" in msg
            )
        # Registration, grants, tracking and capability changes require
        # reconciliation. Ordinary readings affect only this installation.
        if (
            row is self.entry.subentries.get(session.row_id)
            and "location" not in msg
            and (not channel or previous_permissions == channel.permissions)
            and row.unique_id in self._by_install
        ):
            self.schedule(install=session.install_id)
        else:
            self.schedule()

    def _sensor_update(self, row, session, channel, batch, sensors):
        """Keep background telemetry separate from the status snapshot that grants control."""
        data = dict(row.data)
        data[SENSOR_UPDATES] = True
        if session is channel:
            session.sensor_until = self.hass.loop.time() + STATUS_AGE.total_seconds()
            session.sensor_frequency = (
                sensors.frequency if sensors.enabled and sensors.remote else None
            )
            session.sensor_background = sensors.enabled and sensors.background
        if sensors.sampled:
            batch.sample_order = max(batch.sample_order, session.order)
            if sensors.retain is not None and "phone_sensors" in data:
                batch.restrict_readings(data, PHONE_CORE | sensors.retain)
                self._phone_choices(row, data, sensors.retain, session.device_id)
            keys = sensors.readings.keys() & (
                BATTERY | {"last_check_in", "interactive"}
            )
            data["known"] = sorted(set(data.get("known", ())) | keys)
            readings = {**sensors.readings, **sensors.history(sensors.sampled)}
            batch.update_readings(data, readings, sampled=sensors.sampled, partial=True)
        if data != row.data:
            self.hass.config_entries.async_update_subentry(self.entry, row, data=data)
            return self.entry.subentries[session.row_id]
        return row

    def _phone_choices(self, row, data, selected, device_id):
        """Match Android choices to HA's disabled list. Respect per-entity user overrides."""
        previous = set(data.get("phone_sensors", ()))
        data["phone_sensors"] = sorted(selected)
        if previous == selected:
            return
        registry = er.async_get(self.hass)
        disabled = er.RegistryEntryDisabler.INTEGRATION
        for key in previous ^ selected:
            if data.get(tracking.FEATURE) and key in tracking.ACCURACY:
                continue
            domain = "binary_sensor" if key in phone.PHONE_BINARY else "sensor"
            uid = f"{row.unique_id}_diag_{key}"
            eid = registry.async_get_entity_id(domain, DOMAIN, uid)
            item = registry.async_get(eid) if eid else None
            if (
                not item
                or item.config_entry_id != self.entry.entry_id
                or item.config_subentry_id != row.subentry_id
                or item.device_id != device_id
            ):
                continue
            if key in selected and item.disabled_by is disabled:
                registry.async_update_entity(eid, disabled_by=None)
                # A disabled platform object has no state. Reattach the entity to this
                # snapshot before Core's delayed reload, even if View closes immediately.
                self.entities.pop(uid, None)
            elif (
                key not in selected
                and stock_entity(item, row, device_id, phone_diagnostic=True)
            ):
                registry.async_update_entity(eid, disabled_by=disabled)

    def sync_optional(self, session, msg):
        """Follow explicit choices only. Missing data and expired grants are not opt-outs."""
        choices = {}
        if isinstance(grants := msg.get("permissions"), dict):
            choices.update(dict.fromkeys(FINDER, grants["finder"]))
        if msg.get("location") is not None:
            choices["tracker"] = True
        elif tracking.FEATURE in msg and msg[tracking.FEATURE]["mode"] == "off":
            choices["tracker"] = False

        registry = er.async_get(self.hass)
        disabled = er.RegistryEntryDisabler.INTEGRATION
        for key, enabled in choices.items():
            uid = f"{session.install_id}_{key}"
            eid = registry.async_get_entity_id(OPTIONAL_ENTITIES[key], DOMAIN, uid)
            item = registry.async_get(eid) if eid else None
            if (
                not item
                or item.config_entry_id != self.entry.entry_id
                or item.config_subentry_id != session.row_id
                or item.device_id != session.device_id
            ):
                continue
            if not enabled and not item.disabled:
                registry.async_update_entity(eid, disabled_by=disabled)
            elif enabled and item.disabled_by is disabled:
                registry.async_update_entity(eid, disabled_by=None)
                # Attach immediately, before Home Assistant's coalesced reload.
                self.entities.pop(uid, None)
                self._by_install.pop(session.install_id, None)

    def _first_use(self, row, report, keys):
        """Delay optional entity creation, preserving all existing IDs even when offline."""
        registry = er.async_get(self.hass)
        for key, domain in OPTIONAL_ENTITIES.items():
            if key not in keys or (key in FINDER and report.allows(key)):
                continue
            if key == "tracker" and (
                report.location is not None or report.zone_ids is not None
            ):
                continue
            uid = f"{row.unique_id}_{key}"
            if uid not in self.entities and not registry.async_get_entity_id(
                domain, DOMAIN, uid
            ):
                keys.discard(key)

    def _invalidate(self, row, *, new_status=False):
        install = row.unique_id
        report = self.report(row)
        button = self.entities.get(f"{install}_{CAPTURE}")
        image = self.entities.get(f"{install}_{IMAGE}")
        if image and (not report.capture_permitted or not button or not button.linked):
            image.clear()
        if channel := self.channels.get(install):
            if channel.face_change:
                desired, done = channel.face_change
                if not done.done() and new_status and report.admin_ready:
                    if report.face_state == desired:
                        done.set_result(True)
                    elif report.face_state not in ("on", "off"):
                        done.set_result(False)
            if channel.schedule_change:
                channel.schedule_change.observe(report, new_status)
            if channel.protection:
                channel.protection.observe(report, new_status)
            for receipt, (key, timer, access) in list(channel.pending.items()):
                keys = (key, *access.controls) if access else (key,)
                if any(
                    not (entity := self.entities.get(f"{install}_{required}"))
                    or not entity.linked
                    or not report.allows(required)
                    for required in keys
                ):
                    timer.cancel()
                    channel._expire(receipt)
        for pending in list(self.captures.values()):
            if pending.button.source_id == install and not pending.valid():
                pending.cancel()

    @callback
    def _refresh(self):
        self._pending = None
        if self._stopped or self.entry.state not in (
            ConfigEntryState.SETUP_IN_PROGRESS,
            ConfigEntryState.LOADED,
        ):
            return
        dirty, self._dirty = self._dirty, set()
        full, self._full = self._full, False
        if dirty and not full:
            for install in dirty:
                row_id, entities = self._by_install[install]
                row = self.entry.subentries.get(row_id)
                if row is None or row.unique_id != install or not self.device(row):
                    break
                self._invalidate(row)
                report = self.report(row)
                for entity in entities:
                    entity.refresh(report)
                    self.sync_visibility(entity)
            else:
                return
        for session in list(self.sessions.values()):
            if not session.valid():
                session.close(
                    "revoked"
                    if session.row_id not in self.entry.subentries
                    else "unavailable"
                )
        self.managed.refresh()
        devices = {r.unique_id: self.device(r) for r in self.entry.subentries.values()}
        names = {k: (d.name_by_user or d.name) for k, d in devices.items() if d}
        frequency = Counter(names.values())
        for removed in self.batches.keys() - names.keys():
            del self.batches[removed]
        current = {}
        by_install = {}
        for row in list(self.entry.subentries.values()):
            install = row.unique_id
            device = devices[install]
            if not device:
                continue
            if (
                is_app_version(row.data["app_version"])
                and device.sw_version != (version := software_version(row.data))
            ):
                device = dr.async_get(self.hass).async_update_device(
                    device.id, sw_version=version
                )
            title = names[install] or row.data["name"]
            if frequency[title] > 1:
                title += " · " + device.id[-6:]
            if title != row.data["default_title"]:
                self.hass.config_entries.async_update_subentry(
                    self.entry,
                    row,
                    title=title
                    if row.title == row.data["default_title"]
                    else row.title,
                    data={**row.data, "default_title": title},
                )
                row = self.entry.subentries[row.subentry_id]
            self._invalidate(row)
            report = self.report(row)
            keys = report.controls
            # The catalogue is a UI capability. Showing its disabled rows never
            # depends on sampling, Android permissions or an active subscription.
            if row.data.get("phone_personal") and row.data["platform"] == "Android":
                keys.update(f"diag_{key}" for key in phone.PHONE_READINGS)
            self._first_use(row, report, keys)
            attached = []
            by_install[install] = (row.subentry_id, attached)
            for supported, factory, add in self.platforms:
                new = []
                for key in sorted(supported & keys):
                    uid = f"{install}_{key}"
                    entity = self.entities.get(uid)
                    if (
                        not entity
                        or entity.row_id != row.subentry_id
                        or entity.device_id != device.id
                    ):
                        entity = factory(self.entry, row, device, key, report)
                        new.append(entity)
                    else:
                        entity.refresh(report)
                        self.sync_visibility(entity)
                    current[uid] = entity
                    attached.append(entity)
                if new:
                    add(new, config_subentry_id=row.subentry_id)
        self._by_install = by_install
        self.entities = current
        self.notifications.prune(self)
        # Only reconcile entity types that the loaded platforms actually own.
        # An unknown registry row cannot create a control or change user preferences.
        supported_keys = {key for keys, _, _ in self.platforms for key in keys}
        registry = er.async_get(self.hass)
        for item in er.async_entries_for_config_entry(registry, self.entry.entry_id):
            if item.platform != DOMAIN or item.unique_id in current:
                continue
            # Unsupported registrations stay inert. Their registry preferences
            # belong to the user and must survive until the registration is removed.
            row = self.entry.subentries.get(item.config_subentry_id)
            if row is None or (
                self.native(row)
                and item.unique_id.startswith(f"{row.unique_id}_")
                and item.unique_id.removeprefix(f"{row.unique_id}_") in supported_keys
            ):
                registry.async_remove(item.entity_id)
