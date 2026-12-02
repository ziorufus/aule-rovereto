from datetime import date, datetime

from pydantic import BaseModel


class RoomOut(BaseModel):
    code: str
    name: str
    capacity: int | None = None
    area: str | None = None


class LayerOut(BaseModel):
    layer_id: str
    room_code: str | None = None
    label: str | None = None
    display_label: str | None = None
    unusable: bool = False
    room: RoomOut | None = None


class MapOut(BaseModel):
    id: int
    name: str
    position: int
    svg_url: str
    layers: list[LayerOut]
    updated_at: datetime


class AdminMapOut(MapOut):
    warnings: list[str] = []


class EventOut(BaseModel):
    room_code: str
    start: str
    end: str
    name: str
    type: str
    color: str
    teachers: str


class EventTypeOut(BaseModel):
    name: str
    color: str


class DayEventsOut(BaseModel):
    date: date
    synced_at: datetime | None
    last_sync: datetime | None  # ultima chiamata riuscita a EasyAcademy (qualsiasi giorno)
    events: list[EventOut]
    types: list[EventTypeOut]  # tutti i tipi di evento noti, per la legenda


class LayerMappingIn(BaseModel):
    layer_id: str
    room_code: str | None = None
    label: str | None = None
    display_label: str | None = None
    unusable: bool = False


class OrderIn(BaseModel):
    ids: list[int]


class SyncStatusOut(BaseModel):
    enabled: bool
    num_days: int
    query_interval: float
    today_every_n_ticks: int
    last_run: str | None
    last_error: str | None
    cursor: str | None
    days_synced: int
    rooms: int
