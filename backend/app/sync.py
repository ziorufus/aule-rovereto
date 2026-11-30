"""Sincronizzazione a rotazione con EasyAcademy.

Ogni QUERY_INTERVAL minuti viene interrogato un giorno: la rotazione va da oggi a
oggi + NUM_DAYS - 1 e poi ricomincia. Ogni TODAY_EVERY_N_TICKS tick, invece del giorno
successivo della rotazione, viene riaggiornato oggi (che quindi è escluso dalla rotazione).
I giorni passati non vengono più interrogati, ma restano nel database.

Con più worker uvicorn solo il processo che ottiene il lock su LOCK_FILE esegue la
sincronizzazione; gli altri riprovano periodicamente a ottenerlo.
"""

import asyncio
import fcntl
import html
import logging
import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import Settings
from .db import SessionLocal
from .models import DaySync, Event, EventType, Room, SyncState

log = logging.getLogger("aule.sync")

# --- Parametri della chiamata (modificabili) ---------------------------------------
EASYACADEMY_URL = "https://easyacademy.unitn.it/AgendaStudentiUnitn/rooms_call.php"
DATE_PLACEHOLDER = "DATE"
DATE_FORMAT = "%d-%m-%Y"
EASYACADEMY_BODY = (
    "form-type=rooms&view=rooms&include=rooms&aula=&sede_get%5B%5D=E0705&sede%5B%5D=E0705"
    "&aula%5B%5D=all&date=DATE&_lang=it&list=&week_grid_type=-1&ar_codes_=&ar_select_="
    "&col_cells=0&empty_box=0&only_grid=0&highlighted_date=0&all_events=0&_lang=it"
)
REQUEST_TIMEOUT = 60  # secondi
# Il server rifiuta (403) lo User-Agent di default di httpx: serve un UA esplicito
USER_AGENT = "aule-dipartimento/1.0"
LOCK_RETRY_SECONDS = 60

# Colore usato se l'API non fornisce la palette
FALLBACK_COLOR = "#C5FFB1"
# Come nel sito originale, le chiusure hanno un colore fisso
FIXED_TYPE_COLORS = {"chiusura_type": "#BDF2F2"}
# ------------------------------------------------------------------------------------

TAG_RE = re.compile(r"<[^>]+>")


def clean_text(value: str | None) -> str:
    text = html.unescape(TAG_RE.sub(" ", value or ""))
    return " ".join(text.split())


def hhmm(value: str) -> str:
    return value[:5]


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)


def build_body(day: date) -> str:
    return EASYACADEMY_BODY.replace(DATE_PLACEHOLDER, day.strftime(DATE_FORMAT))


async def fetch_day(client: httpx.AsyncClient, day: date) -> dict:
    resp = await client.post(
        EASYACADEMY_URL,
        content=build_body(day),
        headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
    )
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict) or "events" not in payload or "all_rooms" not in payload:
        raise ValueError("Risposta EasyAcademy senza 'events' o 'all_rooms'")
    return payload


def _type_color(db: Session, type_name: str, palette: list[str], cache: dict[str, str]) -> str:
    if type_name in cache:
        return cache[type_name]
    existing = db.get(EventType, type_name)
    if existing is None:
        color = FIXED_TYPE_COLORS.get(type_name)
        if color is None:
            n = db.scalar(select(func.count()).select_from(EventType)) or 0
            color = palette[n % len(palette)] if palette else FALLBACK_COLOR
        existing = EventType(name=type_name, color=color)
        db.add(existing)
        db.flush()
    cache[type_name] = existing.color
    return existing.color


def store_day(db: Session, day: date, payload: dict, now: datetime) -> int:
    """Salva aule ed eventi di un giorno sostituendo quelli presenti. Ritorna il n. di eventi."""
    rooms = payload.get("all_rooms") or {}
    if isinstance(rooms, dict):
        for code, r in rooms.items():
            room = db.get(Room, code) or Room(code=code)
            room.name = clean_text(r.get("room_name")) or code
            room.capacity = r.get("capacity") if isinstance(r.get("capacity"), int) else None
            room.area_code = r.get("area_code")
            room.area = r.get("area")
            room.last_seen = now
            db.merge(room)

    palette = [c for c in (payload.get("colori") or []) if isinstance(c, str)]
    colors: dict[str, str] = {}

    db.execute(delete(Event).where(Event.day == day))
    n = 0
    for e in payload.get("events") or []:
        if str(e.get("Annullato", "0")) == "1" or not e.get("CodiceAula"):
            continue
        type_name = e.get("type") or e.get("tipo") or "Evento"
        _type_color(db, type_name, palette, colors)
        db.add(
            Event(
                source_id=str(e.get("id", "")),
                day=day,
                room_code=e["CodiceAula"],
                start=hhmm(e.get("from", "00:00")),
                end=hhmm(e.get("to", "00:00")),
                name=clean_text(e.get("name") or e.get("nome")) or "Evento",
                type=type_name,
                teachers=clean_text(e.get("utenti")),
            )
        )
        n += 1

    db.merge(DaySync(day=day, synced_at=now, n_events=n))
    return n


# --- Stato della rotazione ------------------------------------------------------------

def _get_state(db: Session, key: str) -> str | None:
    row = db.get(SyncState, key)
    return row.value if row else None


def _set_state(db: Session, key: str, value: str) -> None:
    db.merge(SyncState(key=key, value=value))


def next_target(db: Session, today: date, settings: Settings) -> tuple[date, dict[str, str]]:
    """Calcola il prossimo giorno da interrogare e lo stato da salvare se la richiesta riesce."""
    tick = int(_get_state(db, "tick") or 0) + 1
    n = settings.today_every_n_ticks
    num_days = max(settings.num_days, 1)
    new_state = {"tick": str(tick)}

    if n > 0 and (tick % n == 0 or num_days == 1):
        return today, new_state

    first = today + timedelta(days=1) if n > 0 else today
    last = today + timedelta(days=num_days - 1)
    raw = _get_state(db, "cursor")
    cursor = date.fromisoformat(raw) if raw else first
    if cursor < first or cursor > last:
        cursor = first
    following = cursor + timedelta(days=1)
    new_state["cursor"] = (following if following <= last else first).isoformat()
    return cursor, new_state


class FileLock:
    def __init__(self, path: str):
        self.path = path
        self.fd: int | None = None

    def try_acquire(self) -> bool:
        if self.fd is not None:
            return True
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        self.fd = fd
        return True

    def release(self) -> None:
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None


class SyncWorker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.tz = ZoneInfo(settings.timezone)
        self.lock = FileLock(settings.lock_file)

    def _now(self) -> datetime:
        return datetime.now(self.tz).replace(tzinfo=None)

    async def tick(self, client: httpx.AsyncClient) -> None:
        now = self._now()
        with SessionLocal() as db:
            day, new_state = next_target(db, now.date(), self.settings)
        try:
            payload = await fetch_day(client, day)
        except Exception as e:  # rete, HTTP, JSON: si riprova lo stesso giorno al prossimo tick
            log.warning("Sync %s fallita: %s", day, e)
            with SessionLocal() as db:
                _set_state(db, "last_error", f"{now.isoformat(timespec='seconds')} {day}: {e}")
                db.commit()
            return

        def _store() -> int:
            with SessionLocal() as db:
                n = store_day(db, day, payload, self._now())
                for k, v in new_state.items():
                    _set_state(db, k, v)
                _set_state(db, "last_run", f"{self._now().isoformat(timespec='seconds')} {day}")
                db.commit()
                return n

        n = await asyncio.to_thread(_store)
        log.info("Sync %s: %d eventi", day, n)

    async def run(self) -> None:
        while not self.lock.try_acquire():
            await asyncio.sleep(LOCK_RETRY_SECONDS)
        log.info("Lock di sincronizzazione ottenuto (pid %s)", os.getpid())
        try:
            async with make_client() as client:
                while True:
                    try:
                        await self.tick(client)
                    except Exception:
                        log.exception("Errore inatteso nella sincronizzazione")
                    await asyncio.sleep(self.settings.query_interval * 60)
        finally:
            self.lock.release()
