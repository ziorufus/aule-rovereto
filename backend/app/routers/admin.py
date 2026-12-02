from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..config import get_settings
from ..db import get_db
from ..models import DaySync, LayerMapping, Map, Room, SyncState
from ..schemas import AdminMapOut, LayerMappingIn, OrderIn, RoomOut, SyncStatusOut
from ..svg import SvgError, process_svg
from .public import load_maps, serialize_map

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

MAX_SVG_BYTES = 5 * 1024 * 1024


async def _read_svg(file: UploadFile):
    data = await file.read(MAX_SVG_BYTES + 1)
    if len(data) > MAX_SVG_BYTES:
        raise HTTPException(413, "File SVG troppo grande (max 5 MB)")
    try:
        return process_svg(data)
    except SvgError as e:
        raise HTTPException(422, str(e)) from e


def _rooms(db: Session) -> dict[str, Room]:
    return {r.code: r for r in db.scalars(select(Room))}


def _get_map(db: Session, map_id: int) -> Map:
    m = db.get(Map, map_id)
    if not m:
        raise HTTPException(404, "Mappa non trovata")
    return m


def _out(db: Session, m: Map, warnings: list[str] | None = None) -> AdminMapOut:
    db.refresh(m)
    return serialize_map(m, _rooms(db), cls=AdminMapOut, warnings=warnings or [])


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db)):
    return [
        RoomOut(code=r.code, name=r.name, capacity=r.capacity, area=r.area)
        for r in db.scalars(select(Room).order_by(Room.code))
    ]


@router.get("/maps", response_model=list[AdminMapOut])
def list_maps(db: Session = Depends(get_db)):
    rooms = _rooms(db)
    return [serialize_map(m, rooms, cls=AdminMapOut) for m in load_maps(db)]


@router.post("/maps", response_model=AdminMapOut, status_code=201)
async def create_map(name: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    processed = await _read_svg(file)
    position = (db.scalar(select(func.max(Map.position))) or 0) + 1
    m = Map(
        name=name.strip() or "Mappa",
        position=position,
        svg=processed.svg,
        layers=processed.layers,
        updated_at=datetime.now(),
    )
    db.add(m)
    db.commit()
    return _out(db, m, processed.warnings)


@router.patch("/maps/{map_id}", response_model=AdminMapOut)
async def update_map(
    map_id: int,
    name: str | None = Form(None),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    """Rinomina e/o sostituisce l'SVG. Le associazioni dei livelli ancora presenti restano."""
    m = _get_map(db, map_id)
    warnings: list[str] = []
    if name is not None and name.strip():
        m.name = name.strip()
    if file is not None:
        processed = await _read_svg(file)
        m.svg = processed.svg
        m.layers = processed.layers
        warnings = processed.warnings
        keep = set(processed.layers)
        m.mappings = [lm for lm in m.mappings if lm.layer_id in keep]
    m.updated_at = datetime.now()
    db.commit()
    return _out(db, m, warnings)


@router.put("/maps/{map_id}/layers", response_model=AdminMapOut)
def set_layers(map_id: int, items: list[LayerMappingIn], db: Session = Depends(get_db)):
    m = _get_map(db, map_id)
    valid_layers = set(m.layers)
    existing = {lm.layer_id: lm for lm in m.mappings}
    for item in items:
        if item.layer_id not in valid_layers:
            raise HTTPException(422, f"Livello '{item.layer_id}' non presente nell'SVG")
        room_code = item.room_code or None
        label = (item.label or "").strip() or None
        display_label = (item.display_label or "").strip()[:50] or None
        lm = existing.get(item.layer_id)
        if room_code is None and label is None and display_label is None and not item.unusable:
            if lm:
                m.mappings.remove(lm)
            continue
        if lm is None:
            lm = LayerMapping(layer_id=item.layer_id)
            m.mappings.append(lm)
        lm.room_code = room_code
        lm.label = label
        lm.display_label = display_label
        lm.unusable = item.unusable
    db.commit()
    return _out(db, m)


@router.put("/maps/order", response_model=list[AdminMapOut])
def reorder_maps(body: OrderIn, db: Session = Depends(get_db)):
    maps = {m.id: m for m in db.scalars(select(Map))}
    if set(body.ids) != set(maps):
        raise HTTPException(422, "L'ordine deve contenere tutte le mappe")
    for pos, map_id in enumerate(body.ids, start=1):
        maps[map_id].position = pos
    db.commit()
    return list_maps(db)


@router.delete("/maps/{map_id}", status_code=204)
def delete_map(map_id: int, db: Session = Depends(get_db)):
    db.delete(_get_map(db, map_id))
    db.commit()


@router.get("/sync", response_model=SyncStatusOut)
def sync_status(db: Session = Depends(get_db)):
    s = get_settings()
    state = {row.key: row.value for row in db.scalars(select(SyncState))}
    return SyncStatusOut(
        enabled=s.sync_enabled,
        num_days=s.num_days,
        query_interval=s.query_interval,
        today_every_n_ticks=s.today_every_n_ticks,
        last_run=state.get("last_run"),
        last_error=state.get("last_error"),
        cursor=state.get("cursor"),
        days_synced=db.scalar(select(func.count()).select_from(DaySync)) or 0,
        rooms=db.scalar(select(func.count()).select_from(Room)) or 0,
    )
