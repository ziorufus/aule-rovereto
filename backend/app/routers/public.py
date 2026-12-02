import colorsys
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import DaySync, Event, EventType, LayerMapping, Map, Room
from ..schemas import DayEventsOut, EventOut, EventTypeOut, LayerOut, MapOut, RoomOut

router = APIRouter(prefix="/api", tags=["public"])

DEFAULT_EVENT_COLOR = "#C5FFB1"

# Tipi di evento da NON mostrare nella legenda (gli eventi restano comunque visibili su mappa ed elenco).
# Il nome è quello del campo `type` di EasyAcademy.
# - chiusura_type: chiusure per festività, es. "Festività: Immacolata concezione" (tutte le aule, 00:00–24:00)
LEGEND_HIDDEN_TYPES = {
    "chiusura_type",
    "Aula occupata"
}

# I pastelli di EasyAcademy sono molto chiari: li scuriamo un po' in uscita (nel DB restano originali).
# Luminosità HLS ridotta di SHADE_DARKEN, saturazione moltiplicata per SHADE_SATURATION.
SHADE_DARKEN = 0.20
SHADE_SATURATION = 0.70


def shade_color(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return hex_color
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(hue, max(0.0, light - SHADE_DARKEN), sat * SHADE_SATURATION)
    return "#{:02X}{:02X}{:02X}".format(*(round(x * 255) for x in (r, g, b)))


def serialize_map(m: Map, rooms: dict[str, Room], cls=MapOut, **extra):
    by_layer = {lm.layer_id: lm for lm in m.mappings}
    layers = []
    for layer_id in m.layers:
        lm = by_layer.get(layer_id)
        room = rooms.get(lm.room_code) if lm and lm.room_code else None
        layers.append(
            LayerOut(
                layer_id=layer_id,
                room_code=lm.room_code if lm else None,
                label=lm.label if lm else None,
                display_label=lm.display_label if lm else None,
                unusable=lm.unusable if lm else False,
                room=RoomOut(code=room.code, name=room.name, capacity=room.capacity, area=room.area)
                if room
                else None,
            )
        )
    return cls(
        id=m.id,
        name=m.name,
        position=m.position,
        svg_url=f"/api/maps/{m.id}/svg?v={int(m.updated_at.timestamp())}",
        layers=layers,
        updated_at=m.updated_at,
        **extra,
    )


def load_maps(db: Session) -> list[Map]:
    return list(
        db.scalars(select(Map).options(selectinload(Map.mappings)).order_by(Map.position, Map.id))
    )


@router.get("/maps", response_model=list[MapOut])
def list_maps(db: Session = Depends(get_db)):
    rooms = {r.code: r for r in db.scalars(select(Room))}
    return [serialize_map(m, rooms) for m in load_maps(db)]


@router.get("/maps/{map_id}/svg")
def map_svg(map_id: int, db: Session = Depends(get_db)):
    m = db.get(Map, map_id)
    if not m:
        raise HTTPException(404, "Mappa non trovata")
    return Response(
        m.svg,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
        },
    )


@router.get("/events", response_model=DayEventsOut)
def day_events(date: date, db: Session = Depends(get_db)):
    mapped = select(LayerMapping.room_code).where(LayerMapping.room_code.is_not(None))
    events = db.scalars(
        select(Event)
        .where(Event.day == date, Event.room_code.in_(mapped))
        .order_by(Event.room_code, Event.start)
    )
    colors = {t.name: t.color for t in db.scalars(select(EventType))}
    sync = db.get(DaySync, date)
    return DayEventsOut(
        date=date,
        synced_at=sync.synced_at if sync else None,
        last_sync=db.scalar(select(func.max(DaySync.synced_at))),
        events=[
            EventOut(
                room_code=e.room_code,
                start=e.start,
                end=e.end,
                name=e.name,
                type=e.type,
                color=shade_color(colors.get(e.type, DEFAULT_EVENT_COLOR)),
                teachers=e.teachers,
            )
            for e in events
        ],
        types=[
            EventTypeOut(name=name, color=shade_color(c))
            for name, c in sorted(colors.items())
            if name not in LEGEND_HIDDEN_TYPES
        ],
    )
