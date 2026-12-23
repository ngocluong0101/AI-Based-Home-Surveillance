"""
@author: Ngoc Luong <ngocluongg0101@gmail.com>

Request and response bodies.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

# What the engine may name a snapshot: a plain file name, so that it can never point outside SNAPSHOT_DIR.
SNAPSHOT_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,186}\.jpg$"

SourceType = Literal["file", "rtsp"]
EventType = Literal["PERSON_DETECTED", "FALL", "FIGHT", "RESTRICTED_AREA"]
EVENT_TYPES = ("PERSON_DETECTED", "FALL", "FIGHT", "RESTRICTED_AREA")
# How much an event matters (a badge in the app): a fall or a fight asks for someone to look now.
SEVERITY = {"PERSON_DETECTED": "info", "RESTRICTED_AREA": "medium", "FALL": "high", "FIGHT": "high"}
BehaviorName = Literal["fall", "fight", "zones"]
ZoneKind = Literal["restricted", "lie_ok", "ignore"]
MAX_ZONES = 8            # the engine's limit (BEHAVIOR_MAX_ZONES)
MAX_ZONE_POINTS = 32
_SCHEMES = {"file": ("file://",), "rtsp": ("rtsp://", "rtsps://")}


def mask_uri(uri: str) -> str:
    """The URI without credentials: user, password and the query string (it may hold a token). Never raises: one stored
    address that cannot be parsed must not take the whole camera list down."""
    try:
        parts = urlsplit(uri)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return uri.partition("://")[0] + "://***"
    if ":" in host:   # IPv6
        host = f"[{host}]"
    netloc = host + (f":{port}" if port else "")
    if parts.username is not None or parts.password is not None:
        netloc = "***@" + netloc
    return urlunsplit((parts.scheme, netloc, parts.path, "***" if parts.query else "", ""))


def _check_uri(source_type: str, uri: str) -> None:
    if not uri.lower().startswith(_SCHEMES[source_type]):
        raise ValueError(f"source_uri of a {source_type} camera must start with {' or '.join(_SCHEMES[source_type])}")
    # The messages never repeat the address: it may hold a password.
    if any(ord(c) < 32 or ord(c) == 127 for c in uri):   # the engine manager refuses the whole list over one of these
        raise ValueError("source_uri must not contain line breaks or other control characters")
    if source_type != "rtsp":
        return
    hint = "; special characters in the login must be percent-encoded (/ is %2F, # is %23, @ is %40)"
    try:
        parts = urlsplit(uri)
        host, _ = parts.hostname, parts.port   # reading the port checks it
    except ValueError:
        raise ValueError("source_uri has a bad host or port" + hint) from None
    if not host:
        raise ValueError("source_uri has no host")
    # What a password with a raw / or # looks like when the part before it happens to be a valid port.
    if "#" in uri or (parts.username is None and "@" in parts.path):
        raise ValueError("source_uri has a # or an @ in the wrong place" + hint)


class ZoneIn(BaseModel):
    """A polygon on the picture: coordinates relative to the frame (0..1, x to the right, y down)."""

    model_config = ConfigDict(extra="forbid")

    kind: ZoneKind                       # restricted: standing in it raises an alert; lie_ok: a bed or a sofa, lying there is no
                                         # fall; ignore: nothing in it is looked at (a TV, a mirror)
    zone_id: int | None = Field(default=None, ge=0, le=100000)   # left out: the next free number, from 1
    points: list[list[float]] = Field(min_length=3, max_length=MAX_ZONE_POINTS)

    @field_validator("points")
    @classmethod
    def _points_in_frame(cls, value: list[list[float]]) -> list[list[float]]:
        for point in value:
            if len(point) != 2 or not all(0.0 <= v <= 1.0 for v in point):
                raise ValueError("each point is [x, y] with both between 0 and 1")
        return value


class ZoneOut(BaseModel):
    kind: str
    zone_id: int
    points: list[list[float]]


def _check_rules(behaviors: list[str] | None, zones: list[ZoneIn] | None) -> None:
    if behaviors is not None and len(set(behaviors)) != len(behaviors):
        raise ValueError("behaviors lists a rule twice")
    if zones is None:
        return
    if len(zones) > MAX_ZONES:
        raise ValueError(f"at most {MAX_ZONES} zones per camera")
    taken = [z.zone_id for z in zones if z.zone_id is not None]
    if len(set(taken)) != len(taken):
        raise ValueError("two zones have the same zone_id")
    next_id = 1
    for z in zones:
        if z.zone_id is None:
            while next_id in taken:
                next_id += 1
            z.zone_id = next_id
            taken.append(next_id)


class CameraCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    source_type: SourceType
    source_uri: str = Field(min_length=1, max_length=2000)
    enabled: bool = True
    ai_enabled: bool = True
    conf_threshold: float = Field(default=0.25, ge=0, le=1)
    absence_timeout: float = Field(default=10.0, ge=0, le=86400)
    behaviors: list[BehaviorName] = Field(default_factory=list, max_length=3)
    zones: list[ZoneIn] = Field(default_factory=list, max_length=MAX_ZONES)
    fall_net: Literal[0, 1, 2] = 0   # what decides a fall: 0 rules, 1 skeleton network, 2 network or rules
    fall_net_thr: float = Field(default=0.95, ge=0, le=1)   # the network's score that counts as "fall"
    fall_net_k: int = Field(default=3, ge=1, le=100)        # this many such scores in a row make a fall

    @model_validator(mode="after")
    def _uri_matches_type(self) -> "CameraCreate":
        _check_uri(self.source_type, self.source_uri)
        _check_rules(self.behaviors, self.zones)
        return self


class CameraUpdate(BaseModel):
    """PATCH body: only the fields that are present change. source_type and source_uri go together."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    source_type: SourceType | None = None
    source_uri: str | None = Field(default=None, min_length=1, max_length=2000)
    enabled: bool | None = None
    ai_enabled: bool | None = None
    conf_threshold: float | None = Field(default=None, ge=0, le=1)
    absence_timeout: float | None = Field(default=None, ge=0, le=86400)
    behaviors: list[BehaviorName] | None = Field(default=None, max_length=3)
    zones: list[ZoneIn] | None = Field(default=None, max_length=MAX_ZONES)
    fall_net: Literal[0, 1, 2] | None = None
    fall_net_thr: float | None = Field(default=None, ge=0, le=1)
    fall_net_k: int | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def _no_nulls_and_pair(self) -> "CameraUpdate":
        _check_rules(self.behaviors, self.zones)
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        if ("source_type" in self.model_fields_set) != ("source_uri" in self.model_fields_set):
            raise ValueError("source_type and source_uri must be changed together")
        if self.source_type is not None and self.source_uri is not None:
            _check_uri(self.source_type, self.source_uri)
        return self


class CameraOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    source_type: SourceType
    source_uri: str   # masked, see mask_uri()
    enabled: bool
    ai_enabled: bool
    desired_state: Literal["running", "stopped"]
    conf_threshold: float
    absence_timeout: float
    behaviors: list[str]
    zones: list[ZoneOut]
    fall_net: Literal[0, 1, 2]
    fall_net_thr: float
    fall_net_k: int
    created_at: datetime
    updated_at: datetime

    @field_validator("source_uri")
    @classmethod
    def _mask(cls, value: str) -> str:
        return mask_uri(value)


_HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class SettingsUpdate(BaseModel):
    """PATCH /api/settings: only the settings that are present change."""

    model_config = ConfigDict(extra="forbid")

    alerts_enabled: bool | None = None
    quiet_hours_enabled: bool | None = None
    quiet_start: str | None = Field(default=None, pattern=_HHMM)   # "22:00", server's local time
    quiet_end: str | None = Field(default=None, pattern=_HHMM)
    snapshot_retention_days: int | None = Field(default=None, ge=1, le=365)
    default_conf_threshold: float | None = Field(default=None, ge=0, le=1)
    default_absence_timeout: float | None = Field(default=None, ge=0, le=86400)

    @model_validator(mode="after")
    def _no_nulls(self) -> "SettingsUpdate":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SettingsOut(BaseModel):
    """What the Settings page shows: the settings, plus what it may not change (read-only facts)."""

    alerts_enabled: bool
    quiet_hours_enabled: bool
    quiet_start: str
    quiet_end: str
    snapshot_retention_days: int
    default_conf_threshold: float
    default_absence_timeout: float
    telegram_configured: bool   # Telegram is set up in .env (token and chat id are never shown)
    snapshot_count: int         # snapshot files on disk
    snapshot_bytes: int
    version: str


class NotificationCheckOut(BaseModel):
    """Result of "send a test message": a Telegram that does not work is ok=False with a reason, not an HTTP error."""

    ok: bool
    message: str


class EngineInfo(BaseModel):
    manager: Literal["reachable", "unreachable", "not_configured"]
    state: str | None = None   # stopped | running | stopping | backoff | exited (the engine process)
    in_engine: bool | None = None   # the running process serves this camera
    applied: bool | None = None   # the manager has the current camera list
    starts: int | None = None
    last_exit_code: int | None = None


class EngineSummary(BaseModel):
    """The engine as a whole, for the Cameras page."""

    manager: Literal["reachable", "unreachable", "not_configured"]
    state: str | None = None       # stopped | running | stopping | backoff | exited
    capacity: int | None = None    # places in the running engine (or the next one); None = unknown, or no spare places
    running: int | None = None     # cameras the running engine serves
    wanted: int                    # cameras that should run now (enabled, not deleted, started)
    applied: bool | None = None    # the manager has the current list
    room: int | None = None        # free places for more cameras without a restart; None = unknown


class StreamInfo(BaseModel):
    """What the engine itself says about the camera, from its heartbeat (ROADMAP 3.6)."""

    reporting: bool   # a recent heartbeat names this camera; False = the engine is down, still starting, or not serving it
    state: Literal["RUNNING", "RECONNECTING", "ENDED"] | None = None
    fps: float | None = None
    last_frame_age: float | None = None   # seconds without a frame, as of the heartbeat
    heartbeat_age: float | None = None    # seconds since that heartbeat arrived; None = the engine never reported
    people: int | None = None             # tracked persons in the latest frame; None = the engine cannot tell (no recent frame)


class StreamLink(BaseModel):
    """Where a browser watches the camera. Never the camera's own address: the engine publishes the video to
    MediaMTX and only MediaMTX is named here."""

    camera_id: int
    whep_url: str     # WebRTC-HTTP egress protocol endpoint, for a player that speaks WHEP
    player_url: str   # MediaMTX's own page with a player, for a quick look or an <iframe>
    available: bool   # the engine is running this camera right now (a recent heartbeat names it)


class CameraStatus(BaseModel):
    camera_id: int
    enabled: bool
    desired_state: Literal["running", "stopped"]
    should_run: bool   # enabled and desired_state is running
    engine: EngineInfo
    stream: StreamInfo


class ConnectionCheckIn(BaseModel):
    """Either the address to try, or the id of a saved camera (whose address the API never shows, password included)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    camera_id: int | None = None
    source_type: SourceType | None = None
    source_uri: str | None = Field(default=None, min_length=1, max_length=2000)
    timeout: float = Field(default=5.0, ge=1, le=15)

    @model_validator(mode="after")
    def _one_of(self) -> "ConnectionCheckIn":
        if self.camera_id is not None:
            if self.source_type is not None or self.source_uri is not None:
                raise ValueError("give either camera_id or source_type with source_uri, not both")
        else:
            if self.source_type is None or self.source_uri is None:
                raise ValueError("give camera_id, or source_type together with source_uri")
            _check_uri(self.source_type, self.source_uri)
        return self


class ConnectionCheck(BaseModel):
    name: Literal["connect", "auth", "stream", "codec", "resolution", "file"]
    ok: bool
    message: str


class ConnectionCheckOut(BaseModel):
    ok: bool
    summary: str
    checks: list[ConnectionCheck]
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    latency_ms: int | None = None


class EventIn(BaseModel):
    """What the engine POSTs (event schema v1, ROADMAP 2.3). Unknown fields are ignored so that a
    newer engine can add some without breaking an older backend."""

    model_config = ConfigDict(extra="ignore")

    schema_version: Literal[1, 2]     # 2: a behaviour event (track_ids, occurred_at, zone_id); 1: PERSON_DETECTED
    event_id: uuid.UUID
    camera_id: int = Field(ge=0, le=2**31 - 1)
    pipeline_run_id: uuid.UUID
    type: EventType
    track_id: int = Field(ge=0, le=2**63 - 1)
    confidence: float = Field(ge=0, le=1)
    timestamp: AwareDatetime
    bbox: list[float] = Field(min_length=4, max_length=4)
    snapshot: str | None = Field(default=None, pattern=SNAPSHOT_NAME_PATTERN)
    # schema 2 only; an engine of schema 1 sends none of them
    track_ids: list[Annotated[int, Field(ge=0, le=2**63 - 1)]] | None = Field(default=None, min_length=1, max_length=2)
    zone_id: int | None = Field(default=None, ge=0, le=100000)
    occurred_at: AwareDatetime | None = None

    @field_validator("bbox")
    @classmethod
    def _bbox_relative(cls, value: list[float]) -> list[float]:
        if not all(0.0 <= v <= 1.0 for v in value):
            raise ValueError("bbox values are relative to the frame and must be between 0 and 1")
        return value


class HeartbeatCameraIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    camera_id: int = Field(ge=0, le=2**31 - 1)
    state: Literal["RUNNING", "RECONNECTING", "ENDED"]
    fps: float = Field(ge=0, le=1e9)
    last_frame_age: float = Field(ge=0, le=1e9)
    people: int | None = Field(default=None, ge=0, le=100000)   # absent: older engine, or it cannot tell right now


class HeartbeatIn(BaseModel):
    """What the engine POSTs every few seconds: one per process, all its cameras (ROADMAP 3.6)."""

    model_config = ConfigDict(extra="ignore")

    schema_version: Literal[1]
    run_id: uuid.UUID
    cameras: list[HeartbeatCameraIn] = Field(max_length=1024)


VERIFICATION_STATES = ("not_required", "pending", "confirmed", "rejected", "unverified")


class EventOut(BaseModel):
    event_id: uuid.UUID
    camera_id: int
    pipeline_run_id: uuid.UUID
    type: str
    track_id: int
    confidence: float
    timestamp: datetime          # when the event was reported
    bbox: list[float]
    track_ids: list[int]         # the people involved (a fight: two); [track_id] for older events
    zone_id: int | None
    occurred_at: datetime | None  # when the behaviour began (a fall: the impact); None for older events
    severity: str                # info | medium | high
    snapshot_url: str | None   # /api/events/{id}/snapshot, or None when there is no image
    status: str
    notify_status: str
    # VLM check (V2-6): not_required | pending | confirmed | rejected | unverified; the score is the VLM's probability of yes
    verification: str = "not_required"
    verification_score: float | None = None
    verification_reason: str | None = None


class EventPatch(BaseModel):
    """What a user may change on an event: whether it was looked at."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["new", "acknowledged"]


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    limit: int
    offset: int
