from datetime import date, datetime, timedelta

from sqlalchemy import delete, select

from app.config import Settings
from app.db import SessionLocal
from app.models import DaySync, Event, EventType, SyncState
from app.sync import build_body, next_target, store_day

from .conftest import fake_payload

DAY = date(2026, 11, 30)


def test_build_body_replaces_date():
    body = build_body(DAY)
    assert "&date=30-11-2026&" in body and "DATE" not in body


def test_store_day_replaces_and_filters(client):
    with SessionLocal() as db:
        n = store_day(db, DAY, fake_payload(), datetime(2026, 11, 30, 8))
        db.commit()
        assert n == 3  # l'evento annullato è escluso
        events = db.scalars(select(Event).where(Event.day == DAY).order_by(Event.start)).all()
        assert [e.name for e in events] == ["Analisi & algebra", "Seminario", "Statistica"]
        assert events[0].start == "08:30" and events[0].teachers == "MARIO ROSSI"
        colors = {t.name: t.color for t in db.scalars(select(EventType))}
        assert colors == {"Lezione": "#C5FFB1", "Istituzionale": "#FFE6BB"}

        # una seconda sincronizzazione sostituisce gli eventi del giorno
        payload = fake_payload()
        payload["events"] = payload["events"][:1]
        assert store_day(db, DAY, payload, datetime(2026, 11, 30, 9)) == 1
        db.commit()
        assert db.scalar(select(Event.name).where(Event.day == DAY)) == "Analisi & algebra"
        assert db.get(DaySync, DAY).n_events == 1


def _rotate(db, today, settings, ticks):
    seen = []
    for _ in range(ticks):
        day, state = next_target(db, today, settings)
        for k, v in state.items():
            db.merge(SyncState(key=k, value=v))
        seen.append(day)
    return seen


def test_rotation_with_today_every_2(client):
    s = Settings(num_days=4, today_every_n_ticks=2)
    with SessionLocal() as db:
        db.execute(delete(SyncState))
        seen = _rotate(db, DAY, s, 8)
        d = lambda n: DAY + timedelta(days=n)  # noqa: E731
        assert seen == [d(1), DAY, d(2), DAY, d(3), DAY, d(1), DAY]
        # il giorno dopo la rotazione riparte senza tornare indietro
        assert _rotate(db, d(2), s, 2)[0] == d(3)
        db.rollback()


def test_rotation_without_today_refresh(client):
    s = Settings(num_days=3, today_every_n_ticks=0)
    with SessionLocal() as db:
        db.execute(delete(SyncState))
        assert _rotate(db, DAY, s, 4) == [DAY, DAY + timedelta(1), DAY + timedelta(2), DAY]
        db.rollback()
