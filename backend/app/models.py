from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Room(Base):
    """Aula come restituita da `all_rooms` dell'API EasyAcademy."""

    __tablename__ = "rooms"

    code: Mapped[str] = mapped_column(String(100), primary_key=True)  # es. "E0705/AM"
    name: Mapped[str] = mapped_column(String(300))
    capacity: Mapped[int | None] = mapped_column(Integer)
    area_code: Mapped[str | None] = mapped_column(String(50))
    area: Mapped[str | None] = mapped_column(String(300))
    last_seen: Mapped[datetime] = mapped_column(DateTime)


class Event(Base):
    """Prenotazione di un'aula in un giorno (eventi annullati esclusi)."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_day_room", "day", "room_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(String(50))
    day: Mapped[date] = mapped_column(Date)
    room_code: Mapped[str] = mapped_column(String(100))
    start: Mapped[str] = mapped_column(String(5))  # "HH:MM"
    end: Mapped[str] = mapped_column(String(5))
    name: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(100))
    teachers: Mapped[str] = mapped_column(Text, default="")


class EventType(Base):
    """Colore stabile per ogni tipo di evento (presi in ordine dalla palette `colori`)."""

    __tablename__ = "event_types"

    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    color: Mapped[str] = mapped_column(String(20))


class DaySync(Base):
    """Ultimo aggiornamento riuscito di un giorno."""

    __tablename__ = "day_syncs"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime)
    n_events: Mapped[int] = mapped_column(Integer)


class SyncState(Base):
    """Stato persistente della rotazione (chiave/valore)."""

    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Map(Base):
    __tablename__ = "maps"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)
    svg: Mapped[str] = mapped_column(Text)
    layers: Mapped[list[str]] = mapped_column(JSON)  # id dei livelli-aula (no sfondo/scritte)
    updated_at: Mapped[datetime] = mapped_column(DateTime)

    mappings: Mapped[list["LayerMapping"]] = relationship(
        back_populates="map", cascade="all, delete-orphan", passive_deletes=True
    )


class LayerMapping(Base):
    __tablename__ = "layer_mappings"
    __table_args__ = (UniqueConstraint("map_id", "layer_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    map_id: Mapped[int] = mapped_column(ForeignKey("maps.id", ondelete="CASCADE"))
    layer_id: Mapped[str] = mapped_column(String(200))
    room_code: Mapped[str | None] = mapped_column(String(100))
    label: Mapped[str | None] = mapped_column(String(100))  # etichetta breve sulla mappa
    # Nome breve usato solo nelle miniature del display all'ingresso (facoltativo, per i nomi lunghi)
    display_label: Mapped[str | None] = mapped_column(String(50))
    # Aula non utilizzabile: quando non è prenotata appare "non utilizzabile" (righine rosse) anziché libera
    unusable: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    map: Mapped[Map] = relationship(back_populates="mappings")
