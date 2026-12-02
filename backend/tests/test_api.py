from datetime import date, datetime

from app.db import SessionLocal
from app.models import EventType
from app.sync import store_day

from .conftest import EXAMPLES, fake_payload


def _upload(c, name, filename):
    return c.post(
        "/api/admin/maps",
        data={"name": name},
        files={"file": (filename, (EXAMPLES / filename).read_bytes(), "image/svg+xml")},
    )


def test_admin_requires_login(client):
    assert client.get("/api/admin/maps").status_code == 401
    assert client.get("/api/auth/me").json() == {"user": None, "is_admin": False}


def test_csrf_header_required():
    """Con sessione admin ma senza X-Requested-With i metodi non sicuri sono rifiutati."""
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from app.auth import require_admin

    req = SimpleNamespace(method="POST", headers={}, session={"user": {"email": "ADMIN@example.org"}})
    with pytest.raises(HTTPException) as e:
        require_admin(req)
    assert e.value.status_code == 403
    req.headers = {"x-requested-with": "fetch"}
    assert require_admin(req)["email"] == "ADMIN@example.org"
    req.session = {"user": {"email": "other@example.org"}}
    with pytest.raises(HTTPException) as e:
        require_admin(req)
    assert e.value.status_code == 401


def test_full_flow(admin):
    with SessionLocal() as db:
        store_day(db, date(2026, 12, 1), fake_payload("01-12-2026"), datetime.now())
        db.commit()

    r1 = _upload(admin, "Piano 1", "mappa-piomarta-1.svg")
    assert r1.status_code == 201, r1.text
    m1 = r1.json()
    assert m1["warnings"] == []
    r0 = _upload(admin, "Piano terra", "mappa-piomarta-0.svg")
    m0 = r0.json()

    # nessuna aula mappata: nessun evento esposto
    day = admin.get("/api/events", params={"date": "2026-12-01"}).json()
    assert day["events"] == []
    assert {t["name"] for t in day["types"]} >= {"Lezione"}
    # ultima chiamata riuscita: vale anche per un giorno mai sincronizzato
    assert day["last_sync"] is not None
    assert admin.get("/api/events", params={"date": "2027-01-01"}).json()["last_sync"] == day["last_sync"]

    r = admin.put(
        f"/api/admin/maps/{m1['id']}/layers",
        json=[{"layer_id": "magna", "room_code": "E0705/AM", "label": "Magna"},
              {"layer_id": "aula-11", "room_code": "E0705/A11 I"}],
    )
    assert r.status_code == 200, r.text
    layers = {l["layer_id"]: l for l in r.json()["layers"]}
    assert layers["magna"]["room"]["name"] == "Aula Magna" and layers["magna"]["label"] == "Magna"
    assert layers["magna"]["unusable"] is False
    assert admin.put(f"/api/admin/maps/{m1['id']}/layers", json=[{"layer_id": "nope"}]).status_code == 422

    # flag "non utilizzabile": si salva, si toglie, e da solo basta a tenere la riga
    r = admin.put(f"/api/admin/maps/{m1['id']}/layers",
                  json=[{"layer_id": "aula-11", "room_code": "E0705/A11 I", "unusable": True}])
    assert {l["layer_id"]: l for l in r.json()["layers"]}["aula-11"]["unusable"] is True
    pub = {l["layer_id"]: l for m in admin.get("/api/maps").json() for l in m["layers"]}
    assert pub["aula-11"]["unusable"] is True
    r = admin.put(f"/api/admin/maps/{m1['id']}/layers", json=[{"layer_id": "aula-11", "room_code": "E0705/A11 I"}])
    assert {l["layer_id"]: l for l in r.json()["layers"]}["aula-11"]["unusable"] is False

    # nome breve per il display: facoltativo, ripulito dagli spazi, esposto nell'API pubblica
    r = admin.put(f"/api/admin/maps/{m1['id']}/layers",
                  json=[{"layer_id": "aula-11", "room_code": "E0705/A11 I", "display_label": "  A11 "}])
    assert {l["layer_id"]: l for l in r.json()["layers"]}["aula-11"]["display_label"] == "A11"
    pub = {l["layer_id"]: l for m in admin.get("/api/maps").json() for l in m["layers"]}
    assert pub["aula-11"]["display_label"] == "A11" and pub["magna"]["display_label"] is None
    r = admin.put(f"/api/admin/maps/{m1['id']}/layers", json=[{"layer_id": "aula-11", "room_code": "E0705/A11 I"}])
    assert {l["layer_id"]: l for l in r.json()["layers"]}["aula-11"]["display_label"] is None

    ev = admin.get("/api/events", params={"date": "2026-12-01"}).json()
    assert ev["synced_at"] is not None
    assert {(e["room_code"], e["start"]) for e in ev["events"]} == {
        ("E0705/AM", "08:30"), ("E0705/AM", "11:00"), ("E0705/A11 I", "14:00")}
    assert all(e["color"].startswith("#") for e in ev["events"])

    # riordino: Piano terra prima
    r = admin.put("/api/admin/maps/order", json={"ids": [m0["id"], m1["id"]]})
    assert [m["name"] for m in r.json()] == ["Piano terra", "Piano 1"]
    public = admin.get("/api/maps").json()
    assert [m["name"] for m in public] == ["Piano terra", "Piano 1"]
    svg = admin.get(public[1]["svg_url"])
    assert svg.headers["content-type"].startswith("image/svg+xml") and b"magna" in svg.content

    # sostituzione SVG: le associazioni dei livelli spariti vengono rimosse
    r = admin.patch(
        f"/api/admin/maps/{m1['id']}",
        data={"name": "Primo piano"},
        files={"file": ("s.svg", (EXAMPLES / "mappa-piomarta-S.svg").read_bytes(), "image/svg+xml")},
    )
    assert r.json()["name"] == "Primo piano"
    assert all(l["room_code"] is None for l in r.json()["layers"])

    # eliminazione: anche le associazioni spariscono
    admin.put(f"/api/admin/maps/{m0['id']}/layers", json=[{"layer_id": "aula-7", "room_code": "E0705/AM"}])
    assert admin.delete(f"/api/admin/maps/{m0['id']}").status_code == 204
    from sqlalchemy import func, select

    from app.models import LayerMapping

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(LayerMapping).where(LayerMapping.map_id == m0["id"])) == 0
    assert admin.get("/api/admin/sync").json()["days_synced"] >= 1


def test_legend_hides_types(client):
    with SessionLocal() as db:
        db.add(EventType(name="chiusura_type", color="#BDF2F2"))
        db.commit()
    try:
        types = client.get("/api/events", params={"date": "2026-12-08"}).json()["types"]
        assert "chiusura_type" not in {t["name"] for t in types}
    finally:
        with SessionLocal() as db:
            db.delete(db.get(EventType, "chiusura_type"))
            db.commit()
